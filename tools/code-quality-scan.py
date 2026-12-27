#!/usr/bin/env python3
"""Static code-quality scan for LuminaOS Python sources.

Scans src/**/*.py and tools/*.py for:
  - bare except / except Exception: pass
  - unused imports (simple)
  - TODO/FIXME/XXX marker comments
  - functions defined but never referenced (rough)
  - print() left in library code (src/lib)

Usage:
  python tools/code-quality-scan.py [--json] [--root DIR] [PATH ...]

Exit status is 1 when findings are reported, 0 when clean.
"""
import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
BROAD_EXCEPTIONS = {"Exception", "BaseException"}
EXTRA_PYTHON_SCRIPTS = (
    "src/bin/lumina-app",
    "src/bin/lumina-shell",
    "src/libexec/lumina-ai-service",
    "src/libexec/lumina-rescue",
    "system/usr/libexec/lumina/lumina-greeter.py",
)
FRAMEWORK_METHODS = {
    "setUp", "tearDown", "setUpClass", "tearDownClass", "setUpModule", "tearDownModule",
    "do_GET", "do_POST", "do_PUT", "do_DELETE", "do_HEAD", "do_OPTIONS", "do_PATCH",
    "handle_starttag", "handle_endtag", "handle_data", "handle_startendtag",
    "handle_comment", "handle_decl", "handle_pi", "unknown_decl", "getDescription", "log_message",
}


def default_paths(root):
    root = Path(root)
    files = sorted((root / "src").rglob("*.py")) + sorted((root / "tools").glob("*.py"))
    return [p for p in files if "__pycache__" not in p.parts]


def rel(path, root):
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _handler_names(handler):
    if handler.type is None:
        return None
    if isinstance(handler.type, ast.Name):
        return {handler.type.id}
    if isinstance(handler.type, ast.Tuple):
        return {e.id for e in handler.type.elts if isinstance(e, ast.Name)}
    return set()


def _is_pass_body(body):
    if len(body) != 1:
        return False
    stmt = body[0]
    if isinstance(stmt, ast.Pass):
        return True
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis


def _annotation_names(node, out):
    if node is None:
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            parsed = ast.parse(node.value, mode="eval")
        except SyntaxError:
            return
        for sub in ast.walk(parsed):
            if isinstance(sub, ast.Name):
                out.add(sub.id)
        return
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            out.add(sub.id)


