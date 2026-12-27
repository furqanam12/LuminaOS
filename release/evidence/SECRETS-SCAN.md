# Secrets Scan — LuminaOS 1.1.1 (LUMI-112)

**Date:** 2026-12-27  
**Scanned tree:** branch `fix/secrets-scan` at `ca19a10` (parent of this report commit; branched from `1.1.1`)  
**Scope:** 529 tracked files at HEAD (112 MB; 137 binary), full git history reachable from all refs (209 commits at scan time; 1,948 blobs ≤ 2 MB scanned — text line-by-line, binary for literal prefixes — plus 11 large blobs >2 MB: 4 ZIPs, 1 tar.gz, 6 PNGs; 2 DOCX and 3 PDFs text-extracted), commit messages, and the `origin/legacy` archives.  
**Method:** Python regex scan of every line of every text file/blob, binary scan for literal credential prefixes and personal paths, text extraction from ZIP/tar.gz/DOCX/PDF archives, and commit-message scan. No history rewrite was performed and no files were changed except this report. Secret values are redacted in this report.

## Verdict

| Class | Count | Summary |
|---|---|---|
| **Real secrets in current tree** | **2 locations** | Yescrypt password hashes of the test-VM account `furqan` in the Calamares install logs (`release/evidence/install/calamares-session.log:641`, `release/evidence/install-diagnostic/calamares-session.log:522`). Test-VM only and a 4-digit numeric password (trivially brute-forceable), but real credential material. |
| **Real secrets in git history only** | **1 plaintext password (12 commits, 14 file:line locations) + 1 extra hash (4 commits)** | The known 4-digit test-VM password appears in 12 commits on 2026-12-25; it was redacted from the current tree by `8aff6f3` but remains reachable from `master`, `1.1.1`, `origin/main`, `origin/1.1.1` and `HEAD`. A third yescrypt hash exists at `release/evidence/install/calamares-session.log:533` in commits `591c482`, `12a764c`, `92716c4`, `e9328f9`. |
| **Documented intentional credential (not a secret)** | **1** | Live-session demo account `lumina` with password `live` (`system/usr/lib/live/config/2000-lumina:12`), documented in `REPORT.md`, `docs/security/AUTHENTICATION-POLICY.md`, `release/evidence/boot/README.md`, i18n strings and the Settings UI. Live-only, removed on install; not a secret by design. |
| **API keys / tokens / private keys** | **0 real** | No GitHub (`ghp_`/`gho_`/`github_pat_`), AWS (`AKIA`/`ASIA`), OpenAI/Anthropic/Stripe (`sk-…`), Slack, Google, GitLab, npm, PyPI, Hugging Face, JWT, Bearer, SendGrid, Telegram, Azure or private-key material found. All `sk-…` hits are synthetic test fixtures in `tools/test-platform.py`; the only private-key header is a documentation example in a history-only runbook. |
| **Personal paths / PII (not secrets)** | **see Appendix A/B** | Local build paths (`E:/LuminaOS…`, `C:\LuminaOS-Build…`), owner Windows path (`C:\Users\<owner>\…`) in two PowerShell scripts and VirtualBox logs, test account `/home/<user>` in evidence, owner name in evidence and hardcoded in `lumina-greeter.py` fallback. |
| **False positives** | **all remaining hits** | Test fixtures, code identifiers/expressions, docs placeholders, binary noise. |

**Bottom line:** no API keys, tokens, private keys or production credentials are present. The only real secrets are the test-VM password (plaintext in history, redacted from the current tree) and the yescrypt hashes of that same test-VM password that remain in two tracked Calamares logs. Nothing was rewritten or removed; see Recommendations.

## 1. Real secrets

### 1.1 Yescrypt password hashes in the current tree — REAL SECRET (test-VM credential material)

| Location | Redacted value | Context | Classification |
|---|---|---|---|
| `release/evidence/install/calamares-session.log:641` | `$y$…` (yescrypt, 73 chars, redacted) | `Running "usermod" "-p" "<hash>" "furqan"` — Calamares job 21/37, 2026-12-25 11:57:26, install validation on ISO `795b7ae8` | **REAL SECRET** — password hash for test-VM user `furqan`; the plaintext is the 4-digit test-VM password redacted from the same evidence in `8aff6f3`. Trivially brute-forceable (10,000 candidates). |
| `release/evidence/install-diagnostic/calamares-session.log:522` | `$y$…` (yescrypt, 73 chars, redacted) | `Running "usermod" "-p" "<hash>" "furqan"` — Calamares job 21/37, 2026-12-25 04:32:56, install diagnostic on ISO `42ed9f86` | **REAL SECRET** — same class as above; different salt, same test-VM account. |

History also contains a third distinct yescrypt hash at `release/evidence/install/calamares-session.log:533` (2026-12-25 07:37:51, install validation on ISO `ea06af85`), present in commits `591c482`, `12a764c`, `92716c4`, `e9328f9` and overwritten later; it is not in the current tree. All three hashes are redacted here.

Why this is a real secret — the plaintext was explicitly treated as sensitive in commit `8aff6f3` ("Evidence hygiene: redact test-VM password from release evidence"), but the same logs still expose the yescrypt hashes of that 4-digit numeric password. Impact is limited to the throwaway test VM (the account is `furqan` on the validation VM, not a production account), but the hashes should be redacted like the plaintext was.

### 1.2 Plaintext test-VM password in git history — REAL SECRET (history only)

The known 4-digit VM password pattern (redacted here as `[REDACTED-4DIGIT]`) appears in **12 commits** on 2026-12-25, in **5 files / 14 unique file:line locations**:

| Location | Commits containing the blob | Note |
|---|---|---|
| `release/evidence/gate-evidence.json:18, 53, 74, 88` | 8: `21f0502`, `12a764c`, `15b3707`, `97a1937`, `591c482`, `92716c4`, `ba3c4bc`, `e9328f9` | `login furqan/<password>` in gate evidence prose (two generations of the file) |
| `release/evidence/install-diagnostic/README.md:19` | 12: `21f0502`, `12a764c`, `15b3707`, `c72bc90`, `97a1937`, `92716c4`, `591c482`, `c7e89ae`, `ba3c4bc`, `33d9002`, `ef5f365`, `e9328f9` | `user furqan / password <password>` in the install-diagnostic table |
| `release/evidence/install/install-validation.json:46, 47` | 8: `21f0502`, `12a764c`, `15b3707`, `97a1937`, `591c482`, `92716c4`, `ba3c4bc`, `e9328f9` | `login furqan/<password>` in the validation result |
| `release/evidence/release-gate.json:258, 279` | 6: `591c482`, `92716c4`, `21f0502`, `ba3c4bc`, `15b3707`, `97a1937` | gate evidence prose copied into the gate JSON |
| `release/evidence/release-gate.md:32, 121, 126, 127, 129` | 6: `21f0502`, `15b3707`, `97a1937`, `591c482`, `92716c4`, `ba3c4bc` | gate evidence prose copied into the gate Markdown |

Commits (all 2026-12-25, oldest first): `33d9002` (15:31 +0500), `ef5f365` (15:36), `c72bc90` (17:16), `c7e89ae` (17:27), `92716c4` (17:43), `591c482` (19:02), `e9328f9` (21:35), `12a764c` (21:56), `21f0502` (22:06), `ba3c4bc` (22:12), `97a1937` (22:33), `15b3707` (22:36).

- **Current tree:** 0 occurrences — `8aff6f3` (2026-12-25 22:47 +0500, "Evidence hygiene: redact test-VM password from release evidence") replaced the plaintext with `<redacted>` in the tracked files.
- **History:** all 12 commits are ancestors of `8aff6f3` and are reachable from `master`, `1.1.1`, `origin/main`, `origin/1.1.1` and `HEAD` (not from `origin/legacy`). Because the repository is public on GitHub, the plaintext remains visible in history.
- **Action taken:** none beyond this report — the brief says do not rewrite history. See Recommendations.

## 2. Documented live-session credential (not a secret)

| Location | Content | Classification |
|---|---|---|
| `system/usr/lib/live/config/2000-lumina:12` | `echo 'lumina:live' \| chpasswd` | **DOCUMENTED LIVE CREDENTIAL** — intentional live-only demo account; removed from installed systems by `lumina-live-cleanup`; documented in `REPORT.md:24,151`, `docs/security/AUTHENTICATION-POLICY.md:19`, `release/evidence/boot/README.md:10`, `src/data/i18n/en.json:1585`, `src/data/i18n/ur.json:1585`, `src/ui/apps/settings.html:743` and `src/ui/overlay.html` (history). |
| `system/usr/lib/live/config/2000-lumina:11` | comment `Temporary demo password: documented live-only credential…` | **DOCUMENTED LIVE CREDENTIAL** (comment) |
| `REPORT.md:24`, `src/ui/apps/settings.html:743` | prose/UI string `password is "live"` | **DOCUMENTED LIVE CREDENTIAL** (documentation) |

The live session auto-logs in as `lumina`; the password is public by design and only exists in the live ISO session. No action required unless the project wants to change the live demo credential policy.

## 3. API keys, tokens and private keys — none real

