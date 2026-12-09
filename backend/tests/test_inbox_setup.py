"""Inbox Setup 2026-12-07 (Colin's doc, temporary SOP pending Marco's).

Retired accounts (released / removed talents) are dead on purpose: they must never
raise the stall alarm or a reconnect prompt. Talent Access gets the normal flow
(Marco's SOP 2026-12-07).
"""
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from backend.models.db import ProcessedEmail, TalentToken
from backend.services import inbox_setup, poller
from backend.services.stall_alarm import _dead_tokens


def test_layout_matches_the_inbox_setup_doc():
    assert inbox_setup.retired_keys() == {"audur", "colleen", "katrina", "kylika", "sam", "trin"}
    assert {r["talent_key"] for r in inbox_setup.needs_connect()} == {"BKuhl", "Lizz"}


def _dead(db, key, email):
    db.add(TalentToken(talent_key=key, email=email, access_token="a", refresh_token="r",
                       active=False, deactivated_at=datetime.utcnow(),
                       consecutive_failures=3,
                       last_error="RefreshError: invalid_grant: Account has been deleted"))
    db.commit()


def test_retired_tokens_are_not_dead_tokens(db_session):
    _dead(db_session, "Audur", "audur@taboost.me")
    _dead(db_session, "Sam", "samjones@taboost.me")
    _dead(db_session, "Sylvia", "sylvia@taboost.me")  # a real one still alarms
    keys, _ = _dead_tokens(db_session)
    assert [k.lower() for k in keys] == ["sylvia"]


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
            token.id, mid, alias_map=alias_map,
            talent_map={k.lower(): p for k, p in get_settings().talent_profiles.items()},
            draft_mode=True,
        )
    return result, mock_process


@pytest.mark.parametrize("alias,key", [("angela@taboost.me", "Angela"), ("jenn@taboost.me", "Jenn"),
                                       ("allee@taboost.me", "Allee")])
def test_talent_access_alias_gets_the_normal_flow(db_session, monkeypatch, alias, key):
    """Marco's SOP 2026-12-07: Talent Access aliases are on talent-mgmt@ with normal replies."""
    monkeypatch.setattr(poller, "_get_session_factory", lambda: (lambda: db_session))
    detail = {"thread_id": "ta-" + key, "sender": key + "@brand.com", "subject": "Collab " + key,
              "body_text": "Hi", "headers": {"bcc": alias, "to": "partner@brand.com",
                                             "delivered-to": "talent-mgmt@taboost.me"},
              "email_date": None}
    _, mock_process = _run(db_session, detail, "ta-m-" + key)
    assert mock_process.call_args.kwargs["talent_key"] == key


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


def test_bkuhl_and_lizz_are_off_talent_mgmt():
    """Marco 2026-12-07: BKuhl and Lizz get their own inboxes; no talent-mgmt@ alias or Reply-To."""
    from backend.core.config import get_settings
    from backend.services.inbox_routing import reply_to_for_talent

    class Token:
        email = "talent-mgmt@taboost.me"
    cfg = get_settings().app_config
    for alias, key in (("bkuhl@taboost.me", "BKuhl"), ("lizz@taboost.me", "Lizz")):
        assert alias not in cfg["single_inbox"]["alias_map"]
        assert reply_to_for_talent(key, token_row=Token()) is None


SIGNED = {"Alana", "Stephanie", "Wesley", "Lindsay", "Jocelyn", "Angela", "Jenn", "Allee"}  # off for the 2026-12-08 two-week test
ROSTER = {"Katrina", "Trin", "Colleen", "Sam", "Anastasiya", "Mahogany", "Audur", "Kylika"}  # last 4 back on 2026-12-09


def test_colins_on_off_list_2026_12_07():
    """Colin's list 2026-12-07, plus 2026-12-08: the signed talents are off for a two-week
    no-automation test. Only ROSTER REPLY is routed; everyone else is off."""
    from backend.core.config import get_settings
    from backend.services.inbox_setup import off_keys

    s = get_settings()
    cfg = s.app_config
    assert set(cfg["single_inbox"]["alias_map"].values()) == ROSTER
    groups = cfg["reply_to_routing"]["groups"]
    assert {cfg["single_inbox"]["alias_map"][a] for a in groups["partnerships@taboost.me"]} == ROSTER
    profiles = s.talent_profiles
    for key in {"Brittanie", "Skyler", "Hana", "Grayson"} | SIGNED:
        assert profiles[key].paused, key
    for key in ROSTER:
        assert not profiles[key].paused, key
    assert {k.lower() for k in SIGNED} <= off_keys()


