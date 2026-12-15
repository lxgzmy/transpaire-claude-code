r"""Create a variation's folder and filled spreadsheet in the job folder (VR-5). Stdlib only.

    python variation_folder.py --job 26049 --kind owner --osc-references VAR-001 --items items.json
    python variation_folder.py --job 26049 --kind owner --osc-references VAR-001 VAR-002 --reference VAR-002 --items items.json --write

Without --write it only shows what it would create. With --write it makes
`<job>\ESTIMATING\1. SALES\2. VARIATIONS\VAR-00X\VAR-<job>00X.xlsx` from the
job's own `VARIATION TEMPLATE - COPY INTO VARIATION.xlsx` (owner sign-off,
15 Dec 2026). It never overwrites or moves anything, changes nothing in OSC,
and stops with the reason where a rule is not settled.

--osc-references  every reference on the job's Variations tab in OSC (none: give the flag alone).
--reference       the variation is already in OSC under this reference; without it the next
                  number is worked out from OSC's references and the VAR folders on the drive.
--items           a JSON list: [{"description": "...", "qty": 1, "unit_price": 0}, ...];
                  unit_price includes GST; qty and unit_price default to 1 and 0.

The wording of each item is the person's or the request's; this writes what it is given.
"""
import argparse
import getpass
import io
import json
import math
import os
import re
import sys
import zipfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.sax.saxutils import escape

import probe_job
from variation_plan import INTERNAL, OWNER, REFERENCE, SPREADSHEET_TEMPLATE, VARIATIONS_FOLDER, PlanError, plan

HERE = Path(__file__).resolve().parent
LOG = HERE.parents[2] / "runtime" / "contract-admin" / "logs" / "variation-folder.jsonl"
SHEET, WORKBOOK, CALC_CHAIN = "xl/worksheets/sheet1.xml", "xl/workbook.xml", "xl/calcChain.xml"
MAX_ITEMS = 50
LINE_HEIGHT = 16.5
# Characters a line of the Description column holds before it wraps. Counted at 48, the height is
# never under the one Excel gave the same wording on 283 item rows of live variations (15 Dec 2026;
# at 50 one row was a line short), so no wording is cut off, and the spare line on about a third of
# rows is the space VR-5.3 asks for between items.
WRAP = 48
FORMULAS = {"F3": "D3*E3", "F8": "SUM(F3:F7)/1.1", "F9": "F8*0.1", "F10": "SUM(F8:F9)"}
ILLEGAL_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


class TemplateError(PlanError):
    """The job's spreadsheet template is not the one this was built on."""


def read_items(source):
    """[(description, qty, unit price incl. GST)] from the JSON list, checked."""
    if not isinstance(source, list) or not source:
        raise PlanError("The items file must be a list with at least one item.")
    if len(source) > MAX_ITEMS:
        raise PlanError(f"A variation spreadsheet takes at most {MAX_ITEMS} items here.")
    items = []
    for n, item in enumerate(source, 1):
        if not isinstance(item, dict) or set(item) - {"description", "qty", "unit_price"}:
            raise PlanError(f"Item {n}: give description, qty and unit_price, and nothing else.")
        text = ILLEGAL_XML.sub("", str(item.get("description") or "")).replace("\r\n", "\n").replace("\r", "\n")
        text = "\n".join(line.rstrip() for line in text.strip().split("\n"))
        if not text:
            raise PlanError(f"Item {n} has no description.")
        try:
            qty, price = Decimal(str(item.get("qty", 1))), Decimal(str(item.get("unit_price", 0)))
        except InvalidOperation:
            raise PlanError(f"Item {n}: qty and unit_price must be numbers.") from None
        if not (qty.is_finite() and price.is_finite()) or qty <= 0:
            raise PlanError(f"Item {n}: qty must be above zero, and both must be plain numbers.")
        items.append((text, qty, price))
    return items


def row_height(text):
    lines = sum(max(1, math.ceil(len(line) / WRAP)) for line in text.split("\n"))
    return lines * LINE_HEIGHT


