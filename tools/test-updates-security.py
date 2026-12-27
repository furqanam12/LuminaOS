#!/usr/bin/env python3
"""Security regression tests for the update path (LUMI-103).

Covers lumina-pkg argument validation, core-package protection, archive
member checks before extraction, AppImage symlink safety, install-file
ownership checks, repository key handling, APT hardening configuration,
updates.py parsing/error handling, and Update Centre UI escaping/errors.

Pure stdlib; runs on Windows and Linux.
"""
import importlib.util
import io
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG_PATH = ROOT / "src/libexec/lumina-pkg"
PKG = PKG_PATH.read_text(encoding="utf-8")
UPDATES_PATH = ROOT / "src/lib/lumina/updates.py"
UPDATES_SRC = UPDATES_PATH.read_text(encoding="utf-8")
UI = (ROOT / "src/ui/apps/updates.html").read_text(encoding="utf-8")
SERVICE = (ROOT / "src/libexec/lumina-auto-updates.service").read_text(encoding="utf-8")
APT_CONF = ROOT / "system/etc/apt/apt.conf.d/99lumina-security"
BUILD = (ROOT / "build.sh").read_text(encoding="utf-8")
PACKAGING = (ROOT / "packaging/build-packages.sh").read_text(encoding="utf-8")
SH = shutil.which("sh")


def pkg_prefix():
    """Everything before the command dispatcher: variables + helper functions."""
    return PKG.split('case "$cmd" in', 1)[0]


def run_pkg(snippet, args=(), env=None, cwd=None):
    script = "set -- lumina-pkg-test\n" + pkg_prefix()
    if args:
        script += "\nset -- " + " ".join(shlex.quote(a) for a in args)
    script += "\n" + snippet
    e = dict(os.environ)
    e.pop("PKEXEC_UID", None)
    e.pop("SUDO_USER", None)
    if env:
        e.update(env)
    return subprocess.run([SH, "-c", script], capture_output=True, text=True,
                          timeout=90, env=e, cwd=cwd)


def make_tar(path, members):
    with tarfile.open(path, "w") as tf:
        for m in members:
            ti = tarfile.TarInfo(m["name"])
            ti.type = m.get("type", tarfile.REGTYPE)
            ti.linkname = m.get("linkname", "")
            ti.mode = m.get("mode", 0o644)
            data = m.get("data", b"x")
            ti.size = len(data) if ti.type == tarfile.REGTYPE else 0
            tf.addfile(ti, io.BytesIO(data) if ti.type == tarfile.REGTYPE else None)


