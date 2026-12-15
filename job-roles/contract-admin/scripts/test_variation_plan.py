r"""Self-test for variation_plan.py (rules/variation-rules.md, issue #127).

    python test_variation_plan.py

Synthetic values, the forms read from live records on 13 Dec 2026 and
contract admin's answers of 15 Dec 2026 (no
client, street or staff name). No OSC, no Z:.
"""
import sys
from decimal import Decimal

from variation_plan import PlanError, main, next_reference, plan, totals

FAILS = []


def check(ok, what):
    if not ok:
        FAILS.append(what)
        print(f"FAIL: {what}")


def stops(call, what):
    try:
        call()
    except PlanError:
        return
    check(False, what)


def run():
    # VR-2: first numbers, onwards, the two ranges kept apart, gaps not filled
    check(next_reference("owner")[0] == 1, "first owner variation is 001")
    check(next_reference("internal")[0] == 21, "first internal variation is 021")
    live = ["VAR-022", "VAR - 021", "VAR-001", "VAR-002"]  # one job's references as OSC holds them
    n, flags = next_reference("owner", live)
    check(n == 3 and len(flags) == 1 and "VAR - 021" in flags[0], "owner: 003, the spaced reference flagged")
    check(next_reference("internal", live)[0] == 23, "internal: 023")
    check(next_reference("internal", ["VAR-021", "VAR-024"])[0] == 25, "a gap is not filled")
    check(next_reference("owner", ["var-004"])[0] == 5, "case does not matter")
    stops(lambda: next_reference("owner", [f"VAR-{i:03d}" for i in range(1, 21)]), "owner past 020 stops")
    stops(lambda: next_reference("owner", ["VAR-1"]), "a malformed reference stops")
    stops(lambda: next_reference("client"), "an unknown type stops")

    # VR-3 to VR-6: wording and names per type
    p = plan("26049", "owner", topic=" Change of  Address ")
    check(p["reference"] == "VAR-001" and p["summary"] == "Variation - 001 (Change of Address)", "owner summary")
    check(p["workflow_template"].startswith("9.1 ") and p["appended_templates"].startswith("9.2 ")
          and "; then 9.3 " in p["appended_templates"], "owner workflow 9.1, 9.2, 9.3")
    check(p["document_template"] == "Variation Template - Post Contract Variation", "owner document template")
    check(p["folder"] == r"ESTIMATING\1. SALES\2. VARIATIONS\VAR-001", "folder")
    check(p["spreadsheet"] == "VAR-26049001.xlsx" and p["pdf"] == "VAR-26049001.pdf", "file names")
    check('subject "Variation - 001"' in p["alert"] and not p["flags"] and "totals" not in p, "alert, no flags")
    check(p["osc_document"] == "Document Type Sales Docs, Move Option Move", "owner document type")

    p = plan("26049", "owner", ["VAR-001"], construction=True)
    check(p["summary"] == "Building Variation - 002", "building summary, no topic")
    check(p["document_template"].endswith("Building Variation") and p["workflow_template"].startswith("9.1 "),
          "building templates")
    check(not p["flags"] and "Sales Docs" in p["osc_document"] and "9.3 " in p["appended_templates"],
          "building: wording kept without a flag (contract admin, 15 Dec 2026), owner-side documents")

    p = plan("26035", "internal", ["VAR-021", "VAR-001"], topic="ENERGY", construction=True)
    check(p["summary"] == "Internal Variation - 022 (ENERGY)" and p["spreadsheet"] == "VAR-26035022.xlsx",
          "internal summary and file")
    check(p["workflow_template"].startswith("9.4 - Internal Variation Part 1")
          and p["appended_templates"].startswith("9.4 - Internal Variation Part 2"), "internal workflow, parts 1 and 2")
    check(p["osc_document"] == "Document Type Executed Documents, Move Option Move"
          and "teams involved" in p["alert"], "internal: Executed Documents, staff alerted")
    check(p["document_template"].endswith("Internal Variation"), "internal document template")

    stops(lambda: plan("26020.01", "owner"), "a sub-job number stops")
    stops(lambda: plan("2604", "owner"), "a 4-digit job number stops")

    # VR-5.4: the template's formulas
    check(totals([]) == {"excluding_gst": Decimal("0.00"), "gst": Decimal("0.00"), "total": Decimal("0.00")},
          "nil cost")
    t = totals([(2, "1650"), (1, 0), ("1", "2557.00")])
    check(t == {"excluding_gst": Decimal("5324.55"), "gst": Decimal("532.45"), "total": Decimal("5857.00")},
          f"totals {t}")
    check(plan("26049", "owner", items=[(1, 1100)])["totals"]["excluding_gst"] == Decimal("1000.00"), "plan totals")

    # a variation OSC already holds keeps its reference
    p = plan("26049", "owner", ["VAR-001", "VAR-002", "VAR-021"], reference="var-002")
    check(p["reference"] == "VAR-002" and p["spreadsheet"] == "VAR-26049002.xlsx", "held reference kept")
    stops(lambda: plan("26049", "owner", ["VAR-001"], reference="VAR-002"), "a reference OSC does not hold stops")
    stops(lambda: plan("26049", "owner", ["VAR-021"], reference="VAR-021"), "an internal number for an owner type stops")
    stops(lambda: plan("26049", "internal", ["VAR-001"], reference="VAR-001"), "an owner number for an internal type stops")

    # the command line
    check(main(["--job", "26049", "--kind", "owner", "--existing", "VAR-001", "--item", "1", "110"]) == 0, "cli ok")
    check(main(["--job", "26049", "--kind", "owner", "--existing", "VAR-020"]) == 1, "cli stop")
    check(main(["--job", "26049", "--kind", "owner", "--item", "1", "abc"]) == 1, "cli bad price stops")


if __name__ == "__main__":
    run()
    print("FAIL" if FAILS else "PASS: variation plan")
    sys.exit(1 if FAILS else 0)