def _renumber(row_xml, old, new):
    return re.sub(r'\br="([A-Z]*)%d"' % old, lambda m: f'r="{m.group(1)}{new}"', row_xml)


def _set_formula(row_xml, cell, formula, value):
    out, n = re.subn(r'(<c r="%s"[^>]*>)<f>[^<]*</f><v>[^<]*</v></c>' % cell,
                     lambda m: f"{m.group(1)}<f>{formula}</f><v>{value}</v></c>", row_xml)
    if n != 1:
        raise TemplateError(f"cell {cell} is not the formula cell it was")
    return out


def _num(value):
    return format(value.normalize(), "f") if isinstance(value, Decimal) else repr(value)


def build_xlsx(template, items):
    """The template's bytes with the items written in, as the bytes of the new spreadsheet.

    The layout staff leave: the header row, one row per item, one blank row, the three total rows.
    Every style, width and print setting is the template's own.
    """
    try:
        zin = zipfile.ZipFile(io.BytesIO(template))
        sheet = zin.read(SHEET).decode("utf-8")
        workbook = zin.read(WORKBOOK).decode("utf-8")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as exc:
        raise TemplateError(f"it could not be read as a spreadsheet ({exc})") from None
    rows = {int(m.group(1)): m.group(0) for m in re.finditer(r'<row r="(\d+)".*?</row>', sheet, re.S)}
    if sorted(rows) != list(range(2, 11)):
        raise TemplateError("its rows are not the header, three items, two blank rows and three totals")
    for cell, formula in FORMULAS.items():
        if f'<f>{formula}</f>' not in rows[int(cell[1:])]:
            raise TemplateError(f"cell {cell} does not hold ={formula}")
    merges = re.search(r"<mergeCells[^>]*>.*?</mergeCells>", sheet, re.S)
    if not merges or sorted(re.findall(r'ref="([^"]+)"', merges.group(0))) != ["C10:D10", "C8:D8", "C9:D9"]:
        raise TemplateError("its merged cells are not the three total labels")
    if not re.fullmatch(r'<row r="3"[^>]*>(<c r="[B-F]3"[^>]*?(/>|>.*?</c>)){5}</row>', rows[3], re.S):
        raise TemplateError("its first item row is not five cells, B to F")
    style = dict(re.findall(r'<c r="([B-F])3" s="(\d+)"', rows[3]))
    if len(style) != 5:
        raise TemplateError("its first item row has a cell without a style")
    head = re.match(r"<row [^>]*>", rows[3]).group(0)
    head = re.sub(r'\s(ht|customHeight)="[^"]*"', "", head)

    out, inc = [rows[2]], Decimal(0)
    for n, (text, qty, price) in enumerate(items, 1):
        r = 2 + n
        line = qty * price
        inc += line
        out.append(
            re.sub(r'r="3"', f'r="{r}" ht="{_num(Decimal(str(row_height(text))))}"', head, count=1)
            + f'<c r="B{r}" s="{style["B"]}"><v>{n}</v></c>'
            + f'<c r="C{r}" s="{style["C"]}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'
            + f'<c r="D{r}" s="{style["D"]}"><v>{_num(qty)}</v></c>'
            + f'<c r="E{r}" s="{style["E"]}"><v>{_num(price)}</v></c>'
            + f'<c r="F{r}" s="{style["F"]}"><f>D{r}*E{r}</f><v>{_num(line)}</v></c></row>')
    blank = 3 + len(items)
    first, last = blank + 1, blank + 3
    ex = float(inc) / 1.1
    out.append(_renumber(rows[7], 7, blank))
    out.append(_set_formula(_renumber(rows[8], 8, first), f"F{first}", f"SUM(F3:F{blank})/1.1", _num(ex)))
    out.append(_set_formula(_renumber(rows[9], 9, first + 1), f"F{first + 1}", f"F{first}*0.1", _num(ex * 0.1)))
    out.append(_set_formula(_renumber(rows[10], 10, last), f"F{last}", f"SUM(F{first}:F{first + 1})",
                            _num(ex + ex * 0.1)))

    start, end = sheet.index(rows[2]), sheet.index(rows[10]) + len(rows[10])
    sheet = sheet[:start] + "".join(out) + sheet[end:]
    sheet = sheet.replace(merges.group(0), '<mergeCells count="3">' + "".join(
        f'<mergeCell ref="C{r}:D{r}"/>' for r in range(first, last + 1)) + "</mergeCells>")
    sheet, n = re.subn(r'<dimension ref="[^"]*"/>', f'<dimension ref="B2:F{last}"/>', sheet)
    if n != 1:
        raise TemplateError("it has no sheet dimension")
    # Excel works every total again when the file is opened; the list of formula cells is rebuilt by it.
    workbook, n = re.subn(r"<calcPr\b([^>]*?)/>", lambda m: f'<calcPr{m.group(1)} fullCalcOnLoad="1"/>', workbook)
    if n != 1:
        raise TemplateError("its workbook has no calculation setting")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == CALC_CHAIN:
                continue
            if info.filename == SHEET:
                data = sheet.encode("utf-8")
            elif info.filename == WORKBOOK:
                data = workbook.encode("utf-8")
            elif info.filename in ("[Content_Types].xml", "xl/_rels/workbook.xml.rels"):
                data = re.sub(r"<(Override|Relationship)\b[^>]*calcChain[^>]*/>", "", data.decode("utf-8")).encode("utf-8")
            zout.writestr(info.filename, data)
    return buffer.getvalue()


