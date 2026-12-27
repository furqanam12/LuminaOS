#!/usr/bin/env python3
"""Behavioural tests for system/usr/libexec/lumina/lumina-swap-setup.

Runs the real shell helper against a temporary root tree with stubbed
privileged commands (fallocate, mkswap, swapon, findmnt, blkid, filefrag,
update-grub, update-initramfs) so the swapfile sizing, fstab, resume= and
idempotency logic is exercised without root or a real disk.
"""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "system/usr/libexec/lumina/lumina-swap-setup"
SH = shutil.which("sh") or shutil.which("bash")


@unittest.skipUnless(SH, "POSIX shell not available")
class SwapSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lumina-swap-")
        self.root = os.path.join(self.tmp, "root")
        self.bin = os.path.join(self.tmp, "bin")
        self.log = os.path.join(self.tmp, "stub.log")
        os.makedirs(os.path.join(self.root, "etc/default/grub.d"))
        os.makedirs(os.path.join(self.root, "etc/initramfs-tools/conf.d"))
        os.makedirs(os.path.join(self.root, "proc"))
        os.makedirs(os.path.join(self.root, "var/log"))
        os.makedirs(self.bin)
        with open(os.path.join(self.root, "etc/fstab"), "w") as f:
            f.write("UUID=root / ext4 errors=remount-ro 0 1\n")
        self.stub("fallocate", 'echo "fallocate $*" >> "$STUB_LOG"; : > "$3"')
        self.stub("chattr", 'echo "chattr $*" >> "$STUB_LOG"')
        self.stub("mkswap", 'echo "mkswap $*" >> "$STUB_LOG"')
        self.stub("swapon", 'echo "swapon $*" >> "$STUB_LOG"')
        self.stub("findmnt", 'echo "/dev/sda2"')
        self.stub("blkid", 'echo "11111111-2222-3333-4444-555555555555"')
        self.stub("filefrag", 'printf " ext: logical_offset: physical_offset: length: expected: flags:\\n   0:        0..  262143:   2564096..  2826239: 262144: \\n"')
        self.stub("update-grub", 'echo "update-grub" >> "$STUB_LOG"')
        self.stub("update-initramfs", 'echo "update-initramfs $*" >> "$STUB_LOG"')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stub(self, name, body):
        p = os.path.join(self.bin, name)
        with open(p, "w", newline="\n") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="\n") as f:
            f.write(text)

    def read(self, rel):
        p = os.path.join(self.root, rel)
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8") as f:
            return f.read()

    def run_helper(self, ram_kb=4194304, free_kb=20 * 1024 * 1024, extra=None):
        env = dict(os.environ)
        env["PATH"] = self.bin + os.pathsep + env.get("PATH", "")
        env["LUMINA_SWAP_ROOT"] = self.root
        env["LUMINA_SWAP_RAM_KB"] = str(ram_kb)
        env["LUMINA_SWAP_FREE_KB"] = str(free_kb)
        env["STUB_LOG"] = self.log
        if extra:
            env.update(extra)
        r = subprocess.run([SH, str(HELPER)], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def stub_log(self):
        if not os.path.exists(self.log):
            return ""
        return Path(self.log).read_text(encoding="utf-8")

    def test_fresh_install_creates_ram_sized_swap_and_resume(self):
        self.run_helper(ram_kb=4194304, free_kb=20 * 1024 * 1024)
        log = self.stub_log()
        self.assertIn("chattr +C", log)
        self.assertIn("fallocate -l 4096M", log)
        self.assertIn("mkswap", log)
        self.assertIn("swapon", log)
        self.assertIn("update-grub", log)
        self.assertIn("update-initramfs -u -k all", log)
        self.assertIn("/swapfile none swap sw 0 0", self.read("etc/fstab"))
        grub = self.read("etc/default/grub.d/zz-lumina-resume.cfg")
        self.assertIn("resume=UUID=11111111-2222-3333-4444-555555555555", grub)
        self.assertIn("resume_offset=2564096", grub)
        self.assertIn('${GRUB_CMDLINE_LINUX_DEFAULT}', grub)
        self.assertIn("RESUME=UUID=11111111-2222-3333-4444-555555555555",
                      self.read("etc/initramfs-tools/conf.d/resume"))
        self.assertTrue(os.path.exists(os.path.join(self.root, "etc/lumina/swap-setup-done")))
        self.assertIn("creating 4096 MiB swapfile", self.read("var/log/lumina-swap-setup.log"))

    def test_second_run_is_a_noop(self):
        self.run_helper()
        first = self.stub_log()
        self.run_helper()
        self.assertEqual(self.stub_log(), first, "second run must not redo work")
        self.assertEqual(self.read("etc/fstab").count("/swapfile"), 1)

    def test_existing_swap_covering_ram_skips_creation(self):
        self.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n/swapfile file 4194304 0 -2\n")
        self.run_helper(ram_kb=4194304)
        self.assertNotIn("fallocate", self.stub_log())
        self.assertNotIn("/swapfile", self.read("etc/fstab"))
        self.assertTrue(os.path.exists(os.path.join(self.root, "etc/lumina/swap-setup-done")))
        self.assertIn("already covers RAM", self.read("var/log/lumina-swap-setup.log"))

    def test_swap_smaller_than_ram_is_replaced(self):
        self.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n/swapfile file 1048576 0 -2\n")
        self.run_helper(ram_kb=4194304)
        self.assertIn("fallocate -l 4096M", self.stub_log())

    def test_size_capped_by_free_disk(self):
        self.run_helper(ram_kb=16 * 1024 * 1024, free_kb=4 * 1024 * 1024)
        self.assertIn("fallocate -l 1024M", self.stub_log())

    def test_size_capped_at_16_gib(self):
        self.run_helper(ram_kb=64 * 1024 * 1024, free_kb=200 * 1024 * 1024)
        self.assertIn("fallocate -l 16384M", self.stub_log())

    def test_low_disk_skips_without_done_marker(self):
        self.run_helper(ram_kb=4194304, free_kb=1024 * 1024)
        self.assertNotIn("fallocate", self.stub_log())
        self.assertFalse(os.path.exists(os.path.join(self.root, "etc/lumina/swap-setup-done")))
        self.assertIn("not enough free disk", self.read("var/log/lumina-swap-setup.log"))

    def test_live_media_does_nothing(self):
        self.write("run/live/medium", "live\n")
        self.run_helper()
        self.assertNotIn("fallocate", self.stub_log())
        self.assertFalse(os.path.exists(os.path.join(self.root, "etc/lumina/swap-setup-done")))
        self.assertEqual(self.read("var/log/lumina-swap-setup.log"), "")

    def test_btrfs_subvolume_root_source_is_stripped(self):
        self.stub("findmnt", 'echo "/dev/sda2[/@]"')
        self.run_helper()
        grub = self.read("etc/default/grub.d/zz-lumina-resume.cfg")
        self.assertIn("resume=UUID=11111111-2222-3333-4444-555555555555", grub)
        self.assertIn("resume_offset=2564096", grub)

    def test_missing_filefrag_writes_resume_without_offset(self):
        os.unlink(os.path.join(self.bin, "filefrag"))
        self.run_helper()
        grub = self.read("etc/default/grub.d/zz-lumina-resume.cfg")
        self.assertIn("resume=UUID=11111111-2222-3333-4444-555555555555", grub)
        self.assertNotIn("resume_offset", grub)

    def test_missing_root_uuid_still_creates_swap(self):
        os.unlink(os.path.join(self.bin, "blkid"))
        self.run_helper()
        self.assertIn("fallocate -l 4096M", self.stub_log())
        self.assertIn("/swapfile none swap sw 0 0", self.read("etc/fstab"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "etc/default/grub.d/zz-lumina-resume.cfg")))
        self.assertIn("could not determine root filesystem UUID", self.read("var/log/lumina-swap-setup.log"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
