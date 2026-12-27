"""Lumina Operation Manager (Lumina Activity Centre backend).

Master Plan section 25: every long-running desktop action (backup, restore, file
copy/move, archive extraction, package install, update, download) shares one
operation model with a unique ID, an owner, an honest progress model, safe-only
cancellation, failure recovery information and survival across shell restarts.

This module is pure stdlib and safe to import without GTK on any platform.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import secrets
import threading
import time

HOME = os.path.expanduser("~")
STATE_FILE = os.path.join(HOME, ".cache", "lumina", "operations.json")
MAX_KEEP = 100
MAX_WORKERS = 4
OP_TIMEOUT = 900.0
WATCHDOG_INTERVAL = 1.0
SAVE_RETRIES = 3
SAVE_BACKOFF = 0.05
SCHEMA_VERSION = 1
ACTIVE_STATES = ("queued", "running", "paused", "cancelling")
TERMINAL_STATES = ("completed", "failed", "cancelled")
_SECRET_WORDS = frozenset({
    "key", "keys", "apikey", "apikeys", "token", "tokens",
    "password", "passwords", "passwd", "passphrase", "passphrases",
    "secret", "secrets", "credential", "credentials",
})
_WORD_SPLIT_RE = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])")
log = logging.getLogger("lumina.ops")


def _is_secret_key(key):
    """True only when a whole word in the key name is a secret word.

    Substring matches such as keyboard_layout or tokenizer_version are kept so
    retries still receive the parameters they need.
    """
    parts = [p.lower() for p in _WORD_SPLIT_RE.split(str(key)) if p]
    return any(p in _SECRET_WORDS for p in parts)


def _clean_params(params):
    """Keep retry parameters JSON-safe and never persist secrets."""
    if not isinstance(params, dict):
        return {}
    out = {}
    for k, v in params.items():
        if _is_secret_key(k):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[str(k)] = v
        elif isinstance(v, (list, tuple)) and len(v) <= 50:
            out[str(k)] = [x for x in v if isinstance(x, (str, int, float, bool))][:50]
    return out


def _write_atomic(path, data, mode=0o600):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    tmp = "%s.tmp-%d-%d" % (path, os.getpid(), threading.get_ident())
    try:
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
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class OperationManager:
    """Thread-safe registry + bounded worker pool for long-running operations."""

    def __init__(self, state_file=None, max_keep=MAX_KEEP, max_workers=MAX_WORKERS,
                 op_timeout=OP_TIMEOUT, watchdog_interval=WATCHDOG_INTERVAL,
                 save_retries=SAVE_RETRIES, save_backoff=SAVE_BACKOFF, archive_file=None):
        self.state_file = state_file or STATE_FILE
        self.max_keep = max(1, int(max_keep))
        self.max_workers = max(1, int(max_workers))
        self.op_timeout = float(op_timeout)
        interval = float(watchdog_interval)
        if self.op_timeout > 0:
            interval = min(interval, max(0.01, self.op_timeout / 4.0))
        self.watchdog_interval = max(0.01, interval)
        self.save_retries = max(1, int(save_retries))
        self.save_backoff = max(0.0, float(save_backoff))
        self.archive_file = archive_file or self._default_archive_file(self.state_file)
        self.lock = threading.RLock()
        self.ops = {}             # id -> public operation dict
        self._order = []          # oldest -> newest insertion order
        self._cancel = {}         # id -> threading.Event
        self._threads = {}        # id -> Thread currently running the op
        self._runners = {}        # id -> runner callable passed to start()
        self._handlers = {}       # (owner, type) -> callable(op_id, params, ctx)
        self.on_event = None      # optional callback(event_name, payload)
        self.last_save_error = None
        self.last_archive_error = None
        self._queue = queue.Queue()
        self._workers = []
        self._idle_workers = 0
        self._worker_idle_timeout = 30.0
        self._watchdog = None
        self._last_activity = {}
        self._closed = False

    @staticmethod
    def _default_archive_file(state_file):
        base, _ext = os.path.splitext(state_file)
        return base + "-archive.jsonl"

    # ------------------------------------------------------------- persistence
    def load(self):
        with self.lock:
            records = self._read_state()
            self.ops.clear()
            self._order.clear()
            self._last_activity.clear()
            now = time.time()
            for raw in records:
                if not isinstance(raw, dict) or not raw.get("id"):
                    continue
                rec = self._normalize_record(raw, now)
                if rec["status"] in ACTIVE_STATES:
                    # A previous process died mid-operation: be honest about it.
                    rec["status"] = "failed"
                    rec["finished"] = now
                    rec["error"] = "Interrupted before completion (desktop session restarted)"
                    if rec.get("preserved") is None:
                        rec["preserved"] = "Operations interrupted during apply keep their rollback state; check the item before retrying."
                    rec["recovery"] = self._default_recovery(rec)
                rec["canCancel"] = False
                if rec["id"] in self.ops:
                    continue
                self.ops[rec["id"]] = rec
                self._order.append(rec["id"])
            self._prune_locked()
            self._save_locked()
            return self.list()

    def _read_state(self):
        try:
            with open(self.state_file, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return []
        if isinstance(data, dict):
            records = data.get("operations")
            if records is None:
                records = data.get("ops")
            return records if isinstance(records, list) else []
        if isinstance(data, list):
            return data
        return []

    def _normalize_record(self, raw, now):
        rec = dict(raw)
        rec["id"] = str(rec.get("id"))
        rec["owner"] = str(rec.get("owner") or "system")[:64]
        rec["type"] = str(rec.get("type") or "task")[:64]
        rec["title"] = str(rec.get("title") or rec["type"] or "Operation")[:200]
        status = rec.get("status")
        if status not in ACTIVE_STATES + TERMINAL_STATES:
            status = "failed"
            if not rec.get("error"):
                rec["error"] = "Operation record was incomplete"
            if not rec.get("finished"):
                rec["finished"] = now
        rec["status"] = status
        defaults = {
            "progress": None, "indeterminate": True, "done": None, "total": None,
            "unit": None, "etaSeconds": None, "error": None, "preserved": None,
            "recovery": None, "created": now, "started": None, "finished": None,
            "result": None, "retryOf": None,
        }
        for k, v in defaults.items():
            if k not in rec or (k == "created" and rec[k] is None):
                rec[k] = v
        rec["canCancel"] = bool(rec.get("canCancel"))
        rec["cancelScope"] = str(rec.get("cancelScope") or (
            "Can stop safely before finalising" if rec["canCancel"]
            else "This step cannot be stopped safely once started"))[:240]
        rec["params"] = _clean_params(rec.get("params") or {})
        return rec

    def _save_locked(self):
        items = [self.ops[i] for i in self._order if i in self.ops]
        payload = {"schema": SCHEMA_VERSION, "operations": items}
        last_err = None
        for attempt in range(self.save_retries):
            try:
                _write_atomic(self.state_file, payload)
                self.last_save_error = None
                return True
            except Exception as e:
                last_err = e
                if attempt + 1 < self.save_retries:
                    time.sleep(self.save_backoff * (2 ** attempt))
        self.last_save_error = str(last_err) or last_err.__class__.__name__
        log.error("Failed to persist operations state to %s after %d attempt(s): %s",
                  self.state_file, self.save_retries, last_err)
        return False

    def _prune_locked(self):
        excess = len(self._order) - self.max_keep
        if excess <= 0:
            return
        archived = []
        keep = []
        for oid in self._order:
            rec = self.ops.get(oid)
            if rec is None:
                continue
            if excess > 0 and rec.get("status") in TERMINAL_STATES:
                archived.append(self.public(rec))
                excess -= 1
            else:
                keep.append(oid)
        if not archived:
            return
        if self._archive_locked(archived):
            self._order = keep
            for rec in archived:
                self.ops.pop(rec["id"], None)

    def _archive_locked(self, records):
        try:
            d = os.path.dirname(self.archive_file)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.archive_file, "a", encoding="utf-8") as f:
                for rec in records:
                    f.write(json.dumps(rec, separators=(",", ":")) + "\n")
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            if os.name == "posix":
                try:
                    os.chmod(self.archive_file, 0o600)
                except OSError:
                    pass
            self.last_archive_error = None
            return True
        except Exception as e:
            self.last_archive_error = str(e) or e.__class__.__name__
            log.error("Failed to archive %d operation(s) to %s: %s",
                      len(records), self.archive_file, e)
            return False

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

    # ------------------------------------------------------------- worker pool
    def _ensure_workers_locked(self):
        if self._closed:
            return
        while self._queue.qsize() > self._idle_workers and len(self._workers) < self.max_workers:
            t = threading.Thread(target=self._worker_loop,
                                 name="lumina-op-worker-%d" % (len(self._workers) + 1),
                                 daemon=True)
            self._workers.append(t)
            t.start()

    def _worker_loop(self):
        me = threading.current_thread()
        try:
            while True:
                with self.lock:
                    self._idle_workers += 1
                try:
                    oid = self._queue.get(timeout=self._worker_idle_timeout)
                except queue.Empty:
                    with self.lock:
                        self._idle_workers -= 1
                        if self._queue.empty():
                            try:
                                self._workers.remove(me)
                            except ValueError:
                                pass
                            return
                    continue
                with self.lock:
                    self._idle_workers -= 1
                if oid is None:
                    return
                try:
                    self._run_op(oid)
                except Exception:
                    log.exception("Operation worker failed while running %s", oid)
                finally:
                    self._queue.task_done()
        finally:
            with self.lock:
                try:
                    self._workers.remove(me)
                except ValueError:
                    pass

    def _ensure_watchdog_locked(self):
        if self._closed or self.op_timeout <= 0:
            return
        if self._watchdog is not None and self._watchdog.is_alive():
            return
        t = threading.Thread(target=self._watchdog_loop, name="lumina-op-watchdog", daemon=True)
        self._watchdog = t
        t.start()

    def _watchdog_loop(self):
        while True:
            time.sleep(self.watchdog_interval)
            snaps = []
            with self.lock:
                if self._closed:
                    self._watchdog = None
                    return
                now = time.time()
                running = []
                for oid in self._order:
                    r = self.ops.get(oid)
                    if r is None:
                        continue
                    if r.get("status") == "running" or (r.get("status") == "cancelling" and r.get("started")):
                        running.append(oid)
                if not running:
                    self._watchdog = None
                    return
                for oid in running:
                    r = self.ops.get(oid)
                    if r is None:
                        continue
                    last = self._last_activity.get(oid) or r.get("started") or r.get("created") or now
                    if now - last <= self.op_timeout:
                        continue
                    r["status"] = "failed"
                    r["finished"] = now
                    r["canCancel"] = False
                    r.pop("_t0", None)
                    r["error"] = "Operation timed out after %gs without progress" % self.op_timeout
                    if r.get("preserved") is None:
                        r["preserved"] = "The operation stopped responding and was marked failed; check the item before retrying."
                    r["recovery"] = self._default_recovery(r)
                    ev = self._cancel.get(oid)
                    if ev is not None:
                        ev.set()
                    self._last_activity.pop(oid, None)
                    self._prune_locked()
                    self._save_locked()
                    snaps.append(dict(r))
            for snap in snaps:
                self._emit(snap)

    def close(self, timeout=2.0):
        """Stop idle workers and the watchdog; running operations finish normally."""
        with self.lock:
            self._closed = True
            workers = list(self._workers)
            for _ in workers:
                self._queue.put(None)
        for t in workers:
            if t is not threading.current_thread():
                t.join(timeout)

    # ------------------------------------------------------------- lifecycle
    def start(self, owner, op_type, title, runner=None, params=None, can_cancel=False,
              cancel_reason="", recoverable=None):
        """Create and schedule an operation. Returns the public record dict.

        runner(op_id, ctx) is called on a pooled worker thread. ctx provides:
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
        with self.lock:
            if self._closed:
                raise RuntimeError("OperationManager is closed")
            self.ops[oid] = rec
            self._order.append(oid)
            self._cancel[oid] = cancel_ev
            if runner is not None:
                self._runners[oid] = runner
            self._prune_locked()
            self._save_locked()
            initial = self.public(rec)
            self._queue.put(oid)
            self._ensure_workers_locked()
        self._emit(initial)
        return initial

    def _make_ctx(self, oid, cancel_ev):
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

        return Ctx()

    def _run_op(self, oid):
        try:
            with self.lock:
                r = self.ops.get(oid)
                if r is None:
                    return
                cancel_ev = self._cancel.get(oid)
                if cancel_ev is None:
                    cancel_ev = threading.Event()
                    self._cancel[oid] = cancel_ev
                if cancel_ev.is_set():
                    r["status"] = "cancelled"
                    r["finished"] = time.time()
                    r["canCancel"] = False
                    r["error"] = "Cancelled before it started"
                    self._prune_locked()
                    self._save_locked()
                    snap = dict(r)
                    cancelled_early = True
                else:
                    r["status"] = "running"
                    r["started"] = time.time()
                    r["_t0"] = r["started"]
                    self._last_activity[oid] = r["started"]
                    self._threads[oid] = threading.current_thread()
                    self._ensure_watchdog_locked()
                    self._save_locked()
                    rec = r
                    snap = dict(r)
                    cancelled_early = False
            self._emit(snap)
            if cancelled_early:
                return
            fn = self._runners.pop(oid, None)
            if fn is None:
                fn = self._handlers.get((rec["owner"], rec["type"]))
            try:
                if fn is None:
                    raise RuntimeError("No worker registered for this operation")
                out = fn(oid, rec["params"], self._make_ctx(oid, cancel_ev))
                with self.lock:
                    r = self.ops.get(oid)
                    if r is None:
                        return
                    r.pop("_t0", None)
                    if r["status"] not in ACTIVE_STATES:
                        # Watchdog already failed this operation; keep its verdict.
                        return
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
                    if r["status"] not in ACTIVE_STATES:
                        return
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
        finally:
            with self.lock:
                self._threads.pop(oid, None)
                self._cancel.pop(oid, None)
                self._last_activity.pop(oid, None)
                self._runners.pop(oid, None)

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
            self._last_activity[oid] = time.time()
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
            self._last_activity[oid] = time.time()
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
        # _run_op resolves the registered handler when runner=None.
        new_rec = self.start(owner, op_type, title, runner=None, params=params,
                             can_cancel=False, cancel_reason="Starting new attempt")
        with self.lock:
            if src_id in self.ops and new_rec["id"] in self.ops:
                self.ops[new_rec["id"]]["retryOf"] = src_id
                self._save_locked()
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
            return {"active": total_active, "failed": failed_unseen,
                    "saveError": self.last_save_error,
                    "archiveError": self.last_archive_error}


# Default singleton used by api.py (state file resolved lazily so tests can override).
DEFAULT_MANAGER = OperationManager()
