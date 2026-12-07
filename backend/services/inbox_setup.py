"""Inbox Setup (2026-12-07): which talent inboxes are retired, handled by hand, or not
connected yet.

Source: Colin's "Inbox Setup" doc, mirrored in config/settings.json ``inbox_setup`` and
sheets/sop.md Part 0. Three states the rest of the system needs to know about:

  retired        The talent's own Google account is gone on purpose (released talent,
                 removed talent). A dead token for them is expected, so it must not
                 trip the stall alarm or ask anyone to reconnect. Released talents'
                 mail still reaches talent-mgmt@ through single_inbox.alias_map.

  manual         Talent Access: mail lives at talent@ and is handled by hand (Marco).
                 The automation never triages or drafts for them. Mail to one of
                 their aliases that still lands in talent-mgmt@ is left in the inbox,
                 recorded under the talent, and is not counted as unrouted.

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


def manual_aliases(settings=None) -> dict[str, str]:
    """Lower-cased alias email -> talent_key for talents handled by hand."""
    raw = _cfg(settings).get("manual_aliases") or {}
    return {_norm(a): k for a, k in raw.items() if _norm(a) and not a.startswith("_")}


def manual_keys(settings=None) -> set[str]:
    """Lower-cased talent keys the automation must never triage or draft for."""
    return {_norm(k) for k in manual_aliases(settings).values()}


def no_reconnect_keys(settings=None) -> set[str]:
    """Keys that must never be reported as a disconnected inbox."""
    return retired_keys(settings) | manual_keys(settings)


def needs_connect(settings=None) -> list[dict]:
    """[{talent_key, note}] reminders for inboxes still to be created or connected."""
    raw = _cfg(settings).get("needs_connect") or {}
    return [
        {"talent_key": k, "note": str(note)}
        for k, note in raw.items()
        if _norm(k) and not k.startswith("_")
    ]
