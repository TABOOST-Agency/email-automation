"""SOP v16 Part 3 — Reply-To Routing List.

Part 3 defines three groups keyed on the TALENT INBOX. After the v16
consolidation a talent's inbox is the ALIAS the brand emailed, not the mailbox
that received it — 13 talents share talent-mgmt@taboost.me. Resolving on the
receiving token alone (the pre-fix behaviour) matched only the four Partnerships
talents and left the other 13 with no Reply-To at all, so the five
creator-mgmt@ talents had brand replies routed to the wrong mailbox.

Deviating from Part 3 is an SOP violation, so these tests read the group
membership out of sheets/sop.md itself rather than restating it.
"""
import re
from pathlib import Path

import pytest

from backend.core.config import get_settings
from backend.services.inbox_routing import reply_to_for_talent, reply_to_groups

SOP_PATH = Path(__file__).resolve().parents[2] / "sheets" / "sop.md"


def _sop_part3_groups() -> dict[str, list[str]]:
    text = SOP_PATH.read_text(encoding="utf-8")
    part3 = text[text.index("Part 3 — Reply-To Routing List"):text.index("Part 4")]
    groups: dict[str, list[str]] = {}
    current = None
    for line in part3.splitlines():
        line = line.strip()
        m = re.match(r"Use Reply-To:\s*(\S+@\S+)", line)
        if m:
            current = m.group(1).lower()
            groups.setdefault(current, [])
            continue
        m = re.match(r"-\s*(.+?)\s*/\s*(\S+@\S+)\s*$", line)
        if m and current:
            groups[current].append(m.group(2).lower())
    return groups


# creator-mgmt@taboost.me was retired, and for a while its five talents sat in no
# Part 3 group at all — meaning they sent with no Reply-To and brand replies went
# wherever the brand's own reply-to pointed. SOP V-16d closes that: Mahogany and
# Anastasiya move to partnerships@, Jenn/Grayson/BKuhl to talent-mgmt@. Every alias
# now resolves to a live mailbox, so there is no deviation left to carry.
RETIRED_GROUPS = {"creator-mgmt@taboost.me"}
NO_REPLY_TO_BY_DESIGN: set[str] = set()


def test_config_mirrors_sop_part3_exactly():
    """settings.json is a mirror of Part 3 — any drift is an SOP violation."""
    sop = {addr: sorted(m) for addr, m in _sop_part3_groups().items()}
    cfg = {addr: sorted(m) for addr, m in reply_to_groups().items()}
    assert cfg == sop


def test_retired_group_appears_in_neither_sop_nor_config():
    """Guards against a dead mailbox being reintroduced to either file."""
    assert not (set(reply_to_groups()) & RETIRED_GROUPS)
    assert not (set(_sop_part3_groups()) & RETIRED_GROUPS)


def test_live_groups_are_present():
    assert set(reply_to_groups()) == {
        "talent-mgmt@taboost.me",
        "partnerships@taboost.me",
    }


@pytest.mark.parametrize("talent_key,expected", [
    # Mail polled through the shared talent-mgmt@ token resolves by the talent's alias.
    # (The signed talents on talent-mgmt@ are off for the 2026-12-08 two-week test, so the
    # roster-reply talents carry this check; put Alana etc. back when they are switched on.)
    ("Katrina", "partnerships@taboost.me"),
    ("Trin", "partnerships@taboost.me"),
    ("Colleen", "partnerships@taboost.me"),
    ("Sam", "partnerships@taboost.me"),
])
def test_shared_inbox_talents_resolve_by_alias(talent_key, expected):
    class Token:  # the shared mailbox — in no Part 3 group itself
        email = "talent-mgmt@taboost.me"
    assert reply_to_for_talent(talent_key, token_row=Token()) == expected


def test_talent_key_is_case_insensitive():
    class Token:
        email = "talent-mgmt@taboost.me"
    assert reply_to_for_talent("katrina", token_row=Token()) == "partnerships@taboost.me"
    assert reply_to_for_talent("KATRINA", token_row=Token()) == "partnerships@taboost.me"


@pytest.mark.parametrize("talent_key", ["Alana", "Stephanie", "Wesley", "Lindsay", "Jocelyn", "Angela", "Jenn", "Allee"])
def test_signed_talents_off_get_no_reply_to(talent_key):
    """Two-week no-automation test from 2026-12-08: the signed talents' aliases are out of
    the routing map, so nothing is drafted for them and no Reply-To resolves."""
    class Token:
        email = "talent-mgmt@taboost.me"
    assert reply_to_for_talent(talent_key, token_row=Token()) is None


def test_partnerships_talents_still_resolve_from_their_own_token():
    class Token:
        email = "katrina@taboost.me"
    assert reply_to_for_talent("Katrina", token_row=Token()) == "partnerships@taboost.me"


def test_unlisted_talent_gets_no_reply_to():
    """Part 3: 'If a talent or inbox is not listed here, leave Reply-To blank/default.'"""
    class Token:
        email = "talent-mgmt@taboost.me"
    assert reply_to_for_talent("Katrina2", token_row=Token()) is None
    assert reply_to_for_talent(None, token_row=Token()) is None


INDIVIDUAL_AUTO_SEND_TALENTS = {
    "Brittanie": "bestiebriitt@taboost.me",
}


def test_individual_auto_send_talents_have_no_reply_to_group():
    """(Sam moved to the partnerships@ roster group, Marco 2026-12-07.)
    Brittanie runs their own connected Gmail with individual auto-send —
    they are not on the talent-mgmt/partnerships shared inboxes and must never be
    added to a Part 3 group. Guards against a future roster edit silently folding
    them into shared routing, which would put a Reply-To header on mail that
    should carry none."""
    all_members = set().union(*reply_to_groups().values())
    for talent_key, own_email in INDIVIDUAL_AUTO_SEND_TALENTS.items():
        assert own_email not in all_members, f"{talent_key} must stay out of every Reply-To group"

        class Token:
            email = own_email
        assert reply_to_for_talent(talent_key, token_row=Token()) is None


def test_every_alias_map_talent_is_either_routed_or_knowingly_blank():
    """A shared-inbox talent in no Part 3 group gets no Reply-To. That is correct
    for the five ex-creator-mgmt talents and a silent bug for anyone else — no
    error, no log line, and nobody finds out until a deal is lost. New aliases
    must be added to Part 3 or to NO_REPLY_TO_BY_DESIGN with a reason."""
    alias_map = (get_settings().app_config.get("single_inbox") or {}).get("alias_map") or {}
    listed = set().union(*_sop_part3_groups().values()) | NO_REPLY_TO_BY_DESIGN
    missing = sorted(a for a in alias_map if a.lower() not in listed)
    assert not missing, f"aliases neither in sop.md Part 3 nor knowingly blank: {missing}"