def _import_bindings(tree):
    bindings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                bindings.append((name, node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                name = alias.asname or alias.name
                bindings.append((name, node.lineno, "%s.%s" % (node.module or "", alias.name)))
    return bindings


def _used_names(tree):
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _annotation_names(node.returns, used)
            for arg in list(node.args.args) + list(node.args.kwonlyargs) + list(node.args.posonlyargs):
                _annotation_names(arg.annotation, used)
            if node.args.vararg is not None:
                _annotation_names(node.args.vararg.annotation, used)
            if node.args.kwarg is not None:
                _annotation_names(node.args.kwarg.annotation, used)
        elif isinstance(node, ast.AnnAssign):
            _annotation_names(node.annotation, used)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                used.add(elt.value)
    return used


def _noqa_lines(source):
    lines = set()
    for lineno, line in enumerate(source.splitlines(), 1):
        if "# noqa" in line.lower():
            lines.add(lineno)
    return lines


def _markers(source):
    found = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                for match in MARKER_RE.finditer(tok.string):
                    found.append((tok.start[0], match.group(1), tok.string.strip()[:120]))
    except (tokenize.TokenError, IndentationError):
        for lineno, line in enumerate(source.splitlines(), 1):
            for match in MARKER_RE.finditer(line):
                found.append((lineno, match.group(1), line.strip()[:120]))
    return found


def _is_testcase(class_node):
    for base in class_node.bases:
        name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
        if name.endswith("TestCase") or name in ("TestCase",):
            return True
    return class_node.name.endswith(("Tests", "Test", "TestCase"))


def _functions(tree):
    funcs = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append((node.name, node.lineno, "function", "", False))
        elif isinstance(node, ast.ClassDef):
            testcase = _is_testcase(node)
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs.append((child.name, child.lineno, "method", node.name, testcase))
    return funcs


def _reference_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Call):
            func = node.func
            fname = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if fname in ("getattr", "setattr", "hasattr", "delattr") and len(node.args) >= 2:
                arg = node.args[1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    names.add(arg.value)
            elif fname == "get" and isinstance(func, ast.Attribute) and isinstance(func.value, ast.Call):
                inner = func.value.func
                if isinstance(inner, ast.Name) and inner.id in ("globals", "locals", "vars") and node.args:
                    arg = node.args[0]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        names.add(arg.value)
        elif isinstance(node, ast.Subscript):
            if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) \
                    and node.value.func.id in ("globals", "locals", "vars"):
                sl = node.slice
                if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                    names.add(sl.value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                    for elt in node.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            names.add(elt.value)
    return names


def scan_file(path, root):
    path = Path(path)
    relpath = rel(path, root)
    findings = []
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [{"category": "read-error", "file": relpath, "line": 0, "name": "", "detail": str(exc)}], set(), []
    try:
        tree = ast.parse(source, filename=relpath)
    except SyntaxError as exc:
        return [{"category": "syntax-error", "file": relpath, "line": exc.lineno or 0, "name": "", "detail": str(exc)}], set(), []

    lines = source.splitlines()
    noqa = _noqa_lines(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            names = _handler_names(node)
            if names is None:
                findings.append({
                    "category": "bare-except", "file": relpath, "line": node.lineno,
                    "name": "except:", "detail": lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                })
            elif names & BROAD_EXCEPTIONS and _is_pass_body(node.body):
                findings.append({
                    "category": "except-pass", "file": relpath, "line": node.lineno,
                    "name": "except %s: pass" % "/".join(sorted(names & BROAD_EXCEPTIONS)),
                    "detail": lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                })

    used = _used_names(tree)
    for name, lineno, origin in _import_bindings(tree):
        if name in used or lineno in noqa:
            continue
        findings.append({
            "category": "unused-import", "file": relpath, "line": lineno, "name": name,
            "detail": lines[lineno - 1].strip() if lineno <= len(lines) else origin,
        })

    for lineno, marker, text in _markers(source):
        findings.append({
            "category": "marker", "file": relpath, "line": lineno, "name": marker, "detail": text,
        })

    if relpath.startswith("src/lib/"):
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                findings.append({
                    "category": "print-in-library", "file": relpath, "line": node.lineno,
                    "name": "print()", "detail": lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                })

    return findings, _reference_names(tree), _functions(tree)


def _extra_references(root):
    refs = set()
    for relpath in EXTRA_PYTHON_SCRIPTS:
        path = Path(root) / relpath
        if not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relpath)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        refs.update(_reference_names(tree))
    return refs


def scan(paths=None, root=ROOT):
    root = Path(root)
    paths = [Path(p) for p in (paths or default_paths(root))]
    findings = []
    refs = _extra_references(root)
    funcs = []
    for path in paths:
        file_findings, file_refs, file_funcs = scan_file(path, root)
        findings.extend(file_findings)
        refs.update(file_refs)
        for name, lineno, kind, class_name, testcase in file_funcs:
            funcs.append((name, rel(path, root), lineno, kind, class_name, testcase))

    for name, relpath, lineno, kind, class_name, testcase in funcs:
        if name.startswith("__") and name.endswith("__"):
            continue
        if kind == "function" and name.startswith("test_") and relpath.startswith("tools/test-"):
            continue
        if kind == "method" and testcase and name.startswith("test_"):
            continue
        if kind == "method" and name in FRAMEWORK_METHODS:
            continue
        if name not in refs:
            findings.append({
                "category": "unused-function", "file": relpath, "line": lineno, "name": name,
                "detail": "%s%s defined but never referenced" % (kind, (" on " + class_name) if class_name else ""),
            })

    order = {
        "syntax-error": 0, "read-error": 0, "bare-except": 1, "except-pass": 2,
        "unused-import": 3, "marker": 4, "unused-function": 5, "print-in-library": 6,
    }
    findings.sort(key=lambda f: (order.get(f["category"], 9), f["file"], f["line"], f["name"]))
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Static code-quality scan for LuminaOS Python sources.")
    parser.add_argument("paths", nargs="*", help="files or directories (default: src/**/*.py and tools/*.py)")
    parser.add_argument("--root", default=str(ROOT), help="repository root for relative paths")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--category", action="append", help="only report these categories (repeatable)")
    args = parser.parse_args(argv)

    root = Path(args.root)
    if args.paths:
        paths = []
        for raw in args.paths:
            p = Path(raw)
            if p.is_dir():
                paths.extend(sorted(p.rglob("*.py")))
            else:
                paths.append(p)
    else:
        paths = default_paths(root)

    findings = scan(paths, root)
    if args.category:
        findings = [f for f in findings if f["category"] in set(args.category)]
    if args.json:
        print(json.dumps({"root": str(root), "files": len(paths), "findings": findings}, indent=2))
    else:
        counts = {}
        for f in findings:
            counts[f["category"]] = counts.get(f["category"], 0) + 1
        print("Scanned %d files; %d findings" % (len(paths), len(findings)))
        for category in sorted(counts):
            print("  %-18s %d" % (category, counts[category]))
        for f in findings:
            print("%s:%d: [%s] %s - %s" % (f["file"], f["line"], f["category"], f["name"], f["detail"]))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
