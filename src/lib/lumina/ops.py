"""Lumina Operation Manager (Lumina Activity Centre backend).

Master Plan section 25: every long-running desktop action (backup, restore, file
copy/move, archive extraction, package install, update, download) shares one
operation model with a unique ID, an owner, an honest progress model, safe-only
cancellation, failure recovery information and survival across shell restarts.

This module is pure stdlib and safe to import without GTK on any platform.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time

HOME = os.path.expanduser("~")
STATE_FILE = os.path.join(HOME, ".cache", "lumina", "operations.json")
MAX_KEEP = 100
ACTIVE_STATES = ("queued", "running", "paused", "cancelling")
TERMINAL_STATES = ("completed", "failed", "cancelled")
_SECRET_KEY_RE = re.compile(r"(key|token|password|secret|credential)", re.I)


def _clean_params(params):
    """Keep retry parameters JSON-safe and never persist secrets."""
    if not isinstance(params, dict):
        return {}
    out = {}
    for k, v in params.items():
        if _SECRET_KEY_RE.search(str(k)):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[str(k)] = v
        elif isinstance(v, (list, tuple)) and len(v) <= 50:
            out[str(k)] = [x for x in v if isinstance(x, (str, int, float, bool))][:50]
    return out


def _write_atomic(path, data, mode=0o600):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    tmp = "%s.tmp-%d" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    if os.name == "posix":
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
    os.replace(tmp, path)


class OperationManager:
    """Thread-safe registry + worker supervisor for long-running operations."""

    def __init__(self, state_file=None, max_keep=MAX_KEEP):
        self.state_file = state_file or STATE_FILE
        self.max_keep = max_keep
        self.lock = threading.RLock()
        self.ops = {}             # id -> public operation dict
        self._order = []          # oldest -> newest insertion order
        self._cancel = {}         # id -> threading.Event
        self._threads = {}        # id -> Thread
        self._handlers = {}       # (owner, type) -> callable(op_id, params, ctx)
        self.on_event = None      # optional callback(event_name, payload)

    # ------------------------------------------------------------- persistence
    def load(self):
        with self.lock:
            try:
                with open(self.state_file, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = []
            if not isinstance(data, list):
                data = []
            self.ops.clear()
            self._order.clear()
            now = time.time()
            for rec in data:
                if not isinstance(rec, dict) or not rec.get("id"):
                    continue
                if rec.get("status") in ACTIVE_STATES:
                    # A previous process died mid-operation: be honest about it.
                    rec["status"] = "failed"
                    rec["finished"] = now
                    rec["error"] = "Interrupted before completion (desktop session restarted)"
                    if rec.get("preserved") is None:
                        rec["preserved"] = "Operations interrupted during apply keep their rollback state; check the item before retrying."
                    rec["recovery"] = self._default_recovery(rec)
                rec["canCancel"] = False
                self.ops[rec["id"]] = rec
                self._order.append(rec["id"])
            self._prune_locked()
            self._save_locked()
            return self.list()

    def _save_locked(self):
        try:
            items = [self.ops[i] for i in self._order if i in self.ops]
            _write_atomic(self.state_file, items[-self.max_keep:])
        except Exception:
            pass

    def _prune_locked(self):
        while len(self._order) > self.max_keep:
            oldest = self._order[0]
            if self.ops.get(oldest, {}).get("status") in ACTIVE_STATES:
                break
            self._order.pop(0)
            self.ops.pop(oldest, None)

    # ------------------------------------------------------------- events
    def _emit(self, rec):
        if self.on_event:
            try:
                self.on_event("ops", self.public(rec))
            except Exception:
                pass

    # ------------------------------------------------------------- handlers
    def register_handler(self, owner, op_type, fn):
        """Register retry handler fn(op_id, params, ctx) for (owner, type)."""
        self._handlers[(str(owner), str(op_type))] = fn

    def has_handler(self, owner, op_type):
        return (str(owner), str(op_type)) in self._handlers

    # ------------------------------------------------------------- lifecycle
    def start(self, owner, op_type, title, runner=None, params=None, can_cancel=False,
              cancel_reason="", recoverable=None):
        """Create and schedule an operation. Returns the public record dict.

        runner(op_id, ctx) is called on a worker thread. ctx provides:
          progress(pct=None, done=None, total=None, unit=None)
          set_phase(can_cancel, reason="")
          cancel_event  (threading.Event)
          is_cancelled() -> bool
          result(dict)  -> attach verified result summary
        """
        oid = "op_" + secrets.token_hex(8)
        now = time.time()
        rec = {
            "id": oid,
            "owner": str(owner or "system")[:64],
            "type": str(op_type or "task")[:64],
            "title": str(title or op_type or "Operation")[:200],
            "status": "queued",
            "progress": None,
            "indeterminate": True,
            "done": None,
            "total": None,
            "unit": None,
            "etaSeconds": None,
            "canCancel": bool(can_cancel),
            "cancelScope": str(cancel_reason or ("Can stop safely before finalising" if can_cancel else "This step cannot be stopped safely once started"))[:240],
            "error": None,
            "preserved": None,
            "recovery": None,
            "created": now,
            "started": None,
            "finished": None,
            "result": None,
            "params": _clean_params(params or {}),
            "retryOf": None,
            "_speedSamples": [],
        }
        if rec["canCancel"]:
            rec["recovery"] = None

        cancel_ev = threading.Event()
        mgr = self

        class Ctx:
            cancel_event = cancel_ev

            @staticmethod
            def is_cancelled():
                return cancel_ev.is_set()

            @staticmethod
            def progress(pct=None, done=None, total=None, unit=None):
                mgr.update(oid, progress=pct, done=done, total=total, unit=unit)

            @staticmethod
            def set_phase(can_cancel, reason=""):
                mgr.set_can_cancel(oid, can_cancel, reason)

            @staticmethod
            def result(data):
                with mgr.lock:
                    r = mgr.ops.get(oid)
                    if r is not None and isinstance(data, dict):
                        r["result"] = {k: v for k, v in data.items() if isinstance(v, (str, int, float, bool, type(None)))}

        with self.lock:
            self.ops[oid] = rec
            self._order.append(oid)
            self._cancel[oid] = cancel_ev
            self._prune_locked()
            self._save_locked()
        self._emit(rec)

        def _worker():
            with self.lock:
                r = self.ops.get(oid)
                if r is None:
                    return
                if cancel_ev.is_set():
                    r["status"] = "cancelled"
                    r["finished"] = time.time()
                    r["canCancel"] = False
                    r["error"] = "Cancelled before it started"
                    self._save_locked()
                    snap = dict(r)
                    self._emit(r)
                    return
                r["status"] = "running"
                r["started"] = time.time()
                r["_t0"] = r["started"]
                self._save_locked()
            self._emit(self.ops[oid])
            fn = runner
            if fn is None:
                fn = self._handlers.get((rec["owner"], rec["type"]))
            try:
                if fn is None:
                    raise RuntimeError("No worker registered for this operation")
                out = fn(oid, rec["params"], Ctx())
                with self.lock:
                    r = self.ops.get(oid)
                    if r is None:
                        return
                    r.pop("_t0", None)
                    r["canCancel"] = False
                    r["finished"] = time.time()
                    if isinstance(out, dict) and isinstance(out.get("result"), dict):
                        r["result"] = out["result"]
                    if out is False or (isinstance(out, dict) and out.get("ok") is False and not out.get("cancelled")):
                        r["status"] = "failed"
                        r["error"] = (isinstance(out, dict) and (out.get("error") or out.get("detail"))) or "Operation failed"
                        r["preserved"] = isinstance(out, dict) and out.get("preserved") or r.get("preserved")
                        r["recovery"] = self._default_recovery(r)
                    elif isinstance(out, dict) and out.get("cancelled"):
                        r["status"] = "cancelled"
                        r["error"] = out.get("error") or "Cancelled by user"
                        r["preserved"] = out.get("preserved")
                        r["recovery"] = self._default_recovery(r)
                    else:
                        r["status"] = "completed"
                        if r["progress"] is not None:
                            r["progress"] = 100.0
                        r["indeterminate"] = False
                    self._prune_locked()
                    self._save_locked()
                    snap = dict(r)
            except Exception as e:
                with self.lock:
                    r = self.ops.get(oid)
                    if r is None:
                        return
                    r.pop("_t0", None)
                    cancelled = cancel_ev.is_set()
                    r["status"] = "cancelled" if cancelled else "failed"
                    r["finished"] = time.time()
                    r["canCancel"] = False
                    r["error"] = ("Cancelled by user" if cancelled else str(e)[:500]) or "Operation failed"
                    r["recovery"] = self._default_recovery(r)
                    self._prune_locked()
                    self._save_locked()
                    snap = dict(r)
            self._emit(snap)
            with self.lock:
                self._threads.pop(oid, None)
                self._cancel.pop(oid, None)

        t = threading.Thread(target=_worker, name="lumina-op-" + oid[-6:], daemon=True)
        with self.lock:
            self._threads[oid] = t
        t.start()
        return self.public(rec)

    def _default_recovery(self, rec):
        can_retry = self.has_handler(rec.get("owner"), rec.get("type"))
        rec_out = {"label": "Retry operation", "action": "retry"} if can_retry else None
        if rec.get("type") == "restore":
            # After a failed restore, suggest a verified restore again rather than blind retry.
            rec_out = {"label": "Try restore again", "action": "retry"} if can_retry else None
        return rec_out

    # ------------------------------------------------------------- updates
    def update(self, oid, progress=None, done=None, total=None, unit=None):
        with self.lock:
            r = self.ops.get(oid)
            if not r or r["status"] not in ACTIVE_STATES:
                return
            if unit is not None:
                r["unit"] = str(unit)[:24]
            if done is not None and total is not None and total:
                r["done"] = int(done)
                r["total"] = int(total)
                pct = max(0.0, min(100.0, 100.0 * float(done) / float(total)))
                r["progress"] = round(pct, 1)
                r["indeterminate"] = False
                now = time.time()
                t0 = r.get("_t0") or r.get("started") or now
                elapsed = now - t0
                if elapsed >= 2.0 and done > 0 and total > done:
                    rate = float(done) / max(0.001, elapsed)
                    eta = max(0.0, (total - done) / rate) if rate > 0 else None
                    # Only report an ETA with a defensible basis (>=3% of work done).
                    r["etaSeconds"] = round(eta) if eta is not None and (done / total) >= 0.03 else None
                else:
                    r["etaSeconds"] = None
            elif progress is not None:
                p = float(progress)
                if p < 0:
                    r["progress"] = None
                    r["indeterminate"] = True
                    r["etaSeconds"] = None
                else:
                    r["progress"] = round(max(0.0, min(100.0, p)), 1)
                    r["indeterminate"] = False
            snap = dict(r)
        self._emit(snap)

    def set_can_cancel(self, oid, can_cancel, reason=""):
        with self.lock:
            r = self.ops.get(oid)
            if not r:
                return
            active = r["status"] in ("queued", "running", "paused")
            r["canCancel"] = bool(can_cancel) and active
            if reason:
                r["cancelScope"] = str(reason)[:240]
            snap = dict(r)
        self._emit(snap)

    def cancel(self, oid):
        """Request cancellation ONLY if the current phase is safe to stop."""
        oid = str(oid or "")
        with self.lock:
            r = self.ops.get(oid)
            if not r:
                return {"ok": False, "error": "Operation not found"}
            if r["status"] not in ACTIVE_STATES:
                return {"ok": False, "error": "Operation is not running"}
            if not r.get("canCancel"):
                return {"ok": False, "error": r.get("cancelScope") or "This step cannot be cancelled safely right now"}
            ev = self._cancel.get(oid)
            if ev:
                ev.set()
            r["status"] = "cancelling"
            r["canCancel"] = False
            r["cancelScope"] = "Stopping at the next safe point"
            self._save_locked()
            snap = dict(r)
        self._emit(snap)
        return {"ok": True, "operation": self.public(snap)}

    def retry(self, oid, params_override=None):
        with self.lock:
            r = self.ops.get(str(oid or ""))
            if not r:
                return {"ok": False, "error": "Operation not found"}
            if r["status"] not in ("failed", "cancelled"):
                return {"ok": False, "error": "Only failed or cancelled operations can be retried"}
            fn = self._handlers.get((r["owner"], r["type"]))
            if fn is None:
                return {"ok": False, "error": "This operation type cannot be retried automatically; reopen its app to start it again"}
            params = dict(r.get("params") or {})
            if isinstance(params_override, dict):
                params.update(_clean_params(params_override))
            title, owner, op_type = r["title"], r["owner"], r["type"]
            src_id = r["id"]
        # _worker resolves the registered handler when runner=None.
        new_rec = self.start(owner, op_type, title, runner=None, params=params,
                             can_cancel=False, cancel_reason="Starting new attempt")
        with self.lock:
            if src_id in self.ops and new_rec["id"] in self.ops:
                self.ops[new_rec["id"]]["retryOf"] = src_id
                new_rec = dict(self.ops[new_rec["id"]])
        return {"ok": True, "operation": self.public(new_rec)}

    # ------------------------------------------------------------- queries
    @staticmethod
    def public(rec):
        out = {k: v for k, v in rec.items() if not k.startswith("_")}
        return out

    def get(self, oid):
        with self.lock:
            r = self.ops.get(str(oid or ""))
            return self.public(dict(r)) if r else None

    def list(self, include_finished=True, limit=100):
        with self.lock:
            items = [self.ops[i] for i in reversed(self._order) if i in self.ops]
            if not include_finished:
                items = [r for r in items if r["status"] in ACTIVE_STATES]
            active = sum(1 for r in items if r["status"] in ACTIVE_STATES)
            return {"ok": True, "active": active, "operations": [self.public(r) for r in items[:max(1, min(500, int(limit)))]]}

    def summary(self):
        with self.lock:
            counts = {}
            for r in self.ops.values():
                if r["status"] in ACTIVE_STATES:
                    counts[r["status"]] = counts.get(r["status"], 0) + 1
            total_active = sum(counts.values())
            failed_unseen = sum(1 for r in self.ops.values() if r["status"] == "failed")
            return {"active": total_active, "failed": failed_unseen}


# Default singleton used by api.py (state file resolved lazily so tests can override).
DEFAULT_MANAGER = OperationManager()
