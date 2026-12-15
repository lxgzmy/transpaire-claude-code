# Variation Rules — Variation Stage 1

Transcribed from `CREATING A VARIATION - STAGE 1.pdf` (issue #127; see
`../reference/README.md`). Screenshots and the manual's client example stay in
the source; only the decision rules live here. Each rule is written to be
testable; the ones a script can decide are in `../scripts/variation_plan.py`
(`test_variation_plan.py`).

**Checked 13 Dec 2026** against the production OnSite Companion (read-only: 26
variations on 7 jobs, their activities and documents, the reason and approval
lists) and 21 jobs' `2. VARIATIONS` folders on `Z:`. **Contract admin answered
the open questions on 15 Dec 2026**; a rule that rests on an answer says so.
Two points are still open, listed at the end.

Stage 1 ends when the variation document is ready for a staff member to send
to the owner. Claude sends nothing to an owner.

## VR-1 Variation type

Three types, and the wording of each is kept (contract admin, 15 Dec 2026):

1. **Variation**: a change after the contract is executed and before
   construction starts. Raised from the owner's side or the builder's.
2. **Building Variation**: a change during construction. Raised from either
   side, mostly the builder's.
3. **Internal Variation**: a change the builder raises that the client does
   not need to be told about.
4. Which type a request is, is a person's call; the script takes the type and
   whether the job is in construction as given.

## VR-2 Reference

1. The reference is `VAR-` plus three digits (`VAR-001`), no spaces.
2. Variations and Building Variations share one run: `VAR-001`, `002`, `003`
   onwards. Internal Variations run `VAR-021`, `022`, `023` onwards.
3. The next reference is one above the highest the job already holds in that
   run, read from the job's Variations tab in OSC. A gap is not filled.
4. A reference OSC holds in another form (one live record reads `VAR - 021`)
   counts as its number and is flagged.
5. What an owner-side variation takes after `VAR-020` is not settled (open
   question 1). The script stops there for a person.

## VR-3 Variation Summary

1. Variation: `Variation - 001 (Topic)`.
2. Building Variation: `Building Variation - 001 (Topic)`.
3. Internal Variation: `Internal Variation - 021 (Topic)`.
4. The number is the reference's. Live records use a plain hyphen, and the
   topic is often in capitals or left out; the script keeps the topic as
   given and leaves it out when none is given.

## VR-4 OSC variation record

1. Job → Variations tab → Add. Reference per VR-2, Variation Summary per VR-3.
2. Start Date is the day it is raised; Approval stays `Pending`; Reason stays
   the default `VO - Variation Order` (all 26 live records). Costs stay $0.00
   at this point.
3. Workflow Template (pencil icon → Workflow Template Selector). Only the
   first template is added now; the workflow prompts for the others:
   - Variation and Building Variation: `9.1 - Post Contract Variation -
     Initial Request`, then `9.2 - Pre Acceptance` at `APPEND Pre-Signature
     Variation Template`, then `9.3 - Post Acceptance` at `APPEND
     Post-Signature Variation Template`.
   - Internal Variation: `9.4 - Internal Variation Part 1`, then `9.4 -
     Internal Variation Part 2` at `APPEND Internal Variation Template`.
4. Activities are completed top down from the Completion cell, each `Ok` or
   `N/A`; an activity's questions are answered `Comp` or `N/A`.
