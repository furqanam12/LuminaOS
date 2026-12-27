"""Unified application lifecycle and system-wide resource policy.

Implements Master Plan sections 8 (one effective activity policy combining
application state, native window state, session state, power state and app
requirements) and 16 (nine operating states coordinated by one policy that
never suspends essential work, and never overrides an accessibility motion
preference with a power profile).

Pure stdlib; no GTK/psutil required.
"""
from __future__ import annotations

import os

# Nine operating states (Master Plan section 16.1)
STATES = (
    "normal",
    "idle",
    "battery_saving",
    "memory_pressure",
    "thermal_pressure",
    "presentation",
    "locked",
    "suspend_preparation",
    "recovery",
)
STATE_PRIORITY = (
    "recovery",
    "suspend_preparation",
    "locked",
    "presentation",
    "battery_saving",
    "memory_pressure",
    "thermal_pressure",
    "idle",
    "normal",
)
MOTION_RANK = {"off": 0, "subtle": 1, "full": 2}

# Work the policy may never silently suspend (Master Plan section 16.2)
NEVER_SUSPEND = (
    "document saves",
    "package transactions",
    "security updates",
    "backup finalisation",
    "update recovery journal writes",
)

# Per-state coordination. "motionCap" only lowers animation workload; it can
# never raise a user's saved accessibility motion preference.
_POLICY_TABLE = {
    "normal": {"motionCap": "full", "polling": "normal", "thumbnails": True,
               "indexing": "normal", "notifications": True, "flushDrafts": False,
               "releaseCaches": False},
    "idle": {"motionCap": "subtle", "polling": "reduced", "thumbnails": True,
             "indexing": "deferred", "notifications": True, "flushDrafts": False,
             "releaseCaches": False},
    "battery_saving": {"motionCap": "subtle", "polling": "reduced", "thumbnails": False,
                       "indexing": "paused", "notifications": True, "flushDrafts": False,
                       "releaseCaches": False},
    "memory_pressure": {"motionCap": "subtle", "polling": "reduced", "thumbnails": False,
                        "indexing": "paused", "notifications": True, "flushDrafts": False,
                        "releaseCaches": True},
    "thermal_pressure": {"motionCap": "subtle", "polling": "reduced", "thumbnails": False,
                         "indexing": "deferred", "notifications": True, "flushDrafts": False,
                         "releaseCaches": False},
    "presentation": {"motionCap": "subtle", "polling": "reduced", "thumbnails": True,
                     "indexing": "deferred", "notifications": False, "flushDrafts": False,
                     "releaseCaches": False},
    "locked": {"motionCap": "full", "polling": "paused", "thumbnails": False,
               "indexing": "paused", "notifications": False, "flushDrafts": False,
               "releaseCaches": False},
    "suspend_preparation": {"motionCap": "full", "polling": "paused", "thumbnails": False,
                            "indexing": "paused", "notifications": False, "flushDrafts": True,
                            "releaseCaches": False},
    "recovery": {"motionCap": "off", "polling": "paused", "thumbnails": False,
                 "indexing": "paused", "notifications": True, "flushDrafts": False,
                 "releaseCaches": True},
}


def _min_motion(*levels):
    best = "full"
    for lv in levels:
        if lv in MOTION_RANK and MOTION_RANK[lv] < MOTION_RANK[best]:
            best = lv
    return best


def user_motion(settings):
    """Return the user's saved accessibility motion preference (never altered by power)."""
    settings = settings if isinstance(settings, dict) else {}
    lv = settings.get("motionLevel")
    if lv in MOTION_RANK:
        return lv
    return "off" if settings.get("reduceMotion") else "full"


def detect_states(settings=None, stats_data=None, locked=False, idle_seconds=0, safe_mode=None):
    """Derive active operating states from real inputs only."""
    settings = settings if isinstance(settings, dict) else {}
    stats_data = stats_data if isinstance(stats_data, dict) else {}
    if safe_mode is None:
        safe_mode = os.environ.get("LUMINA_SAFE_MODE") == "1"
    active = []
    if safe_mode:
        active.append("recovery")
    if locked:
        active.append("locked")
    if settings.get("focus") or settings.get("presentationMode"):
        active.append("presentation")
    battery = stats_data.get("battery")
    battery = battery if isinstance(battery, dict) else {}
    pct = battery.get("percent")
    plugged = battery.get("plugged", True)
    if settings.get("performancePreset") == "low-power" or (
            isinstance(pct, (int, float)) and not isinstance(pct, bool) and pct <= 20 and not plugged):
        active.append("battery_saving")
    mem = stats_data.get("mem")
    mem_pct = mem.get("percent") if isinstance(mem, dict) else None
    if isinstance(mem_pct, (int, float)) and not isinstance(mem_pct, bool) and mem_pct >= 90:
        active.append("memory_pressure")
    temp = stats_data.get("temp")
    if isinstance(temp, (int, float)) and not isinstance(temp, bool) and temp >= 80:
        active.append("thermal_pressure")
    try:
        idle_num = float(idle_seconds or 0)
    except (TypeError, ValueError):
        idle_num = 0.0
    if idle_num >= 300:
        active.append("idle")
    if not active:
        active = ["normal"]
    # Keep priority order unique
    ordered = [s for s in STATE_PRIORITY if s in active]
    return ordered


