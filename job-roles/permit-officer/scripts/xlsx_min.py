#!/usr/bin/env python3
"""Minimal stdlib .xlsx reader/writer for the permit-officer workflows.

No third-party packages on the server (no openpyxl), so this reads and
writes the OOXML parts directly: sharedStrings + a worksheet, resolving
cell values; the writer emits a workbook of one or more sheets with inline
strings and a small fixed style set (see ``write_workbook`` /
``write_xlsx``).

Usage:
  python xlsx_min.py BOOK.xlsx                 # sheet list + row/col summary
  python xlsx_min.py BOOK.xlsx --rows N        # dump first N rows (all cells)
  python xlsx_min.py BOOK.xlsx --rows 0        # dump every row
  python xlsx_min.py BOOK.xlsx --sheet 2       # pick a sheet by 1-based index
  python xlsx_min.py BOOK.xlsx --tsv           # tab-separated values to stdout

Reading never modifies the workbook; writing only ever creates new files.
"""
import re
import sys
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def load_shared(z):
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall(f"{M}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{M}t")))
    return shared


def sheet_parts(z):
    """Return [(name, part_path)] in workbook order."""
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/xl/workbook.xml.rels".replace("xl/_rels/xl/", "xl/_rels/")))
    rel_map = {}
    for rel in rels:
        rel_map[rel.get("Id")] = rel.get("Target")
    out = []
    for s in wb.iter(f"{M}sheet"):
        target = rel_map.get(s.get(f"{R}id"), "")
        if target.startswith("/"):
            target = target[1:]
        elif not target.startswith("xl/"):
            target = "xl/" + target
        out.append((s.get("name"), target))
    return out


def col_of(ref):
    return re.sub(r"\d", "", ref or "")


def col_index(col):
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - 64)
    return n


def cell_value(c, shared):
    v = c.find(f"{M}v")
    if v is None:
        inline = c.find(f"{M}is")
        if inline is not None:
            return "".join(t.text or "" for t in inline.iter(f"{M}t"))
        return ""
    if c.get("t") == "s":
        try:
            return shared[int(v.text)]
        except (ValueError, IndexError):
            return ""
    return v.text or ""


def read_rows(z, part, shared):
    root = ET.fromstring(z.read(part))
    rows = []
    for r in root.findall(f".//{M}row"):
        cells = {}
        for c in r.findall(f"{M}c"):
            val = cell_value(c, shared)
            if val != "":
                cells[col_of(c.get("r"))] = val
        rows.append((r.get("r"), cells))
    return rows


# ---------------------------------------------------------------- writer

# Style indexes accepted by write_xlsx cells (cellXfs order below).
S_DEFAULT = 0
S_HEADER = 1     # bold, grey fill, wrapped
S_WRAP = 2       # wrapped text
S_RED = 3        # red bold text, wrapped (pending / outstanding items)
S_YELLOW = 4     # yellow fill, wrapped (age flag: at or under the tier threshold)
S_REDFILL = 5    # red fill, wrapped (age flag: over the tier threshold)
S_DATE = 6       # dd/mm/yyyy number format
S_FLAGGED = 7    # light-grey fill (low-confidence / review-me; never an age signal)
S_AMBER = S_YELLOW  # v0.1 name kept for callers

# The OnSite export's look (issue #138): dark header with white bold text, thin borders, every cell
# left-aligned, centred vertically and wrapped, dates in the short date format, rows filled by colour.
# X_FILLS[colour] gives the style for a text cell, a date cell and a note (red bold words in a
# date column), in that order.
S_X_HEADER = 8
X_TEXT, X_DATE, X_NOTE = 0, 1, 2
X_FILLS = {"yellow": (9, 10, 11), "green": (12, 13, 14), "grey": (15, 16, 17), "white": (18, 19, 20)}
S_X_UNPAID = 21  # solid red, the export's "approved but deposit not paid" cell

_X_ALIGN = '<alignment horizontal="left" vertical="center" wrapText="1"/>'