5. A template is appended with Add Workflow → Insert Workflow Template (Link
   Pred's) → Link Pred's.

## VR-5 Variation folder and spreadsheet (`Z:`)

1. Folder: `Z:\PROJECTS\<REGION>\<job>\ESTIMATING\1. SALES\2. VARIATIONS\VAR-001\`,
   named as the reference. It holds the variation's email correspondence and
   its Excel file.
2. Copy `VARIATION TEMPLATE - COPY INTO VARIATION.xlsx` (in `2. VARIATIONS`)
   into it and rename it `VAR-<5-digit job number><3-digit number>`:
   `VAR-26049001.xlsx`. No slash or second hyphen: every live file is the
   8-digit form, and contract admin's samples are too.
3. One row per item: Item number, Description, QTY, Unit Price (incl. GST).
   Unused item rows are deleted. A blank line is left at the end of an item's
   wording so the items sit apart in the finished document. A nil-cost item
   ends `Note: Nil Cost Variation`.
4. The template works the totals: row total = QTY × Unit Price;
   `Total this Variation Excluding GST` = sum of row totals ÷ 1.1;
   `GST Amount for this Variation` = that × 0.1;
   `This Variation Total Amount` = the two added. Each cell rounds for
   display only, so the three shown can differ by a cent from one another.
5. **Claude creates the folder and the spreadsheet** (owner sign-off,
   15 Dec 2026; `variation_folder.py`). It shows what it will create first
   and creates it on the person's yes. The spreadsheet is the job's own
   template with the items written in, laid out as staff leave it: one row
   per item, one blank row, the three totals. It stops, creating nothing,
   when:
   - the job folder is not found exactly once, or is only under `CANCELLED`;
   - the job has no `2. VARIATIONS` folder or no template in it;
   - the template is not the one the step was built on;
   - the `VAR` folder already holds a file of that name (nothing is
     overwritten, moved or deleted);
   - the reference is one of the two unsettled cases (open questions).
6. The reference comes from the job's Variations tab in OSC: a variation
   already there keeps its reference; a new one takes the next number, and
   `VAR` folders on the drive count too, flagged when OSC was not given them.
7. The wording of each item is the person's or the request's. The step
   writes what it is given.

## VR-6 Variation document

1. Copy the spreadsheet's variation area (header row to the total rows) into
   the variation's Detailed Description tab in OSC.
2. Tick the outstanding activities, then Variation Documents → Document
   Manager → Generate Document; search `variation` and pick by type:
   `Variation Template - Post Contract Variation`, `- Building Variation` or
   `- Internal Variation`.
3. Check the Word document's format, wording and spelling, then File → Save as
   Adobe PDF into the variation folder under the spreadsheet's name
   (`VAR-26049001.pdf`).
4. Drag the PDF into Variation Documents, Move Option `Move`, Attach, then
   Save & Refresh on the job. `Move` is right: the copy staff refer to is the
   one in OSC, not the one on `Z:` (contract admin, 15 Dec 2026).
5. Document Type: `Sales Docs` for a Variation or Building Variation (the
   copy issued to the client to confirm). `Executed Documents` for an
   Internal Variation: it has no signing step, so the saved copy is the final
   one (contract admin, 15 Dec 2026).
6. Later documents keep the same name with a suffix: `VAR-26049001
   COUNTERSIGNED` (the executed variation) and `VAR-26049001 CONTRACT REPORT`
   (the variation report from DataBuild). Both are after Stage 1.

## VR-7 Hand over

1. Variation and Building Variation: tick the activities up to `Send
   Variation Document to Client`, then on that activity add a message of type
   `Alert` to the staff member who sends it: subject `Variation - 001`, a
   line saying the variation is ready to be sent to the owner.
2. Internal Variation: staff are alerted too, by an OSC alert or an email, to
   the teams involved (contract admin, 15 Dec 2026).
3. Who receives an alert is case by case; a person names them. No staff name
   is kept in this repo.
4. Sending to the owner, and everything after it, is outside Stage 1.

## What Claude can do

OSC's API (checked 13 Dec 2026) can create a variation and update its fields.
It cannot add a workflow template to a variation, tick a variation activity,
generate or attach a variation document, or raise an alert on a variation
activity, and it does not list the 9.x templates. A variation created through
it would have no workflow, so VR-4, VR-6 and VR-7 stay a person's steps in
OSC, and the gate allows no variation change.

`variation_plan.py` works out VR-2, VR-3, the template names, the folder and
file names, the document type and the totals from what a person supplies, and
changes nothing. `variation_folder.py` creates the variation's folder and
spreadsheet on `Z:` (VR-5.5), the one variation write Claude makes. Any OSC
variation write needs its own owner sign-off before it is built.

## Open questions

1. **After `VAR-020`.** Owner-side references run on from `VAR-001` and
   internal ones start at `VAR-021`; the answer of 15 Dec 2026 does not say
   what a job's 21st owner-side variation takes.
2. **Sub-job file name.** The file name takes the job number; a sub-job's
   (`26020.01`) is not five digits and no sample covers it.
