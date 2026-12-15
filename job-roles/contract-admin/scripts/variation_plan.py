r"""Work out a Stage 1 variation's names and totals (rules/variation-rules.md, VR-*). Stdlib only.

    python variation_plan.py --job 26049 --kind owner --existing VAR-001 VAR-021 --topic "Change of Address"
    python variation_plan.py --job 26049 --kind internal
    python variation_plan.py --job 26049 --kind owner --construction --item 2 1650 --item 1 0

Read-only: it reads nothing from OSC or Z: and writes nothing. A person gives
the job number, the type (their call, VR-1.4), the references the job's
Variations tab already holds, and whether the job is in construction. It
prints the reference, the summary, the workflow and document templates, the
folder and file names, the OSC document type, the alert, and the totals the
spreadsheet template would show.
Anything the manual does not settle stops with the reason instead of a guess.
"""
import argparse
import re
import sys
from decimal import ROUND_HALF_UP, Decimal

OWNER, INTERNAL = "owner", "internal"
FIRST = {OWNER: 1, INTERNAL: 21}
OWNER_LAST = 20  # internal references start at 021 (VR-2.2)
REFERENCE = re.compile(r"^\s*VAR\s*-\s*(\d{3})\s*$", re.I)
VARIATIONS_FOLDER = r"ESTIMATING\1. SALES\2. VARIATIONS"
SPREADSHEET_TEMPLATE = "VARIATION TEMPLATE - COPY INTO VARIATION.xlsx"
WORKFLOW = {OWNER: "9.1 - Post Contract Variation - Initial Request",
            INTERNAL: "9.4 - Internal Variation Part 1"}
APPENDED = {OWNER: ["9.2 - Post Contract Variation - Pre Acceptance (at APPEND Pre-Signature Variation Template)",
                    "9.3 - Post Contract Variation - Post Acceptance (at APPEND Post-Signature Variation Template)"],
            INTERNAL: ["9.4 - Internal Variation Part 2 (at APPEND Internal Variation Template)"]}
DOCUMENT_TYPE = {OWNER: "Sales Docs", INTERNAL: "Executed Documents"}  # VR-6.5
ALERT = {OWNER: 'on Send Variation Document to Client, to the staff member who sends it, subject "{subject}"',
         INTERNAL: "an OSC alert or an email to the teams involved; a person names them"}  # VR-7
CENT = Decimal("0.01")


class PlanError(ValueError):
    """A reason the plan cannot be worked out, worded for the person."""


def next_reference(kind, existing=()):
    """(number, flags): one above the highest the job holds in the type's range (VR-2)."""
    if kind not in FIRST:
        raise PlanError(f"The type must be {OWNER} or {INTERNAL}, not {kind!r}.")
    flags, used = [], []
    for ref in existing:
        found = REFERENCE.match(str(ref))
        if not found:
            raise PlanError(f"\"{ref}\" is not a VAR-000 reference, so the next number cannot be worked out.")
        number = int(found.group(1))
        if str(ref).strip().upper() != f"VAR-{number:03d}":
            flags.append(f"OSC holds \"{ref}\", read as VAR-{number:03d} (VR-2.4).")
        used.append(number)
    mine = [n for n in used if (n <= OWNER_LAST) == (kind == OWNER) and n >= 1]
    number = max(mine, default=FIRST[kind] - 1) + 1
    if kind == OWNER and number > OWNER_LAST:
        raise PlanError("The job already holds VAR-020 and internal variations start at VAR-021. What an "
                        "owner-side variation takes next is not settled, so a person chooses the reference "
                        "(VR-2.5).")
    if number > 999:
        raise PlanError("The job already holds VAR-999.")
    return number, flags