Patterns checked with zero real hits: GitHub tokens (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`), OpenAI/Anthropic/Stripe-style `sk-…` / `rk_live_…` / `pk_live_…`, AWS (`AKIA…`, `ASIA…`), private-key blocks (RSA/EC/DSA/OpenSSH/PGP/encrypted, PuTTY, age), Slack (`xox[baprs]-`, `xapp-`), Google (`AIza…`, `ya29.`), GitLab (`glpat-`), npm (`npm_`), PyPI (`pypi-`), Hugging Face (`hf_`), JWTs (`eyJ…`), `Authorization: Bearer …`, URL credentials, SendGrid, Telegram bot tokens, Azure `AccountKey=`, Shopify, Square, Mailgun, Databricks, Facebook, `_authToken`, Docker `auth`, and generic `password`/`secret`/`token`/`api_key` assignments.

All `sk-…` hits (15 in the current tree, 124 across history) are synthetic test fixtures in `tools/test-platform.py` (e.g. `sk-…` values ending in `1234567890`). The only private-key header hit is a documentation example in `release/RELEASE_RUNBOOK_1.1.1.md:673` (history only, not in the current tree) showing the `GPG_PRIVATE_KEY` format — no key material. CI uses `${{ secrets.GPG_KEY_ID }}` / `${{ secrets.GPG_PRIVATE_KEY }}` references only (`.github/workflows/ci.yml:29,44`), not values.

## 4. Personal paths / PII (not secrets)

These are not credentials, but they expose the owner's local environment in a public repository:

| Finding | Locations (current tree) | Classification |
|---|---|---|
| Owner Windows path `C:\Users\<owner>\…` | `release/evidence/boot/bios-VBox.log:57,58,59,62,87`; `release/evidence/boot/uefi-VBox.log:57,58,59,62,87,244`; `release/wsl2/build-in-wsl.ps1:4`; `release/wsl2/vm-acceptance.ps1:5` | **PERSONAL PATH / PII** — not a secret; redact if the repo is public |
| Owner name in evidence/logs | `release/evidence/updates/archive-check.log:10-21`; `release/evidence/install/calamares-session.log:636`; `release/evidence/install-diagnostic/calamares-session.log:517`; `release/evidence/install/install-validation.json:35,53`; `release/evidence/install-diagnostic/install-validation.json:36,57`; `release/evidence/install/installed-system-facts.log:29`; `release/evidence/install-diagnostic/installed-system-facts.log:29`; `release/evidence/gate-evidence.json:46,179`; `release/evidence/release-gate.json:850`; `release/evidence/release-gate.md:90,135,154`; `release/evidence/reliability/README.md:75`; `release/evidence/boot/bios-VBox.log:57,58,59,62,87`; `release/evidence/boot/uefi-VBox.log:57,58,59,62,87,244` | **PERSONAL PATH / PII** — test account full name in evidence |
| Owner name hardcoded in product code | `system/usr/libexec/lumina/lumina-greeter.py:1414,2202` (fallback user `{"name": "furqan", "display": "<owner>"}` and `--user` default) | **PERSONAL PATH / PII** — should be generic; not a secret |
| Owner name in test harness | `tools/ui-harness.py:166` (`"user": "furqan", "fullname": "<owner>"`) | **FALSE POSITIVE — test fixture** (uses owner name) |
| Test account home `/home/<user>` | `release/evidence/install/install-validation.json:53,55`; `release/evidence/install-diagnostic/install-validation.json:57,62`; `release/evidence/install/installed-system-facts.log:29,40,66`; `release/evidence/install-diagnostic/installed-system-facts.log:29,40,66`; `release/evidence/install/calamares-session.log:638`; `release/evidence/install-diagnostic/calamares-session.log:519`; `release/evidence/install-diagnostic/README.md:54`; `release/evidence/gate-evidence.json:46`; `release/evidence/release-gate.md:135`; `release/evidence/ux/795b7ae8/ux-evidence.json:71-73,90,127-131,181-189,210-211,232-234,252-255`; `release/evidence/ux/ea06af85/ux-evidence.json:50-52,69,106-109,160-168,189-190,211-213,231-234`; `release/evidence/updates/e02-f05-after-policy-fix.json:89-91,128-131` | **PERSONAL PATH / PII** — test account username in evidence |
| Local build paths `E:/LuminaOS…`, `E:\LuminaOS…`, `E:\LuminaOS-Artifacts…` | 87 hits in 35 files (docs, release notes, evidence logs, `tools/evidence.py`, `release/wsl2/*`, etc. — see Appendix A) | **PERSONAL PATH / PII** — local machine layout; not a secret |
| Local build path `C:\LuminaOS-Build\install20.vdi` | `release/evidence/install-diagnostic/02-offline-proof.log:20`; `README.md:12,74`; `install-validation.json:18`; `media-removal.log:2` | **PERSONAL PATH / PII** — local build path; not a secret |
| Placeholder paths `C:\Users\you\…` / `C:/Users/Demo/…` | `REPORT.md:166`; `virtualbox/create-luminaos-vm.ps1:2`; `tools/ui-harness.py:170-176,185-189,200,201` | **FALSE POSITIVE** — docs placeholder / demo fixture |
| Placeholder emails | `packaging/build-packages.sh:17` (`maintainer@luminaos.local`); `release/BUILD_AND_ACCEPTANCE.md:73` (`release@example.org`) | **FALSE POSITIVE** — placeholder addresses |

Note: the repository's public GitHub handle `furqanam12` appears in `README.md:14` (presentation repo link) and the git author metadata; that is public by design, not a secret.

## 5. History findings summary

All refs were scanned (209 commits; `master`, `1.1.1`, `origin/main`, `origin/1.1.1`, `origin/legacy`, all `fix/*` branches). History-only findings beyond the real secrets above:

| Pattern | Unique locations | Classification |
|---|---|---|
| `private_key_block` | `release/RELEASE_RUNBOOK_1.1.1.md:673` (commits `d7bd2f6`, `ab08ebd`, `97e846d`, `313f4e4`, `caf1e99`, `43d3025`, `a726e32`; not in HEAD) | **FALSE POSITIVE** — documentation example of the `GPG_PRIVATE_KEY` format; no key material |
| `url_credentials` | `tools/benchmark-performance.py:77` (commit `36b8dc6`); `tools/test-infra-tools.py:547` (commit `76e916b`) | **FALSE POSITIVE** — test fixture URLs (`http://user:<redacted>@127.0.0.1:7700`, `http://127.0.0.1:<redacted>@evil.example`) |
| `sk_key` | 69 unique locations, all `tools/test-platform.py` | **FALSE POSITIVE** — synthetic test keys |
| `password_quoted` / `json_quoted_secret` | test fixtures and docs (`tools/test-platform.py`, `tools/test-error-shape.py`, `tools/test-security.py`, `tools/a11y-audit.py`, `tools/test-lib-modules.py`, `API.md`, `AI_ASSISTANT_README.md`, `src/ui/js/lumina.js`) | **FALSE POSITIVE** — test fixtures / docs placeholders / code |
| `chpasswd` | `src/libexec/lumina-pkg`, `system/usr/lib/live/config/2000-lumina` (documented live credential), legacy `LuminaOS-performance/...`, tests | **FALSE POSITIVE** except the documented live credential |
| `cli_password_flag` | `tools/ux-evidence.py:6` and `release/RELEASE_RUNBOOK_1.1.1.md:802,817,1437` (history only) | **FALSE POSITIVE** — CLI usage docs |
| `password_assignment` / `password_prose` | 163 + 169 unique locations (see Appendix B4) | **FALSE POSITIVE** — code identifiers, error messages, test fixtures; documented live credential where noted |
| Personal paths / PII | 715 unique (pattern, path, line) history locations across 89 paths (see Appendix B3) | **PERSONAL PATH / PII** — same classes as HEAD plus legacy `LuminaOS-performance/` paths |
| Commit messages | `61d7df2` (`E:/LuminaOS/Artifacts`), `8152838` (`E:\LuminaOS`), `8cd25a9` (`E:\LuminaOS`), `33d9002` (`/home/<user>`) | **PERSONAL PATH / PII** — local paths in commit messages; no secrets |

Legacy branch archives (`origin/legacy`: 4 ZIPs, 1 tar.gz, 2 DOCX, 3 PDF names / 5 blobs, 6 large PNGs) were also unpacked/text-extracted and scanned: 128 hits, all **FALSE POSITIVE** (documented `lumina:live`, code/docs placeholders, personal paths/names in legacy docs/PDFs, binary noise). No real secrets in the archives.

## 6. Recommendations (not applied — outside this task's scope)

1. Redact the two yescrypt hashes from `release/evidence/install/calamares-session.log:641` and `release/evidence/install-diagnostic/calamares-session.log:522` (replace the hash with `<redacted>`, as was done for the plaintext in `8aff6f3`).
2. Decide whether to rewrite public history to remove the plaintext test-VM password (12 commits) and the three hashes; this report does not rewrite history. If the test VM is kept, rotate its password (the 4-digit value is weak and now public in history).
3. Consider genericizing the owner's name in `system/usr/libexec/lumina/lumina-greeter.py:1414,2202` and `tools/ui-harness.py:166`, and the owner Windows path in `release/wsl2/build-in-wsl.ps1:4` / `release/wsl2/vm-acceptance.ps1:5`; redact owner path/name from the VirtualBox logs and `archive-check.log` if the repository is public.
4. Keep the live-session `lumina` / `live` credential as documented; no action needed unless the live-demo policy changes.

## 7. Method and pattern list

- **Current tree:** all 529 tracked files at `ca19a10`; 137 binary files scanned for literal credential prefixes and personal paths (PNG compressed data produced only random email-like false positives).
- **History:** all 209 commits reachable from all refs; 1,948 blobs ≤ 2 MB scanned (text line-by-line, binary for literal prefixes); 11 large blobs (>2 MB: 4 ZIPs, 1 tar.gz, 6 PNGs) handled separately; 2 DOCX and 3 PDFs text-extracted (`pypdf`, Python `zipfile`/`tarfile`).
- **Commit messages:** all 209 commit messages scanned.
- **Patterns:** GitHub tokens, `sk-`/Stripe keys, AWS keys, private-key blocks (RSA/EC/DSA/OpenSSH/PGP/encrypted/PuTTY/age), Slack tokens, Google API/OAuth, GitLab, npm, PyPI, Hugging Face, JWT, Bearer headers, URL credentials, SendGrid, Telegram, Azure, Shopify, Square, Mailgun, Databricks, Facebook, password hashes (yescrypt/bcrypt/sha-crypt/MD5-crypt/APR1/argon2), the known 4-digit VM password pattern, `chpasswd`, `usermod -p`, `sudo -S`, `sshpass`, `--password`, env password variables, `password`/`secret`/`token`/`api_key` assignments (plain, quoted and JSON-quoted), prose `password is …`, `_authToken`, Docker `auth`, Windows user paths, `/home/…`, `/Users/…`, `E:/LuminaOS…`, `C:\LuminaOS…`, `.ssh/…`, emails, and the owner name/handle.
- **Redaction:** all secret values in this report are redacted (prefix/length only); the plaintext test-VM password and full hashes are not reproduced.

## Appendix A — Current tree hit register (every unique file:line)

All 320 unique `file:line` locations with at least one hit at `ca19a10` (359 pattern-location pairs; a line can match more than one pattern). Binary hits have no line number and are marked `(binary)`.

| # | Location | Pattern(s) | Classification | Redacted match |
|---|---|---|---|---|
| 1 | `AI_ASSISTANT_README.md:35` | password_assignment | FALSE POSITIVE — docs/placeholder | Token: … (len=5] |
| 2 | `AI_ASSISTANT_README.md:72` | json_quoted_secret | FALSE POSITIVE — docs/placeholder | "api_key": … (len=5] |
| 3 | `API.md:53` | json_quoted_secret | FALSE POSITIVE — docs/placeholder | "token":… (len=5] |
| 4 | `CHANGELOG.md:12` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 5 | `CHANGELOG.md:18` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`. |
| 6 | `FINAL_SYSTEM_REPORT.md:12` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 7 | `FINAL_SYSTEM_REPORT.md:20` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\` |
| 8 | `FINAL_SYSTEM_REPORT.md:81` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso |
| 9 | `README.md:14` | owner_name | FALSE POSITIVE — public author handle | <owner-name> |
| 10 | `README.md:213` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 11 | `README.md:217` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`. |
| 12 | `REPORT.md:24` | password_prose | DOCUMENTED LIVE CREDENTIAL | password is … (len=4] |
| 13 | `REPORT.md:166` | win_user_path | FALSE POSITIVE — docs/placeholder | C:\Users\<user> |
| 14 | `docs/security/INCIDENT-RESPONSE.md:54` | ssh_key_path | FALSE POSITIVE — docs/placeholder | .ssh/authorized_keys |
| 15 | `docs/security/SUPPORTED-RELEASES.md:12` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS/Archive/LuminaOS-1.0`; E:/LuminaOS/ISO/LuminaOS-1.0-amd64.iso` |
| 16 | `docs/security/SUPPORTED-RELEASES.md:14` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS/Artifacts/LuminaOS-1.1-amd64.iso` |
| 17 | `packaging/build-packages.sh:17` | email | FALSE POSITIVE — docs/placeholder | m***@luminaos.local |
| 18 | `release/ARTIFACT_MANIFEST.md:19` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\`: |
| 19 | `release/ARTIFACT_MANIFEST.md:23` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 20 | `release/ARTIFACT_MANIFEST.md:24` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso.sha256` |
| 21 | `release/ARTIFACT_MANIFEST.md:25` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso.manifest.json` |
| 22 | `release/ARTIFACT_MANIFEST.md:37` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`: |
| 23 | `release/ARTIFACT_MANIFEST.md:63` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts` |
| 24 | `release/BUILD_AND_ACCEPTANCE.md:7` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts`. |
| 25 | `release/BUILD_AND_ACCEPTANCE.md:12` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Source\LuminaOS-1.1-tree |
| 26 | `release/BUILD_AND_ACCEPTANCE.md:32` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 27 | `release/BUILD_AND_ACCEPTANCE.md:34` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\` |
| 28 | `release/BUILD_AND_ACCEPTANCE.md:73` | email | FALSE POSITIVE — docs/placeholder | r***@example.org |
| 29 | `release/QA_MATRIX.md:80` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\` |
| 30 | `release/README.md:22` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 31 | `release/README.md:26` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`. |
| 32 | `release/RELEASE_CHECKLIST.md:12` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso`; E:\LuminaOS\Artifacts\archive\` |
| 33 | `release/RELEASE_NOTES.md:9` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 34 | `release/RELEASE_STATUS.md:11` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 35 | `release/RELEASE_STATUS.md:18` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`: |
| 36 | `release/evidence/README.md:25` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts` |
| 37 | `release/evidence/README.md:79` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\*.iso` |
| 38 | `release/evidence/boot/README.md:3` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 39 | `release/evidence/boot/README.md:59` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\archive\`. |
| 40 | `release/evidence/boot/bios-VBox.log:25` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 41 | `release/evidence/boot/bios-VBox.log:57` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 42 | `release/evidence/boot/bios-VBox.log:58` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 43 | `release/evidence/boot/bios-VBox.log:59` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 44 | `release/evidence/boot/bios-VBox.log:62` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 45 | `release/evidence/boot/bios-VBox.log:87` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 46 | `release/evidence/boot/bios-VBox.log:165` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 47 | `release/evidence/boot/bios-VBox.log:578` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 48 | `release/evidence/boot/bios-VBox.log:1296` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 49 | `release/evidence/boot/bios-VBox.log:1661` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 50 | `release/evidence/boot/bios-VBox.log:1662` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 51 | `release/evidence/boot/bios-VBox.log:1663` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 52 | `release/evidence/boot/bios-run.log:1` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso |
| 53 | `release/evidence/boot/uefi-VBox.log:25` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 54 | `release/evidence/boot/uefi-VBox.log:57` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 55 | `release/evidence/boot/uefi-VBox.log:58` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 56 | `release/evidence/boot/uefi-VBox.log:59` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 57 | `release/evidence/boot/uefi-VBox.log:62` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 58 | `release/evidence/boot/uefi-VBox.log:87` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 59 | `release/evidence/boot/uefi-VBox.log:165` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 60 | `release/evidence/boot/uefi-VBox.log:244` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 61 | `release/evidence/boot/uefi-VBox.log:571` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 62 | `release/evidence/boot/uefi-VBox.log:1294` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 63 | `release/evidence/boot/uefi-VBox.log:1868` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 64 | `release/evidence/boot/uefi-VBox.log:1869` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 65 | `release/evidence/boot/uefi-VBox.log:1870` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 66 | `release/evidence/boot/uefi-run.log:1` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS-Artifacts/LuminaOS-1.1-amd64.iso |
| 67 | `release/evidence/gate-evidence.json:4` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS\\ISO\\LuminaOS-1.0-amd64.iso |
| 68 | `release/evidence/gate-evidence.json:39` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts. |
| 69 | `release/evidence/gate-evidence.json:46` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 70 | `release/evidence/gate-evidence.json:123` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 71 | `release/evidence/gate-evidence.json:172` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts\\archive |
| 72 | `release/evidence/gate-evidence.json:179` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 73 | `release/evidence/install-diagnostic/02-offline-proof.log:20` | c_luminaos_path | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |
| 74 | `release/evidence/install-diagnostic/02-offline-proof.log:21` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts\\LuminaOS-1.1-amd64.iso |
| 75 | `release/evidence/install-diagnostic/README.md:8` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` |
| 76 | `release/evidence/install-diagnostic/README.md:12` | c_luminaos_path | PERSONAL PATH / PII | C:\LuminaOS-Build\install20.vdi` |
| 77 | `release/evidence/install-diagnostic/README.md:24` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 78 | `release/evidence/install-diagnostic/README.md:54` | home_path | PERSONAL PATH / PII | /home/<user> |
| 79 | `release/evidence/install-diagnostic/README.md:74` | c_luminaos_path | PERSONAL PATH / PII | C:\LuminaOS-Build\install20.vdi`. |
| 80 | `release/evidence/install-diagnostic/calamares-session.log:8` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 81 | `release/evidence/install-diagnostic/calamares-session.log:517` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 82 | `release/evidence/install-diagnostic/calamares-session.log:519` | home_path | PERSONAL PATH / PII | /home/<user> |
| 83 | `release/evidence/install-diagnostic/calamares-session.log:522` | password_hash | REAL SECRET | [yescrypt hash — redacted] |
| 84 | `release/evidence/install-diagnostic/install-validation.json:6` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts\\LuminaOS-1.1-amd64.iso |
| 85 | `release/evidence/install-diagnostic/install-validation.json:18` | c_luminaos_path | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |
| 86 | `release/evidence/install-diagnostic/install-validation.json:36` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 87 | `release/evidence/install-diagnostic/install-validation.json:57` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 88 | `release/evidence/install-diagnostic/install-validation.json:58` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 89 | `release/evidence/install-diagnostic/install-validation.json:62` | home_path | PERSONAL PATH / PII | /home/<user> |
| 90 | `release/evidence/install-diagnostic/installed-system-facts.log:29` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 91 | `release/evidence/install-diagnostic/installed-system-facts.log:40` | home_path | PERSONAL PATH / PII | /home/<user> |
| 92 | `release/evidence/install-diagnostic/installed-system-facts.log:66` | home_path | PERSONAL PATH / PII | /home/<user> |
| 93 | `release/evidence/install-diagnostic/installed-system-facts.log:93` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 94 | `release/evidence/install-diagnostic/media-removal.log:2` | c_luminaos_path | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |
| 95 | `release/evidence/install/calamares-session.log:8` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 96 | `release/evidence/install/calamares-session.log:636` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 97 | `release/evidence/install/calamares-session.log:638` | home_path | PERSONAL PATH / PII | /home/<user> |
| 98 | `release/evidence/install/calamares-session.log:641` | password_hash | REAL SECRET | [yescrypt hash — redacted] |
| 99 | `release/evidence/install/install-validation.json:5` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts\\LuminaOS-1.1-amd64.iso |
| 100 | `release/evidence/install/install-validation.json:17` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-InstallTest\\install20-900f37a.vdi |
| 101 | `release/evidence/install/install-validation.json:35` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 102 | `release/evidence/install/install-validation.json:53` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 103 | `release/evidence/install/install-validation.json:54` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 104 | `release/evidence/install/install-validation.json:55` | home_path | PERSONAL PATH / PII | /home/<user> |
| 105 | `release/evidence/install/installed-system-facts.log:29` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 106 | `release/evidence/install/installed-system-facts.log:40` | home_path | PERSONAL PATH / PII | /home/<user> |
| 107 | `release/evidence/install/installed-system-facts.log:66` | home_path | PERSONAL PATH / PII | /home/<user> |
| 108 | `release/evidence/install/installed-system-facts.log:92` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 109 | `release/evidence/install/media-removal.log:6` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-InstallTest\\install20-900f37a.vdi |
| 110 | `release/evidence/perf/baseline-1.0-notes.md:9` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso` |
| 111 | `release/evidence/perf/comparison-1.0-vs-1.1.md:4` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso` |
| 112 | `release/evidence/records/iso-build-2026-12-25.json:17` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts |
| 113 | `release/evidence/release-gate.json:118` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts. |
| 114 | `release/evidence/release-gate.json:530` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS\\ISO\\LuminaOS-1.0-amd64.iso |
| 115 | `release/evidence/release-gate.json:850` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 116 | `release/evidence/release-gate.json:1014` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts\\archive |
| 117 | `release/evidence/release-gate.md:33` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts. |
| 118 | `release/evidence/release-gate.md:67` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso |
| 119 | `release/evidence/release-gate.md:90` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 120 | `release/evidence/release-gate.md:104` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\archive |
| 121 | `release/evidence/release-gate.md:129` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\ISO\LuminaOS-1.0-amd64.iso |
| 122 | `release/evidence/release-gate.md:134` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts. |
| 123 | `release/evidence/release-gate.md:135` | home_path, owner_name | PERSONAL PATH / PII | /home/<user>; <owner-name> |
| 124 | `release/evidence/release-gate.md:146` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 125 | `release/evidence/release-gate.md:153` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\archive |
| 126 | `release/evidence/release-gate.md:154` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 127 | `release/evidence/reliability/README.md:75` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 128 | `release/evidence/updates/archive-check.log:4` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\archive |
| 129 | `release/evidence/updates/archive-check.log:5` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\LuminaOS-1.1-amd64.iso |
| 130 | `release/evidence/updates/archive-check.log:9` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\archive |
| 131 | `release/evidence/updates/archive-check.log:10` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 132 | `release/evidence/updates/archive-check.log:11` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 133 | `release/evidence/updates/archive-check.log:12` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 134 | `release/evidence/updates/archive-check.log:13` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 135 | `release/evidence/updates/archive-check.log:14` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 136 | `release/evidence/updates/archive-check.log:15` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 137 | `release/evidence/updates/archive-check.log:16` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 138 | `release/evidence/updates/archive-check.log:17` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 139 | `release/evidence/updates/archive-check.log:18` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 140 | `release/evidence/updates/archive-check.log:19` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 141 | `release/evidence/updates/archive-check.log:20` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 142 | `release/evidence/updates/archive-check.log:21` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 143 | `release/evidence/updates/archive-check.log:46` | home_path | FALSE POSITIVE — CI path | /home/<user> |
| 144 | `release/evidence/updates/archive-check.log:64` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts |
| 145 | `release/evidence/updates/archive-check.log:74` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts\archive |
| 146 | `release/evidence/updates/archive-check.log:76` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-Artifacts. |
| 147 | `release/evidence/updates/e02-f05-after-policy-fix.json:89` | home_path | PERSONAL PATH / PII | /home/<user> |
| 148 | `release/evidence/updates/e02-f05-after-policy-fix.json:90` | home_path | PERSONAL PATH / PII | /home/<user> |
| 149 | `release/evidence/updates/e02-f05-after-policy-fix.json:91` | home_path | PERSONAL PATH / PII | /home/<user> |
| 150 | `release/evidence/updates/e02-f05-after-policy-fix.json:128` | home_path | PERSONAL PATH / PII | /home/<user> |
| 151 | `release/evidence/updates/e02-f05-after-policy-fix.json:129` | home_path | PERSONAL PATH / PII | /home/<user> |
| 152 | `release/evidence/updates/e02-f05-after-policy-fix.json:130` | home_path | PERSONAL PATH / PII | /home/<user> |
| 153 | `release/evidence/updates/e02-f05-after-policy-fix.json:131` | home_path | PERSONAL PATH / PII | /home/<user> |
| 154 | `release/evidence/updates/installed-pkexec-finding.md:15` | password_prose | FALSE POSITIVE — docs/placeholder | password is … (len=8] |
| 155 | `release/evidence/ux/795b7ae8/screenshots/f02-calculator-shortcut.png` (binary) | email | FALSE POSITIVE — binary noise | Q***@s-.xE |
| 156 | `release/evidence/ux/795b7ae8/screenshots/f08-alt-tab.png` (binary) | email | FALSE POSITIVE — binary noise | I***@G.Nds |
| 157 | `release/evidence/ux/795b7ae8/screenshots/f11-start-2560x1600.png` (binary) | email | FALSE POSITIVE — binary noise | b***@D.PD; p***@b.Yv |
| 158 | `release/evidence/ux/795b7ae8/ux-evidence.json:71` | home_path | PERSONAL PATH / PII | /home/<user> |
| 159 | `release/evidence/ux/795b7ae8/ux-evidence.json:72` | home_path | PERSONAL PATH / PII | /home/<user> |
| 160 | `release/evidence/ux/795b7ae8/ux-evidence.json:73` | home_path | PERSONAL PATH / PII | /home/<user> |
| 161 | `release/evidence/ux/795b7ae8/ux-evidence.json:90` | home_path | PERSONAL PATH / PII | /home/<user> |
| 162 | `release/evidence/ux/795b7ae8/ux-evidence.json:127` | home_path | PERSONAL PATH / PII | /home/<user> |
| 163 | `release/evidence/ux/795b7ae8/ux-evidence.json:128` | home_path | PERSONAL PATH / PII | /home/<user> |
| 164 | `release/evidence/ux/795b7ae8/ux-evidence.json:129` | home_path | PERSONAL PATH / PII | /home/<user> |
| 165 | `release/evidence/ux/795b7ae8/ux-evidence.json:130` | home_path | PERSONAL PATH / PII | /home/<user> |
| 166 | `release/evidence/ux/795b7ae8/ux-evidence.json:181` | home_path | PERSONAL PATH / PII | /home/<user> |
| 167 | `release/evidence/ux/795b7ae8/ux-evidence.json:182` | home_path | PERSONAL PATH / PII | /home/<user> |
| 168 | `release/evidence/ux/795b7ae8/ux-evidence.json:183` | home_path | PERSONAL PATH / PII | /home/<user> |
| 169 | `release/evidence/ux/795b7ae8/ux-evidence.json:184` | home_path | PERSONAL PATH / PII | /home/<user> |
| 170 | `release/evidence/ux/795b7ae8/ux-evidence.json:185` | home_path | PERSONAL PATH / PII | /home/<user> |
| 171 | `release/evidence/ux/795b7ae8/ux-evidence.json:186` | home_path | PERSONAL PATH / PII | /home/<user> |
| 172 | `release/evidence/ux/795b7ae8/ux-evidence.json:187` | home_path | PERSONAL PATH / PII | /home/<user> |
| 173 | `release/evidence/ux/795b7ae8/ux-evidence.json:188` | home_path | PERSONAL PATH / PII | /home/<user> |
| 174 | `release/evidence/ux/795b7ae8/ux-evidence.json:189` | home_path | PERSONAL PATH / PII | /home/<user> |
| 175 | `release/evidence/ux/795b7ae8/ux-evidence.json:210` | home_path | PERSONAL PATH / PII | /home/<user> |
| 176 | `release/evidence/ux/795b7ae8/ux-evidence.json:211` | home_path | PERSONAL PATH / PII | /home/<user> |
| 177 | `release/evidence/ux/795b7ae8/ux-evidence.json:232` | home_path | PERSONAL PATH / PII | /home/<user> |
| 178 | `release/evidence/ux/795b7ae8/ux-evidence.json:233` | home_path | PERSONAL PATH / PII | /home/<user> |
| 179 | `release/evidence/ux/795b7ae8/ux-evidence.json:234` | home_path | PERSONAL PATH / PII | /home/<user> |
| 180 | `release/evidence/ux/795b7ae8/ux-evidence.json:252` | home_path | PERSONAL PATH / PII | /home/<user> |
| 181 | `release/evidence/ux/795b7ae8/ux-evidence.json:253` | home_path | PERSONAL PATH / PII | /home/<user> |
| 182 | `release/evidence/ux/795b7ae8/ux-evidence.json:254` | home_path | PERSONAL PATH / PII | /home/<user> |
| 183 | `release/evidence/ux/795b7ae8/ux-evidence.json:255` | home_path | PERSONAL PATH / PII | /home/<user> |
| 184 | `release/evidence/ux/ea06af85/screenshots/f08-settings.png` (binary) | email | FALSE POSITIVE — binary noise | Z***@U.JU |
| 185 | `release/evidence/ux/ea06af85/screenshots/f11-start-2560x1600.png` (binary) | email | FALSE POSITIVE — binary noise | s***@J.TU |
| 186 | `release/evidence/ux/ea06af85/ux-evidence.json:50` | home_path | PERSONAL PATH / PII | /home/<user> |
| 187 | `release/evidence/ux/ea06af85/ux-evidence.json:51` | home_path | PERSONAL PATH / PII | /home/<user> |
| 188 | `release/evidence/ux/ea06af85/ux-evidence.json:52` | home_path | PERSONAL PATH / PII | /home/<user> |
| 189 | `release/evidence/ux/ea06af85/ux-evidence.json:69` | home_path | PERSONAL PATH / PII | /home/<user> |
| 190 | `release/evidence/ux/ea06af85/ux-evidence.json:106` | home_path | PERSONAL PATH / PII | /home/<user> |
| 191 | `release/evidence/ux/ea06af85/ux-evidence.json:107` | home_path | PERSONAL PATH / PII | /home/<user> |
| 192 | `release/evidence/ux/ea06af85/ux-evidence.json:108` | home_path | PERSONAL PATH / PII | /home/<user> |
| 193 | `release/evidence/ux/ea06af85/ux-evidence.json:109` | home_path | PERSONAL PATH / PII | /home/<user> |
| 194 | `release/evidence/ux/ea06af85/ux-evidence.json:160` | home_path | PERSONAL PATH / PII | /home/<user> |
| 195 | `release/evidence/ux/ea06af85/ux-evidence.json:161` | home_path | PERSONAL PATH / PII | /home/<user> |
| 196 | `release/evidence/ux/ea06af85/ux-evidence.json:162` | home_path | PERSONAL PATH / PII | /home/<user> |
| 197 | `release/evidence/ux/ea06af85/ux-evidence.json:163` | home_path | PERSONAL PATH / PII | /home/<user> |
| 198 | `release/evidence/ux/ea06af85/ux-evidence.json:164` | home_path | PERSONAL PATH / PII | /home/<user> |
| 199 | `release/evidence/ux/ea06af85/ux-evidence.json:165` | home_path | PERSONAL PATH / PII | /home/<user> |
| 200 | `release/evidence/ux/ea06af85/ux-evidence.json:166` | home_path | PERSONAL PATH / PII | /home/<user> |
| 201 | `release/evidence/ux/ea06af85/ux-evidence.json:167` | home_path | PERSONAL PATH / PII | /home/<user> |
| 202 | `release/evidence/ux/ea06af85/ux-evidence.json:168` | home_path | PERSONAL PATH / PII | /home/<user> |
| 203 | `release/evidence/ux/ea06af85/ux-evidence.json:189` | home_path | PERSONAL PATH / PII | /home/<user> |
| 204 | `release/evidence/ux/ea06af85/ux-evidence.json:190` | home_path | PERSONAL PATH / PII | /home/<user> |
| 205 | `release/evidence/ux/ea06af85/ux-evidence.json:211` | home_path | PERSONAL PATH / PII | /home/<user> |
| 206 | `release/evidence/ux/ea06af85/ux-evidence.json:212` | home_path | PERSONAL PATH / PII | /home/<user> |
| 207 | `release/evidence/ux/ea06af85/ux-evidence.json:213` | home_path | PERSONAL PATH / PII | /home/<user> |
| 208 | `release/evidence/ux/ea06af85/ux-evidence.json:231` | home_path | PERSONAL PATH / PII | /home/<user> |
| 209 | `release/evidence/ux/ea06af85/ux-evidence.json:232` | home_path | PERSONAL PATH / PII | /home/<user> |
| 210 | `release/evidence/ux/ea06af85/ux-evidence.json:233` | home_path | PERSONAL PATH / PII | /home/<user> |
| 211 | `release/evidence/ux/ea06af85/ux-evidence.json:234` | home_path | PERSONAL PATH / PII | /home/<user> |
| 212 | `release/wsl2/README.md:20` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Source\LuminaOS-1.1-tree |
| 213 | `release/wsl2/README.md:34` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-WSL`. |
| 214 | `release/wsl2/README.md:43` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Source\LuminaOS-1.1-tree |
| 215 | `release/wsl2/README.md:53` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts`. |
| 216 | `release/wsl2/README.md:58` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso |
| 217 | `release/wsl2/README.md:59` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso.sha256 |
| 218 | `release/wsl2/README.md:60` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\build-manifest.json |
| 219 | `release/wsl2/build-in-wsl.ps1:4` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 220 | `release/wsl2/build-in-wsl.ps1:5` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts |
| 221 | `release/wsl2/prepare-wsl2.ps1:5` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS-WSL |
| 222 | `release/wsl2/vm-acceptance.ps1:3` | e_luminaos_path | PERSONAL PATH / PII | E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso |
| 223 | `release/wsl2/vm-acceptance.ps1:5` | owner_name, win_user_path | PERSONAL PATH / PII | <owner-name>; C:\Users\<user> |
| 224 | `screenshots/04-launchpad.png` (binary) | email | FALSE POSITIVE — binary noise | Z***@5.UP |
| 225 | `screenshots/07-lock-screen.png` (binary) | email | FALSE POSITIVE — binary noise | U***@R.IZ |
| 226 | `screenshots/19-store-detail.png` (binary) | email | FALSE POSITIVE — binary noise | C***@D.DN |
| 227 | `screenshots/vm-02-start-menu.png` (binary) | email | FALSE POSITIVE — binary noise | J***@o-.RJ |
| 228 | `screenshots/vm-07-settings.png` (binary) | email | FALSE POSITIVE — binary noise | e***@r.XE |
| 229 | `src/lib/lumina/api.py:194` | password_assignment | FALSE POSITIVE — code | token = … (len=7] |
| 230 | `src/lib/lumina/api.py:311` | password_assignment | FALSE POSITIVE — code | token: … (len=3] |
| 231 | `src/lib/lumina/api.py:4077` | password_assignment | FALSE POSITIVE — code | token= … (len=12] |
| 232 | `src/lib/lumina/api.py:4277` | password_assignment | FALSE POSITIVE — code | token= … (len=7] |
| 233 | `src/lib/lumina/api.py:5132` | password_prose | FALSE POSITIVE — code | password is … (len=5] |
| 234 | `src/lib/lumina/api.py:5478` | password_assignment, password_prose | FALSE POSITIVE — code | password = … (len=10]; password = … (len=5] |
| 235 | `src/lib/lumina/api.py:5484` | password_prose | FALSE POSITIVE — code | password is … (len=8] |
| 236 | `src/lib/lumina/api.py:5497` | password_assignment, password_prose | FALSE POSITIVE — code | password = … (len=10]; password = … (len=5] |
| 237 | `src/lib/lumina/live_policy.py:111` | password_assignment | FALSE POSITIVE — code | passwd = … (len=17] |
| 238 | `src/libexec/lumina-live-cleanup:38` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 239 | `src/libexec/lumina-pkg:455` | password_prose | FALSE POSITIVE — code | password is … (len=8] |
| 240 | `src/libexec/lumina-pkg:457` | chpasswd | FALSE POSITIVE — code | chpasswd |
| 241 | `src/libexec/lumina-pkg:474` | password_prose | FALSE POSITIVE — code | password is … (len=8] |
| 242 | `src/libexec/lumina-pkg:479` | chpasswd | FALSE POSITIVE — code | chpasswd |
| 243 | `src/ui/apps/ai-assistant.html:218` | password_assignment | FALSE POSITIVE — code | api_key: … (len=10] |
| 244 | `src/ui/apps/settings.html:694` | password_assignment | FALSE POSITIVE — code | password: … (len=4] |
| 245 | `src/ui/apps/settings.html:743` | password_prose | DOCUMENTED LIVE CREDENTIAL | password is … (len=5] |
| 246 | `src/ui/js/lumina.js:385` | home_path | FALSE POSITIVE — docs/placeholder | /home/<user> |
| 247 | `src/ui/js/lumina.js:579` | password_quoted | FALSE POSITIVE — code | token=… (len=11] |
| 248 | `src/ui/js/lumina.js:785` | json_quoted_secret | FALSE POSITIVE — code | 'password' : … (len=6] |
| 249 | `system/usr/lib/live/config/2000-lumina:11` | password_assignment | DOCUMENTED LIVE CREDENTIAL | password: … (len=10] |
| 250 | `system/usr/lib/live/config/2000-lumina:12` | chpasswd | DOCUMENTED LIVE CREDENTIAL | chpasswd |
| 251 | `system/usr/lib/live/config/2000-lumina:15` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 252 | `system/usr/lib/live/config/2000-lumina:16` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 253 | `system/usr/lib/live/config/2000-lumina:18` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 254 | `system/usr/lib/live/config/2000-lumina:19` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 255 | `system/usr/lib/live/config/2000-lumina:20` | home_path | FALSE POSITIVE — expected live-account path | /home/<user> |
| 256 | `system/usr/libexec/lumina/lumina-greeter.py:1414` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 257 | `system/usr/libexec/lumina/lumina-greeter.py:1587` | password_assignment | FALSE POSITIVE — code | secret = … (len=6] |
| 258 | `system/usr/libexec/lumina/lumina-greeter.py:2148` | password_assignment | FALSE POSITIVE — code | password = … (len=15] |
| 259 | `system/usr/libexec/lumina/lumina-greeter.py:2160` | password_assignment, password_prose | FALSE POSITIVE — code | password = … (len=12]; password = … (len=3] |
| 260 | `system/usr/libexec/lumina/lumina-greeter.py:2202` | owner_name | PERSONAL PATH / PII | <owner-name> |
| 261 | `tools/evidence.py:393` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS\\Artifacts. |
| 262 | `tools/evidence.py:407` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS/Artifacts |
| 263 | `tools/evidence.py:408` | e_luminaos_path | PERSONAL PATH / PII | E:/LuminaOS-Artifacts |
| 264 | `tools/evidence.py:432` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts; E:\\LuminaOS\\Artifacts |
| 265 | `tools/evidence.py:528` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS-Artifacts; E:\\LuminaOS\\Artifacts |
| 266 | `tools/test-import-smoke.py:19` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 267 | `tools/test-installer.py:90` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 268 | `tools/test-platform.py:117` | sk_key | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=25] |
| 269 | `tools/test-platform.py:183` | password_quoted, sk_key | FALSE POSITIVE — test fixture | secret = … (len=31]; sk-t…[REDACTED len=29] |
| 270 | `tools/test-platform.py:211` | json_quoted_secret, sk_key | FALSE POSITIVE — test fixture | "api_key": … (len=27]; sk-l…[REDACTED len=25] |
| 271 | `tools/test-platform.py:213` | sk_key | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| 272 | `tools/test-platform.py:219` | sk_key | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| 273 | `tools/test-platform.py:223` | sk_key | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| 274 | `tools/test-platform.py:225` | sk_key | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| 275 | `tools/test-platform.py:244` | sk_key | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| 276 | `tools/test-platform.py:252` | sk_key | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| 277 | `tools/test-platform.py:268` | sk_key | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| 278 | `tools/test-platform.py:276` | sk_key | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| 279 | `tools/test-platform.py:279` | sk_key | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| 280 | `tools/test-platform.py:303` | sk_key | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| 281 | `tools/test-platform.py:407` | json_quoted_secret | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| 282 | `tools/test-platform.py:544` | json_quoted_secret | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| 283 | `tools/test-platform.py:545` | json_quoted_secret | FALSE POSITIVE — test fixture | "access_token": … (len=5] |
| 284 | `tools/test-platform.py:549` | json_quoted_secret | FALSE POSITIVE — test fixture | "API-KEY": … (len=7] |
| 285 | `tools/test-platform.py:767` | sk_key | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| 286 | `tools/test-platform.py:772` | ssh_key_path | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| 287 | `tools/test-platform.py:834` | ssh_key_path | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| 288 | `tools/test-platform.py:876` | sk_key | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| 289 | `tools/test-platform.py:882` | ssh_key_path | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| 290 | `tools/test-platform.py:891` | ssh_key_path | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| 291 | `tools/test-release.py:278` | e_luminaos_path | PERSONAL PATH / PII | E:\\LuminaOS\\Artifacts |
| 292 | `tools/test-security-policy.py:42` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 293 | `tools/test-security-policy.py:116` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 294 | `tools/test-security-policy.py:155` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 295 | `tools/test-security.py:218` | json_quoted_secret | FALSE POSITIVE — test fixture | "token": … (len=6] |
| 296 | `tools/test-security.py:308` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 297 | `tools/test-security.py:316` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 298 | `tools/test-security.py:433` | password_assignment | FALSE POSITIVE — test fixture | Token:… (len=4] |
| 299 | `tools/test-security.py:642` | chpasswd | FALSE POSITIVE — test fixture | chpasswd |
| 300 | `tools/test-stage4.py:186` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 301 | `tools/ui-harness.py:166` | owner_name | FALSE POSITIVE — test fixture | <owner-name> |
| 302 | `tools/ui-harness.py:170` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 303 | `tools/ui-harness.py:171` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 304 | `tools/ui-harness.py:172` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 305 | `tools/ui-harness.py:173` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 306 | `tools/ui-harness.py:174` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 307 | `tools/ui-harness.py:175` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 308 | `tools/ui-harness.py:176` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 309 | `tools/ui-harness.py:185` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 310 | `tools/ui-harness.py:186` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 311 | `tools/ui-harness.py:187` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 312 | `tools/ui-harness.py:188` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 313 | `tools/ui-harness.py:189` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 314 | `tools/ui-harness.py:200` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 315 | `tools/ui-harness.py:201` | mac_user_path, win_user_path | FALSE POSITIVE — test fixture | /Users/<user>; C:/Users/<user> |
| 316 | `tools/ui-harness.py:234` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 317 | `tools/ui-harness.py:235` | home_path | FALSE POSITIVE — test fixture | /home/<user> |
| 318 | `tools/ux-evidence.py:6` | cli_password_flag | FALSE POSITIVE — docs/placeholder | --password |
| 319 | `tools/ux-evidence.py:658` | password_assignment, password_prose | FALSE POSITIVE — code | PASSWORD = … (len=13]; PASSWORD = … (len=4] |
| 320 | `virtualbox/create-luminaos-vm.ps1:2` | win_user_path | FALSE POSITIVE — docs/placeholder | C:\Users\<user> |

## Appendix B — History hit register (all refs, unique locations)

History hits are collapsed to unique `(pattern, path, line)` locations across all blobs/commits (1,246 locations; 2,093 raw hits). `First commit` is the earliest commit that introduced/changed the blob; `In HEAD` means the same blob is present at `ca19a10`.

### B1. Real secrets in history

**Plaintext test-VM password (`[REDACTED-4DIGIT]`)** — 14 unique locations in 5 files, 12 commits (see section 1.2):

| Location | Commits containing the blob (count) |
|---|---|
| `release/evidence/gate-evidence.json:18` | 7: `21f0502`, `12a764c`, `15b3707`, `97a1937`, `591c482`, `ba3c4bc`, `e9328f9` |
| `release/evidence/gate-evidence.json:53` | 1: `92716c4` |
| `release/evidence/gate-evidence.json:74` | 1: `92716c4` |
| `release/evidence/gate-evidence.json:88` | 7: `21f0502`, `12a764c`, `15b3707`, `97a1937`, `591c482`, `ba3c4bc`, `e9328f9` |
| `release/evidence/install-diagnostic/README.md:19` | 12: `21f0502`, `12a764c`, `15b3707`, `c72bc90`, `97a1937`, `92716c4`, `591c482`, `c7e89ae`, `ba3c4bc`, `33d9002`, `ef5f365`, `e9328f9` |
| `release/evidence/install/install-validation.json:46` | 4: `591c482`, `92716c4`, `12a764c`, `e9328f9` |
| `release/evidence/install/install-validation.json:47` | 4: `21f0502`, `ba3c4bc`, `15b3707`, `97a1937` |
| `release/evidence/release-gate.json:258` | 2: `591c482`, `92716c4` |
| `release/evidence/release-gate.json:279` | 4: `21f0502`, `ba3c4bc`, `15b3707`, `97a1937` |
| `release/evidence/release-gate.md:32` | 6: `21f0502`, `15b3707`, `97a1937`, `591c482`, `92716c4`, `ba3c4bc` |
| `release/evidence/release-gate.md:121` | 4: `21f0502`, `ba3c4bc`, `15b3707`, `97a1937` |
| `release/evidence/release-gate.md:126` | 2: `591c482`, `92716c4` |
| `release/evidence/release-gate.md:127` | 4: `21f0502`, `ba3c4bc`, `15b3707`, `97a1937` |
| `release/evidence/release-gate.md:129` | 2: `591c482`, `92716c4` |

**Yescrypt password hashes** — 3 distinct blobs:

| Location | In HEAD | Commits containing the blob |
|---|---|---|
| `release/evidence/install-diagnostic/calamares-session.log:522` | yes | 74 commits (591c482 (2026-12-25) … 67ff10b (2026-12-27)) |
| `release/evidence/install/calamares-session.log:533` | no | 4 commits (591c482 (2026-12-25) … e9328f9 (2026-12-25)) |
| `release/evidence/install/calamares-session.log:641` | yes | 66 commits (e52045d (2026-12-25) … 67ff10b (2026-12-27)) |

### B2. History-only credential-pattern hits (non-personal)

**private_key_block** — 1 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `release/RELEASE_RUNBOOK_1.1.1.md:673` | 313f4e4 (2026-12-27) | no | FALSE POSITIVE — docs example | [PGP PRIVATE KEY BLOCK header — doc example] |

**url_credentials** — 2 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `tools/benchmark-performance.py:77` | 36b8dc6 (2026-12-27) | no | FALSE POSITIVE — test fixture | http://user:<redacted>@127.0.0.1:7700 |
| `tools/test-infra-tools.py:547` | 76e916b (2026-12-27) | no | FALSE POSITIVE — test fixture | http://127.0.0.1:<redacted>@evil.example |

**sk_key** — 69 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `tools/test-platform.py:116` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=25] |
| `tools/test-platform.py:117` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=25] |
| `tools/test-platform.py:118` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=25] |
| `tools/test-platform.py:119` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=25] |
| `tools/test-platform.py:182` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=29] |
| `tools/test-platform.py:183` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=29] |
| `tools/test-platform.py:184` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=29] |
| `tools/test-platform.py:185` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=29] |
| `tools/test-platform.py:210` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:211` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:212` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:213` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:214` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:215` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-l…[REDACTED len=25] |
| `tools/test-platform.py:218` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:219` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:220` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:221` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:222` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:223` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:224` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:225` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:226` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:227` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-e…[REDACTED len=21] |
| `tools/test-platform.py:243` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:244` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:245` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:246` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:251` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:252` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:253` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:254` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:267` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:268` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:269` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:270` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:275` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:276` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:277` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:278` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=30] |
| `tools/test-platform.py:279` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:280` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:281` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-v…[REDACTED len=23] |
| `tools/test-platform.py:302` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:303` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:304` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:305` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:375` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:436` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:456` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-t…[REDACTED len=22] |
| `tools/test-platform.py:476` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=19] |
| `tools/test-platform.py:479` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=19] |
| `tools/test-platform.py:480` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=19] |
| `tools/test-platform.py:481` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-s…[REDACTED len=19] |
| `tools/test-platform.py:510` | 20f8980 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:517` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:549` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:550` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:552` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:602` | 20f8980 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:609` | 739a06c (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:626` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:658` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:659` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:661` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:669` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:767` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:778` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |
| `tools/test-platform.py:876` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | sk-m…[REDACTED len=31] |

**password_quoted** — 30 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `src/ui/js/lumina.js:219` | 5a83343 (2026-12-06) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:220` | fea656d (2026-11-20) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:318` | 4495047 (2026-12-15) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:390` | 834c3ee (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:391` | 30588bb (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:392` | 349c9ae (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:397` | 0ddb5a2 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:398` | d5d4282 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:428` | 381811d (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:484` | 7bc4e07 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:493` | 0913789 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:503` | 0e54917 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:504` | b3d86fa (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:506` | f86fc79 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:550` | 29ef4d6 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:559` | 3582b05 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:561` | 0d87f21 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:562` | f546b60 (2026-12-24) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:574` | ac9877a (2026-12-27) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:579` | 713300d (2026-12-25) | yes | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:592` | fe4a06f (2026-12-27) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:603` | 51fa401 (2026-12-27) | no | FALSE POSITIVE — code | token=… (len=11] |
| `src/ui/js/lumina.js:607` | bebd0cf (2026-12-27) | no | FALSE POSITIVE — code | token=… (len=11] |
| `tools/a11y-audit.py:744` | fe4a06f (2026-12-27) | no | FALSE POSITIVE — test fixture | password = … (len=8] |
| `tools/test-api-integration.py:238` | 04f2086 (2026-12-27) | no | FALSE POSITIVE — test fixture | token=… (len=17] |
| `tools/test-api-integration.py:329` | 04f2086 (2026-12-27) | no | FALSE POSITIVE — test fixture | token=… (len=15] |
| `tools/test-platform.py:182` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | secret = … (len=31] |
| `tools/test-platform.py:183` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | secret = … (len=31] |
| `tools/test-platform.py:184` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | secret = … (len=31] |
| `tools/test-platform.py:185` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | secret = … (len=31] |

**json_quoted_secret** — 50 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `AI_ASSISTANT_README.md:72` | c11d8a1 (2026-12-24) | yes | FALSE POSITIVE — docs/placeholder | "api_key": … (len=5] |
| `API.md:17` | 2577699 (2026-11-20) | no | FALSE POSITIVE — docs/placeholder | "token": … (len=5] |
| `API.md:53` | fed77e1 (2026-12-24) | yes | FALSE POSITIVE — docs/placeholder | "token":… (len=5] |
| `LuminaOS-performance/API.md:17` | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — docs/placeholder | "token": … (len=5] |
| `LuminaOS-performance/src/ui/js/lumina.js:290` | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `LuminaOS-performance/src/ui/js/lumina.js:291` | a28788a (2026-11-22) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:290` | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:306` | 5a83343 (2026-12-06) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:307` | fea656d (2026-11-20) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:429` | 4495047 (2026-12-15) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:505` | 834c3ee (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:506` | 30588bb (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:507` | 349c9ae (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:512` | 0ddb5a2 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:538` | d5d4282 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:569` | 381811d (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:654` | 7bc4e07 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:663` | 0913789 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:673` | 0e54917 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:674` | b3d86fa (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:676` | f86fc79 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:734` | 29ef4d6 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:743` | 3582b05 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:745` | 0d87f21 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:746` | f546b60 (2026-12-24) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:780` | ac9877a (2026-12-27) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:785` | 713300d (2026-12-25) | yes | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:802` | fe4a06f (2026-12-27) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `src/ui/js/lumina.js:813` | 51fa401 (2026-12-27) | no | FALSE POSITIVE — code | 'password' : … (len=6] |
| `tools/test-error-shape.py:306` | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture | "password": … (len=13] |
| `tools/test-error-shape.py:307` | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture | "password": … (len=13] |
| `tools/test-error-shape.py:310` | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture | "password": … (len=13] |
| `tools/test-error-shape.py:330` | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture | "api_key": … (len=7] |
| `tools/test-error-shape.py:466` | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture | "password": … (len=13] |
| `tools/test-platform.py:210` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | "api_key": … (len=27] |
| `tools/test-platform.py:211` | 4da54be (2026-12-24) | yes | FALSE POSITIVE — test fixture | "api_key": … (len=27] |
| `tools/test-platform.py:212` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | "api_key": … (len=27] |
| `tools/test-platform.py:213` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | "api_key": … (len=27] |
| `tools/test-platform.py:372` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:404` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:405` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:407` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:524` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:544` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | "api_key": … (len=8] |
| `tools/test-platform.py:545` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | "access_token": … (len=5] |
| `tools/test-platform.py:549` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | "API-KEY": … (len=7] |
| `tools/test-security.py:170` | ba05afd (2026-11-20) | no | FALSE POSITIVE — test fixture | "token": … (len=6] |
| `tools/test-security.py:171` | 1a411a7 (2026-12-15) | no | FALSE POSITIVE — test fixture | "token": … (len=6] |
| `tools/test-security.py:218` | 650bec3 (2026-12-24) | yes | FALSE POSITIVE — test fixture | "token": … (len=6] |
| `tools/test-security.py:220` | ac9877a (2026-12-27) | no | FALSE POSITIVE — test fixture | "token": … (len=6] |

**chpasswd** — 26 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `LuminaOS-performance/src/lib/lumina/api.py:2152` | 9697cef (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/lib/lumina/api.py:2156` | 778eef6 (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/lib/lumina/api.py:2159` | c033707 (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/lib/lumina/api.py:2190` | ef7124c (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/lib/lumina/api.py:2195` | 6ce9292 (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/lib/lumina/api.py:2207` | 6d09af2 (2026-11-20) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/src/libexec/lumina-pkg:192` | a28788a (2026-11-22) | no | FALSE POSITIVE — code | chpasswd |
| `LuminaOS-performance/system/usr/lib/live/config/2000-lumina:9` | 66c4eb3 (2026-11-18) | no | DOCUMENTED LIVE CREDENTIAL | chpasswd |
| `LuminaOS-performance/tools/test-features.py:284` | fae3a05 (2026-11-22) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:376` | 1a411a7 (2026-12-15) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:394` | 1a411a7 (2026-12-15) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:448` | c11d8a1 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:449` | 650bec3 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:453` | d69ac52 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:457` | e52045d (2026-12-25) | yes | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:466` | c11d8a1 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:471` | 650bec3 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:475` | d69ac52 (2026-12-24) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:479` | e52045d (2026-12-25) | yes | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:564` | d5325ff (2026-12-27) | no | FALSE POSITIVE — code | chpasswd |
| `src/libexec/lumina-pkg:586` | d5325ff (2026-12-27) | no | FALSE POSITIVE — code | chpasswd |
| `system/usr/lib/live/config/2000-lumina:9` | 66c4eb3 (2026-11-18) | no | DOCUMENTED LIVE CREDENTIAL | chpasswd |
| `system/usr/lib/live/config/2000-lumina:12` | c11d8a1 (2026-12-24) | yes | DOCUMENTED LIVE CREDENTIAL | chpasswd |
| `tools/test-security.py:392` | 1a411a7 (2026-12-15) | no | FALSE POSITIVE — test fixture | chpasswd |
| `tools/test-security.py:642` | 650bec3 (2026-12-24) | yes | FALSE POSITIVE — test fixture | chpasswd |
| `tools/test-security.py:757` | ac9877a (2026-12-27) | no | FALSE POSITIVE — test fixture | chpasswd |

**cli_password_flag** — 4 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `release/RELEASE_RUNBOOK_1.1.1.md:802` | 313f4e4 (2026-12-27) | no | FALSE POSITIVE — docs/placeholder | --password |
| `release/RELEASE_RUNBOOK_1.1.1.md:817` | 313f4e4 (2026-12-27) | no | FALSE POSITIVE — docs/placeholder | --password |
| `release/RELEASE_RUNBOOK_1.1.1.md:1437` | 313f4e4 (2026-12-27) | no | FALSE POSITIVE — docs/placeholder | --password |
| `tools/ux-evidence.py:6` | 591c482 (2026-12-25) | yes | FALSE POSITIVE — docs/placeholder | --password |

**email** — 6 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `packaging/build-packages.sh:17` | f546638 (2026-12-24) | yes | FALSE POSITIVE — docs/placeholder | m***@luminaos.local |
| `packaging/build-packages.sh:22` | 5256fe1 (2026-12-27) | no | FALSE POSITIVE — docs/placeholder | m***@luminaos.local |
| `release/BUILD_AND_ACCEPTANCE.md:51` | 1f7cc45 (2026-12-15) | no | FALSE POSITIVE — docs/placeholder | r***@example.org |
| `release/BUILD_AND_ACCEPTANCE.md:62` | 15b3707 (2026-12-25) | no | FALSE POSITIVE — docs/placeholder | r***@example.org |
| `release/BUILD_AND_ACCEPTANCE.md:73` | 3510ec2 (2026-12-27) | yes | FALSE POSITIVE — docs/placeholder | r***@example.org |
| `tools/test-infra-tools.py:547` | 76e916b (2026-12-27) | no | FALSE POSITIVE — test fixture | 7***@evil.example |

**ssh_key_path** — 32 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `docs/security/INCIDENT-RESPONSE.md:41` | 82eca16 (2026-12-24) | no | FALSE POSITIVE — docs/placeholder | .ssh/authorized_keys |
| `docs/security/INCIDENT-RESPONSE.md:42` | ac9877a (2026-12-27) | no | FALSE POSITIVE — docs/placeholder | .ssh/authorized_keys |
| `docs/security/INCIDENT-RESPONSE.md:54` | 400186e (2026-12-27) | yes | FALSE POSITIVE — docs/placeholder | .ssh/authorized_keys |
| `tools/test-platform.py:515` | 20f8980 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:522` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:554` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:555` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:557` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:560` | 20f8980 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:567` | 739a06c (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:584` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:608` | 20f8980 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:615` | 739a06c (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:616` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:617` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:619` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:624` | 739a06c (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:632` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:641` | 1a756c8 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:664` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:665` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:667` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:673` | 9f2eac1 (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:674` | 4da54be (2026-12-24) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:676` | e48aa29 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:736` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:772` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:784` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:793` | a15b9f5 (2026-12-27) | no | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:834` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:882` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | .ssh/authorized_keys |
| `tools/test-platform.py:891` | ccdbbef (2026-12-27) | yes | FALSE POSITIVE — test fixture | .ssh/authorized_keys |

**c_luminaos_path** — 5 unique locations:

| Location | First commit | In HEAD | Classification | Redacted match |
|---|---|---|---|---|
| `release/evidence/install-diagnostic/02-offline-proof.log:20` | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |
| `release/evidence/install-diagnostic/README.md:12` | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII | C:\LuminaOS-Build\install20.vdi` |
| `release/evidence/install-diagnostic/README.md:74` | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII | C:\LuminaOS-Build\install20.vdi`. |
| `release/evidence/install-diagnostic/install-validation.json:18` | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |
| `release/evidence/install-diagnostic/media-removal.log:2` | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII | C:\\LuminaOS-Build\\install20.vdi |

### B3. History personal-path / PII hits (grouped by path; every line listed)

**e_luminaos_path** — 248 unique locations in 52 path/class groups:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `CHANGELOG.md` | 5, 11, 12, 18, 36, 42 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `FINAL_SYSTEM_REPORT.md` | 12, 20, 80, 81, 82, 87 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `LuminaOS-performance/docs/BUILD_AND_DEPLOY.md` | 152, 154 | 7f58b2e (2026-11-20) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/docs/index.html` | 231, 233 | 7f58b2e (2026-11-20) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/BUILD_AND_ACCEPTANCE.md` | 7 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/RELEASE_STATUS.md` | 34, 42, 43 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/README.md` | 34, 53, 58, 59, 60 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/build-in-wsl.ps1` | 5 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/prepare-wsl2.ps1` | 5 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/vm-acceptance.ps1` | 3 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/tools/test-release.py` | 71, 73, 80 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/tools/vm-acceptance.py` | 9 | 7f58b2e (2026-11-20) | no | PERSONAL PATH / PII |
| `README.md` | 195, 196, 199, 200, 203, 204, 208, 212, 213, 214, 217, 218 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `REPORT.md` | 7, 9, 26, 27, 30, 175 | e25edfb (2026-12-27) | no | PERSONAL PATH / PII |
| `docs/security/SUPPORTED-RELEASES.md` | 11, 12, 14 | 82eca16 (2026-12-24) | yes | PERSONAL PATH / PII |
| `release/ARTIFACT_MANIFEST.md` | 19, 23, 24, 25, 36, 37, 62, 63 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/BUILD_AND_ACCEPTANCE.md` | 7, 12, 32, 34 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/MERGE-STATUS.md` | 3, 140, 154 | 6b63eca (2026-12-27) | no | PERSONAL PATH / PII |
| `release/QA_MATRIX.md` | 68, 80 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/README.md` | 22, 26 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/RELEASE_CHECKLIST.md` | 12 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/RELEASE_NOTES.md` | 9 | 15b3707 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/RELEASE_NOTES_1.1.1.md` | 88, 125 | 4446510 (2026-12-27) | no | PERSONAL PATH / PII |
| `release/RELEASE_RUNBOOK_1.1.1.md` | 40, 242, 243, 530, 532, 538, 539, 551, 577, 581, 743, 746, 803, 898, 1015, 1020, 1021, 1022, 1023, 1024, 1025, 1026, 1029, 1033, 1038, 1053, 1206, 1213, 1218, 1386 | 313f4e4 (2026-12-27) | no | PERSONAL PATH / PII |
| `release/RELEASE_STATUS.md` | 11, 18, 34, 43, 49 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/VERIFICATION-1.1.1.md` | 5, 113, 139, 181 | 0931ea4 (2026-12-27) | no | PERSONAL PATH / PII |
| `release/evidence/README.md` | 25, 79 | 8cd25a9 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/README.md` | 3, 56, 59 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/bios-VBox.log` | 25, 35, 165, 175, 578, 597, 1296, 1315 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/bios-run.log` | 1 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/uefi-VBox.log` | 25, 35, 165, 175, 571, 590, 1294, 1313 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/uefi-run.log` | 1 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/gate-evidence.json` | 4, 11, 25, 39, 95, 172 | 17939eb (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/02-offline-proof.log` | 21 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/README.md` | 8 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/install-validation.json` | 6 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/02-offline-proof.log` | 19, 20 | 92716c4 (2026-12-25) | no | PERSONAL PATH / PII |
| `release/evidence/install/install-validation.json` | 5, 17 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/media-removal.log` | 2, 6, 12 | 92716c4 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/perf/baseline-1.0-notes.md` | 9 | 86f38c4 (2026-12-26) | yes | PERSONAL PATH / PII |
| `release/evidence/perf/comparison-1.0-vs-1.1.md` | 4 | 86f38c4 (2026-12-26) | yes | PERSONAL PATH / PII |
| `release/evidence/records/iso-build-2026-12-25.json` | 17, 18 | e9328f9 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/release-gate.json` | 79, 82, 87, 92, 95, 103, 104, 105, 107, 116, 117, 118, 121, 127, 128, 140, 143, 152, 156, 168, 473, 491, 530, 533, 823, 836, 841, 868, 874, 889, 928, 946, 1014, 1017 | c7e89ae (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/release-gate.md` | 23, 33, 57, 67, 94, 104, 119, 120, 122, 124, 128, 129, 132, 134, 143, 153 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/updates/archive-check.log` | 4, 5, 9, 54, 64, 66, 74, 76 | ba3c4bc (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/wsl2/README.md` | 20, 34, 43, 53, 58, 59, 60 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/wsl2/build-in-wsl.ps1` | 5 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/wsl2/prepare-wsl2.ps1` | 5 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/wsl2/vm-acceptance.ps1` | 3 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `src/ui/LuminaOS_UI_Professional_Audit_Report.md` | 4 | 4495047 (2026-12-15) | no | PERSONAL PATH / PII |
| `tools/evidence.py` | 393, 407, 408, 431, 432, 527, 528, 591, 605, 606, 631, 731 | 8cd25a9 (2026-12-25) | yes | PERSONAL PATH / PII |
| `tools/test-release.py` | 71, 73, 80, 144, 147, 150, 152, 154, 278 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |

**home_path** — 192 unique locations in 38 path/class groups:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `LuminaOS-performance/system/usr/lib/live/config/2000-lumina` | 12, 13, 15, 16 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — expected live-account path |
| `LuminaOS-performance/tools/test-installer.py` | 90 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — expected live-account path |
| `LuminaOS-performance/tools/test-live.py` | 417, 419 | 2480ec8 (2026-11-19) | no | PERSONAL PATH / PII |
| `release/evidence/boot/bios-VBox.log` | 1661, 1662, 1663, 1679, 1680, 1681, 1690, 1691, 1692 | 12a764c (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/boot/uefi-VBox.log` | 1866, 1867, 1868, 1869, 1870, 1876, 1877, 1878 | 17939eb (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/gate-evidence.json` | 67, 74, 123 | 92716c4 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/gate-evidence.json` | 18, 46 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/README.md` | 24 | 8aff6f3 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install-diagnostic/README.md` | 54 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/calamares-session.log` | 8 | 33d9002 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install-diagnostic/calamares-session.log` | 519 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/install-validation.json` | 58 | 33d9002 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install-diagnostic/install-validation.json` | 57, 62 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/installed-system-facts.log` | 93 | 33d9002 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install-diagnostic/installed-system-facts.log` | 29, 40, 66 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/calamares-session.log` | 8 | 21f0502 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install/calamares-session.log` | 530, 638 | 92716c4 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/install-validation.json` | 54 | 8aff6f3 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install/install-validation.json` | 52, 53, 55 | 92716c4 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/installed-system-facts.log` | 92 | 21f0502 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/install/installed-system-facts.log` | 29, 40, 66 | 21f0502 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/release-gate.md` | 128, 129, 136, 146 | 92716c4 (2026-12-25) | yes | FALSE POSITIVE — expected live-account path |
| `release/evidence/release-gate.md` | 121, 125, 135 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/updates/archive-check.log` | 36, 46 | 591c482 (2026-12-25) | yes | FALSE POSITIVE — CI path |
| `release/evidence/updates/e02-f05-after-policy-fix.json` | 89, 90, 91, 128, 129, 130, 131 | 591c482 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/ux/795b7ae8/ux-evidence.json` | 71, 72, 73, 90, 127, 128, 129, 130, 181, 182, 183, 184, 185, 186, 187, 188, 189, 210, 211, 232, 233, 234, 252, 253, 254, 255 | ba3c4bc (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/ux/ea06af85/ux-evidence.json` | 50, 51, 52, 69, 106, 107, 108, 109, 160, 161, 162, 163, 164, 165, 166, 167, 168, 189, 190, 211, 212, 213, 231, 232, 233, 234 | 591c482 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/ux/ux-evidence.json` | 50, 51, 52, 69, 106, 107, 108, 109, 160, 161, 162, 163, 164, 165, 166, 167, 168, 189, 190, 211, 212, 213, 231, 232, 233, 234 | 591c482 (2026-12-25) | yes | PERSONAL PATH / PII |
| `src/libexec/lumina-live-cleanup` | 33, 38 | f546638 (2026-12-24) | yes | FALSE POSITIVE — expected live-account path |
| `src/ui/js/lumina.js` | 176, 228, 229, 248, 292, 301, 311, 313, 357, 366, 368, 369, 380, 385, 395, 405, 413 | 4495047 (2026-12-15) | yes | FALSE POSITIVE — docs/placeholder |
| `system/usr/lib/live/config/2000-lumina` | 12, 13, 15, 16, 18, 19, 20 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — expected live-account path |
| `tools/test-apps.py` | 194 | 36b8dc6 (2026-12-27) | no | FALSE POSITIVE — test fixture |
| `tools/test-import-smoke.py` | 19 | c357e0e (2026-11-20) | yes | FALSE POSITIVE — test fixture |
| `tools/test-installer.py` | 90 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — test fixture |
| `tools/test-security-policy.py` | 42, 116, 155 | 739a06c (2026-12-24) | yes | FALSE POSITIVE — test fixture |
| `tools/test-security.py` | 308, 316, 422, 430 | 650bec3 (2026-12-24) | yes | FALSE POSITIVE — test fixture |
| `tools/test-stage4.py` | 141, 153, 154, 186, 187 | 20f8980 (2026-12-24) | yes | FALSE POSITIVE — test fixture |
| `tools/ui-harness.py` | 226, 227, 234, 235, 306, 307 | 1a411a7 (2026-12-15) | yes | FALSE POSITIVE — test fixture |

**owner_name** — 114 unique locations in 31 path/class groups:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `LuminaOS-performance/CONTRIBUTING.md` | 111, 112 | 469e717 (2026-11-19) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/docs/README.md` | 73 | 4fd886e (2026-11-20) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/docs/index.html` | 22, 27, 29, 46, 105, 106, 207, 208, 242, 245, 247, 299, 302, 305 | 7f58b2e (2026-11-20) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/BUILD_AND_ACCEPTANCE.md` | 12 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/README.md` | 20, 43 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/build-in-wsl.ps1` | 4 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/vm-acceptance.ps1` | 5 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/tools/build-docs.py` | 149, 159 | 4fd886e (2026-11-20) | no | PERSONAL PATH / PII |
| `README.md` | 14 | 3caa2ff (2026-12-26) | yes | FALSE POSITIVE — public author handle |
| `release/BUILD_AND_ACCEPTANCE.md` | 12 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `release/RELEASE_RUNBOOK_1.1.1.md` | 15, 185, 256, 326, 360, 1269, 1422 | 313f4e4 (2026-12-27) | no | PERSONAL PATH / PII |
| `release/evidence/boot/bios-VBox.log` | 57, 58, 59, 62, 67, 68, 69, 72, 87, 97 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/uefi-VBox.log` | 57, 58, 59, 62, 67, 68, 69, 72, 87, 97, 244, 254 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/gate-evidence.json` | 18, 46, 74, 179 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/calamares-session.log` | 517 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/install-validation.json` | 36, 57 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install-diagnostic/installed-system-facts.log` | 29 | 33d9002 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/calamares-session.log` | 528, 636 | 92716c4 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/install-validation.json` | 35, 52, 53 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/install/installed-system-facts.log` | 29 | 21f0502 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/release-gate.json` | 774, 792, 850, 853 | 3caa2ff (2026-12-26) | yes | PERSONAL PATH / PII |
| `release/evidence/release-gate.md` | 80, 90, 121, 125, 129, 135, 144, 154 | 8aff6f3 (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/reliability/README.md` | 75, 96 | 86f38c4 (2026-12-26) | yes | PERSONAL PATH / PII |
| `release/evidence/updates/archive-check.log` | 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21 | ba3c4bc (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/wsl2/README.md` | 20, 43 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `release/wsl2/build-in-wsl.ps1` | 4 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/wsl2/vm-acceptance.ps1` | 5 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `system/usr/libexec/lumina/lumina-greeter.py` | 1414, 1419, 1439, 2202, 2274, 2511 | f546638 (2026-12-24) | yes | PERSONAL PATH / PII |
| `tools/a11y-audit.py` | 624, 710, 740, 753 | fe4a06f (2026-12-27) | no | PERSONAL PATH / PII |
| `tools/test-stability.py` | 349, 361 | a15b9f5 (2026-12-27) | no | PERSONAL PATH / PII |
| `tools/ui-harness.py` | 137, 166, 238 | 5a83343 (2026-12-06) | yes | FALSE POSITIVE — test fixture |

**win_user_path** — 78 unique locations in 17 path/class groups:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `LuminaOS-performance/REPORT.md` | 166 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `LuminaOS-performance/release/BUILD_AND_ACCEPTANCE.md` | 12 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/README.md` | 20, 43 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/build-in-wsl.ps1` | 4 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/release/wsl2/vm-acceptance.ps1` | 5 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `LuminaOS-performance/virtualbox/create-luminaos-vm.ps1` | 2 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `REPORT.md` | 166 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — docs/placeholder |
| `VirtualBox VM Creator (Windows).ps1` | 2 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `release/BUILD_AND_ACCEPTANCE.md` | 12 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `release/RELEASE_RUNBOOK_1.1.1.md` | 579 | 313f4e4 (2026-12-27) | no | PERSONAL PATH / PII |
| `release/evidence/boot/bios-VBox.log` | 57, 58, 59, 62, 67, 68, 69, 72, 87, 97 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/evidence/boot/uefi-VBox.log` | 57, 58, 59, 62, 67, 68, 69, 72, 87, 97, 244, 254 | 12a764c (2026-12-25) | yes | PERSONAL PATH / PII |
| `release/wsl2/README.md` | 20, 43 | 66c4eb3 (2026-11-18) | no | PERSONAL PATH / PII |
| `release/wsl2/build-in-wsl.ps1` | 4 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `release/wsl2/vm-acceptance.ps1` | 5 | 66c4eb3 (2026-11-18) | yes | PERSONAL PATH / PII |
| `tools/ui-harness.py` | 141, 142, 143, 144, 145, 146, 147, 156, 157, 158, 159, 160, 170, 171, 172, 173, 174, 175, 176, 185, 186, 187, 188, 189, 200, 201, 242, 243, 244, 245, 246, 247, 248, 257, 258, 259, 260, 261, 272, 273 | 5a83343 (2026-12-06) | yes | FALSE POSITIVE — test fixture |
| `virtualbox/create-luminaos-vm.ps1` | 2 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — docs/placeholder |

**mac_user_path** — 40 unique locations in 1 path/class groups:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `tools/ui-harness.py` | 141, 142, 143, 144, 145, 146, 147, 156, 157, 158, 159, 160, 170, 171, 172, 173, 174, 175, 176, 185, 186, 187, 188, 189, 200, 201, 242, 243, 244, 245, 246, 247, 248, 257, 258, 259, 260, 261, 272, 273 | 5a83343 (2026-12-06) | yes | FALSE POSITIVE — test fixture |

### B4. History password-assignment / prose hits (grouped by path; every line listed)

**password_assignment** — 163 unique locations in 17 paths:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `AI_ASSISTANT_README.md` | 35 | c11d8a1 (2026-12-24) | yes | FALSE POSITIVE — docs/placeholder |
| `LuminaOS-performance/src/lib/lumina/api.py` | 75, 76 | 9d1f26a (2026-11-18) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/src/ui/apps/settings.html` | 477 | 9697cef (2026-11-20) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/tools/download-artifact.py` | 41, 75 | 7f58b2e (2026-11-20) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/tools/vm-acceptance.py` | 120 | 7f58b2e (2026-11-20) | no | FALSE POSITIVE — code |
| `src/bin/lumina-ctl` | 6, 9 | fea656d (2026-11-20) | no | FALSE POSITIVE — code |
| `src/lib/lumina/api.py` | 75, 76, 79, 80, 163, 188, 193, 194, 195, 305, 310, 311, 312, 1412, 1413, 1425, 1453, 1512, 1552, 1558, 1559, 1571, 1599, 1669, 1709, 1761, 1918, 2564, 2583, 2598, 2599, 2628, 2636, 2699, 2784, 2785, 2814, 2822, 2885, 3234, 3246, 3315, 3423, 3431, 3434, 3446, 3462, 3515, 3623, 3631, 3662, 3699, 3732, 3769, 3788, 3797, 3816, 3837, 3845, 3856, 3864, 3875, 3894, 3899, 3924, 3932, 3941, 3943, 4037, 4046, 4050, 4077, 4079, 4128, 4141, 4237, 4246, 4250, 4277, 4287, 4333, 4511, 4523, 4530, 4532, 4542, 4551, 4601, 4620, 4709, 4717, 4728, 4736, 4786, 4805, 5050, 5069, 5083, 5102, 5323, 5342, 5421, 5430, 5434, 5440, 5449, 5453, 5478, 5489, 5497, 5508, 5587, 5610 | ba05afd (2026-11-20) | yes | FALSE POSITIVE — code |
| `src/lib/lumina/live_policy.py` | 111, 116 | c11d8a1 (2026-12-24) | yes | FALSE POSITIVE — code |
| `src/ui/apps/ai-assistant.html` | 208, 214, 218, 219 | c11d8a1 (2026-12-24) | yes | FALSE POSITIVE — code |
| `src/ui/apps/settings.html` | 544, 581, 584, 589, 621, 652, 654, 682, 694, 702, 749, 757 | 1a411a7 (2026-12-15) | yes | FALSE POSITIVE — code |
| `system/usr/lib/live/config/2000-lumina` | 11 | c11d8a1 (2026-12-24) | yes | DOCUMENTED LIVE CREDENTIAL |
| `system/usr/libexec/lumina/lumina-greeter.py` | 1587, 1588, 1594, 1612, 2148, 2160, 2220, 2232, 2457, 2469 | f546638 (2026-12-24) | yes | FALSE POSITIVE — code |
| `tools/test-api-integration.py` | 69, 84, 121 | 04f2086 (2026-12-27) | no | FALSE POSITIVE — test fixture |
| `tools/test-error-shape.py` | 49, 79, 110 | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture |
| `tools/test-lib-modules.py` | 670 | 35eced7 (2026-12-27) | no | FALSE POSITIVE — test fixture |
| `tools/test-security.py` | 270, 433, 547 | 650bec3 (2026-12-24) | yes | FALSE POSITIVE — test fixture |
| `tools/ux-evidence.py` | 658, 690 | 591c482 (2026-12-25) | yes | FALSE POSITIVE — code |

**password_prose** — 169 unique locations in 20 paths:

| Path | Lines | First commit | Blob in HEAD | Classification |
|---|---|---|---|---|
| `LuminaOS-performance/REPORT.md` | 24 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — docs/placeholder |
| `LuminaOS-performance/src/lib/lumina/api.py` | 1741, 1784, 1786, 1925, 1971, 1974, 2003, 2008, 2020, 2021 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/src/ui/apps/settings.html` | 478, 483, 513, 516 | b9f50db (2026-11-18) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/src/ui/apps/setup.html` | 104 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/src/ui/overlay.html` | 478, 479, 484, 485 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code |
| `LuminaOS-performance/tools/test-live.py` | 424 | 2480ec8 (2026-11-19) | no | FALSE POSITIVE — code |
| `REPORT.md` | 24, 33 | 66c4eb3 (2026-11-18) | yes | FALSE POSITIVE — docs/placeholder |
| `release/RELEASE_RUNBOOK_1.1.1.md` | 652 | 313f4e4 (2026-12-27) | no | FALSE POSITIVE — docs/placeholder |
| `release/evidence/updates/installed-pkexec-finding.md` | 15 | ba3c4bc (2026-12-25) | yes | FALSE POSITIVE — docs/placeholder |
| `src/bin/lumina-shell` | 329 | 4495047 (2026-12-15) | no | FALSE POSITIVE — code |
| `src/lib/lumina/api.py` | 1832, 1978, 1979, 1991, 2021, 2106, 2150, 2362, 2564, 2570, 2583, 3495, 3496, 3536, 3544, 3574, 3623, 3769, 3775, 3788, 3797, 3803, 3816, 3837, 3843, 3845, 3851, 3856, 3864, 3875, 3881, 3894, 3924, 3930, 3943, 4202, 4214, 4223, 4292, 4400, 4408, 4472, 4511, 4517, 4523, 4529, 4530, 4532, 4538, 4542, 4551, 4601, 4607, 4620, 4709, 4710, 4715, 4717, 4723, 4728, 4736, 4743, 4786, 4792, 4805, 4986, 5050, 5056, 5069, 5083, 5084, 5089, 5093, 5097, 5102, 5132, 5143, 5220, 5323, 5329, 5342, 5421, 5427, 5430, 5434, 5436, 5440, 5449, 5453, 5478, 5484, 5489, 5495, 5497, 5508, 5587, 5593, 5610 | 2577699 (2026-11-20) | yes | FALSE POSITIVE — code |
| `src/libexec/lumina-pkg` | 374, 392, 446, 447, 451, 455, 464, 466, 470, 474, 562, 581 | 1a411a7 (2026-12-15) | yes | FALSE POSITIVE — code |
| `src/ui/apps/settings.html` | 478, 502, 511, 532, 586, 623, 626, 631, 670, 701, 703, 731, 743, 751, 805, 813 | 2577699 (2026-11-20) | yes | FALSE POSITIVE — code |
| `src/ui/apps/setup.html` | 104 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code |
| `src/ui/overlay.html` | 478, 484, 502, 508, 516, 528, 594 | 66c4eb3 (2026-11-18) | no | FALSE POSITIVE — code |
| `system/usr/libexec/lumina/lumina-greeter.py` | 2160, 2232, 2469 | f546638 (2026-12-24) | yes | FALSE POSITIVE — code |
| `tools/a11y-audit.py` | 744 | fe4a06f (2026-12-27) | no | FALSE POSITIVE — code |
| `tools/test-error-shape.py` | 308, 474 | 9754069 (2026-12-27) | no | FALSE POSITIVE — test fixture |
| `tools/ux-evidence.py` | 658, 690 | 591c482 (2026-12-25) | yes | FALSE POSITIVE — code |
| `tools/validate-guest.py` | 78 | 76e916b (2026-12-27) | no | FALSE POSITIVE — code |

### B5. Commit-message hits

| Commit | Date | Pattern | Redacted match |
|---|---|---|---|
| `61d7df2` | 2026-12-27 | e_luminaos_path | E:/LuminaOS/Artifacts |
| `8152838` | 2026-12-26 | e_luminaos_path | E:\LuminaOS |
| `33d9002` | 2026-12-25 | home_path | /home/<user> |
| `8cd25a9` | 2026-12-25 | e_luminaos_path | E:\LuminaOS-Artifacts |

## Appendix C — Legacy archives, DOCX, PDF and large-PNG scan

The scan covered 4 legacy ZIPs (~44 MB each), 1 legacy tar.gz (~44 MB), 2 DOCX (legacy report + current sample), 3 PDF names / 5 blobs (legacy reports + current sample) and 6 PNGs > 2 MB (legacy + evidence screenshots). Text was extracted from all archives/documents and scanned; large PNGs were scanned as binary. **128 hits, all false positives** (no real secrets).

| Archive / file | Pattern | Hits | Classification |
|---|---|---|---|
| `LuminaOS 1.0 Project Report.pdf` | password_prose | 1 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS 1.0 Project Report.pdf` | win_user_path | 1 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS 1.0 Source and Screenshots.gz` | chpasswd | 1 | DOCUMENTED LIVE CREDENTIAL |
| `LuminaOS 1.0 Source and Screenshots.gz` | json_quoted_secret | 1 | FALSE POSITIVE — code |
| `LuminaOS 1.0 Source and Screenshots.gz` | password_prose | 5 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS 1.0 Source and Screenshots.gz` | win_user_path | 2 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-1.1-Release-Kit.zip` | chpasswd | 1 | DOCUMENTED LIVE CREDENTIAL |
| `LuminaOS-1.1-Release-Kit.zip` | e_luminaos_path | 12 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-1.1-Release-Kit.zip` | home_path | 5 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-1.1-Release-Kit.zip` | json_quoted_secret | 1 | FALSE POSITIVE — code |
| `LuminaOS-1.1-Release-Kit.zip` | owner_name | 5 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-1.1-Release-Kit.zip` | password_prose | 6 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS-1.1-Release-Kit.zip` | win_user_path | 7 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | chpasswd | 1 | DOCUMENTED LIVE CREDENTIAL |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | home_path | 5 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | json_quoted_secret | 1 | FALSE POSITIVE — code |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | password_prose | 6 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS-Features-1.4-1.5-Patch.zip` | win_user_path | 2 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-Installer-FirstRun-Patch.zip` | chpasswd | 1 | DOCUMENTED LIVE CREDENTIAL |
| `LuminaOS-Installer-FirstRun-Patch.zip` | home_path | 5 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-Installer-FirstRun-Patch.zip` | json_quoted_secret | 1 | FALSE POSITIVE — code |
| `LuminaOS-Installer-FirstRun-Patch.zip` | password_prose | 6 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS-Installer-FirstRun-Patch.zip` | win_user_path | 2 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-Performance-Patch-1.1.zip` | chpasswd | 1 | DOCUMENTED LIVE CREDENTIAL |
| `LuminaOS-Performance-Patch-1.1.zip` | json_quoted_secret | 1 | FALSE POSITIVE — code |
| `LuminaOS-Performance-Patch-1.1.zip` | password_prose | 5 | FALSE POSITIVE — docs/code (documented live credential or error text) |
| `LuminaOS-Performance-Patch-1.1.zip` | win_user_path | 2 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-performance/docs/LuminaOS-Documentation.pdf` | e_luminaos_path | 4 | PERSONAL PATH / PII (legacy docs/archives) |
| `LuminaOS-performance/docs/LuminaOS-Documentation.pdf` | owner_name | 33 | PERSONAL PATH / PII (legacy docs/archives) |
| `luminaos-running.png` | email | 1 | FALSE POSITIVE — binary noise |
| `release/evidence/ux/795b7ae8/screenshots/f11-start-2560x1600.png` | email | 2 | FALSE POSITIVE — binary noise |
| `release/evidence/ux/ea06af85/screenshots/f11-start-2560x1600.png` | email | 1 | FALSE POSITIVE — binary noise |

Notable archive hits: `lumina:live` in `system/usr/lib/live/config/2000-lumina` inside all 4 ZIPs and the tar.gz (documented live credential); owner name/paths in legacy PDFs (`LuminaOS 1.0 Project Report.pdf`, `LuminaOS-performance/docs/LuminaOS-Documentation.pdf`) and legacy docs; no API keys, tokens, private keys or the test-VM password pattern in any archive.

