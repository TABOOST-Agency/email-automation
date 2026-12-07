"""Inbox Setup (2026-12-07): which talent inboxes are retired or not connected yet.

Source: Colin's "Inbox Setup" doc, mirrored in config/settings.json ``inbox_setup`` and
sheets/sop.md Part 0. Two states the rest of the system needs to know about:

  retired        The talent's own Google account is gone on purpose (released talent,
                 removed talent). A dead token for them is expected, so it must not
                 trip the stall alarm or ask anyone to reconnect. Released talents'
                 mail still reaches talent-mgmt@ through single_inbox.alias_map.

  off            Automation is switched off on purpose (Colin's list 2026-12-07; SOP
                 says Paused: yes). Never a "talent paused" stall alarm.

  needs_connect  The talent should have their own connected account but it does not
                 exist or is not connected yet. Shown as a reminder only, never an alarm.
"""
from __future__ import annotations


def _cfg(settings=None) -> dict:
    if settings is None:
        from backend.core.config import get_settings
        settings = get_settings()
    return settings.app_config.get("inbox_setup") or {}


def _norm(value: str | None) -> str:
    return (value or "").lower().strip()


def retired_keys(settings=None) -> set[str]:
    """Lower-cased talent keys whose own Gmail account is retired on purpose."""
    return {_norm(k) for k in (_cfg(settings).get("retired") or []) if _norm(k)}


def off_keys(settings=None) -> set[str]:
    """Lower-cased talent keys whose automation is switched off on purpose."""
    return {_norm(k) for k in (_cfg(settings).get("off") or []) if _norm(k)}


def no_reconnect_keys(settings=None) -> set[str]:
    """Keys that must never be reported as a disconnected inbox."""
    return retired_keys(settings)


def needs_connect(settings=None) -> list[dict]:
    """[{talent_key, note}] reminders for inboxes still to be created or connected."""
    raw = _cfg(settings).get("needs_connect") or {}
    return [
        {"talent_key": k, "note": str(note)}
        for k, note in raw.items()
        if _norm(k) and not k.startswith("_")
    ]
