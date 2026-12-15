---
name: ca-variation
description: >
  Contract Admin: raise a Stage 1 variation's folder and filled spreadsheet in
  the job folder. Use when the user invokes /ca-variation, or asks to raise,
  start or set up a variation, building variation or internal variation for a
  job, or to make the variation spreadsheet (VAR-001, VAR-021 ...). Reads the
  job and its existing variations from OnSite Companion (read-only), works out
  the reference, summary and file names, shows what it will create, and on the
  person's yes creates the VAR folder and spreadsheet in the job's
  2. VARIATIONS folder on Z:. Never overwrites anything, never changes OnSite
  Companion, never sends anything to an owner.
---

# Variation Stage 1: folder and spreadsheet

Rules: `job-roles/contract-admin/rules/variation-rules.md` (`VR-*`). Read it
once before the first run of a session. The script does the deciding and the
writing; you gather what it needs, show the person its preview, and run it
again on their yes.

**What this does:** creates `VAR-00X\VAR-<job>00X.xlsx` in the job's
`ESTIMATING\1. SALES\2. VARIATIONS` (owner sign-off, 15 Dec 2026).

**What stays the person's** (OnSite Companion's API cannot do it): the
variation record's workflow template, ticking activities, pasting the
description, generating and attaching the document, the alert, and sending to
the owner. Make no OnSite Companion change for a variation.

## 1. What you need from the person

Ask only for what is missing, in one message:

- **Job number** (5 digits).
- **Type**: a Variation or Building Variation (the owner acknowledges it), or
  an Internal Variation (staff only). This is the person's call. Never pick it
  for them.
- **Items**: for each, the wording, the quantity (default 1) and the unit
  price including GST (default $0.00). A nil-cost item ends
  `Note: Nil Cost Variation`.
- **Topic** for the summary, if they want one (for example `SOLAR`).

Use the person's or the request's wording for each item. If you had to word
an item yourself, say so beside it in the preview so they can correct it.
`job-roles/contract-admin/scripts/variation_list.py --region <NSW|QLD>
--search "<request>"` shows the Standard Variation wording as a help; the
choice of row is the person's.

## 2. Read OnSite Companion (read-only)

With `osc_get` (see the `osc-api` skill):

1. The job: `/api/Jobs`, filter `contractNumber eq '<job>'`,
   `odata_filter {"shouldShowMyJobsOnly": false}`. Take `jobID` and
   `workflowStatusName`.
2. Its variations: `/api/Jobs/<jobID>/Variations`, select
   `reference,summary`. Every `reference` goes to the script as given.

Then:

- Status `4. Construction` and an owner-side type: it is a **Building
  Variation**. Tell the person and pass `--construction`.
- If the person says the variation is already in OnSite Companion, or one of
  the summaries is plainly this variation, pass its reference with
  `--reference`. Otherwise leave it out and the next number is used.
- If OnSite Companion cannot be read, stop and say so. Do not guess the
  references.

## 3. Preview

Write the items to
`runtime\contract-admin\state\variations\<job>-<yyyymmdd-hhmm>.json`:

```json
[{"description": "Wording of item 1.\n\nNote: Nil Cost Variation", "qty": 1, "unit_price": 0}]
```

Run from `job-roles\contract-admin\scripts`:

```
python variation_folder.py --job <job> --kind <owner|internal> --osc-references <ref> <ref> ... --items <file> [--topic "<TOPIC>"] [--construction] [--reference VAR-00X]
```

`--osc-references` is always given, with nothing after it when the job has no
variations.

Show the person, in plain words: the job folder, the reference and summary,
the full path it will create, every item's full wording with quantity and
price, the three totals, and every `FLAG` line. Then ask once: create it?

## 4. Create

Only on the person's plain yes, run the same command with `--write`. Any
change they ask for means a new preview first.

Then tell them the file is created, with its path, and list what is left for
them in OnSite Companion, using the values the script prints: Reference,
Variation Summary, the workflow template to add, the document template, the
PDF name, the document type and Move, and the alert.

## When it stops

A `STOP:` line means nothing was created. Give the person the reason as
written and what they can do. Do not work around it: never create the folder,
copy the template or edit a spreadsheet by hand or with another tool. The
usual stops:

- the spreadsheet is already there: the person edits that file;
- the job's template is missing or not the usual one: the person raises this
  spreadsheet;
- the job folder is not found once, or is cancelled;
- past `VAR-020` on the owner side, or a sub-job number: not settled with
  contract admin yet, so the person chooses.
