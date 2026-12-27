#!/usr/bin/env python3
"""Focused checks for the LuminaOS 1.1 release-readiness kit."""
import ast
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
REQUIRED_DOCS = [
    "README.md", "RELEASE_NOTES.md", "RELEASE_CHECKLIST.md", "QA_MATRIX.md",
    "BUILD_AND_ACCEPTANCE.md", "RELEASE_STATUS.md", "ARTIFACT_MANIFEST.md",
    "SIGNOFF_TEMPLATE.md", "wsl2/README.md",
]
REQUIRED_SCRIPTS = [
    "tools/build-release.sh", "tools/run-tests.sh", "tools/sign-iso.sh",
    "tools/validate-guest.py",
    "release/wsl2/prepare-wsl2.ps1", "release/wsl2/wsl-build.sh",
    "release/wsl2/build-in-wsl.ps1", "release/wsl2/vm-acceptance.ps1",
]


class ReleaseTests(unittest.TestCase):
    def test_build_version(self):
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        self.assertIn('VERSION="1.1"', build)
        for rel in ("virtualbox/create-luminaos-vm.sh", "virtualbox/create-luminaos-vm.ps1"):
            self.assertIn("LuminaOS-1.1-amd64.iso", (ROOT / rel).read_text(encoding="utf-8"))

    def test_release_documents(self):
        for name in REQUIRED_DOCS:
            path = RELEASE / name
            self.assertTrue(path.is_file(), name)
            self.assertGreater(len(path.read_text(encoding="utf-8").strip()), 200, name)
        checklist = (RELEASE / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
        matrix = (RELEASE / "QA_MATRIX.md").read_text(encoding="utf-8")
        status = (RELEASE / "RELEASE_STATUS.md").read_text(encoding="utf-8")
        self.assertIn("Guest-pending", matrix)
        self.assertIn("[GUEST]", checklist)
        self.assertIn("795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993", status)
        self.assertIn("Validated on the final ISO", status)
        self.assertIn("57 evidenced, 14 pending, 0 failed", status)

        contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.assertIn("tools/run-tests.sh", contributing)
        self.assertIn("src/lib/lumina/", contributing)
        self.assertNotIn("no central git", contributing.lower())
        self.assertNotIn("Areas That Need Help", contributing)
        self.assertNotIn("no test suite exists", contributing.lower())

        guide = (ROOT / "docs/USER-GUIDE.md").read_text(encoding="utf-8")
        guide_ur = (ROOT / "docs/USER-GUIDE-UR.md").read_text(encoding="utf-8")
        for heading in ("## First start", "## Desktop", "## Keyboard shortcuts"):
            self.assertIn(heading, guide, heading)
        for heading in ("## پہلا آغاز", "## ڈیسک ٹاپ", "## کی بورڈ شارٹ کٹس"):
            self.assertIn(heading, guide_ur, heading)
        for binding in ("Super + A", "Super + Tab", "Super + G", "Super + P", "Ctrl + K",
                        "Ctrl + Alt + T", "Alt + Tab", "Alt + F4", "Super + ← / →"):
            self.assertIn(binding, guide, binding)
            self.assertIn(binding, guide_ur, binding)
        for surface in ("Welcome tour", "LuminaOS Setup", "Desktop widgets", "Task View",
                        "Launchpad", "Notification Centre", "KNOWN-ISSUES.md"):
            self.assertIn(surface, guide, surface)

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("MOTION-SYSTEM.md", readme)
        adrs = sorted((ROOT / "docs/architecture").glob("ADR-*.md"))
        self.assertGreaterEqual(len(adrs), 11)
        self.assertIn("ADR-001..%03d" % len(adrs), readme)
        deliverables = (ROOT / "docs/TECHNICAL-DELIVERABLES.md").read_text(encoding="utf-8")
        self.assertIn("ADR-001..%03d" % len(adrs), deliverables)
        top = len(list((ROOT / "docs").glob("*.md")))
        sec = len(list((ROOT / "docs/security").glob("*.md")))
        arch = len(list((ROOT / "docs/architecture").glob("*.md")))
        self.assertIn("%d files: %d top-level + %d security + %d architecture" % (top + sec + arch, top, sec, arch),
                      deliverables)

        troubleshooting = (ROOT / "TROUBLESHOOTING.md").read_text(encoding="utf-8")
        self.assertIn("**Motion**", troubleshooting)
        self.assertIn("signed Debian repository", troubleshooting)
        self.assertNotIn("curl | bash", troubleshooting)

        prism = (ROOT / "docs/PRISM-DESIGN-SYSTEM.md").read_text(encoding="utf-8")
        self.assertIn("--m-feedback", prism)
        self.assertIn("110 / 170 / 240 / 380 / 460 ms", prism)

        incident = (ROOT / "docs/security/INCIDENT-RESPONSE.md").read_text(encoding="utf-8")
        supported = (ROOT / "docs/security/SUPPORTED-RELEASES.md").read_text(encoding="utf-8")
        self.assertNotIn("`main`", incident)
        self.assertNotIn("`main`", supported)
        self.assertIn("`master`", incident)
        self.assertIn("`master`", supported)
        self.assertIn("24 Dec 2026", supported)

        signoff = (RELEASE / "SIGNOFF_TEMPLATE.md").read_text(encoding="utf-8")
        self.assertIn("tools/run-tests.sh", signoff)
        for stale in ("___ / 10", "___ / 8", "___ / 46"):
            self.assertNotIn(stale, signoff)

        stale_counts = ("389 checks on Windows", "389 local checks", "389 checks passed across",
                        "389 checks across 16", "391 checks", "400 checks on Windows",
                        "400 local checks", "400 checks passed", "400 checks across",
                        "474 checks on Windows", "474 local checks", "474 checks passed across",
                        "474 checks across 17", "627 checks on Windows", "627 local checks",
                        "627 checks passed across", "627 checks across 23",
                        "641 checks on Windows", "641 local checks", "641 checks passed across",
                        "641 checks across 23")
        for rel in ("README.md", "KNOWN-ISSUES.md", "FINAL_SYSTEM_REPORT.md",
                    "docs/TECHNICAL-DELIVERABLES.md", "release/QA_MATRIX.md",
                    "release/README.md", "release/RELEASE_CHECKLIST.md",
                    "release/RELEASE_STATUS.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for stale in stale_counts:
                self.assertNotIn(stale, text, rel + ": " + stale)

    def test_release_scripts_exist_and_parse(self):
        for rel in REQUIRED_SCRIPTS:
            self.assertTrue((ROOT / rel).is_file(), rel)
        for rel in ("tools/build-release.sh", "tools/run-tests.sh", "tools/sign-iso.sh"):
            result = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, rel + ": " + result.stderr)
        env = dict(os.environ)
        env.pop("LUMINA_GPG_KEY", None)
        missing = subprocess.run(["bash", str(ROOT / "tools/sign-iso.sh")],
                                 capture_output=True, text=True, env=env)
        self.assertEqual(missing.returncode, 2, "sign-iso.sh must refuse to run without arguments/key")
        source = (ROOT / "tools/validate-guest.py").read_text(encoding="utf-8")
        compile(source, str(ROOT / "tools/validate-guest.py"), "exec")
        for rel in ("release/wsl2/wsl-build.sh", "virtualbox/create-luminaos-vm.sh"):
            result = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, rel + ": " + result.stderr)

    def test_build_pool_documented_and_staged(self):
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        for marker in ("ORCHARDOS_POOL", "--help", "--pool", "--pool-dists",
                       "installer will fetch packages online"):
            self.assertIn(marker, build, marker)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("ORCHARDOS_POOL", readme)
        self.assertIn("Offline package pool", readme)
        bash = shutil.which("bash")
        self.assertIsNotNone(bash, "bash is required")
        help_run = subprocess.run([bash, str(ROOT / "build.sh"), "--help"],
                                  capture_output=True, text=True)
        self.assertEqual(help_run.returncode, 0, help_run.stderr)
        self.assertIn("Usage:", help_run.stdout)
        self.assertIn("ORCHARDOS_POOL", help_run.stdout)
        bad_run = subprocess.run([bash, str(ROOT / "build.sh"), "--bogus"],
                                 capture_output=True, text=True)
        self.assertEqual(bad_run.returncode, 2)

        match = re.search(r"^stage_offline_pool\(\) \{\n.*?^\}\n", build, re.S | re.M)
        self.assertIsNotNone(match, "stage_offline_pool() not found in build.sh")
        function = match.group(0)
        with tempfile.TemporaryDirectory(prefix="lumina-pool-") as tmp:
            tmp = pathlib.Path(tmp)
            here = tmp / "tree"
            here.mkdir()
            iso = tmp / "iso"
            iso.mkdir()
            script = tmp / "stage.sh"

            def write_script(iso_dir):
                script.write_text(
                    "set -euo pipefail\n"
                    "HERE=%s\nISO=%s\n%s\nstage_offline_pool\n"
                    % (shlex.quote(here.as_posix()), shlex.quote(iso_dir.as_posix()), function),
                    encoding="utf-8")

            def run(env_extra=None):
                env = dict(os.environ)
                env.pop("ORCHARDOS_POOL", None)
                if env_extra:
                    env.update(env_extra)
                return subprocess.run([bash, script.as_posix()], capture_output=True,
                                      text=True, env=env)

            write_script(iso)
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("not found", result.stdout)
            self.assertIn("installer will fetch packages online", result.stdout)
            self.assertFalse((iso / "pool").exists())

            src = tmp / "legacy" / "iso"
            (src / "pool" / "main").mkdir(parents=True)
            (src / "dists" / "trixie").mkdir(parents=True)
            (src / "pool" / "main" / "grub.deb").write_bytes(b"deb")
            (src / "dists" / "trixie" / "Packages").write_text("Package: grub\n", encoding="utf-8")
            result = run({"ORCHARDOS_POOL": (src / "pool").as_posix()})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("copied", result.stdout)
            self.assertTrue((iso / "pool" / "main" / "grub.deb").is_file())
            self.assertTrue((iso / "dists" / "trixie" / "Packages").is_file())

            result = run({"ORCHARDOS_POOL": (tmp / "missing").as_posix()})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("reusing existing", result.stdout)

            iso2 = tmp / "iso2"
            iso2.mkdir()
            write_script(iso2)
            broken = tmp / "broken" / "pool"
            broken.mkdir(parents=True)
            (broken / "a.deb").write_bytes(b"deb")
            result = run({"ORCHARDOS_POOL": broken.as_posix()})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("no sibling dists/", result.stderr)
            self.assertIn("installer will fetch packages online", result.stdout)
            self.assertFalse((iso2 / "pool").exists())

    def test_build_manifest_records_pool_checksum(self):
        tool = ROOT / "tools/build-manifest.py"
        with tempfile.TemporaryDirectory(prefix="lumina-manifest-") as tmp:
            tmp = pathlib.Path(tmp)
            iso = tmp / "LuminaOS-1.1-amd64.iso"
            iso.write_bytes(b"iso-bytes")
            pool = tmp / "iso" / "pool"
            dists = tmp / "iso" / "dists"
            (pool / "main").mkdir(parents=True)
            (dists / "trixie").mkdir(parents=True)
            (pool / "main" / "grub.deb").write_bytes(b"deb-bytes")
            (dists / "trixie" / "Packages").write_bytes(b"Package: grub\n")

            def build_manifest(out, *extra):
                result = subprocess.run(
                    [sys.executable, str(tool), "iso", str(iso), str(out)] + list(extra),
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(out.read_text(encoding="utf-8"))

            manifest = build_manifest(tmp / "explicit.manifest.json",
                                      "--pool", str(pool), "--pool-dists", str(dists))
            self.assertTrue(manifest["pool"]["used"])
            self.assertEqual(manifest["pool"]["fileCount"], 2)
            self.assertEqual([f["path"] for f in manifest["pool"]["files"]],
                             ["dists/trixie/Packages", "pool/main/grub.deb"])
            lines = "".join("%s  %s\n" % (f["sha256"], f["path"])
                            for f in manifest["pool"]["files"])
            self.assertEqual(manifest["pool"]["sha256"],
                             hashlib.sha256(lines.encode("utf-8")).hexdigest())
            self.assertEqual(manifest["pool"]["size"],
                             len(b"deb-bytes") + len(b"Package: grub\n"))
            self.assertEqual(manifest["pool"]["files"][1]["sha256"],
                             hashlib.sha256(b"deb-bytes").hexdigest())

            sibling = build_manifest(tmp / "sibling.manifest.json", "--pool", str(pool))
            self.assertEqual(sibling["pool"], manifest["pool"])

            absent = build_manifest(tmp / "absent.manifest.json", "--pool", str(tmp / "missing"))
            self.assertEqual(absent["pool"], {"used": False})

    def test_guest_validator_is_read_only(self):
        source = (ROOT / "tools/validate-guest.py").read_text(encoding="utf-8")
        # urllib.request.Request with headers is the read-only GET path; a body,
        # an explicit POST method or a mutating helper is what must not appear.
        for forbidden in ('method="POST"', "data=", "L.setSettings", "subprocess", "os.chmod", "os.remove"):
            self.assertNotIn(forbidden, source)

    def test_wsl2_workflow_safety(self):
        readme = (RELEASE / "wsl2/README.md").read_text(encoding="utf-8")
        prepare = (RELEASE / "wsl2/prepare-wsl2.ps1").read_text(encoding="utf-8")
        build = (RELEASE / "wsl2/build-in-wsl.ps1").read_text(encoding="utf-8")
        self.assertIn("does **not** unregister", readme)
        self.assertIn("wsl.exe --shutdown", prepare)
        self.assertIn("Press Enter to continue", prepare)
        self.assertNotIn("wsl.exe --unregister", prepare)
        self.assertNotIn("Remove-Item", prepare)
        self.assertIn("LuminaBuild", build)
        self.assertIn("E:\\LuminaOS-Artifacts", build)

    def test_manifest_checksums(self):
        manifest = (RELEASE / "ARTIFACT_MANIFEST.md").read_text(encoding="utf-8")
        pattern = r"`([0-9a-f]{64})`"
        hashes = re.findall(pattern, manifest)
        self.assertGreaterEqual(len(hashes), 8)
        for h in hashes:
            self.assertEqual(len(h), 64)
        self.assertIn("795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993", hashes)
        self.assertIn("LuminaOS-1.1-amd64.iso", manifest)
        self.assertIn("226bf531f3c5fbeed9d32e916b1178b696ef0e1c", manifest)
        self.assertIn("package-sha256.txt", manifest)
        for archived in (
            "3b74fc2e00ba06ae890ccb610f263b29ef9f68a030048460785b7cb3235dc4a4",
            "c8203781490040d8ab700e3f188ede3569187706d48abb4f47451f038d1d2dd2",
            "42ed9f860e9baf42437d8aecf580f0a374fbbf0e47b69fa76964a9bc49aa8dbb",
            "ea06af8510fc5fa201bbf51b94c7eee022844f4c17b3b3ec7bc8f4231ef541fb",
        ):
            self.assertIn(archived, hashes)

    def test_no_false_release_claim(self):
        status = (RELEASE / "RELEASE_STATUS.md").read_text(encoding="utf-8")
        self.assertIn("pending", status.lower())
        self.assertIn("NOT READY FOR STABLE", status)
        self.assertNotIn("**READY FOR STABLE**", status)
        self.assertIn("795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993", status)
        self.assertIn("Validated on the final ISO", status)
        self.assertIn("57 evidenced, 14 pending, 0 failed", status)
        self.assertIn("Physical hardware", status)
        self.assertIn("A-08", status)
        self.assertIn("C-11", status)

    def test_gpg_signing_wired_into_build_release_and_ci(self):
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        self.assertIn("LUMINA_GPG_KEY", build)
        self.assertIn("tools/sign-iso.sh", build)
        wrapper = (ROOT / "tools/build-release.sh").read_text(encoding="utf-8")
        self.assertIn("tools/run-tests.sh", wrapper)
        self.assertIn("iso_gpg_signature", wrapper)
        self.assertIn("gpg --batch --verify", wrapper)
        signer = (ROOT / "tools/sign-iso.sh").read_text(encoding="utf-8")
        for marker in ("--detach-sign", "--armor", "--verify", "LUMINA_GPG_KEY"):
            self.assertIn(marker, signer)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        for marker in ("tools/run-tests.sh", "GPG_KEY_ID", "GPG_PRIVATE_KEY", "LUMINA_GPG_KEY",
                       "LuminaOS-*-amd64.iso.asc"):
            self.assertIn(marker, ci)
        runner = (ROOT / "tools/run-tests.sh").read_text(encoding="utf-8")
        for test in ("test-security.py", "test-import-smoke.py", "test-features.py",
                     "test-installer.py", "test-release.py", "test-motion.py",
                     "test-performance.py", "test-performance.js"):
            self.assertIn(test, runner)


if __name__ == "__main__":
    unittest.main(verbosity=2)