def find_job(job):
    """The one live job folder whose name starts with the job number."""
    hits = [h for h in probe_job.find_jobs(job) if re.match(rf"{job}\b", h[1].name)]
    live = [h for h in hits if not h[2]]
    if len(live) != 1:
        if not live and hits:
            raise PlanError(f"Job {job} is only in a CANCELLED folder, so nothing is created.")
        found = "no" if not live else str(len(live))
        raise PlanError(f"Found {found} job folders for {job} under {probe_job.PROJECTS}, so a person "
                        "says which folder it is.")
    return live[0][1]


def drive_references(variations):
    return sorted(p.name for p in variations.iterdir() if p.is_dir() and REFERENCE.match(p.name))


def prepare(job, kind, osc_references, items, topic="", construction=False, reference=""):
    """Everything worked out and checked, nothing written."""
    job = str(job).strip()
    if not re.fullmatch(r"\d{5}", job):
        raise PlanError(f"The file name takes a 5-digit job number; \"{job}\" is not one (VR-5.2).")
    items = read_items(items)
    job_dir = find_job(job)
    variations = job_dir / VARIATIONS_FOLDER
    template = variations / SPREADSHEET_TEMPLATE
    if not variations.is_dir():
        raise PlanError(f"The job folder has no {VARIATIONS_FOLDER} folder, so nothing is created.")
    if not template.is_file():
        raise PlanError(f"\"{SPREADSHEET_TEMPLATE}\" is not in the job's 2. VARIATIONS folder. A person "
                        "copies it in from the master job folder first.")
    on_drive = drive_references(variations)
    flags = []
    pairs = [(q, u) for _, q, u in items]
    if reference:
        p = plan(job, kind, osc_references, topic, construction, pairs, reference)
    else:
        held = {int(m.group(1)) for m in map(REFERENCE.match, map(str, osc_references)) if m}
        only_drive = [r for r in on_drive if int(REFERENCE.match(r).group(1)) not in held]
        if only_drive:
            flags.append(f"The drive has {', '.join(only_drive)} with no variation given from OSC; "
                         "the number is taken past it.")
        p = plan(job, kind, list(osc_references) + on_drive, topic, construction, pairs)
    folder = variations / p["reference"]
    target = folder / p["spreadsheet"]
    stem = target.stem.lower()
    if folder.is_dir():
        taken = sorted(f.name for f in folder.iterdir() if f.name.lower().startswith(stem))
        if taken:
            raise PlanError(f"{folder.name} already holds {', '.join(taken)}. Nothing is overwritten; a person "
                            "edits that spreadsheet.")
        flags.append(f"The folder {folder.name} is already there; only the spreadsheet is added to it.")
    try:
        data = build_xlsx(template.read_bytes(), items)
    except TemplateError as exc:
        raise PlanError(f"This job's \"{SPREADSHEET_TEMPLATE}\" is not the template this step knows: {exc}. "
                        "Nothing is created; a person raises this spreadsheet.") from None
    return {"plan": p, "items": items, "job_dir": job_dir, "folder": folder, "target": target,
            "data": data, "flags": p["flags"] + flags}