def totals(items):
    """The template's totals for (qty, unit price incl. GST) rows, as its cells show them (VR-5.4).

    Each figure is rounded for display only, as Excel does: the GST is a tenth of the unrounded
    ex-GST amount and the total is the rows' sum, so $5,857.00 shows 5,324.55 + 532.45, not 532.46.
    """
    inc = sum((Decimal(str(q)) * Decimal(str(p)) for q, p in items), Decimal(0))
    ex = inc / Decimal("1.1")
    return {"excluding_gst": ex.quantize(CENT, ROUND_HALF_UP),
            "gst": (ex * Decimal("0.1")).quantize(CENT, ROUND_HALF_UP),
            "total": inc.quantize(CENT, ROUND_HALF_UP)}


def held_reference(kind, reference, existing=()):
    """(number, flags) for a variation OSC already holds under this reference (VR-2)."""
    if kind not in FIRST:
        raise PlanError(f"The type must be {OWNER} or {INTERNAL}, not {kind!r}.")
    found = REFERENCE.match(str(reference))
    if not found:
        raise PlanError(f"\"{reference}\" is not a VAR-000 reference.")
    number = int(found.group(1))
    if number < 1 or (number <= OWNER_LAST) != (kind == OWNER):
        raise PlanError(f"VAR-{number:03d} is not in the run for this type: owner-side variations are "
                        "VAR-001 to VAR-020, internal ones VAR-021 onwards (VR-2.2).")
    held = {int(m.group(1)) for m in map(REFERENCE.match, map(str, existing)) if m}
    if number not in held:
        raise PlanError(f"VAR-{number:03d} is not among the references given from OSC. Leave the reference "
                        "out for a new variation, or read the job's Variations tab again.")
    return number, []


def plan(job, kind, existing=(), topic="", construction=False, items=(), reference=""):
    job = str(job).strip()
    if not re.fullmatch(r"\d{5}", job):
        raise PlanError(f"The file name takes a 5-digit job number; \"{job}\" is not one (VR-5.2).")
    number, flags = held_reference(kind, reference, existing) if reference else next_reference(kind, existing)
    reference = f"VAR-{number:03d}"
    if kind == INTERNAL:
        word, document = "Internal Variation", "Variation Template - Internal Variation"
    elif construction:
        word, document = "Building Variation", "Variation Template - Building Variation"
    else:
        word, document = "Variation", "Variation Template - Post Contract Variation"
    topic = re.sub(r"\s+", " ", str(topic or "")).strip()
    stem = f"VAR-{job}{number:03d}"
    out = {
        "reference": reference,
        "summary": f"{word} - {number:03d}" + (f" ({topic})" if topic else ""),
        "workflow_template": WORKFLOW[kind],
        "appended_templates": "; then ".join(APPENDED[kind]),
        "document_template": document,
        "folder": rf"{VARIATIONS_FOLDER}\{reference}",
        "spreadsheet_template": SPREADSHEET_TEMPLATE,
        "spreadsheet": f"{stem}.xlsx",
        "pdf": f"{stem}.pdf",
        "osc_document": f"Document Type {DOCUMENT_TYPE[kind]}, Move Option Move",
        "alert": ALERT[kind].format(subject=f"Variation - {number:03d}"),
        "flags": flags,
    }
    if items:
        out["totals"] = totals(items)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", required=True, help="5-digit job number")
    ap.add_argument("--kind", required=True, choices=[OWNER, INTERNAL])
    ap.add_argument("--existing", nargs="*", default=[], help="references the job already holds in OSC")
    ap.add_argument("--topic", default="")
    ap.add_argument("--construction", action="store_true", help="the job is in construction")
    ap.add_argument("--item", nargs=2, action="append", default=[], metavar=("QTY", "UNIT_PRICE_INC_GST"))
    a = ap.parse_args(argv)
    try:
        result = plan(a.job, a.kind, a.existing, a.topic, a.construction, a.item)
    except PlanError as exc:
        print(f"STOP: {exc}")
        return 1
    except ArithmeticError:
        print("STOP: each --item takes two numbers, the quantity and the unit price incl. GST.")
        return 1
    for key, value in result.items():
        if key == "totals":
            for name, amount in value.items():
                print(f"{name}: ${amount:,.2f}")
        elif key == "flags":
            for flag in value:
                print(f"FLAG: {flag}")
        elif value:
            print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
