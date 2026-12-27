#!/usr/bin/env python3
"""Mechanical enforcement of the LuminaOS security policies (docs/security/).

The policy documents describe controls that used to live only in prose.  This
checker verifies the enforceable ones directly against the source tree:

  1. Every mutating API route requires the per-session token.
     - Handler.route_post starts with the default-deny token gate before any
       route branch, and the gate checks the X-Lumina-Token header (never a
       query-string token).
     - do_POST has no route dispatch of its own and Handler defines no
       do_PUT/do_DELETE/do_PATCH handlers that could bypass the gate.
     - token_ok() compares in constant time and fails closed without a token.
     - do_GET requires the token for every route outside the documented
       OPEN_GET allowlist (health + confined asset routes).
  2. No secrets are logged.
     - No log_error()/audit_log()/print() call in the API and its modules
       passes a token, password, key or other secret-bearing expression.
     - audit_log() calls never pass an unstripped query string or request body.
     - The standalone AI service never logs request bodies.
  3. Release signing is required for tagged builds.
     - The tag-triggered CI build job imports the signing key unconditionally
       (fails when GPG_KEY_ID / GPG_PRIVATE_KEY are missing), builds with
       LUMINA_REQUIRE_SIGNATURE=1 and LUMINA_GPG_KEY, and requires the .asc
       signature before verification and upload.
     - build.sh signs through tools/sign-iso.sh and refuses to finish an
       unsigned build when LUMINA_REQUIRE_SIGNATURE=1.
     - tools/verify-release.sh fails (not warns) on a missing signature when
       LUMINA_REQUIRE_SIGNATURE=1.

Run:  python tools/check-policies.py [--json]
Exit code 0 when every policy check passes, 1 otherwise.
"""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
LIB = ROOT / "src/lib/lumina"
CI = ROOT / ".github/workflows/ci.yml"
BUILD = ROOT / "build.sh"
VERIFY = ROOT / "tools/verify-release.sh"
SIGN = ROOT / "tools/sign-iso.sh"

# Tokenless GETs are limited to the health probe and confined asset routes
# consumed by <img>/CSS (docs/security/SESSION-ISOLATION.md).  There is no
# token bootstrap endpoint: /api/auth/token is removed (404).
ALLOWED_OPEN_GET = frozenset((
    "/api/health",
    "/api/icon",
    "/api/fs/thumb",
    "/api/winicon",
    "/api/wallpaper/blur",
    "/api/wallpaper/file",
    "/api/wallpaper/preview",
    "/api/wallpaper/sized",
))

SECRET_IDENTIFIER_RE = re.compile(
    r"(?i)(token|passwd|password|passphrase|secret|credential|api_?key|apikey|"
    r"private_?key|signing_?key|gpg_?key|auth_?key|(^|_)tok($|_)|(^|_)pw($|_)|(^|_)key($|_))"
)


class PolicyError(AssertionError):
    pass


def require(condition, message):
    if not condition:
        raise PolicyError(message)


# --------------------------------------------------------------------------- YAML subset
def _strip_comment(line):
    out = []
    quote = None
    for i, ch in enumerate(line):
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        else:
            out.append(ch)
    return "".join(out).rstrip()