def load_updates():
    spec = importlib.util.spec_from_file_location("lumina_updates_review", UPDATES_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(SH, "sh not available")
class PkgFunctionTests(unittest.TestCase):
    """Exercise the helper's validation functions without root or apt."""

    def test_valid_accepts_debian_names_and_rejects_options(self):
        good = ["libfoo1", "wine32:i386", "foo.bar+baz_1", "a", "pkg:amd64"]
        bad = ["", "-x", "--help", "=foo", ".hidden", "+plus", "_under",
               ":colon", "foo;bar", "foo bar", "foo/bar", "foo$(id)"]
        r = run_pkg('for p in "$@"; do if ( valid "$p" ) >/dev/null 2>&1; '
                    'then echo "ok:$p"; else echo "bad:$p"; fi; done', good + bad)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[:len(good)], ["ok:" + p for p in good], r.stderr)
        self.assertEqual(lines[len(good):], ["bad:" + p for p in bad], r.stderr)

    def test_core_package_protection_and_arch_qualifier(self):
        protected = ["lightdm", "lightdm:amd64", "systemd:amd64", "sudo:amd64",
                     "lumina-core", "lumina-ui", "lumina-apps", "lumina-shell",
                     "polkitd", "linux-image-amd64", "grub-common", "init"]
        plain = ["libfoo1", "firefox-esr", "vim"]
        r = run_pkg('for p in "$@"; do '
                    'if is_protected "$p"; then ip=1; else ip=0; fi; '
                    'if ( guard_core "$p" ) >/dev/null 2>&1; then gc=0; else gc=$?; fi; '
                    'echo "$p|$ip|$gc"; done', protected + plain)
        rows = {line.split("|")[0]: line.split("|")[1:] for line in r.stdout.splitlines()}
        for p in protected:
            self.assertEqual(rows[p], ["1", "4"], (p, r.stderr))
        for p in plain:
            self.assertEqual(rows[p], ["0", "0"], (p, r.stderr))

    def test_remove_plan_blocks_protected_reverse_dependencies(self):
        r = run_pkg(
            'apt-get() { printf "Remv lightdm [1.2]\\nRemv libfoo [1.0]\\n"; }; '
            'if ( guard_remove_plan libc6 ) >/dev/null 2>&1; then echo "a:0"; else echo "a:$?"; fi; '
            'apt-get() { printf "Remv lightdm:amd64 [1.2]\\n"; }; '
            'if ( guard_remove_plan libc6 ) >/dev/null 2>&1; then echo "b:0"; else echo "b:$?"; fi; '
            'apt-get() { printf "Remv libfoo [1.0]\\n"; }; '
            'if ( guard_remove_plan libfoo ) >/dev/null 2>&1; then echo "c:0"; else echo "c:$?"; fi; '
            'apt-get() { return 100; }; '
            'if ( guard_remove_plan libfoo ) >/dev/null 2>&1; then echo "d:0"; else echo "d:$?"; fi')
        self.assertEqual(r.stdout.split(), ["a:4", "b:4", "c:0", "d:4"], r.stderr)

    def test_archive_dest_rejects_empty_dot_and_option_names(self):
        good = [("foo.tar.gz", "/opt/foo"), ("foo.tgz", "/opt/foo"),
                ("foo.tar.xz", "/opt/foo"), ("foo.tar.bz2", "/opt/foo"),
                ("/tmp/x/bar.tar.gz", "/opt/bar")]
        bad = [".tar.gz", "..tar.gz", "...tar.gz", "-foo.tar.gz",
               "foo bar.tar.gz", "foo;rm.tar.gz", "foo.zip", ""]
        r = run_pkg('for p in "$@"; do '
                    'if out=$(archive_dest "$p" 2>/dev/null); then rc=0; else rc=$?; fi; '
                    'echo "$p|$rc|$out"; done', [g[0] for g in good] + bad)
        rows = {line.split("|", 2)[0]: line.split("|", 2)[1:] for line in r.stdout.splitlines()}
        for name, want in good:
            self.assertEqual(rows[name], ["0", want], (name, r.stderr))
        for name in bad:
            self.assertEqual(rows[name][0], "2", (name, r.stderr))

    def test_safe_extract_rejects_traversal_links_and_devices(self):
        cases = [
            ("traversal", [{"name": "../evil.txt"}]),
            ("nested-traversal", [{"name": "a/../../evil.txt"}]),
            ("absolute", [{"name": "/etc/evil"}]),
            ("symlink", [{"name": "link", "type": tarfile.SYMTYPE, "linkname": "/etc/passwd"}]),
            ("relative-symlink", [{"name": "link", "type": tarfile.SYMTYPE, "linkname": "file"}]),
            ("hardlink", [{"name": "hard", "type": tarfile.LNKTYPE, "linkname": "/etc/passwd"}]),
            ("char-device", [{"name": "dev", "type": tarfile.CHRTYPE}]),
            ("fifo", [{"name": "fifo", "type": tarfile.FIFOTYPE}]),
        ]
        with tempfile.TemporaryDirectory(prefix="lumina-tar-") as tmp:
            names = []
            for label, members in cases:
                make_tar(os.path.join(tmp, label + ".tar"), members)
                names.append(label + ".tar")
            with open(os.path.join(tmp, "bad.tar"), "wb") as f:
                f.write(b"not a tar archive")
            names.append("bad.tar")
            make_tar(os.path.join(tmp, "good.tar"), [
                {"name": "dir", "type": tarfile.DIRTYPE},
                {"name": "dir/file.txt", "data": b"hello"},
            ])
            names.append("good.tar")
            make_tar(os.path.join(tmp, "-evil.tar"), [{"name": "ok.txt", "data": b"ok"}])
            names.append("-evil.tar")
            r = run_pkg('for n in "$@"; do if ( safe_extract "$n" "out-$n" ) >/dev/null 2>&1; '
                        'then echo "ok:$n"; else echo "bad:$n:$?"; fi; done', names, cwd=tmp)
            rows = {line.split(":")[1]: line.split(":")[0] for line in r.stdout.splitlines()}
            for label, _members in cases:
                self.assertEqual(rows.get(label + ".tar"), "bad", (label, r.stdout, r.stderr))
                self.assertFalse(os.path.exists(os.path.join(tmp, "out-" + label + ".tar")), label)
            self.assertEqual(rows.get("bad.tar"), "bad", r.stdout + r.stderr)
            self.assertEqual(rows.get("good.tar"), "ok", r.stdout + r.stderr)
            with open(os.path.join(tmp, "out-good.tar", "dir", "file.txt"), "rb") as f:
                self.assertEqual(f.read(), b"hello")
            self.assertEqual(rows.get("-evil.tar"), "ok", r.stdout + r.stderr)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "out--evil.tar", "ok.txt")))

    def test_check_install_file_requires_caller_ownership(self):
        with tempfile.TemporaryDirectory(prefix="lumina-own-") as tmp:
            with open(os.path.join(tmp, "f.txt"), "w") as f:
                f.write("x")
            uid = subprocess.run([SH, "-c", "id -u"], capture_output=True, text=True).stdout.strip()
            r = run_pkg(
                'if ( PKEXEC_UID=12345 check_install_file f.txt ) >/dev/null 2>&1; then echo "mismatch:0"; else echo "mismatch:$?"; fi; '
                'if ( PKEXEC_UID="$1" check_install_file f.txt ) >/dev/null 2>&1; then echo "match:0"; else echo "match:$?"; fi; '
                'if ( PKEXEC_UID=0 check_install_file f.txt ) >/dev/null 2>&1; then echo "root:0"; else echo "root:$?"; fi; '
                'if ( SUDO_USER=nonexistent-user PKEXEC_UID="$1" check_install_file f.txt ) >/dev/null 2>&1; then echo "spoof:0"; else echo "spoof:$?"; fi; '
                'if ( check_install_file missing.txt ) >/dev/null 2>&1; then echo "missing:0"; else echo "missing:$?"; fi',
                [uid], cwd=tmp, env={"XDG_CURRENT_DESKTOP": "Lumina"})
            self.assertEqual(r.stdout.split(),
                             ["mismatch:2", "match:0", "root:0", "spoof:2", "missing:2"],
                             r.stdout + r.stderr)

    def test_printer_and_audio_validation(self):
        good_pn = ["My_Printer-1@x", "p"]
        bad_pn = ["", "-foo", ".hidden", "a/b", "a;b", "x" * 121]
        r = run_pkg('for p in "$@"; do if ( printer_name "$p" ) >/dev/null 2>&1; '
                    'then echo "ok:$p"; else echo "bad:$p"; fi; done', good_pn + bad_pn)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[:len(good_pn)], ["ok:" + p for p in good_pn], r.stderr)
        self.assertEqual(lines[len(good_pn):], ["bad:" + p for p in bad_pn], r.stderr)
        good_uri = ["ipp://host/printer", "/dev/usb/lp0", "smb://host/share?x=1"]
        bad_uri = ["", "foo", "ipp://host/;rm", "x" * 513]
        r = run_pkg('for p in "$@"; do if ( printer_uri "$p" ) >/dev/null 2>&1; '
                    'then echo "ok:$p"; else echo "bad:$p"; fi; done', good_uri + bad_uri)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[:len(good_uri)], ["ok:" + p for p in good_uri], r.stderr)
        self.assertEqual(lines[len(good_uri):], ["bad:" + p for p in bad_uri], r.stderr)
        # audio-sink rejects option-like names before touching pactl
        r = subprocess.run([SH, PKG_PATH.as_posix(), "audio-sink", "-foo"],
                           capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("invalid audio sink", r.stdout + r.stderr)

    def test_full_script_rejects_protected_remove_and_bad_names(self):
        for args, code in ((["remove", "lightdm:amd64"], 4),
                           (["remove", "lumina-core"], 4),
                           (["remove", "systemd:amd64"], 4),
                           (["install", ".hidden"], 2),
                           (["flatpak-install", ":bad"], 2)):
            r = subprocess.run([SH, PKG_PATH.as_posix()] + args,
                               capture_output=True, text=True, timeout=15)
            self.assertEqual(r.returncode, code, (args, r.stdout, r.stderr))


class UpdatePathContractTests(unittest.TestCase):
    def test_pkg_archive_member_checks(self):
        self.assertIn("safe_extract()", PKG)
        self.assertIn("--no-same-owner", PKG)
        self.assertIn("--no-same-permissions", PKG)
        self.assertIn("chmod -R ug-s", PKG)
        self.assertIn("LC_ALL=C tar -tvf", PKG)
        self.assertIn("^[lhbcp]", PKG)
        self.assertIn("cannot read archive", PKG)
        self.assertIn("archive_dest()", PKG)
        self.assertIn("dest=$(archive_dest \"$f\") || exit 2", PKG)
        self.assertNotIn('dest="/opt/$(basename', PKG)
        self.assertIn("7z l -slt", PKG)
        self.assertIn("Path = ", PKG)

    def test_pkg_appimage_symlink_safety(self):
        self.assertIn('if [ -L "$uhome/.local" ] || [ -L "$uhome/.local/bin" ]', PKG)
        self.assertIn('case "$dest" in "$real_home"/.local/bin)', PKG)
        self.assertIn('rm -f -- "$dest/$name"', PKG)
        self.assertIn('chown -h "$SUDO_USER" "$dest/$name"', PKG)
        self.assertIn('cp -- "$f" "$dest/$name"', PKG)
        self.assertNotIn('chmod +x "$f"', PKG)
        self.assertNotIn('chown "$uid" "$dest" 2>/dev/null || true\n        fi', PKG)

    def test_pkg_install_file_ownership_and_path_resolution(self):
        self.assertIn("check_install_file()", PKG)
        self.assertIn('f=$(readlink -f -- "$1" 2>/dev/null)', PKG)
        self.assertIn('check_install_file "$f"', PKG)
        self.assertIn("stat -c %u --", PKG)
        self.assertIn("refusing file not owned by the invoking user", PKG)

    def test_pkg_remove_plan_guard(self):
        self.assertIn("guard_remove_plan()", PKG)
        self.assertIn('apt-get -s -o Debug::NoLocking=1 remove -- "$@"', PKG)
        self.assertIn("awk '/^Remv / { print $2 }'", PKG)
        self.assertIn('guard_remove_plan "$@"', PKG)

    def test_pkg_core_packages_extended(self):
        self.assertIn('base="${1%%:*}"', PKG)
        for pkg in ("lumina-core", "lumina-ui", "lumina-apps", "polkitd",
                    "linux-image-amd64", "grub-common", "grub2-common", "init"):
            self.assertIn(pkg, PKG.split("is_protected()", 1)[1].split("guard_core()", 1)[0], pkg)

    def test_pkg_kali_repo_uses_signed_by_keyring(self):
        self.assertIn("signed-by=/usr/share/keyrings/kali-archive-keyring.gpg", PKG)
        self.assertIn("https://http.kali.org/kali", PKG)
        self.assertIn("rm -f /etc/apt/trusted.gpg.d/kali-archive-keyring.gpg", PKG)
        self.assertNotIn("> /etc/apt/trusted.gpg.d/kali", PKG)
        self.assertIn("--proto '=https'", PKG)
        self.assertIn("--proto-redir '=https'", PKG)
        self.assertIn("gpg --batch --homedir \"$tmpd\" --yes --dearmor", PKG)
        self.assertIn("gpg --batch --homedir \"$tmpd\" --show-keys --with-colons", PKG)
        self.assertIn("Pin-Priority: 100", PKG)
        self.assertNotIn("curl -fsSL https://archive.kali.org/archive-key.asc | gpg", PKG)

    def test_pkg_android_key_download_is_atomic_and_validated(self):
        self.assertIn('tmpd/waydroid.gpg', PKG)
        self.assertIn('install -m 0644 "$tmpd/waydroid.gpg" "$key"', PKG)
        self.assertIn("gpg --batch --homedir \"$tmpd\" --show-keys --with-colons", PKG)
        self.assertIn("signed-by=%s", PKG)
        self.assertNotIn('curl -fsSL https://repo.waydro.id/waydroid.gpg -o "$key"', PKG)

    def test_pkg_android_setup_prefers_debian_backports(self):
        self.assertIn('bp_suite="${suite}-backports"', PKG)
        self.assertIn("apt-cache policy waydroid", PKG)
        self.assertIn('install -t "$bp_suite" waydroid weston', PKG)
        self.assertIn('binder_linux devices="binder,hwbinder,vndbinder"', PKG)
        self.assertIn("systemctl enable --now waydroid-container", PKG)

    def test_pkg_log_history_private(self):
        self.assertIn("umask 077", PKG)
        self.assertIn('chmod 0600 "$HISTORY_LOG"', PKG)

    def test_apt_hardening_dropin_shipped(self):
        self.assertTrue(APT_CONF.is_file(), "APT hardening drop-in missing")
        conf = APT_CONF.read_text(encoding="utf-8")
        for needle in ('APT::Get::AllowUnauthenticated "false";',
                       'Acquire::AllowInsecureRepositories "false";',
                       'Acquire::AllowDowngradeToInsecureRepositories "false";',
                       'Acquire::Check-Valid-Until "true";'):
            self.assertIn(needle, conf)
        self.assertIn('sudo rsync -a --chown=root:root "$SYS/" "$CH/"', BUILD)
        self.assertIn("system/etc/apt/apt.conf.d/99lumina-security", PACKAGING)

    def test_auto_updates_installs_new_dependency_packages(self):
        self.assertIn("--with-new-pkgs", SERVICE)
        self.assertIn("/bin/bash -eo pipefail -c", SERVICE)
        self.assertIn("User=root", SERVICE)
        self.assertIn("network-online.target", SERVICE)

    def test_updates_ui_escapes_and_handles_errors(self):
        for needle in ("L.bdi(u.name)", "L.bdi(u.from || '?')", "L.bdi(u.to)",
                       "L.bdi(x.kind", "L.bdi(x.state", "L.bdi(x.detail)",
                       "esc(cur.label", "esc(cur.description", "esc((r && r.error)"):
            self.assertIn(needle, UI, needle)
        self.assertIn("m.textContent = t", UI)
        # a11y attributes from the UI audit must stay
        self.assertIn('aria-label="Create a personal backup first"', UI)
        self.assertIn('role="status"', UI)
        self.assertIn('aria-label="Automatic daily security updates"', UI)
        # network failures must not leave the UI stuck in a "working" state
        self.assertIn("try {\n    ok = await L.dialog(", UI)
        self.assertIn("try {\n    if ($('#prebak').checked) {", UI)
        self.assertIn("const b = await L.runOp('/api/backup/create'", UI)
        self.assertIn("const r = await L.post('/api/update/install'", UI)
        self.assertIn("try {\n      const r = await L.post('/api/update/recover'", UI)
        self.assertIn("try {\n      const r = await L.post('/api/update/auto'", UI)
        self.assertIn("$('#bar').style.display = 'none';", UI)
        self.assertIn("L.log('updates: could not start install'", UI)
        self.assertNotIn("console.error", UI)
        node = shutil.which("node")
        if node:
            blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", UI)
            self.assertTrue(blocks)
            for block in blocks:
                r = subprocess.run([node, "--check"], input=block, capture_output=True,
                                   text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_updates_module_uses_list_commands_only(self):
        self.assertNotIn("shell=True", UPDATES_SRC)
        self.assertIn('["apt-get", "-s", "-o", "Debug::NoLocking=1", "--with-new-pkgs", "upgrade"]', UPDATES_SRC)
        self.assertIn('["apt-get", "--print-uris", "-y", "-o", "Debug::NoLocking=1", "--with-new-pkgs", "upgrade"]', UPDATES_SRC)
        self.assertIn("apt-get -s --with-new-pkgs upgrade ;;", PKG)
        self.assertIn("$APT --with-new-pkgs upgrade", PKG)


class UpdatesModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = load_updates()

    def setUp(self):
        self.up._cache.update(t=0.0, data=None)

    def test_security_flag_uses_origin_not_package_name(self):
        sim = ("Inst libsecurity1 [1.0] (1.1 Debian:trixie/stable [amd64])\n"
               "Inst foo [1.0-security1] (1.1 Debian:trixie/stable [amd64])\n"
               "Inst bar [1.0] (1.1 Debian:trixie-security/stable [amd64])\n"
               "Need to get 1 MB of archives.\n")
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (0, sim)
        orig = self.up._security_packages
        self.up._security_packages = lambda: set()
        try:
            r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0)
        finally:
            self.up._security_packages = orig
        by = {u["name"]: u for u in r["updates"]}
        self.assertFalse(by["libsecurity1"]["security"])
        self.assertFalse(by["foo"]["security"])
        self.assertTrue(by["bar"]["security"])
        self.assertEqual(r["securityCount"], 1)

    def test_security_list_fallback_still_marks_packages(self):
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\nNeed to get 1 MB of archives.\n"
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (0, sim)
        orig = self.up._security_packages
        self.up._security_packages = lambda: {"foo"}
        try:
            r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0)
        finally:
            self.up._security_packages = orig
        self.assertTrue(r["updates"][0]["security"])

    def test_apt_timeout_returns_honest_error_and_does_not_poison_cache(self):
        def boom(cmd, timeout=20, inp=None):
            raise subprocess.TimeoutExpired(cmd="apt-get", timeout=timeout)
        r = self.up.check_updates(lambda *a, **k: "", boom, force=True, cache_ttl=0)
        self.assertFalse(r["ok"])
        self.assertEqual(r["updates"], [])
        self.assertEqual(r["count"], 0)
        self.assertIn("timed out", r["error"].lower())
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\nNeed to get 1 MB of archives.\n"
        r2 = self.up.check_updates(lambda *a, **k: "", lambda *a, **k: (0, sim),
                                   force=False, cache_ttl=60)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["count"], 1)

    def test_print_uris_failure_is_honest(self):
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\n"
        def sh_rc(cmd, timeout=20, inp=None):
            if "--print-uris" in cmd:
                raise subprocess.TimeoutExpired(cmd="apt-get", timeout=timeout)
            return 0, sim
        r = self.up.check_updates(lambda *a, **k: "", sh_rc, force=True, cache_ttl=0)
        self.assertTrue(r["ok"])
        self.assertEqual(r["downloadSize"], "unknown (APT simulation did not report a size)")

    def test_malformed_lines_and_non_dict_settings_are_safe(self):
        sim = ("Inst\n"
               "Inst bad name [1.0] (1.1 Debian:trixie/stable [amd64])\n"
               "Inst good [1.0] (1.1 Debian:trixie/stable [amd64])\n"
               "Inst good [1.0] (1.1 Debian:trixie/stable [amd64])\n"
               "Need to get 2 MB of archives.\n")
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (0, sim)
        orig = self.up._security_packages
        self.up._security_packages = lambda: set()
        try:
            r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0, settings="not-a-dict")
        finally:
            self.up._security_packages = orig
        self.assertTrue(r["ok"])
        self.assertEqual([u["name"] for u in r["updates"]], ["good"])
        self.assertNotIn("dataSaver", r)
        info = self.up.channel_info("not-a-dict")
        self.assertEqual(info["current"], "stable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
