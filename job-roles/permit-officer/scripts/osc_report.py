#!/usr/bin/env python3
"""The BA report's rows, rebuilt from OnSite Companion job data (issue #138).

The officer asked for the Monday draft in the layout of the report she exports from OnSite, so she
no longer exports one herself and merges it with the draft. The export is an Executive Reporter
definition the API cannot run, so its rows are rebuilt here from job data the snapshot step reads
(``osc_snapshot.py --report``). Every rule below was checked on 7 Dec 2026 against her export of
that day (32 jobs, 16 columns): the job list, every column and the row colours matched, apart from
five cells changed in OnSite after she exported. See ``reference/osc-field-map.md``.

Stdlib only and no network: this module turns the saved JSON into rows, so the regression suite
runs it on synthetic data.

  rows(report)             -> [{job_no, marketer, address, cells: {column key: value}, band}]
  overlay(prev, osc_rows)  -> the parsed base report's rows, replaced by OnSite's, her notes kept

A cell value is an ISO date, the words OnSite itself shows ("AWAITING RFI"), or None.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ba_report_parse import rfi_cell

REPORT_FILE = "report.json"
MARKETER_LABEL = "marketing company"
OSC_ZONE = timezone(timedelta(hours=10))  # message and alert times show as the office's (UTC+10)
EPOCH = date(1899, 12, 30)

# Column key -> the start of the activity description whose completion date fills it. Keys are the
# parser's for the columns it knows, and the start of the header text (lower case) for the others,
# because those headers change (one carries a staff name, and OnSite shortened two on 7 Dec 2026).
COMPLETION = {
    "submit_for_ba": "Submit Documents to Private Certifier for Building Approval",
    "engineering ordered": "Order Engineering - Piers",
    "forward engineering": "Forward Engineers Footing/Slab",
    "received_rfi": "Receive RFI from Certifier",
    "covenant ordered": "Submit Covenant Application",
    "received_covenant": "Receive Covenant Approval",
    "submit_all_rfi_items": "Return RFI Information to Certifier",
    "ba_received": "h) Building Approval Received",
    "deposit_paid": "Receive Deposit Claim Payment",
    "nominate_site_start": "Nominate Site Start Date",
}
# Column key -> the activity whose latest message or alert dates it (not its completion date).
THREAD = {
    "receive eng": "Receive Engineering - Piers",
    "review eng": "Review Engineering - Piers",
}
SITE_START = "i) Site Start (Physical)"  # the column shows its booked start; ticked, the job leaves
AWAITING_RFI = "AWAITING RFI"

# Row colour bands, in the order the export lists them.
BAND_SITE_START, BAND_APPROVED, BAND_RFI, BAND_AWAITING = "site-start", "approved", "rfi", "awaiting"
BANDS = [BAND_SITE_START, BAND_APPROVED, BAND_RFI, BAND_AWAITING]


class ReportDataError(RuntimeError):
    pass


def load(path, since_iso):
    """(report, note). No file: (None, None). A file that cannot be used: (None, why), so the draft
    falls back to last week's report as its base and says so."""
    path = Path(path) if path else None
    if not path or not path.exists():
        return None, None
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        taken = str(report["retrievedAtUtc"])[:10]
        if not isinstance(report["jobs"], list):
            raise ValueError("no job list")
    except (ValueError, KeyError, TypeError) as exc:
        return None, f"the OnSite report data ({path.name}) could not be read ({exc})"
    if taken <= since_iso:  # a read from the base report's own Monday is last week's, not this one's
        return None, (f"the OnSite report data was read on {taken}, not after the base report ({since_iso}); "
                      "re-run the snapshot step")
    return report, None


def _day(stamp):
    return str(stamp)[:10] if stamp else None


def _local_day(stamp):
    dt = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(OSC_ZONE).date().isoformat()


def _activity(rec, start):
    return next((a for a in rec.get("activities") or [] if (a.get("description") or "").startswith(start)), None)


def _completed(rec, start):
    a = _activity(rec, start)
    return _day(a.get("completionDate")) if a else None


def _thread_day(rec, start):
    a = _activity(rec, start)
    stamps = [x.get("createdOnUtc") for key in ("_messages", "_alerts") for x in (a or {}).get(key) or []
              if x.get("createdOnUtc")]
    return max(_local_day(s) for s in stamps) if stamps else None


def is_listed(rec):
    """Lodged for building approval, and the site start not yet ticked."""
    return bool(_completed(rec, COMPLETION["submit_for_ba"])) and not _completed(rec, SITE_START)


def _address(site):
    site = site or {}
    tail = " ".join(str(x).strip() for x in (site.get("suburb"), site.get("state"), site.get("postcode")) if x)
    parts = [f"Lot {site['lotNumber']}" if site.get("lotNumber") else None, site.get("line1"), site.get("line2"),
             tail]
    return ", ".join(str(p).strip() for p in parts if p and str(p).strip())


def _marketer(job, field_id):
    for v in job.get("customFieldValues") or []:
        if field_id and str(v.get("customFieldID")).lower() == field_id:
            return str(v.get("value") or "").strip()
    return ""


