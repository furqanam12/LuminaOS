#!/usr/bin/env bash
# Run every local source-level check that does not require a Debian build host.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys' >/dev/null 2>&1; then
  PY=python3
else
  PY=python
fi

echo "==> Python syntax"
"$PY" -m py_compile src/lib/lumina/api.py src/lib/lumina/ops.py src/lib/lumina/ai_service.py \
  src/lib/lumina/backup.py src/lib/lumina/privacy.py src/lib/lumina/live_policy.py \
  src/lib/lumina/lifecycle.py src/lib/lumina/display_backend.py src/lib/lumina/luminabench.py \
  src/bin/lumina-shell src/bin/lumina-app \
  tools/validate-guest.py tools/benchmark-performance.py tools/calamares-add-cleanup.py \
  tools/luminabench.py tools/build-manifest.py tools/verify-installed-system.py tools/test-journeys.py tools/endurance.py tools/release-gate.py src/lib/lumina/rescue.py src/lib/lumina/updates.py src/lib/lumina/catalog.py src/lib/lumina/spaces.py src/lib/lumina/lens.py src/lib/lumina/data_saver.py src/lib/lumina/i18n.py

echo "==> Shell syntax"
bash -n build.sh
bash -n tools/build-release.sh
bash -n tools/sign-iso.sh
bash -n tools/run-tests.sh
sh -n src/bin/lumina-ctl
sh -n src/bin/lumina-session
sh -n src/bin/lumina-install
sh -n src/libexec/lumina-pkg
sh -n src/bin/lumina-snapshot
sh -n system/usr/lib/live/config/2000-lumina
sh -n system/etc/grub.d/45_lumina_recovery
sh -n system/usr/libexec/lumina/lumina-autologin
sh -n system/usr/libexec/lumina/lumina-vbox-setup

echo "==> JavaScript syntax"
node --check src/ui/js/lumina.js
node --check src/ui/js/window.js

echo "==> Security regression suite"
"$PY" tools/test-security.py

echo "==> Security policy suite (live/installed, lock, polkit, Privacy Centre)"
"$PY" tools/test-security-policy.py

echo "==> Module import smoke test"
"$PY" tools/test-import-smoke.py

echo "==> Feature tests"
"$PY" tools/test-features.py

echo "==> Platform module tests (AI allowlist, Operation Manager, backup/restore)"
"$PY" tools/test-platform.py

echo "==> Stage 2 tests (lifecycle policy, display backend, LuminaBench)"
"$PY" tools/test-stage2.py

echo "==> Stage 3 tests (Lumina Rescue, Activity Centre, settings revisions)"
"$PY" tools/test-stage3.py

echo "==> Stage 4 tests (Debian packages, signed repo, Update Centre)"
"$PY" tools/test-stage4.py

echo "==> Stage 5 tests (Store verification, Compatibility Centre, hardware DB)"
"$PY" tools/test-stage5.py

echo "==> Stage 6 tests (Prism, Spaces, Lens, Urdu/RTL, Data Saver, accessibility)"
"$PY" tools/test-stage6.py

echo "==> QA pyramid tools (journeys, endurance, release gate)"
"$PY" tools/test-pyramid.py

echo "==> AI Assistant tests"
"$PY" tools/test-ai.py

echo "==> Installer tests"
"$PY" tools/test-installer.py

echo "==> Release tests"
"$PY" tools/test-release.py

echo "==> Motion contract tests"
"$PY" tools/test-motion.py

echo "==> Performance tests (Python)"
"$PY" tools/test-performance.py

echo "==> Performance tests (JavaScript)"
node tools/test-performance.js

echo "==> All local tests passed"
