# Roadmap

Moved out of CLAUDE.md on 2026-12-02 to keep that file short. Content unchanged.

**Now — Stability**
- Connect all 16 talent Gmail accounts (only Katrina connected as of 2026-04-24)
- Verify OpenAI billing is active so triage stops falling back to score=2
- Trigger `POST /api/dashboard/backfill-all?days=30` once all talents are connected

**Next — Dashboard UX**
- Sent tab (show emails where reply was actually sent, status=`sent`)
- Mobile-friendly layout
- Unread badge on sidebar talent names
- Draft approval flow — one-click approve from email list
- Email threading — group replies under original

**Soon — Intelligence**
- Rate negotiation replies — when offer is below minimum, counter-offer instead of flagging
- Brand recognition list — known brands always get Score 3
- Duplicate detection — same brand in 30 days → surface prior interaction in reply
- Daily digest email to Colin/managers

**Later — Autonomy**
- Auto-send mode — flip `draft_mode: false` in settings to send without human review
- Gmail Pub/Sub push notifications — replace polling with real-time triggers
- Multi-manager portal — Cara, Chenni, Nicole each see only their talents