def write(prep, log=LOG):
    """Create the folder if it is missing and the spreadsheet in it. Anything half-made is taken back."""
    folder, target = prep["folder"], prep["target"]
    saving = folder / f"~saving {target.name}"
    made_folder = False
    try:
        if not folder.exists():
            folder.mkdir()
            made_folder = True
        with open(saving, "xb") as handle:
            handle.write(prep["data"])
        if saving.read_bytes() != prep["data"]:
            raise OSError("the saved file does not read back as written")
        os.rename(saving, target)  # on Windows this fails when the name is taken: nothing is overwritten
    except OSError as exc:
        try:
            saving.unlink()
        except OSError:
            pass
        if made_folder:
            try:
                folder.rmdir()
            except OSError:
                pass
        raise PlanError(f"The spreadsheet could not be saved ({exc}). Nothing was left in the job folder.") from None
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"when": datetime.now().isoformat(timespec="seconds"), "by": getpass.getuser(),
                                     "created": str(target), "folder_created": made_folder,
                                     "items": len(prep["items"])}) + "\n")
    except OSError:
        pass  # the spreadsheet is saved; a log that cannot be written does not undo it
    return target


def report(prep, written):
    p, totals = prep["plan"], prep["plan"]["totals"]
    lines = [f"Job folder: {prep['job_dir'].name}",
             f"Variation: {p['reference']}, {p['summary']}",
             f"{'Created' if written else 'Would create'}: {prep['target']}", "", "Items:"]
    for n, (text, qty, price) in enumerate(prep["items"], 1):
        first, _, rest = text.partition("\n")
        first = first if len(first) <= 90 else first[:87] + "..."
        lines.append(f"  {n}. {first}{' [...]' if rest else ''}  (qty {_num(qty)} x ${price:,.2f})")
    lines += [f"Total excluding GST: ${totals['excluding_gst']:,.2f}",
              f"GST: ${totals['gst']:,.2f}", f"Total: ${totals['total']:,.2f}"]
    lines += [f"FLAG: {flag}" for flag in prep["flags"]]
    lines.append("")
    if written:
        lines += ["Still a person's steps in OnSite Companion (VR-4, VR-6, VR-7):",
                  f"  workflow template: {p['workflow_template']}",
                  "  paste the spreadsheet's variation area into Detailed Description",
                  f"  generate the document: {p['document_template']}, save it as {p['pdf']}",
                  f"  attach it: {p['osc_document']}",
                  f"  alert: {p['alert']}"]
    else:
        lines.append("Nothing was created. Run again with --write to create it.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", required=True, help="5-digit job number")
    ap.add_argument("--kind", required=True, choices=[OWNER, INTERNAL])
    ap.add_argument("--osc-references", nargs="*", required=True,
                    help="every reference on the job's Variations tab in OSC")
    ap.add_argument("--reference", default="", help="the variation is already in OSC under this reference")
    ap.add_argument("--topic", default="")
    ap.add_argument("--construction", action="store_true", help="the job is in construction")
    ap.add_argument("--items", required=True, help="JSON file with the items")
    ap.add_argument("--write", action="store_true", help="create the folder and the spreadsheet")
    a = ap.parse_args(argv)
    try:
        try:
            source = json.loads(Path(a.items).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise PlanError(f"The items file could not be read ({exc}).") from None
        prep = prepare(a.job, a.kind, a.osc_references, source, a.topic, a.construction, a.reference)
        if a.write:
            write(prep)
    except PlanError as exc:
        print(f"STOP: {exc}")
        return 1
    print(report(prep, a.write))
    return 0


if __name__ == "__main__":
    sys.exit(main())
