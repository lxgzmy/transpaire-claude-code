# Variation Rules — Variation Stage 1

Transcribed from `CREATING A VARIATION - STAGE 1.pdf` (issue #127; see
`../reference/README.md`). Screenshots and the manual's client example stay in
the source; only the decision rules live here. Each rule is written to be
testable; the ones a script can decide are in `../scripts/variation_plan.py`
(`test_variation_plan.py`).

**Checked 13 Dec 2026** against the production OnSite Companion (read-only: 26
variations on 7 jobs, their activities and documents, the reason and approval
lists) and 21 jobs' `2. VARIATIONS` folders on `Z:`. Where the live record
differs from the manual, the rule says so and the point is listed under
[Open questions](#open-questions). Pending business review.

Stage 1 ends when the variation document is ready for a staff member to send
to the owner. Claude sends nothing to an owner.

## VR-1 Variation type

1. **Post Contract Variation / Building Variation**: a change the owner must
   acknowledge. References run `VAR-001`, `VAR-002` onwards.
2. **Internal Variation**: an amendment only staff need to know about.
   References run `VAR-021`, `VAR-022` onwards.
3. Which type a request is, is a person's call. A variation raised for the
   owner while the job is in construction is a Building Variation (VR-3.2).

## VR-2 Reference

1. The reference is `VAR-` plus three digits (`VAR-001`), no spaces.
2. The next reference is one above the highest the job already holds in that
   type's range (001–020 owner, 021 up internal), read from the job's
   Variations tab in OSC. A gap is not filled.
3. A reference OSC holds in another form (one live record reads `VAR - 021`)
   counts as its number and is flagged.
4. The manual does not say what follows `VAR-020` for an owner variation. The
   script stops there for a person.

## VR-3 Variation Summary

1. Owner variation, post contract: `Variation - 001 (Topic)`.
2. Owner variation, raised in construction: `Building Variation - 001 (Topic)`.
3. Internal: `Internal Variation - 021 (Topic)`.
4. The number is the reference's. Live records use a plain hyphen, and the
   topic is often in capitals or left out (15 of 26 have none); the script
   keeps the topic as given and leaves it out when none is given.

## VR-4 OSC variation record

1. Job → Variations tab → Add. Reference per VR-2, Variation Summary per VR-3.
2. Start Date is the day it is raised; Approval stays `Pending`; Reason stays
   the default `VO - Variation Order` (all 26 live records). Costs stay $0.00
   at this point.
3. Workflow Template (pencil icon → Workflow Template Selector):
   owner variation → `9.1 - Post Contract Variation - Initial Request`;
   internal → `9.4 - Internal Variation Part 1`. Only the first template is
   added now; the workflow prompts for the others.
4. Activities are completed top down from the Completion cell, each `Ok` or
   `N/A`; an activity's questions are answered `Comp` or `N/A`.
5. When 9.1 reaches `APPEND Pre-Signature Variation Template`: Add Workflow →
   Insert Workflow Template (Link Pred's) → Link Pred's →
   `9.2 - Post Contract Variation - Pre Acceptance`.

## VR-5 Variation folder and spreadsheet (`Z:`)

1. Folder: `Z:\PROJECTS\<REGION>\<job>\ESTIMATING\1. SALES\2. VARIATIONS\VAR-001\`,
   named as the reference. It holds the variation's email correspondence and
   its Excel file.
2. Copy `VARIATION TEMPLATE - COPY INTO VARIATION.xlsx` (in `2. VARIATIONS`)
   into it and rename it `VAR-<5-digit job number><3-digit number>`:
   `VAR-26049001.xlsx`. The manual also writes this `VAR-26049/001`; a file
   name cannot hold the slash, and every live file is the 8-digit form.
3. One row per item: Item number, Description, QTY, Unit Price (incl. GST).
   Unused item rows are deleted. A blank line is left at the end of an item's
   wording so the items sit apart in the finished document. A nil-cost item
   ends `Note: Nil Cost Variation`.
4. The template works the totals: row total = QTY × Unit Price;
   `Total this Variation Excluding GST` = sum of row totals ÷ 1.1;
   `GST Amount for this Variation` = that × 0.1;
   `This Variation Total Amount` = the two added.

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
4. Drag the PDF into Variation Documents: Document Type `Sales Docs`, Move
   Option `Move`, Attach. Then Save & Refresh on the job.

## VR-7 Hand over to send

1. Tick the activities up to `Send Variation Document to Client`.
2. On that activity add a message of type `Alert` to the staff member who
   sends it: subject `Variation - 001`, a line saying the variation is ready
   to be sent to the owner.
3. Who receives the alert is not fixed by the manual; a person names them.
4. Sending to the owner, and everything after it, is outside Stage 1.

## What Claude can do

OSC's API (checked 13 Dec 2026) can create a variation and update its fields.
It cannot add a workflow template to a variation, tick a variation activity,
generate or attach a variation document, or raise an alert on a variation
activity, and it does not list the 9.x templates. A variation created through
it would have no workflow, so VR-4, VR-6 and VR-7 stay a person's steps in
OSC, and the gate allows no variation change.

`variation_plan.py` works out VR-2, VR-3, the template names, the folder and
file names and the totals from what a person supplies, and changes nothing.
Creating the folder or the spreadsheet on `Z:`, or any OSC variation write,
needs its own owner sign-off before it is built.

## Open questions

1. **Building Variation wording (VR-3.2).** None of the 26 live summaries uses
   it, on construction jobs included. Is it still wanted?
2. **PDF after attaching (VR-6.4).** The manual's `Move` leaves only the Excel
   file in the folder; all 16 `VAR-001` folders checked hold the PDF as well.
   Copy, or a signed copy saved back?
3. **Internal variation document type.** The one internal variation's
   document checked sits under `Executed Documents`, not `Sales Docs`.
4. **Internal workflow.** The manual covers 9.1/9.2 step by step; 9.4 Part 1
   on a live record reads: Create Variation within Spreadsheet Template, Save
   Internal Variation to OSC, Approve Variation within OSC, APPEND Internal
   Variation Template. No alert step is described for it.
5. **After `VAR-020`** for an owner variation (VR-2.4), and the file name for
   a sub-job (`26020.01`), which is not five digits.