def _scalar(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    if value in ("true", "True"):
        return True
    if value in ("false", "False"):
        return False
    if value in ("null", "~"):
        return None
    return value


def _is_mapping_start(text):
    return bool(re.match(r"^[A-Za-z0-9_.-]+\s*:(\s|$)", text))


class _Yaml:
    """Small block-YAML parser for the subset used by .github/workflows/*.yml."""

    def __init__(self, text):
        self.lines = text.splitlines()
        self.i = 0

    def _peek(self):
        while self.i < len(self.lines):
            raw = self.lines[self.i]
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                self.i += 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            return indent, raw
        return None

    def parse(self):
        first = self._peek()
        if not first:
            return None
        return self._parse_block(first[0])

    def _parse_block(self, indent):
        first = self._peek()
        if not first:
            return None
        text = first[1].lstrip()
        if text.startswith("- ") or text == "-":
            return self._parse_list(indent)
        return self._parse_map(indent)

    def _parse_map(self, indent):
        result = {}
        while True:
            peeked = self._peek()
            if not peeked or peeked[0] < indent:
                break
            ind, raw = peeked
            if ind > indent:
                self.i += 1
                continue
            content = _strip_comment(raw.strip())
            if not content:
                self.i += 1
                continue
            if content.startswith("- ") or content == "-":
                break
            key, sep, rest = content.partition(":")
            if not sep:
                self.i += 1
                continue
            key = key.strip().strip("'\"")
            rest = rest.strip()
            self.i += 1
            if rest in ("|", ">", "|-", ">-", "|+", ">+"):
                result[key] = self._parse_block_scalar(ind, rest)
            elif rest == "":
                nxt = self._peek()
                if nxt and nxt[0] > ind:
                    result[key] = self._parse_block(nxt[0])
                elif nxt and nxt[0] == ind and (nxt[1].lstrip().startswith("- ") or nxt[1].lstrip() == "-"):
                    result[key] = self._parse_list(ind)
                else:
                    result[key] = None
            else:
                result[key] = _scalar(rest)
        return result

    def _parse_list(self, indent):
        items = []
        while True:
            peeked = self._peek()
            if not peeked or peeked[0] < indent:
                break
            ind, raw = peeked
            content = _strip_comment(raw.strip())
            if not (content.startswith("- ") or content == "-"):
                break
            self.i += 1
            rest = content[2:].strip() if content.startswith("- ") else ""
            if rest == "":
                nxt = self._peek()
                if nxt and nxt[0] > ind:
                    items.append(self._parse_block(nxt[0]))
                else:
                    items.append(None)
            elif _is_mapping_start(rest):
                item = {}
                key, _, val = rest.partition(":")
                key = key.strip()
                val = val.strip()
                if val in ("|", ">", "|-", ">-", "|+", ">+"):
                    item[key] = self._parse_block_scalar(ind, val)
                elif val == "":
                    nxt = self._peek()
                    if nxt and nxt[0] > ind + 2:
                        item[key] = self._parse_block(nxt[0])
                    else:
                        item[key] = None
                else:
                    item[key] = _scalar(val)
                nxt = self._peek()
                if nxt and nxt[0] > ind:
                    more = self._parse_map(nxt[0])
                    if isinstance(more, dict):
                        item.update(more)
                items.append(item)
            else:
                items.append(_scalar(rest))
        return items

    def _parse_block_scalar(self, parent_indent, style):
        collected = []
        block_indent = None
        while self.i < len(self.lines):
            raw = self.lines[self.i]
            if not raw.strip():
                collected.append("")
                self.i += 1
                continue
            ind = len(raw) - len(raw.lstrip(" "))
            if ind <= parent_indent:
                break
            if block_indent is None:
                block_indent = ind
            collected.append(raw[block_indent:] if len(raw) >= block_indent else raw.lstrip())
            self.i += 1
        while collected and collected[-1] == "":
            collected.pop()
        if style.startswith(">"):
            return " ".join(part.strip() for part in collected if part.strip())
        return "\n".join(collected)


def parse_yaml(text):
    return _Yaml(text).parse()


# --------------------------------------------------------------------------- AST helpers
def _handler_methods(tree):
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Handler":
            return {m.name: m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
    raise PolicyError("Handler class not found in api.py")


def _call_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_self_attr(node, attr):
    return (isinstance(node, ast.Attribute) and node.attr == attr
            and isinstance(node.value, ast.Name) and node.value.id == "self")


def _is_token_gate(test):
    """True for `not token_ok(self.headers)` (header token, not query token)."""
    if not (isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not)):
        return False
    call = test.operand
    if not isinstance(call, ast.Call) or _call_name(call.func) != "token_ok":
        return False
    return any(_is_self_attr(arg, "headers") for arg in call.args)


def _route_paths_in(node):
    """Yield /api/... string constants compared against the route variable p."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Compare) and isinstance(sub.left, ast.Name) and sub.left.id == "p":
            for op, comp in zip(sub.ops, sub.comparators):
                if isinstance(op, (ast.Eq, ast.In)) and isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                    if comp.value.startswith("/api/"):
                        yield comp.value
                elif isinstance(op, ast.In) and isinstance(comp, (ast.Tuple, ast.List, ast.Set)):
                    for elt in comp.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str) and elt.value.startswith("/api/"):
                            yield elt.value


def _identifiers(node):
    """Names/attributes/subscript keys referenced by an expression."""
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            found.append(sub.id)
        elif isinstance(sub, ast.Attribute):
            found.append(sub.attr)
        elif isinstance(sub, ast.Subscript):
            sl = sub.slice
            if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                found.append(sl.value)
        elif isinstance(sub, ast.keyword) and sub.arg:
            found.append(sub.arg)
    return found


def _secret_identifiers(node):
    hits = []
    for name in _identifiers(node):
        if SECRET_IDENTIFIER_RE.search(name):
            hits.append(name)
    return sorted(set(hits))


# --------------------------------------------------------------------------- policy 1
def check_mutating_routes_require_token():
    tree = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
    methods = _handler_methods(tree)
    details = []

    route_post = methods.get("route_post")
    require(route_post is not None, "Handler.route_post is missing")
    body = list(route_post.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        body = body[1:]
    require(body, "Handler.route_post is empty")
    gate_index = None
    for idx, stmt in enumerate(body):
        if isinstance(stmt, ast.If) and _is_token_gate(stmt.test):
            gate_index = idx
            break
    require(gate_index is not None,
            "Handler.route_post must contain `if not token_ok(self.headers):` before any route branch")
    gate = body[gate_index]
    require(any(isinstance(sub, (ast.Return, ast.Raise)) for sub in ast.walk(gate)),
            "the route_post token gate must return/raise on a missing token")
    for stmt in body[:gate_index]:
        if isinstance(stmt, ast.If):
            early = list(_route_paths_in(stmt.test))
            require(not early, "route(s) %s are dispatched before the token gate" % early)
        require(not isinstance(stmt, (ast.Return, ast.Raise)),
                "route_post returns before the token gate")
    require(not any(_call_name(sub.func) == "_token_ok" for sub in ast.walk(route_post) if isinstance(sub, ast.Call)),
            "route_post must not accept the query-string token (_token_ok); POST requires X-Lumina-Token")
    routes = []
    for stmt in body[gate_index + 1:]:
        if isinstance(stmt, ast.If):
            routes.extend(_route_paths_in(stmt.test))
    require(len(routes) >= 50, "expected the full POST route table after the token gate, found %d routes" % len(routes))
    details.append("%d POST routes behind the default-deny token gate" % len(routes))

    do_post = methods.get("do_POST")
    require(do_post is not None, "Handler.do_POST is missing")
    require(any(isinstance(sub, ast.Call) and _call_name(sub.func) == "route_post" for sub in ast.walk(do_post)),
            "do_POST must dispatch through route_post")
    direct = []
    for sub in ast.walk(do_post):
        if isinstance(sub, ast.If):
            direct.extend(_route_paths_in(sub.test))
    require(not direct, "do_POST dispatches routes directly, bypassing the route_post token gate: %s" % sorted(set(direct)))

    for forbidden in ("do_PUT", "do_DELETE", "do_PATCH"):
        require(forbidden not in methods, "Handler.%s would bypass the POST token gate" % forbidden)

    token_ok = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "token_ok":
            token_ok = node
            break
    require(token_ok is not None, "token_ok() is missing")
    token_src = ast.get_source_segment(API.read_text(encoding="utf-8"), token_ok) or ""
    require("hmac.compare_digest" in token_src, "token_ok() must compare tokens with hmac.compare_digest")
    require("X-Lumina-Token" in token_src, "token_ok() must read the X-Lumina-Token header")
    fails_closed = False
    for sub in ast.walk(token_ok):
        if isinstance(sub, ast.If) and isinstance(sub.test, ast.UnaryOp) and isinstance(sub.test.op, ast.Not):
            if isinstance(sub.test.operand, ast.Name) and sub.test.operand.id == "tok":
                for stmt in sub.body:
                    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant) and stmt.value.value is False:
                        fails_closed = True
    require(fails_closed, "token_ok() must fail closed (`if not tok: return False`)")
    details.append("token_ok() constant-time + fail-closed")

    do_get = methods.get("do_GET")
    require(do_get is not None, "Handler.do_GET is missing")
    get_gate_ok = False
    for sub in ast.walk(do_get):
        if isinstance(sub, ast.If) and isinstance(sub.test, ast.UnaryOp) and isinstance(sub.test.op, ast.Not):
            if isinstance(sub.test.operand, ast.Name) and sub.test.operand.id == "authed":
                for inner in ast.walk(sub):
                    if isinstance(inner, ast.If) and any(
                            isinstance(n, ast.Attribute) and n.attr == "OPEN_GET" for n in ast.walk(inner.test)):
                        if any(isinstance(c, ast.Call) and _call_name(c.func) == "_send"
                               and c.args and isinstance(c.args[0], ast.Constant) and c.args[0].value == 401
                               for c in ast.walk(inner)):
                            get_gate_ok = True
    require(get_gate_ok, "do_GET must return 401 for tokenless requests outside OPEN_GET")

    open_get = None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Handler":
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "OPEN_GET" for t in stmt.targets):
                    open_get = stmt.value
    require(open_get is not None, "Handler.OPEN_GET is missing")
    open_paths = {n.value for n in ast.walk(open_get) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    require("/api/health" in open_paths, "OPEN_GET must contain /api/health")
    extra = sorted(open_paths - ALLOWED_OPEN_GET)
    require(not extra, "OPEN_GET contains routes outside the documented allowlist: %s" % extra)
    details.append("OPEN_GET limited to %d documented routes" % len(open_paths))
    return "; ".join(details)


# --------------------------------------------------------------------------- policy 2
def _python_sources():
    files = sorted(LIB.glob("*.py"))
    for rel in ("src/bin/lumina-shell", "src/bin/lumina-app", "src/libexec/lumina-ai-service"):
        path = ROOT / rel
        if path.is_file():
            files.append(path)
    return files


def check_no_secrets_logged():
    findings = []
    scanned_calls = 0
    for path in _python_sources():
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError:
            continue
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = _call_name(node.func)
            if name not in ("log_error", "audit_log", "print", "debug", "info", "warning", "error", "exception", "critical"):
                continue
            scanned_calls += 1
            for arg in list(node.args) + [kw.value for kw in node.keywords]:
                hits = _secret_identifiers(arg)
                if hits:
                    findings.append("%s:%d %s() passes secret-bearing value(s) %s" % (rel, node.lineno, name, hits))
            if name == "audit_log":
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    if isinstance(arg, ast.Attribute) and arg.attr == "path":
                        findings.append("%s:%d audit_log() logs self.path without stripping the query string" % (rel, node.lineno))
                    for sub in ast.walk(arg):
                        if isinstance(sub, ast.Name) and sub.id in ("q", "body", "b", "raw"):
                            findings.append("%s:%d audit_log() logs request data (%s)" % (rel, node.lineno, sub.id))
    require(not findings, "; ".join(findings))
    require(scanned_calls >= 10, "expected to scan the API logging call sites, found %d" % scanned_calls)

    api_src = API.read_text(encoding="utf-8")
    require(".split(\"?\")" in api_src or ".split('?')" in api_src,
            "api.py request logging must strip query strings")
    ai_src = (LIB / "ai_service.py").read_text(encoding="utf-8")
    require(re.search(r"def log_message\(self, fmt, \*args\):\s*\n(?:\s*#[^\n]*\n)*\s*pass\b", ai_src),
            "AIHandler.log_message must not log request bodies")
    return "%d logging call sites scanned across %d files; none pass secrets or query strings" % (
        scanned_calls, len(_python_sources()))


# --------------------------------------------------------------------------- policy 3
def _ci_job(workflow, name):
    jobs = workflow.get("jobs") if isinstance(workflow, dict) else None
    require(isinstance(jobs, dict), "ci.yml has no jobs mapping")
    job = jobs.get(name)
    require(isinstance(job, dict), "ci.yml has no %s job" % name)
    return job


def _steps(job):
    steps = job.get("steps")
    require(isinstance(steps, list) and steps, "job has no steps")
    return [s for s in steps if isinstance(s, dict)]


def _step_with(steps, needle):
    for step in steps:
        if needle in str(step.get("run", "")):
            return step
    return None


def check_release_signing_required():
    workflow = parse_yaml(CI.read_text(encoding="utf-8"))
    require(isinstance(workflow, dict), "could not parse .github/workflows/ci.yml")
    triggers = workflow.get("on") or workflow.get(True) or {}
    push = triggers.get("push") if isinstance(triggers, dict) else None
    tags = str((push or {}).get("tags", "")) if isinstance(push, dict) else ""
    require("v*" in tags, "ci.yml must trigger on version tags (on.push.tags: [\"v*\"])")

    job = _ci_job(workflow, "build-iso")
    job_if = str(job.get("if", ""))
    require("refs/tags/" in job_if, "build-iso job must run only for tags (if: startsWith(github.ref, 'refs/tags/'))")
    steps = _steps(job)

    import_step = _step_with(steps, "gpg --batch --import")
    require(import_step is not None, "build-iso must import the signing key (gpg --batch --import)")
    require("if" not in import_step, "signing key import must be unconditional for tagged builds (remove the optional if:)")
    import_run = str(import_step.get("run", ""))
    require("GPG_KEY_ID" in import_run and "GPG_PRIVATE_KEY" in import_run,
            "signing key import must fail when GPG_KEY_ID or GPG_PRIVATE_KEY is missing")
    require(re.search(r"test -n \"?\$\{?GPG_KEY_ID", import_run) and re.search(r"test -n \"?\$\{?GPG_PRIVATE_KEY", import_run),
            "signing key import must test both GPG_KEY_ID and GPG_PRIVATE_KEY for emptiness")

    build_step = _step_with(steps, "build.sh")
    require(build_step is not None, "build-iso must run build.sh")
    build_env = build_step.get("env") or {}
    require("GPG_KEY_ID" in str(build_env.get("LUMINA_GPG_KEY", "")),
            "build step must pass LUMINA_GPG_KEY from the GPG_KEY_ID secret")
    require(str(build_env.get("LUMINA_REQUIRE_SIGNATURE", "")) == "1",
            "build step must set LUMINA_REQUIRE_SIGNATURE=1 so an unsigned tagged build fails")

    verify_step = _step_with(steps, "verify-release.sh")
    require(verify_step is not None, "build-iso must run tools/verify-release.sh")
    verify_env = verify_step.get("env") or {}
    verify_run = str(verify_step.get("run", ""))
    require(str(verify_env.get("LUMINA_REQUIRE_SIGNATURE", "")) == "1" or ".asc" in verify_run,
            "verification step must require the .asc signature")
    require(".asc" in verify_run, "verification step must check that the .asc signature exists")

    upload_steps = [s for s in steps if "upload-artifact" in str(s.get("uses", "")) or "action-gh-release" in str(s.get("uses", ""))]
    require(upload_steps, "build-iso must upload the release artifacts")
    require(any("LuminaOS-*-amd64.iso.asc" in str(s.get("with", {})) for s in upload_steps),
            "release upload must include LuminaOS-*-amd64.iso.asc")

    build = BUILD.read_text(encoding="utf-8")
    require("tools/sign-iso.sh" in build and "LUMINA_GPG_KEY" in build,
            "build.sh must sign through tools/sign-iso.sh when LUMINA_GPG_KEY is set")
    match = re.search(r"if \[ -n \"\$\{LUMINA_GPG_KEY:-\}\" \]; then(.*?)\nfi\b", build, re.S)
    require(match is not None, "build.sh signing block not found")
    block = match.group(1)
    require("tools/sign-iso.sh" in block, "build.sh signing block must call tools/sign-iso.sh")
    require("LUMINA_REQUIRE_SIGNATURE" in block and re.search(r"\bexit 1\b", block),
            "build.sh must exit non-zero when LUMINA_REQUIRE_SIGNATURE=1 and LUMINA_GPG_KEY is unset")

    verify = VERIFY.read_text(encoding="utf-8")
    sig_section = verify.split("==> Signature", 1)[-1]
    require("LUMINA_REQUIRE_SIGNATURE" in sig_section and "fail " in sig_section,
            "verify-release.sh must fail (not warn) on a missing signature when LUMINA_REQUIRE_SIGNATURE=1")

    sign = SIGN.read_text(encoding="utf-8")
    for marker in ("LUMINA_GPG_KEY", "--detach-sign", "--armor", "--verify", "exit 2"):
        require(marker in sign, "tools/sign-iso.sh is missing %r" % marker)
    return "tag builds require GPG_KEY_ID/GPG_PRIVATE_KEY, build with LUMINA_REQUIRE_SIGNATURE=1, verify and upload .asc"


CHECKS = [
    ("mutating_routes_require_token", check_mutating_routes_require_token),
    ("no_secrets_logged", check_no_secrets_logged),
    ("release_signing_required_for_tags", check_release_signing_required),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify LuminaOS security policies mechanically.")
    parser.add_argument("--json", action="store_true", help="emit machine-readable results")
    args = parser.parse_args(argv)
    results = []
    for name, fn in CHECKS:
        try:
            detail = fn()
            results.append({"check": name, "ok": True, "detail": detail})
        except Exception as exc:  # noqa: BLE001 - report every policy failure
            results.append({"check": name, "ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)})
    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    if args.json:
        print(json.dumps({"passed": passed, "failed": failed, "checks": results}, indent=2))
    else:
        for r in results:
            print("%s %s: %s" % ("PASS" if r["ok"] else "FAIL", r["check"], r["detail"]))
        print("Policy checks: %d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