def compute_policy(settings=None, stats_data=None, locked=False, idle_seconds=0, safe_mode=None):
    settings = settings if isinstance(settings, dict) else {}
    states = detect_states(settings, stats_data, locked=locked, idle_seconds=idle_seconds, safe_mode=safe_mode)
    primary = states[0]
    # Combine the most restrictive settings from every active state.
    motion_cap = "full"
    polling = "normal"
    thumbnails = True
    indexing = "normal"
    notifications = True
    flush_drafts = False
    release_caches = False
    poll_rank = {"normal": 2, "reduced": 1, "paused": 0}
    idx_rank = {"normal": 2, "deferred": 1, "paused": 0}
    for st in states:
        row = _POLICY_TABLE.get(st, _POLICY_TABLE["normal"])
        motion_cap = _min_motion(motion_cap, row["motionCap"])
        if poll_rank[row["polling"]] < poll_rank[polling]:
            polling = row["polling"]
        if idx_rank[row["indexing"]] < idx_rank[indexing]:
            indexing = row["indexing"]
        thumbnails = thumbnails and row["thumbnails"]
        notifications = notifications and row["notifications"]
        flush_drafts = flush_drafts or row["flushDrafts"]
        release_caches = release_caches or row["releaseCaches"]

    saved_motion = user_motion(settings)
    # Power preset cap (saved setting; the accessibility value itself is untouched)
    power_cap = "full"
    if settings.get("performancePreset") == "low-power":
        cap = settings.get("powerMotionCap")
        power_cap = cap if cap in MOTION_RANK else "subtle"
    elif settings.get("powerMotionCap") in MOTION_RANK:
        power_cap = settings["powerMotionCap"]

    effective_motion = _min_motion(saved_motion, power_cap, motion_cap)
    return {
        "ok": True,
        "state": primary,
        "states": states,
        "motionCap": motion_cap,
        "savedMotionLevel": saved_motion,
        "powerMotionCap": power_cap,
        "effectiveMotionLevel": effective_motion,
        "effectiveReduceMotion": effective_motion != "full",
        "animations": effective_motion,
        "backgroundPolling": polling,
        "thumbnails": thumbnails,
        "indexing": indexing,
        "notifications": notifications,
        "flushDrafts": flush_drafts,
        "releaseCaches": release_caches,
        "essentialWorkAllowed": True,
        "neverSuspend": list(NEVER_SUSPEND),
        "accessibilityIndependent": True,
        "note": ("The saved accessibility motion preference is never changed by power profiles; "
                 "power and system states can only lower the effective animation workload."),
    }


# ----------------------------------------------------------------- application lifecycle
# Master Plan section 8.3 example policy: applications declare requirements;
# the framework computes the effective activity mode.
APP_REQUIREMENTS = {
    "calculator": {"minimized": "idle", "locked": "idle"},
    "taskmgr": {"minimized": "stop_monitoring", "locked": "stop_unnecessary_monitoring"},
    "photos": {"minimized": "pause_slideshow", "locked": "pause"},
    "media": {"minimized": "continue_playback_if_requested", "locked": "continue_per_policy"},
    "store": {"minimized": "continue_active_transactions", "locked": "preserve_active_transactions"},
    "notepad": {"minimized": "preserve_drafts", "locked": "preserve_drafts"},
    "wallpaper": {"minimized": "not_applicable", "locked": "reduce_nonessential_work"},
}
_GENERIC_REQUIREMENTS = {"minimized": "idle", "locked": "idle"}

# Native window states that still count as visible/active.
VISIBLE_NATIVE_STATES = ("visible", "focused", "active", "maximized")


def normalize_native_state(native_state):
    s = str(native_state or "visible").strip().lower()
    if s in ("minimized", "iconified", "minimised"):
        return "minimized"
    if s in ("occluded", "covered", "inactive_workspace", "inactive-workspace", "display_sleeping",
             "display-sleeping", "session_locked", "locked", "backgrounded", "document_hidden",
             "hidden", "closed"):
        return "hidden"
    return "visible"


def effective_activity(app, native_state="visible", doc_visible=True, session_locked=False,
                       policy_state="normal", power_state="normal"):
    """Return {"app", "mode", "allowed", "reason"} for one application.

    Only when the native window is visible, the document is not hidden and the
    session is unlocked is the application considered visibly active.
    """
    app_key = str(app or "").strip().lower()
    req = APP_REQUIREMENTS.get(app_key, _GENERIC_REQUIREMENTS)
    norm = normalize_native_state(native_state)
    if session_locked or policy_state == "locked":
        return {"app": app_key, "mode": req["locked"], "allowed": True, "reason": "session locked"}
    if norm == "minimized":
        return {"app": app_key, "mode": req["minimized"], "allowed": True, "reason": "window minimized"}
    if norm == "hidden" or not doc_visible:
        # Occluded / inactive workspace / display sleeping / document hidden:
        # not visibly active -> same class as minimized for background work.
        return {"app": app_key, "mode": req["minimized"], "allowed": True,
                "reason": "window not visible" if not doc_visible else "native window hidden"}
    if policy_state in ("suspend_preparation", "recovery"):
        if app_key == "notepad":
            return {"app": app_key, "mode": "preserve_drafts", "allowed": True, "reason": "policy state " + policy_state}
        if app_key == "store":
            return {"app": app_key, "mode": "preserve_active_transactions", "allowed": True, "reason": "policy state " + policy_state}
    return {"app": app_key, "mode": "normal", "allowed": True, "reason": "visible and active"}
