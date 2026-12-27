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

TOTAL=0
SUITES=0
RUN_LOGS="$(mktemp -d)"
trap 'rm -rf "$RUN_LOGS"' EXIT

run_suite() {
  local log="$RUN_LOGS/suite-$((SUITES + 1)).log"
  set +e
  "$@" 2>&1 | tee "$log"
  local status="${PIPESTATUS[0]}"
  set -e
  if [ "$status" -ne 0 ]; then
    return "$status"
  fi
  local count
  count="$(grep -Eo '(Ran|JS SUMMARY:) [0-9]+ tests|[0-9]+ passed' "$log" | grep -Eo '[0-9]+' | tail -n 1 || true)"
  if [ -n "$count" ]; then
    TOTAL=$((TOTAL + count))
    SUITES=$((SUITES + 1))
  fi
}

echo "==> Python syntax"
"$PY" -m py_compile src/lib/lumina/api.py src/lib/lumina/ops.py src/lib/lumina/ai_service.py \
  src/lib/lumina/backup.py src/lib/lumina/privacy.py src/lib/lumina/live_policy.py \
  src/lib/lumina/lifecycle.py src/lib/lumina/display_backend.py src/lib/lumina/luminabench.py \
  src/bin/lumina-shell src/bin/lumina-app src/libexec/lumina-ai-service \
  system/usr/libexec/lumina/lumina-greeter.py \
  tools/validate-guest.py tools/benchmark-performance.py tools/calamares-add-cleanup.py \
  tools/luminabench.py tools/build-manifest.py tools/verify-installed-system.py tools/test-journeys.py tools/endurance.py tools/release-gate.py tools/evidence.py src/lib/lumina/rescue.py src/lib/lumina/updates.py src/lib/lumina/catalog.py src/lib/lumina/spaces.py src/lib/lumina/lens.py src/lib/lumina/data_saver.py src/lib/lumina/i18n.py tools/test-systemd-units.py tools/test-swap-setup.py tools/test-hardware.py tools/test-i18n.py tools/test-lib-modules.py tools/code-quality-scan.py tools/test-code-quality.py tools/check-policies.py tools/test-api-integration.py tools/test-infra-tools.py tools/test-cli-tools.py

echo "==> Shell syntax"
bash -n build.sh
bash -n packaging/build-packages.sh
bash -n tools/build-release.sh
bash -n tools/build-repo.sh
bash -n tools/gen-brand.sh
bash -n tools/sign-iso.sh
bash -n tools/verify-release.sh
bash -n tools/run-tests.sh
bash -n src/bin/lumina-terminal
sh -n src/bin/lumina-ctl
sh -n src/bin/lumina-session
sh -n src/bin/lumina-install
sh -n src/bin/lumina-android
sh -n src/libexec/lumina-pkg
sh -n src/libexec/lumina-live-cleanup
sh -n src/bin/lumina-snapshot
sh -n system/usr/lib/live/config/2000-lumina
sh -n system/etc/grub.d/45_lumina_recovery
sh -n system/usr/libexec/lumina/lumina-autologin
sh -n system/usr/libexec/lumina/lumina-display-setup
sh -n system/usr/libexec/lumina/lumina-vbox-setup
sh -n system/usr/libexec/lumina/lumina-swap-setup

echo "==> JavaScript syntax"
node --check src/ui/js/lumina.js
node --check src/ui/js/window.js

echo "==> Security regression suite"
run_suite "$PY" tools/test-security.py

echo "==> Update path security tests (LUMI-103: lumina-pkg, updates.py, APT, Update Centre)"
run_suite "$PY" tools/test-updates-security.py

echo "==> Security policy suite (live/installed, lock, polkit, Privacy Centre)"
run_suite "$PY" tools/test-security-policy.py

echo "==> Security policy enforcement checks (token gate, secret logging, release signing)"
run_suite "$PY" tools/check-policies.py