def marketer_field(report):
    labels = report.get("customFields") or {}
    return next((str(i).lower() for i, label in labels.items()
                 if " ".join(str(label).lower().split()) == MARKETER_LABEL), None)


def band_of(cells):
    if cells.get("site_start_physical"):
        return BAND_SITE_START
    if cells.get("ba_received"):
        return BAND_APPROVED
    if cells.get("received_rfi") and cells["received_rfi"] != AWAITING_RFI:
        return BAND_RFI
    return BAND_AWAITING


def rows(report):
    """One row per listed job, unordered (``overlay`` orders them)."""
    field = marketer_field(report)
    out = []
    for rec in report.get("jobs") or []:
        if not is_listed(rec):
            continue
        job = rec.get("job") or {}
        cells = {key: _completed(rec, start) for key, start in COMPLETION.items()}
        cells.update({key: _thread_day(rec, start) for key, start in THREAD.items()})
        cells["received_rfi"] = cells["received_rfi"] or AWAITING_RFI
        start = _activity(rec, SITE_START)
        cells["site_start_physical"] = _day(start.get("bookedStartDate")) if start else None
        out.append({"job_no": str(job.get("contractNumber") or "").strip(), "marketer": _marketer(job, field),
                    "address": _address(job.get("siteAddress")), "cells": cells, "band": band_of(cells)})
    numbers = [r["job_no"] for r in out]
    if not all(numbers) or len(set(numbers)) != len(numbers):
        raise ReportDataError("the OnSite report data holds a job with no contract number, or one twice")
    return out


def _serial(iso):
    return (date.fromisoformat(iso) - EPOCH).days


def _cell(value):
    """A parsed-report cell for an OnSite value."""
    if value is None:
        return {"raw": "", "date": None}
    try:
        return {"raw": _serial(value), "date": value}
    except ValueError:
        return {"raw": value, "date": None}


def _words(cell):
    return bool(cell and cell.get("raw") not in (None, "") and cell.get("date") is None)


def _extra_key(header):
    text = " ".join(str(header).lower().split())
    return next((k for k in list(COMPLETION) + list(THREAD) if "_" not in k and text.startswith(k)), None)


def _ordered(osc_rows, last_order):
    """The export's order: site start booked (by that date), approved (by the approval date), then
    RFI received and awaiting RFI. Inside the last two the export's own order is not known, so the
    officer's order from last week is kept and a new job goes to the end of its band."""
    def key(r):
        c = r["cells"]
        first = {BAND_SITE_START: c.get("site_start_physical"), BAND_APPROVED: c.get("ba_received")}.get(r["band"])
        return (BANDS.index(r["band"]), first or "", last_order.get(r["job_no"], len(last_order)),
                c.get("submit_for_ba") or "", r["job_no"])
    return sorted(osc_rows, key=key)


def overlay(prev, osc_rows):
    """(rows, notes): the base report's row model with OnSite's jobs, values and order, and the
    officer's notes kept.

    - Her words in a date column stay until OnSite has a date for that cell.
    - Her RFI list stays even then: she decides when the list closes (PO-13).
    - A column OnSite data does not fill (one she added) is carried from her report.
    """
    last = {str(r["job_no"]): r for r in prev["rows"]}
    last_order = {job_no: n for n, job_no in enumerate(last)}
    extra_headers = [c["header"] for c in prev["columns"] if c["key"] is None]
    unfilled = [h for h in extra_headers if _extra_key(h) is None]
    notes, out = [], []
    for r in _ordered(osc_rows, last_order):
        old = last.get(r["job_no"])
        row = {"row": None, "extra": {}, "job_no": r["job_no"], "marketer": r["marketer"] or (old or {}).get("marketer", ""),
               "address": r["address"] or (old or {}).get("address", ""), "band": r["band"], "new_job": old is None,
               "items_unmatched": (old or {}).get("items_unmatched", [])}
        for key, value in r["cells"].items():
            if "_" not in key:
                continue
            was = (old or {}).get(key)
            if key == "submit_all_rfi_items":
                if _words(was):
                    row[key] = was
                    if value:
                        row["rfi_returned_in_osc"] = value
                else:
                    row[key] = rfi_cell(_cell(value))
            else:
                row[key] = was if _words(was) and (value is None or value == AWAITING_RFI) else _cell(value)
        for header in extra_headers:
            key, was = _extra_key(header), ((old or {}).get("extra") or {}).get(header)
            if key is None:
                row["extra"][header] = was or {"raw": "", "date": None}
            else:
                value = r["cells"].get(key)
                row["extra"][header] = was if _words(was) and value is None else _cell(value)
        row["complete"] = row["ba_received"]["date"] is not None
        out.append(row)
    now = {r["job_no"] for r in osc_rows}
    joined, left = [r["job_no"] for r in out if r["new_job"]], [j for j in last if j not in now]
    if joined:
        notes.append(f"new on the report this week (lodged for BA in OnSite): {', '.join(joined)}")
    if left:
        notes.append(f"no longer on the report (site start ticked in OnSite, or no longer lodged): {', '.join(left)}")
    if unfilled:
        notes.append(f"columns OnSite data does not fill, carried from your last report: {', '.join(unfilled)}")
    return out, notes
