r"""Self-test for variation_folder.py (rules/variation-rules.md VR-5, issue #127).

    python test_variation_folder.py

Synthetic values only. Builds a stand-in spreadsheet template with the live
template's rows, formulas and merged cells, and a throwaway projects tree (short names: the share's path is long)
under runtime\contract-admin\state\ (git-ignored, on Z:), removed at the end.
Nothing under Z:\PROJECTS is read or written.
"""
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import probe_job
import variation_folder as vf
from variation_plan import PlanError, SPREADSHEET_TEMPLATE, VARIATIONS_FOLDER

SCRATCH = vf.HERE.parents[2] / "runtime" / "contract-admin" / "state" / "tvf"
FAILS = []
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def check(ok, what):
    if not ok:
        FAILS.append(what)
        print(f"FAIL: {what}")


def stops(call, what, words=""):
    try:
        call()
    except PlanError as exc:
        check(words in str(exc), f"{what}: wrong reason ({exc})")
        return
    check(False, what)


def template(first_total="SUM(F3:F7)/1.1"):
    def item(r, n):
        return (f'<row r="{r}" spans="2:6" ht="16.5"><c r="B{r}" s="2"><v>{n}</v></c><c r="C{r}" s="7"/>'
                f'<c r="D{r}" s="2"><v>1</v></c><c r="E{r}" s="10"><v>0</v></c>'
                f'<c r="F{r}" s="10"><f>D{r}*E{r}</f><v>0</v></c></row>')

    def total(r, text, formula):
        return (f'<row r="{r}" spans="2:6" ht="16.5"><c r="B{r}" s="4"/><c r="C{r}" s="8" t="s"><v>{text}</v></c>'
                f'<c r="D{r}" s="9"/><c r="E{r}" s="5"/><c r="F{r}" s="11"><f>{formula}</f><v>0</v></c></row>')

    sheet = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet {NS}><dimension ref="B2:F10"/>'
             '<sheetData><row r="2" spans="2:6" ht="36" customHeight="1"><c r="B2" s="1" t="s"><v>0</v></c></row>'
             + item(3, 1) + item(4, 2) + item(5, 3)
             + '<row r="6" spans="2:6" ht="16.5"><c r="B6" s="2"/><c r="C6" s="7"/></row>'
             + '<row r="7" spans="2:6" ht="16.5"><c r="B7" s="4"/><c r="F7" s="4"/></row>'
             + total(8, 1, first_total) + total(9, 2, "F8*0.1") + total(10, 3, "SUM(F8:F9)")
             + '</sheetData><mergeCells count="3"><mergeCell ref="C8:D8"/><mergeCell ref="C9:D9"/>'
             '<mergeCell ref="C10:D10"/></mergeCells></worksheet>')
    parts = {
        "[Content_Types].xml": '<Types><Override PartName="/xl/workbook.xml" ContentType="w"/>'
                               '<Override PartName="/xl/calcChain.xml" ContentType="c"/></Types>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                                      '<Relationship Id="rId5" Type="x/calcChain" Target="calcChain.xml"/>'
                                      '</Relationships>',
        "xl/workbook.xml": f'<workbook {NS}><sheets><sheet name="Sheet1" sheetId="1"/></sheets>'
                           '<calcPr calcId="152511"/></workbook>',
        "xl/sharedStrings.xml": f'<sst {NS}><si><t>Item</t></si></sst>',
        "xl/calcChain.xml": f'<calcChain {NS}><c r="F3" i="1"/></calcChain>',
        "xl/worksheets/sheet1.xml": sheet,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return buffer.getvalue()


def job_folder(name, with_template=True, data=None):
    variations = SCRATCH / "P" / "S" / name / VARIATIONS_FOLDER
    variations.mkdir(parents=True)
    if with_template:
        (variations / SPREADSHEET_TEMPLATE).write_bytes(data or template())
    return variations


def sheet_of(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    return z, z.read("xl/worksheets/sheet1.xml").decode("utf-8")


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


ITEMS = [{"description": "Provide a wider entry door & frame <as marked>.\r\n\r\nNote: Nil Cost Variation"},
         {"description": "Second item", "qty": 2, "unit_price": 1650},
         {"description": "Credit for the item removed", "unit_price": "-550.00"},
         {"description": "Fourth item, one more than the template's three rows", "qty": 1, "unit_price": 0}]


def run():
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    probe_job.PROJECTS = SCRATCH / "P"
    log = SCRATCH / "log.jsonl"

    # the spreadsheet itself: four items (the template has three rows), then one item
    data = vf.build_xlsx(template(), vf.read_items(ITEMS))
    z, sheet = sheet_of(data)
    check(re.findall(r'<row r="(\d+)"', sheet) == [str(r) for r in range(2, 11)], "4 items: rows 2 to 10")
    check('<dimension ref="B2:F10"/>' in sheet and sheet.count("<mergeCell ") == 3
          and '<mergeCell ref="C8:D8"/>' in sheet and '<mergeCell ref="C10:D10"/>' in sheet, "4 items: totals merged")
    check("<f>SUM(F3:F7)/1.1</f>" in sheet and "<f>F8*0.1</f>" in sheet and "<f>SUM(F8:F9)</f>" in sheet,
          "4 items: total formulas cover the item rows and the blank row")
    check("wider entry door &amp; frame &lt;as marked&gt;.\n\nNote: Nil Cost Variation</t>" in sheet,
          "wording kept, escaped, line breaks as typed")
    check('<c r="D4" s="2"><v>2</v></c><c r="E4" s="10"><v>1650</v></c><c r="F4" s="10"><f>D4*E4</f><v>3300</v></c>'
          in sheet and '<c r="E5" s="10"><v>-550</v></c>' in sheet and '<c r="B6" s="2"><v>4</v></c>' in sheet,
          "quantities, prices, a credit and the item numbers")
    check('<row r="3" ht="49.5" spans="2:6">' in sheet and '<row r="7" spans="2:6" ht="16.5"><c r="B7" s="4"/>' in sheet,
          "row height for three lines; the blank row is the template's")
    check('<f>SUM(F3:F7)/1.1</f><v>2500.0' in sheet or '<f>SUM(F3:F7)/1.1</f><v>2499.99' in sheet, "cached total")
    names = z.namelist()
    check("xl/calcChain.xml" not in names and b"calcChain" not in z.read("[Content_Types].xml")
          and b"calcChain" not in z.read("xl/_rels/workbook.xml.rels"), "the formula list is left for Excel to rebuild")
    check(b'fullCalcOnLoad="1"' in z.read("xl/workbook.xml") and z.testzip() is None, "Excel works the totals on opening")

    _, sheet = sheet_of(vf.build_xlsx(template(), vf.read_items(ITEMS[:1])))
    check(re.findall(r'<row r="(\d+)"', sheet) == ["2", "3", "4", "5", "6", "7"] and "<f>SUM(F3:F4)/1.1</f>" in sheet
          and '<dimension ref="B2:F7"/>' in sheet and '<mergeCell ref="C5:D5"/>' in sheet,
          "1 item: the unused rows are gone")
    long_line = "word " * 30  # 150 characters: four lines at 48 to a line
    check(vf.row_height(long_line.strip()) == 4 * 16.5 and vf.row_height("a\n\nb") == 3 * 16.5, "row heights")

    stops(lambda: vf.build_xlsx(template("SUM(F3:F6)/1.1"), vf.read_items(ITEMS)), "a changed template stops", "F8")
    stops(lambda: vf.build_xlsx(b"not a spreadsheet", vf.read_items(ITEMS)), "an unreadable template stops")
    stops(lambda: vf.read_items([]), "no items stops")
    stops(lambda: vf.read_items([{"description": " "}]), "an empty description stops")
    stops(lambda: vf.read_items([{"description": "x", "price": 5}]), "an unknown key stops")
    stops(lambda: vf.read_items([{"description": "x", "qty": "two"}]), "a qty that is not a number stops")
    stops(lambda: vf.read_items([{"description": "x", "qty": 0}]), "a zero qty stops")

    # a new variation: the preview writes nothing; the write makes the folder and the file
    variations = job_folder("26901 - LOT 1 SAMPLE ROAD")
    (variations / "VAR-001").mkdir()
    before = tree(SCRATCH)
    prep = vf.prepare("26901", "owner", ["VAR-001", "VAR-021"], ITEMS, topic="DOOR")
    check(tree(SCRATCH) == before, "prepare writes nothing")
    check(prep["plan"]["reference"] == "VAR-002" and prep["target"] == variations / "VAR-002" / "VAR-26901002.xlsx"
          and not prep["flags"], "new owner variation: VAR-002, no flags")
    check("Would create" in vf.report(prep, False) and "Nothing was created" in vf.report(prep, False), "preview text")
    target = vf.write(prep, log)
    check(target.read_bytes() == prep["data"] and tree(variations / "VAR-002") == ["VAR-26901002.xlsx"],
          "written: the one file, nothing else")
    check(json.loads(log.read_text(encoding="utf-8"))["folder_created"] is True, "logged")
    check("Created" in vf.report(prep, True) and "Sales Docs" in vf.report(prep, True), "after-write text")
    stops(lambda: vf.write(prep, log), "a second write does not overwrite", "Nothing was left")
    check(target.read_bytes() == prep["data"] and tree(variations / "VAR-002") == ["VAR-26901002.xlsx"],
          "the first file is untouched, no ~saving file left")

    # numbering: the drive's folders count; an OSC-held variation keeps its reference
    prep = vf.prepare("26901", "owner", ["VAR-001"], ITEMS)
    check(prep["plan"]["reference"] == "VAR-003" and any("VAR-002" in f for f in prep["flags"]),
          "a VAR folder OSC was not given is counted and flagged")
    prep = vf.prepare("26901", "internal", ["VAR-001", "VAR-021"], ITEMS, reference="VAR-021")
    check(prep["target"].name == "VAR-26901021.xlsx" and "Executed Documents" in vf.report(prep, True),
          "internal variation already in OSC: its own reference")
    prep = vf.prepare("26901", "owner", ["VAR-001"], ITEMS, reference="VAR-001")
    check(any("already there" in f for f in prep["flags"]), "an existing empty VAR folder is used, flagged")
    vf.write(prep, log)
    check(tree(variations / "VAR-001") == ["VAR-26901001.xlsx"], "written into the existing folder")
    stops(lambda: vf.prepare("26901", "owner", ["VAR-001"], ITEMS, reference="VAR-001"),
          "a spreadsheet already there stops", "Nothing is overwritten")
    (variations / "VAR-004").mkdir()
    (variations / "VAR-004" / "VAR-26901004.pdf").write_bytes(b"pdf")
    stops(lambda: vf.prepare("26901", "owner", ["VAR-001", "VAR-004"], ITEMS, reference="VAR-004"),
          "a PDF of that name already there stops", "VAR-26901004.pdf")
    stops(lambda: vf.prepare("26901", "owner", ["VAR-001"], ITEMS, reference="VAR-009"),
          "a reference OSC does not hold stops", "not among")

    # a failed save leaves nothing behind
    prep = vf.prepare("26901", "owner", ["VAR-001", "VAR-004"], ITEMS)
    real = vf.os.rename
    vf.os.rename = lambda *a: (_ for _ in ()).throw(OSError("in use"))
    try:
        stops(lambda: vf.write(prep, log), "a failed save stops", "Nothing was left")
    finally:
        vf.os.rename = real
    check(not prep["folder"].exists(), "a failed save: the new folder and the part-saved file are taken back")

    # the job folder
    job_folder("26902 - LOT 2 SAMPLE ROAD", with_template=False)
    stops(lambda: vf.prepare("26902", "owner", [], ITEMS), "no template in the job stops", "master job folder")
    (SCRATCH / "P" / "S" / "26903 - LOT 3 SAMPLE ROAD").mkdir()
    stops(lambda: vf.prepare("26903", "owner", [], ITEMS), "no 2. VARIATIONS folder stops", "2. VARIATIONS")
    stops(lambda: vf.prepare("26999", "owner", [], ITEMS), "an unknown job stops", "no job folders")
    job_folder("26904 - LOT 4 SAMPLE ROAD")
    (SCRATCH / "P" / "O" / "26904 - LOT 4 SAMPLE ROAD").mkdir(parents=True)
    stops(lambda: vf.prepare("26904", "owner", [], ITEMS), "two folders for one job stops", "Found 2")
    (SCRATCH / "P" / "S" / "CANCELLED" / "26905 - LOT 5 SAMPLE ROAD").mkdir(parents=True)
    stops(lambda: vf.prepare("26905", "owner", [], ITEMS), "a cancelled job stops", "CANCELLED")
    job_folder("12345 - LOT 26906 SAMPLE ROAD")
    stops(lambda: vf.prepare("26906", "owner", [], ITEMS), "a lot number is not a job number", "no job folders")
    stops(lambda: vf.prepare("26020.01", "owner", [], ITEMS), "a sub-job number stops", "5-digit")
    job_folder("26907 - LOT 7 SAMPLE ROAD", data=template("SUM(F3:F6)/1.1"))
    stops(lambda: vf.prepare("26907", "owner", [], ITEMS), "a job with a changed template stops", "not the template")

    # the command line
    items = SCRATCH / "items.json"
    items.write_text(json.dumps(ITEMS), encoding="utf-8")
    vf.LOG = log
    job_folder("26908 - LOT 8 SAMPLE ROAD")
    args = ["--job", "26908", "--kind", "owner", "--osc-references", "--items", str(items)]
    folder = SCRATCH / "P" / "S" / "26908 - LOT 8 SAMPLE ROAD" / VARIATIONS_FOLDER
    check(vf.main(args) == 0 and not (folder / "VAR-001").exists(), "cli preview creates nothing")
    check(vf.main(args + ["--write"]) == 0 and (folder / "VAR-001" / "VAR-26908001.xlsx").is_file(), "cli write")
    check(vf.main(args + ["--write", "--reference", "VAR-001"]) == 1, "cli stop")
    check(vf.main(args[:-1] + [str(SCRATCH / "missing.json")]) == 1, "cli missing items file stops")

    shutil.rmtree(SCRATCH)


if __name__ == "__main__":
    run()
    print("FAIL" if FAILS else "PASS: variation folder")
    sys.exit(1 if FAILS else 0)