def test_paused_own_inbox_is_not_polled():
    """Brittanie and Skyler have live tokens; Paused: yes drops them from the poller's talent map."""
    from backend.core.config import get_settings
    keys = poller._talent_profile_map(get_settings())
    assert "brittanie" not in keys and "skyler" not in keys
    assert not {k.lower() for k in SIGNED} & set(keys)
    assert {k.lower() for k in ROSTER} <= set(keys)


def test_switched_off_talent_does_not_trip_paused_alarm(db_session):
    """Anastasiya has an old guardian pause timestamp; now she is off on purpose (Paused: yes).
    That must not stall the pipeline. A paused talent NOT on the off list still alarms (Katrina stands in for one)."""
    from datetime import timedelta
    from unittest.mock import patch
    from backend.core.config import get_settings
    from backend.services import stall_alarm

    old = (datetime.utcnow() - timedelta(days=100)).isoformat()
    states = {"guardian_pause_sent_at_Anastasiya": old, "guardian_pause_sent_at_Katrina": old}
    profiles = dict(get_settings().talent_profiles)
    profiles["Katrina"] = profiles["Katrina"].model_copy(update={"paused": True}) if hasattr(profiles["Katrina"], "model_copy") else profiles["Katrina"]
    if not profiles["Katrina"].paused:
        import dataclasses
        profiles["Katrina"] = dataclasses.replace(profiles["Katrina"], paused=True)
    settings = get_settings()
    with patch("backend.services.guardian._get_state", side_effect=lambda db, k: states.get(k)), \
         patch.object(type(settings), "talent_profiles", new=profiles, create=True):
        result = stall_alarm.check_pipeline_stall(db_session)
    keys = {p["talent_key"] for p in result.get("paused_talents", [])}
    assert "Anastasiya" not in keys
    assert "Katrina" in keys


def test_mail_to_switched_off_talent_is_not_a_routing_regression(db_session):
    """hana@/lizz@ mail lands UNROUTED by design (Colin's list); only unknown
    addresses count toward the routing-regression alarm."""
    from backend.models.db import EmailStatus, ProcessedEmail
    from backend.services import stall_alarm

    for i, to in enumerate(["hana@taboost.me", "Lizz@taboost.me", "grayson@taboost.me",
                            "bkuhl@taboost.me", "talent-mgmt@taboost.me", None]):
        db_session.add(ProcessedEmail(
            talent_key="UNROUTED", gmail_message_id=f"unr-{i}", thread_id=f"t-{i}",
            sender="b@x.com", subject="s", score=0, status=EmailStatus.flagged,
            to_address=to, processed_at=datetime.utcnow(),
        ))
    db_session.commit()
    result = stall_alarm.check_pipeline_stall(db_session)
    assert result["unrouted_last_24h"] == 2


def test_off_list_forces_pause_even_with_an_older_sop(monkeypatch):
    """2026-12-09: production still runs SOP v28 (signed talents Paused: no). The
    settings.json off list alone must switch them off; roster talents stay on."""
    import subprocess
    from pathlib import Path
    from backend.core.config import get_settings
    from backend.services import reply

    root = Path(__file__).resolve().parents[2]
    try:
        old_sop = subprocess.check_output(
            ["git", "show", "67adfe2:sheets/sop.md"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
    except Exception:
        import pytest
        pytest.skip("git history not available")
    monkeypatch.setattr(reply, "_load_sop_md", lambda: old_sop)
    get_settings.cache_clear()
    profiles = {k.lower(): p for k, p in get_settings().talent_profiles.items()}
    for name in sorted(SIGNED | {"Hana", "Grayson"}):
        assert profiles[name.lower()].paused, name
    for name in ROSTER:  # Anastasiya, Mahogany, Audur, Kylika say Paused: yes in v28 but are routed
        assert not profiles[name.lower()].paused, name


def test_dashboard_pause_still_wins_over_roster_routing(monkeypatch):
    """A DB pause (dashboard / guardian) on a roster talent must not be undone by the
    alias_map rule."""
    from backend.core.config import get_settings
    from backend.services import runtime_state

    monkeypatch.setattr(runtime_state, "talent_pause_overrides", lambda: {"anastasiya": True})
    get_settings.cache_clear()
    profiles = {k.lower(): p for k, p in get_settings().talent_profiles.items()}
    assert profiles["anastasiya"].paused
    assert not profiles["mahogany"].paused
