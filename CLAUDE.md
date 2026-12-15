# CLAUDE.md — Transpire Claude Code (org-wide guardrails)

Auto-loaded project memory. These rules apply to **every job-role** in this repo.
Read before creating files, running scripts, or generating any client-facing artefact.

## What this repo is

Transpire's Claude Code project, organised by **job-role** so that each role (and
later, teams) gets its own instructions, context, skills, and runtime workspace
**without mixing**. The first job-role in scope is **Contract Administration**
(`job-roles/contract-admin/`).

Claude Code is the **orchestrator and judgment layer**: it reads inputs, applies
rules, and produces **drafts for human review**. It does not send, sign, move
business files, or write to any system of record without explicit human approval.

## Repository shape

```
CLAUDE.md                 # this file — org-wide guardrails (no client data, ever)
README.md                 # index of job-roles + how the repo is organised
ONBOARDING.md             # start here if you are new to the repo
docs/                     # org-wide architecture & decisions
shared/                   # cross-role assets: skills/, schemas/, conventions/
job-roles/<role>/         # one isolated folder per job-role (each has its own CLAUDE.md)
```

Each `job-roles/<role>/` is self-contained. A role's instructions, rules, and
skills are scoped to that folder and must not leak into another role.

## Information architecture (important)

- The **repo** is organised by **job-role → workflow**.
- **Business records on `Z:`** are organised by **job/project → document-type →
  workflow-stage**, grouped by **region**, with **lifecycle** as state.
- **Roles are a permission overlay** (NTFS / AD groups), never a folder axis. A
  person's role decides what they may see/do, not where a file lives.

## Environment & path rules (MANDATORY on Windows Server 2022)

- The server scripting engine is **PowerShell 7 (`pwsh`)** — target it, not
  Windows PowerShell 5.1.
