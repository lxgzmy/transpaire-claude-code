# Workflows — Permit Officer

| Spec | Status | Build gate |
|---|---|---|
| [ba-weekly-report.md](ba-weekly-report.md) | Pipeline v0.4 (27 Oct 2026: the officer's answers, her edits read back). The four-week pilot (2 to 23 Nov 2026, issue #104, closed) pre-populated 25 of 26 items, 96 % against a criterion of 90 %, with every review under 6 minutes. Since 27 Nov 2026 a scheduled task runs the draft Monday to Wednesday until it is out; its first unattended run delivered the 30 Nov draft (issue #130, closed). Next: the draft in the OnSite export's format, the officer's request (issue #138) | OSC access **cleared** (production); field map **done**; template **agreed** (issue #29) and re-based on the 28 Sep 2026 export. Mailbox evidence: the drafter side is **built** (issue #136, 3 Dec 2026), but nothing fetches the mailbox for the Monday run and the AI account sees the Inbox only, so live drafts still come from OSC alone until IT widens the access |
| [osc-updates.md](osc-updates.md) | Gate built (23 Oct 2026, issue #84): ten building-approval ticks, messages, email attachments, one confirmation per job update | Owner sign-off **given** (23 Oct 2026); built and not yet used (no Permit Officer change made in OSC as at 3 Dec 2026). The first use goes on a `20. Test Job` job. Issue #84 closed 3 Dec 2026 with the build merged; anything new gets its own issue |
| [pre-lodgement-checklist.md](pre-lodgement-checklist.md) | Spec written; corpus gate cleared | Eight NSW RFIs in `Z:\AI test\Permit Officer\PAST RFIs\` (24 Sep 2026); trigger wiring still to confirm with the officer; no code yet |

Form pre-fill (third automation from discovery) has no spec yet — write one
before building.

Sequencing per the business owner's 21 Aug 2026 review: **NSW first** — NSW
status (email + OSC) is reachable, QLD status sits in the certifier portal AI
cannot touch.
