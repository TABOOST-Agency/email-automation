"""Inbox Setup 2026-12-07 (Colin's doc, temporary SOP pending Marco's).

Retired accounts (released / removed talents) and Talent Access (handled by hand at
talent@) are dead or off on purpose: they must never raise the stall alarm or a
reconnect prompt, and the automation must never draft for Talent Access mail.
"""
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from backend.models.db import ProcessedEmail, TalentToken
from backend.services import inbox_setup, poller
from backend.services.stall_alarm import _dead_tokens


def test_layout_matches_the_inbox_setup_doc():
    assert inbox_setup.retired_keys() == {"audur", "colleen", "katrina", "kylika", "sam", "trin"}
    assert inbox_setup.manual_keys() == {"angela", "jenn", "allee", "hana", "grayson"}
    assert {r["talent_key"] for r in inbox_setup.needs_connect()} == {"Lizz", "Sylvia"}


def _dead(db, key, email):
    db.add(TalentToken(talent_key=key, email=email, access_token="a", refresh_token="r",
                       active=False, deactivated_at=datetime.utcnow(),
                       consecutive_failures=3,
                       last_error="RefreshError: invalid_grant: Account has been deleted"))
    db.commit()


def test_retired_and_manual_tokens_are_not_dead_tokens(db_session):
    _dead(db_session, "Audur", "audur@taboost.me")
    _dead(db_session, "Sam", "samjones@taboost.me")
    _dead(db_session, "Angela", "angela@taboost.me")
    _dead(db_session, "Sylvia", "sylvia@taboost.me")  # a real one still alarms
    keys, _ = _dead_tokens(db_session)
    assert [k.lower() for k in keys] == ["sylvia"]


def test_talent_access_mail_is_flagged_by_hand_not_unrouted_or_drafted(db_session, monkeypatch):
    monkeypatch.setattr(poller, "_get_session_factory", lambda: (lambda: db_session))
    token = TalentToken(talent_key="shared-inbox", email="talent-mgmt@taboost.me",
                        access_token="a", refresh_token="r", active=True)
    db_session.add(token)
    db_session.commit()
    detail = {"thread_id": "ta1", "sender": "brand@x.com", "subject": "Collab",
              "body_text": "Hi", "headers": {"to": "angela@taboost.me"}, "email_date": None}
    result, mock_process = _run(db_session, detail, "ta-m1")
    assert not mock_process.called
    assert result["summary"].get("unrouted", 0) == 0
    row = db_session.query(ProcessedEmail).filter_by(gmail_message_id="ta-m1").one()
    assert row.talent_key.lower() == "angela"
    assert row.status == "flagged"


def _run(db, detail, mid):
    """Real header parsing (get_to_address not mocked) with the real alias_map."""
    from backend.core.config import get_settings
    token = db.query(TalentToken).filter_by(email="talent-mgmt@taboost.me").first()
    if token is None:
        token = TalentToken(talent_key="shared-inbox", email="talent-mgmt@taboost.me",
                            access_token="a", refresh_token="r", active=True)
        db.add(token)
        db.commit()
    alias_map = get_settings().app_config["single_inbox"]["alias_map"]
    with patch("backend.services.gmail.build_service", return_value=MagicMock()), \
         patch("backend.services.gmail.get_message_detail", return_value=detail), \
         patch("backend.services.poller._process_one_message") as mock_process:
        result = poller._process_shared_inbox_message(
            token.id, mid, alias_map=alias_map, talent_map={}, draft_mode=True,
        )
    return result, mock_process


@pytest.mark.parametrize("headers", [
    {"to": "partner@brand.com", "bcc": "angela@taboost.me", "delivered-to": "talent-mgmt@taboost.me"},
    {"to": "angela@taboost.me, lizz@taboost.me", "delivered-to": "talent-mgmt@taboost.me"},
    {"to": "bkuhl@taboost.me", "cc": "angela@taboost.me", "delivered-to": "talent-mgmt@taboost.me"},
])
def test_talent_access_alias_anywhere_wins_and_is_never_drafted(db_session, monkeypatch, headers):
    monkeypatch.setattr(poller, "_get_session_factory", lambda: (lambda: db_session))
    detail = {"thread_id": "ta2", "sender": "brand@x.com", "subject": "Collab with Lizz",
              "body_text": "Hi", "headers": headers, "email_date": None}
    result, mock_process = _run(db_session, detail, "ta-m2")
    assert not mock_process.called
    row = db_session.query(ProcessedEmail).filter_by(gmail_message_id="ta-m2").one()
    assert row.talent_key.lower() == "angela"


@pytest.mark.parametrize("alias,key", [("katrina@taboost.me", "Katrina"), ("trinity@taboost.me", "Trin"),
                                       ("colleen@taboost.me", "Colleen"), ("samjones@taboost.me", "Sam")])
def test_released_alias_routes_to_its_talent(db_session, monkeypatch, alias, key):
    monkeypatch.setattr(poller, "_get_session_factory", lambda: (lambda: db_session))
    detail = {"thread_id": "r-" + key, "sender": "brand@x.com", "subject": "Collab",
              "body_text": "Hi", "headers": {"to": alias, "delivered-to": "talent-mgmt@taboost.me"},
              "email_date": None}
    from backend.core.config import get_settings
    tm = {k.lower(): p for k, p in get_settings().talent_profiles.items()}
    token = TalentToken(talent_key="shared-inbox", email="talent-mgmt@taboost.me",
                        access_token="a", refresh_token="r", active=True)
    db_session.add(token)
    db_session.commit()
    alias_map = get_settings().app_config["single_inbox"]["alias_map"]
    with patch("backend.services.gmail.build_service", return_value=MagicMock()), \
         patch("backend.services.gmail.get_message_detail", return_value=detail), \
         patch("backend.services.poller._process_one_message") as mock_process:
        poller._process_shared_inbox_message(token.id, "r-m-" + key, alias_map=alias_map,
                                             talent_map=tm, draft_mode=True)
    assert mock_process.call_args.kwargs["talent_key"] == key


def test_auto_send_never_processes_talent_access(db_session):
    """Drafts already pending for Talent Access at deploy time must never auto-send."""
    from backend.core.config import get_settings
    from backend.services import auto_send
    real = get_settings()
    settings = MagicMock(talent_profiles=real.talent_profiles,
                         app_config={**real.app_config, "auto_send_enabled": True})
    with patch.object(auto_send, "get_settings", return_value=settings), \
         patch.object(auto_send, "_process_talent") as proc:
        auto_send.run_auto_send(db_session)
    sent_for = {c.args[1].lower() for c in proc.call_args_list}
    assert sent_for, "expected some auto-send talents"
    assert not (sent_for & inbox_setup.manual_keys())
    assert "alana" in sent_for