- **Never** write project data, generated files, caches, temp files, logs, or
  working files to the **`C:`** drive. Enforced in `.claude/settings.json` as
  `ask` on `Edit(C:/**)`, not `deny`: Claude Code itself is installed on `C:`, so
  its own config (`C:\Users\<user>\.claude\`) has to stay editable. A deny rule
  cannot be narrowed by an allow rule — deny always wins — so `ask` is what leaves
  room for the exception. Every `C:` write therefore needs a human yes. Approve
  Claude's own configuration; refuse project or client data.
- On the server this repo is checked out at **`Z:\CLAUDE CODE\transpire-claude-code`**
  — the same name as the git repo, so the server workspace mirrors the repo 1:1.
- **All runtime / client data** lives only in that checkout's **git-ignored**
  working folders: `runtime\<job-role>\{state,evidence,outputs,logs,reports}\`,
  or `runtime\shared\` for org-level skills that belong to no single role (e.g.
  `z-drive-ops` reports). It stays on `Z:`, and is never committed, never pushed,
  never on `C:`, never in Dropbox.
- The **dev clone** (e.g. this macOS Dropbox copy) holds **code, skills, rules,
  and docs only** — never client data. `.gitignore` blocks `runtime/`, `state/`,
  `evidence/`, `outputs/`, `reports/`, `*.log`, `*.job.json`, `*.variation.json`
  as a backstop.
- **Never** place credentials, connection strings, PII, client data, or **server
  names/addresses** in prompts, code, logs, or git. Source manuals contain these —
  reference them, do not copy them in (see each role's `reference/`).
- The `Z:` drive is mapped per RDP session; confirm it is mapped before writing.

## Human-in-the-loop (HITL)

- The review gate sits **between analysis and any change or external action**.
- Claude drafts what it intends to do (with an evidence bundle: sources,
  screenshots, diffs); a human approves; then the action runs.
- Start **read-only and draft-only**. Prefer read-only connectors before any write
  access. Flag low-confidence extractions for human confirmation rather than guessing.
- **Sanctioned exception (17 Aug 2026):** `/new-contract-template` saves its
  filled documents in one pass with automatic routing (`contract-docs.md`
  CD-7.6/7.7, per document since 8 Sep 2026: a document the job folder does
  not hold yet goes into the job folder; one it already holds is saved
  there as a revision since 9 Nov 2026, see below) — no preview stop. Everything outward-facing — issue,
  send, sign, DocuSign, OSC/DataBuild writes — stays gated. Any further
  exception needs the same explicit instruction this one had.
- **Sanctioned exception (10 Sep 2026):** on the Sydney inclusions the run
  edits contract content itself — section 18 trimmed to the job's area, the
  Bathroom 2 and air-conditioning notes actioned, the `UPGRADED INCLUSIONS`
  items written from the request (NSW inclusions feedback sheet 9.9, issue
  #35; `contract-docs.md` CD-9). This reversed the "spec content is a
  person's edit" rule. Two judgments stay human by the same instruction:
  which Standard Variation row a request maps to, and any custom wording
  where no row exists — the run applies what the job JSON says and reports
  each item with a confidence flag for confirmation; it never chooses
  silently. A Word layout pass and a quality gate stand between the edit
  and the save; a gate failure blocks the save.
  Since 15 Oct 2026 (issue #63, owner sign-off) this covers the Sydney
  AUXILIARY blanks too: the aux dwelling's upgrade lines are written under
  the same rules and checks (`contract-docs.md` CD-6.3 reversed, CD-9.11).
  Since 28 Oct 2026 (contract admin review of job 26059) it covers the SEQ
  `PROMOTIONAL UPGRADES` section too: the named promotion copied in and the
  request's upgrades written under the same rules and checks (CD-9.12).
- **Gated write, not an exception (13 Oct 2026):** `/new-contract-template`
  step 8 creates a DocuSign **draft** envelope (`status: created`) with the
  job's own PDFs after a real build-contract save, through the local
  `docusign-upload` server's `docusign_create_draft`. That tool is under `ask`
  per server in `.claude/settings.json`, so the create call prompts and that
  prompt is the human approval, per call; its read-only `docusign_token_info`
  and `docusign_draft_preview` are on `allow`. Sending stays human. A real job
  goes only to `docusign-upload-prod`, registered at production Go-Live; until
  then step 8 creates no draft and reports why (any fallback is an open owner
  decision, CD-11.8). The sandbox `docusign-upload` takes synthetic jobs only.
  Step 8 no longer calls the hosted `docusign-demo` server: every write tool
  there stays under `ask` per tool, `createEnvelopeFromTemplate` (it sends and
  cannot be held at draft) under `deny`, and its read-only calls
  (`getUserInfo`, `getTemplates`, `getEnvelopes`,
  `getEnvelopeVsAgreementSkill`) on `allow` for checks.
- **Sanctioned exception (15 Oct 2026, issue #61, owner sign-off):** a
  contract amendment the request marks approved on its own line is applied
  by the run, in three kinds only — the late-payment interest rate, a whole
  NSW HIA clause struck through, words added to or removed from a prelim
  clause the request quotes (`contract-docs.md` CD-10). Each is checked word
  for word against the saved request text, refused when anything does not
  match, and reported with its request line and approval. Every other
  change the request asks for stays a person's. The NSW contract price
  split, deposit and progress payments are worked from the request price by
  a fixed rule the same day (issue #62, CD-5.4); QLD's item 2 and Part B
  follow since 27 Oct 2026 (contract admin review of job 26059, reversing
  issue #73), DataBuild figures a person gives winning in both regions.
- **Sanctioned exception (23 Oct 2026, issue #84, owner sign-off):** the
  Permit Officer workflow makes three kinds of OnSite Companion change, on
  NSW jobs in pre-construction only: tick one of ten named building-approval
  activities complete, add a message to the job or to one of those
  activities, and attach a certifier or council email to that message
  exactly as received. The gate's `permit-officer` allow-list holds them
  apart from the intake's, so neither workflow can make the other's changes
  (`job-roles/permit-officer/workflows/osc-updates.md`). The same
  confirmation applies: one plain-words confirmation per job update, the
  permit officer's own plain yes, a re-check before sending, a read-back,
  and a log of every answer. RFI judgement, portals, payments, external
  email, staff alerts and marking an activity not applicable stay a
  person's.
- **Sanctioned exception (9 Nov 2026, job 26061 feedback):** a document the
  job folder already holds is saved there as a revision, and the version it
  replaces moves into the folder's `SS\` (`contract-docs.md` CD-7.5-7.7).
  Until then it refreshed to template-testing for a person to swap in. The
  new copy is in the folder before anything moves, any failure puts
  everything back, nothing in `SS\` is overwritten (` V2`, ` V3` instead),
  and a signed or executed copy stops the run. That move inside the job's
  own `CONTRACT DOCUMENTATION` is the only business-file move a run makes.
- **Sanctioned exception (9 Nov 2026, job 26061 feedback sheet row 5):** on
  the Gunnedah inclusions (Gunnedah and Tamworth jobs), when a request sends
  another job's inclusions as the base, the run builds from the current
  blank with that sample's specification and applies the removals the
  request names; a label goes with its last line (`contract-docs.md`
  CD-6.6). Removals are the only content edit on this family: writing
  Gunnedah upgrade lines stays a person's edit. The run stops, writing
  nothing, when the sample is not a Word `.docx`, was built on another blank
  or version, or names its own client, lot, street or price. The Word layout
  pass and the quality gate stand before the save, and a scan after it
  checks that nothing of the sample's client is left.
- **Sanctioned exception (15 Dec 2026, issue #127, owner sign-off):** for a
  Stage 1 variation Claude creates the `VAR-00X` folder and the filled
  spreadsheet in the job's `ESTIMATING\1. SALES\2. VARIATIONS`
  (`job-roles/contract-admin/rules/variation-rules.md` VR-5.5). It shows the
  reference, the path, the items and the totals first and creates them on the
  person's yes. Only a new folder and a new file are made: nothing is
  overwritten, moved or deleted, a file already there stops the run, and a
  failed save is taken back. The item wording is the person's or the
  request's. Every OSC variation step, and sending to the owner, stays a
  person's.

## Security posture

- Sanitised / synthetic samples first; no real client data in prototypes or fixtures.
- Read-only before write; preserve NTFS / share permissions; never bypass access controls.
- Human approval before external email, signature, or legal / financial change.
- Log sources, model output, reviewer decisions, and approved actions.
- Keep the canonical job record independent of any single system (e.g. DataBuild).

## Skills

- **All human- or client-facing writing** must go through the project
  **`transpire-writing`** skill: house voice (Australian English, register by
  audience, CAPS/naming) + de-AI, matched to the active job-role. It is the only
  writing skill you invoke directly. It layers on the project `humanizer` (the
  generic de-AI engine, called as step 1) and `shared/conventions/writing-style.md`
  (the house voice). Do not invoke `humanizer` on its own for Transpire writing.
- **Cross-role skills** are registered in `.claude/skills/` and listed in
  `shared/skills/README.md`, which also holds the keep-vs-reference policy.
  `humanizer` is vendored rather than referenced so every checkout has it without
  a per-machine global install.
- **All `Z:` drive work** (finding files, save-location advice, duplicate/clutter
  reports, creating folders) goes through the org-level **`z-drive-ops`** skill —
  it is company-wide, not per-role, and is the one place the drive map and the
  sensitive-folder blocklist are maintained. `windows-fileops` remains the
  PowerShell technique layer underneath it. `z-drive-ops` also reaches
  non-technical staff through **Claude Desktop's Code mode**, which reads it
  straight from this repo — nothing is packaged or installed per user (the old
  zip in `cowork-projects\2.z_drive\` is superseded): see
  `docs/z_drive_claude_setup.md`. Keep that skill folder self-contained (no
  `../` references out of it).
- **Job-role skills** are authored under `job-roles/<role>/skills/` and documented
  there. **Propose any new skill before creating it.** Contract-Admin skill:
  `new-contract-template` (contract request → filled contract templates, saved
  with routed destinations per CD-7.7 — unprefixed because that name was
  requested; see the role's `skills/README.md`) and, since 15 Dec 2026,
  `ca-variation` (a Stage 1 variation's folder and spreadsheet in the job
  folder, previewed first, created on the person's yes). The earlier `ca-new-job` EOI
  intake skill was retired 18 Aug 2026 in its favour. Since 11 September 2026,
  `/new-contract-template` includes OSC intake, following issue #34's Word
  fields and steps. Since 13 October 2026 (owner approval) it writes to the
  **production** OnSite Companion through the `osc-api-prod` MCP; the earlier
  `osc-api` connection reached only a dev copy frozen on 21 Aug 2026 and is
  retired. Every OSC change is prepared, shown to the person in plain words with
  the values it overwrites, and sent only on their plain yes, then read back
  (`shared/mcp/osc-api/osc_mcp/gate.py`); only the intake changes and, since
  23 October 2026, the Permit Officer changes (issue #84) are possible, each
  tied to the named job and to the workflow that asked for it, and every
  answer is logged under `runtime\<role>\logs\`. Since 15 October 2026 the changes are grouped one
  confirmation per intake stage (new client and job; the job's set-up),
  each change still re-checked and read back. This is not an extension of automatic
  document-save permission.
  DataBuild itself stays a human step (no handoff email, no waiting); OSC
  activity 6 "Create Job within Databuild" is completed at the job's set-up
  whether or not DataBuild has the job yet, because DataBuild work can only
  start once it is complete (job 26061 feedback, 9 Nov 2026; until then it
  waited for the person's word that the entry was done). Since
  29 Oct 2026 (issue #94, the job 26059 review) the intake also marks
  activity 10 "Send EOI to Marketer" not applicable. That is the one N/A the
  gate allows. Multipart
  uploads may read files only under `OSC_UPLOAD_ROOTS` (default `runtime\`).
  The Permit Officer changes are the second sanctioned set (see the 23 Oct 2026
  exception above). Other OSC write workflows remain subject to their own discovery and review.
  DataBuild automation is ruled out (23 Aug 2026): the vendor confirmed it has
  no API access, so no MCP server or integration is possible — DataBuild stays
  manual, kept in the docs as background only.

## Git workflow (instruction, 23 Aug 2026)

- **Every change lands through a pull request** — branch per change, a
  detailed commit message (what + why + how it was verified), then the PR.
  Never commit or push directly to `main`; never force-push. PRs are how each
  change is tracked and reviewed.
- **Merging is a human decision.** Leave the PR open; merge only when the
  reviewer says so. If something must come off `main`, `git revert` and
  re-land it via a PR (done for 5b7b3b3 → PR #5) — never rewrite history.
- **No AI attribution** (instruction, 28 Aug 2026): commit messages carry no
  `Co-Authored-By: Claude` trailer, and PR bodies / issue comments no
  "Generated with Claude Code" footer. The harness side is switched off in
  `.claude/settings.json` (`attribution: {commit: "", pr: ""}`); write
  commits, PRs and comments as the team would.
- After a merge, return the server checkout to `main` and pull, so test runs
  exercise the merged code.

## Do not

- Do not write runtime / client data into the repo or any Dropbox-synced folder.
- Do not copy source manuals (they contain PII + server names) into the repo.
- Do not install skills, MCP servers, plugins, or software without approval.
- Do not commit secrets, connection strings, server names, or client PII.
- Do not reference the OpenAI Codex `ecc-*` / `au-family-*` skills under
  `~/Documents/nl-codex` — different platform, and the family skills contain
  unrelated personal PII.
