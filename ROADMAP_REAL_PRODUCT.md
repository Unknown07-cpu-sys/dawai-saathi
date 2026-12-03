# Dawai Saathi: roadmap from prototype to real product (written 1 Dec 2026)

`main` is the frozen hackathon submission. All real-product work happens on branch `real-product`.

## Decisions by Sujal (1 Dec 2026)
1. **Foundation first, then real phone calls.**
2. **Budget: Rs 0**; a paid service only if no free route works, and only after explicit approval for that exact item.
3. **Fictional data only** until the privacy basics (R1 and R3) exist. No real elder before that.

## The steps (one at a time; each is tested on the team's Windows laptop before the next)

| Step | What | Cost | Needs your approval first? | Status |
|---|---|---|---|---|
| R2 | **Automatic dialler**: reminders ring by themselves, no-answer, retry, no response | Rs 0 | No (no schema change, no new library) | **Done.** Verified by the team on Windows/Docker (1 Dec 2026, 6060 passed, manual test PASS). Still passes after R1 (Linux) |
| R1 | **Caregiver accounts and ownership**: login, each caregiver sees only their own elders | Rs 0 | **Yes**: one new table + one new column on `elders` (non-destructive migration of the existing database) and one tiny free library for signed cookies (or stdlib only) | **Built** on `real-product` (commit `1c6f154`), approved by Sujal 1 Dec 2026. Linux-tested: 6281 passed on clean Python 3.12. **Docker build and Windows run NOT yet verified by the team.** See `R1_REPORT.md` |
| R3 | **Privacy basics**: privacy notice page, export one elder's data, erase one elder (the append-only rule blocks deletes, so erasure needs a controlled, documented path), retention rules, still no audio stored | Rs 0 | **Yes**: erasure changes the append-only rule | Not started |
| R4 | **Caregiver alerts by email** (replaces "dashboard only"; says "delivered" only when delivered) | Rs 0 if a free email tier fits (UNVERIFIED: must be checked at the time) | Yes if any account/key is needed | Not started |
| R5 | **Free hosting + durable database** (many free hosts wipe local files, so SQLite on them loses data; a free Postgres would need a code change) | Rs 0 if free tiers still exist (UNVERIFIED) | Yes: database change | Not started |
| R6 | **Better Hindi voice** with Sarvam AI (browser voice stays as fallback); Marathi only after a Marathi reviewer checks every phrase | Free credits UNVERIFIED; otherwise pay-as-you-go | **Yes**: sending audio to a third party and any paid use | Not started |
| R7 | **Real telephone calls to a real number** (pilot with one consenting family member) | **Probably the first real cost**. Provider prices, KYC and the need for a registered entity for Indian numbers are UNVERIFIED and must be re-checked from official pages (the November figures are stale) | **Yes**, explicitly, with a cost table in INR first | Not started |

## Why this order
- Nothing should go on the internet before login (R1, built) and privacy basics (R3, next): an elder's medicine list is personal data.
- R2 is already useful: it is the engine that a real telephone provider (R7) will later plug into (`place_call` in `dialler.py`).
- Alerts (R4) and hosting (R5) are cheap to build once accounts exist; voice quality (R6) and phone calls (R7) are where money and
  third-party data enter, so they come last and each needs your explicit yes.

## Rules that stay in force
"Elder reported", never "verified"; no medical advice; a bare "haan", a question, a repeat request or another medicine is never saved as
"taken"; help always escalates (even when negated) and says 112 for an emergency; a missed call is never a report; notifications never claim
a caregiver was contacted unless they really were; no audio stored; secrets only in environment variables; no paid service without approval.

## Known issue waiting for your decision (still OPEN after R1)
The rule engine can save a wrong `reported_taken`. Re-run on 3 Dec 2026, these are still saved as taken: `maine ni le li` (means "I did not"),
`dadi ne le li` and `papa ne goli le li` (someone else took it), `sugar goli le li` (a different medicine), and a bare `le li` (needs a reviewer's
decision). `lexicon.py`, `intent.py` and `reply_text.py` have **not** been changed. The fix needs a native Hindi reviewer plus a separate, reviewed
classifier change. See `M4_STAGE2_REPORT.md` and `R1_REPORT.md` section 7. **The product is not safe for real elders until this is settled.**
