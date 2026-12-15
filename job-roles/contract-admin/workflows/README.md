# workflows/

One spec per workflow. Each spec states: **trigger, inputs, decision points, the
deterministic steps, HITL gates, outputs, and the rules it relies on.**

Built:

1. [`new-contract.md`](new-contract.md) — build contract request → filled
   inclusions + preliminary agreement + HIA build contract (docx + PDF export
   each; the build contract fills whenever a usable Word template exists,
   CD-5.2b — otherwise its data sheet is the deliverable). Rules in
   `../rules/contract-docs.md`. Includes approved OSC MCP intake (issue #34's
   Word items 1–9, DataBuild excluded) before the document pipeline.
   Skill: `/new-contract-template`.

Retired: `new-job.md` (EOI intake → OSC job setup, skill `/ca-new-job`) was
removed 18 Aug 2026 in favour of `/new-contract-template`; its `JD-*` rules in
`../rules/job-details.md` remain because `new-contract.md` relies on them.

Planned:

- `variation-stage-1.md` — assist raising a Stage 1 variation. Rules
  transcribed (`../rules/variation-rules.md`, issue #127); contract admin's
  answers applied 15 Dec 2026. The `Z:` step is built
  (`../scripts/variation_folder.py`, owner sign-off 15 Dec 2026); OSC's API
  cannot do the workflow, document or alert steps, so those stay a person's.

> The planned `z-drive-adviser.md` workflow was **retired on 4 Aug 2026**: `Z:`
> help is company-wide, not role-specific, so it became the org-level
> [`z-drive-ops`](../../../.claude/skills/z-drive-ops/SKILL.md) skill. See
> [`../skills/README.md`](../skills/README.md) for why. The retired draft is in
> git history at commit `a02c789`.

Stubs are added here as each workflow is designed with the business.
