"""Inbox Setup 2026-12-07 (Colin's doc, temporary SOP pending Marco's).

Retired accounts (released / removed talents) and Talent Access (handled by hand at
talent@) are dead or off on purpose: they must never raise the stall alarm or a
reconnect prompt, and the automation must never draft for Talent Access mail.
"""
from datetime import datetime
from unittest.mock import MagicMock, patch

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
    with patch("backend.services.gmail.build_service", return_value=MagicMock()), \
         patch("backend.services.gmail.get_message_detail", return_value=detail), \
         patch("backend.services.gmail.get_to_address", return_value="angela@taboost.me"), \
         patch("backend.services.poller._process_one_message") as mock_process:
        result = poller._process_shared_inbox_message(
            token.id, "ta-m1", alias_map={}, talent_map={}, draft_mode=True,
        )
    assert not mock_process.called
    assert result["summary"].get("unrouted", 0) == 0
    row = db_session.query(ProcessedEmail).filter_by(gmail_message_id="ta-m1").one()
    assert row.talent_key.lower() == "angela"
    assert row.status == "flagged"
