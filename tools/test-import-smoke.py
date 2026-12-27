#!/usr/bin/env python3
"""Import-time smoke test: exec the whole api.py with mocked psutil.

py_compile cannot catch NameErrors raised while the module body runs (the
PORT/ALLOWED_HOSTS bug was exactly that class).  This file execs the real
module in a sandbox so every module-level statement is executed.
"""
import sys
import types

fake_ps = types.ModuleType("psutil")
fake_ps.cpu_count = lambda: 1
fake_ps.virtual_memory = lambda: types.SimpleNamespace(total=1)
fake_ps.boot_time = lambda: 0
fake_ps.net_io_counters = lambda: None
sys.modules["psutil"] = fake_ps

fake_pwd = types.ModuleType("pwd")
fake_pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_name="lumina", pw_gecos="Lumina", pw_dir="/home/lumina")
sys.modules["pwd"] = fake_pwd

src = open("src/lib/lumina/api.py", encoding="utf-8").read()
ns = {"__name__": "lumina.api"}
exec(compile(src, "api.py", "exec"), ns)
# Single import path: api.py must resolve ops through the lumina package only,
# never as a second top-level `ops` module object.
import lumina.ops as pkg_ops
assert ns["_ops_mod"] is pkg_ops, "api.py loaded a second ops module object"
assert "ops" not in sys.modules, "top-level ops duplicate loaded alongside lumina.ops"
print("IMPORT OK - PORT=%d, ALLOWED_HOSTS=%s, ops=%s" % (
    ns["PORT"], sorted(ns["ALLOWED_HOSTS"]), ns["_ops_mod"].__name__))