echo "==> Module import smoke test"
run_suite "$PY" tools/test-import-smoke.py

echo "==> Feature tests"
run_suite "$PY" tools/test-features.py

echo "==> Platform module tests (AI allowlist, Operation Manager, backup/restore)"
run_suite "$PY" tools/test-platform.py

echo "==> Systemd unit and drop-in tests (boot ordering, swap setup unit)"
run_suite "$PY" tools/test-systemd-units.py

echo "==> First-boot swapfile / hibernation helper tests"
run_suite "$PY" tools/test-swap-setup.py

echo "==> Stage 2 tests (lifecycle policy, display backend, LuminaBench)"
run_suite "$PY" tools/test-stage2.py

echo "==> Stage 3 tests (Lumina Rescue, Activity Centre, settings revisions)"
run_suite "$PY" tools/test-stage3.py

echo "==> Stage 4 tests (Debian packages, signed repo, Update Centre)"
run_suite "$PY" tools/test-stage4.py

echo "==> Stage 5 tests (Store verification, Compatibility Centre, hardware DB)"
run_suite "$PY" tools/test-stage5.py

echo "==> Stage 6 tests (Prism, Spaces, Lens, Urdu/RTL, Data Saver, accessibility)"
run_suite "$PY" tools/test-stage6.py

echo "==> QA pyramid tools (journeys, endurance, release gate)"
run_suite "$PY" tools/test-pyramid.py

echo "==> AI Assistant tests"
run_suite "$PY" tools/test-ai.py

echo "==> Installer tests"
run_suite "$PY" tools/test-installer.py

echo "==> Release tests"
run_suite "$PY" tools/test-release.py

echo "==> Motion contract tests"
run_suite "$PY" tools/test-motion.py

echo "==> API error-shape consistency tests (LUMI-123: real HTTP server, temp HOME/token)"
run_suite "$PY" tools/test-error-shape.py

echo "==> Performance tests (Python)"
run_suite "$PY" tools/test-performance.py

echo "==> Performance tests (JavaScript)"
run_suite node tools/test-performance.js

echo "==> Built-in app page tests (LUMI-21 audit fixes)"
run_suite "$PY" tools/test-apps.py

echo "==> Hardware/i18n completeness tests (Urdu xkb, touchpad, brightness, firmware)"
run_suite "$PY" tools/test-hardware.py

echo "==> Accessibility audit (labels, roles, alt text, keyboard layer)"
run_suite "$PY" tools/a11y-audit.py

echo "==> Stability and error-handling tests (LUMI-49)"
run_suite "$PY" tools/test-stability.py

echo "==> Lib module hardening tests (LUMI-89: backup, catalog, privacy, lens, rescue, lifecycle, spaces, display_backend, updates, live_policy, data_saver, i18n, luminabench)"
run_suite "$PY" tools/test-lib-modules.py

echo "==> Backend i18n tests (server-side catalogue, Store/Security/Privacy/notifications, settings search)"
run_suite "$PY" tools/test-i18n.py

echo "==> Static code-quality scan (bare excepts, unused imports, markers, dead functions, library prints)"
run_suite "$PY" tools/test-code-quality.py
echo "==> API integration tests (real HTTP server on a free port, temp HOME/token)"
if "$PY" -m pytest --version >/dev/null 2>&1; then
  run_suite "$PY" -m pytest -q tools/test-api-integration.py
else
  run_suite "$PY" tools/test-api-integration.py
fi
echo "==> CLI tool error-handling tests (lumina-ctl, lumina-app, lumina-session, lumina-install, lumina-terminal, lumina-android)"
run_suite "$PY" tools/test-cli-tools.py
echo "==> Build/infra helper tool tests (gen-icons, ui-harness, ui-audit, ui-shot, brand-render, build-manifest, ...)"
run_suite "$PY" tools/test-infra-tools.py

echo "==> All local tests passed"
echo "==> Total: $TOTAL checks passed across $SUITES suites"