def _x_xf(fmt, font, fill):
    return (f'  <xf numFmtId="{fmt}" fontId="{font}" fillId="{fill}" borderId="1" xfId="0" applyNumberFormat="1" '
            f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">{_X_ALIGN}</xf>\n')


# header, then text / date / note for yellow (fill 3), green (7), grey (9) and white (8), then unpaid
_X_XFS = (_x_xf(0, 3, 6)
          + "".join(_x_xf(0, 0, f) + _x_xf(14, 0, f) + _x_xf(0, 4, f) for f in (3, 7, 9, 8))
          + _x_xf(0, 0, 10))

_STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>
<fonts count="5">
  <font><sz val="10"/><name val="Calibri"/></font>
  <font><b/><sz val="10"/><name val="Calibri"/></font>
  <font><b/><sz val="10"/><color rgb="FFCC0000"/><name val="Calibri"/></font>
  <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  <font><b/><sz val="10"/><color rgb="FFFF0000"/><name val="Calibri"/></font>
</fonts>
<fills count="11">
  <fill><patternFill patternType="none"/></fill>
  <fill><patternFill patternType="gray125"/></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFD9D9D9"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFFF5050"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFE7E6E6"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FF16365C"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFDAF2D0"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFFFFFFF"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFE8E8E8"/><bgColor indexed="64"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFFF0000"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color auto="1"/></left><right style="thin"><color auto="1"/></right><top style="thin"><color auto="1"/></top><bottom style="thin"><color auto="1"/></bottom><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="22">
  <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
  <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
  <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
  <xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
  <xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
  <xf numFmtId="0" fontId="0" fillId="4" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
  <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0"/>
  <xf numFmtId="0" fontId="0" fillId="5" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
""" + _X_XFS + """</cellXfs>
</styleSheet>"""


def _col_letter(n):
    c = ""
    while n:
        n, rem = divmod(n - 1, 26)
        c = chr(65 + rem) + c
    return c


def _sheet_xml(rows, col_widths=None, freeze_rows=0, layout=None):
    """Worksheet XML for one sheet (see write_workbook for the cell model and ``layout``)."""
    layout = layout or {}
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if freeze_rows:  # header rows stay in view while scrolling (sheetViews precedes cols)
        lines.append(f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{freeze_rows}" '
                     f'topLeftCell="A{freeze_rows + 1}" activePane="bottomLeft" state="frozen"/>'
                     '</sheetView></sheetViews>')
    if col_widths:
        lines.append("<cols>")
        for col, width in sorted(col_widths.items(), key=lambda kv: col_index(kv[0])):
            i = col_index(col)
            lines.append(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>')
        lines.append("</cols>")
    lines.append("<sheetData>")
    for rn, row in enumerate(rows, 1):
        height = layout.get("header_height") if rn == 1 else None
        lines.append(f'<row r="{rn}" ht="{height}" customHeight="1">' if height else f'<row r="{rn}">')
        for cn, cell in enumerate(row, 1):
            style = S_DEFAULT
            value = cell
            if isinstance(cell, tuple):
                value, style = cell
            if value is None or value == "":
                if style != S_DEFAULT:
                    lines.append(f'<c r="{_col_letter(cn)}{rn}" s="{style}"/>')
                continue
            ref = f"{_col_letter(cn)}{rn}"
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                lines.append(f'<c r="{ref}" s="{style}"><v>{value}</v></c>')
            else:
                text = escape(str(value)).replace("\n", "&#10;")
                lines.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        lines.append("</row>")
    lines.append("</sheetData>")
    if layout.get("filter") and rows:  # after sheetData, before the page set-up: the schema's order
        lines.append(f'<autoFilter ref="A1:{_col_letter(len(rows[0]))}1"/>')
    if layout.get("a3_landscape"):
        lines.append('<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>')
        lines.append('<pageSetup paperSize="8" orientation="landscape"/>')
    lines.append("</worksheet>")
    return "\n".join(lines)


def _defined_names(sheets):
    """The names Excel keeps for a filter and for the row repeated on each printed page."""
    names = []
    for i, (name, rows, *rest) in enumerate(sheets):
        layout = rest[2] if len(rest) > 2 and rest[2] else {}
        quoted = "'" + escape(name).replace("'", "''") + "'"
        if layout.get("filter") and rows:
            names.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
                         f'{quoted}!$A$1:${_col_letter(len(rows[0]))}$1</definedName>')
        if layout.get("a3_landscape"):
            names.append(f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">{quoted}!$1:$1</definedName>')
    return f'<definedNames>{"".join(names)}</definedNames>' if names else ""


def write_workbook(path, sheets):
    """Write a workbook with one or more sheets.

    sheets: list of (sheet_name, rows, col_widths[, freeze_rows[, layout]]) in workbook order. rows is
    a list of rows; each row is a list of cells; each cell is either a plain
    value (str/int/float/None) or a (value, style_index) tuple using the S_*
    constants. Numeric values are written as numbers (so Excel date serials +
    S_DATE render as dates); everything else as inline strings. col_widths
    is an optional {column letter: width} per sheet. layout is an optional dict for the OnSite
    export's sheet set-up: ``filter`` (a filter on row 1), ``a3_landscape`` (page set-up, with row 1
    repeated on each printed page) and ``header_height`` (row 1's height in points).
    """
    if not sheets:
        raise ValueError("a workbook needs at least one sheet")
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1))
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                     + overrides +
                     '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                     '</Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 '</Relationships>')
    sheet_tags = "".join(
        f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, (name, *_) in enumerate(sheets, 1))
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f'<sheets>{sheet_tags}</sheets>{_defined_names(sheets)}</workbook>')
    sheet_rels = "".join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1))
    wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + sheet_rels +
               f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
               '</Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/styles.xml", _STYLES_XML)
        for i, (_name, rows, col_widths, *rest) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(rows, col_widths, *rest))


def write_xlsx(path, rows, sheet_name="Sheet 1", col_widths=None):
    """Write a single-sheet workbook (see write_workbook for the cell model)."""
    write_workbook(path, [(sheet_name, rows, col_widths)])


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    # Windows consoles default to cp1252, which cannot show the ⚠ marker.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path = argv[0]
    n_rows = None
    sheet_no = 1
    tsv = False
    args = argv[1:]
    while args:
        a = args.pop(0)
        if a == "--rows":
            n_rows = int(args.pop(0))
        elif a == "--sheet":
            sheet_no = int(args.pop(0))
        elif a == "--tsv":
            tsv = True
    z = zipfile.ZipFile(path)
    shared = load_shared(z)
    sheets = sheet_parts(z)
    if n_rows is None and not tsv:
        print(f"{path}")
        for i, (name, part) in enumerate(sheets, 1):
            rows = read_rows(z, part, shared)
            width = max((max((col_index(c) for c in cells), default=0) for _, cells in rows), default=0)
            print(f"  sheet {i}: {name!r} — {len(rows)} rows x {width} cols ({part})")
        return 0
    name, part = sheets[sheet_no - 1]
    rows = read_rows(z, part, shared)
    if n_rows:
        rows = rows[:n_rows]
    if tsv:
        width = max((max((col_index(c) for c in cells), default=0) for _, cells in rows), default=0)
        cols = []
        i = 0
        while len(cols) < width:
            i += 1
            c, n = "", i
            while n:
                n, rem = divmod(n - 1, 26)
                c = chr(65 + rem) + c
            cols.append(c)
        for rnum, cells in rows:
            print("\t".join((cells.get(c, "") or "").replace("\t", " ").replace("\n", " ¶ ") for c in cols))
    else:
        for rnum, cells in rows:
            pretty = " ; ".join(f"{c}={v[:70]}" for c, v in sorted(cells.items(), key=lambda kv: col_index(kv[0])))
            print(f"ROW {rnum} | {pretty}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
