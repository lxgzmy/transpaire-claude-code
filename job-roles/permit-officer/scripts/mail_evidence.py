"""Mailbox evidence for the weekly BA report draft (issue #136). Read-only, and additive: the draft
works from OSC alone, and an email only ever adds a flagged date or a "please check" to it.

What is read is a file, never the mailbox itself: ``runtime\\permit-officer\\state\\mail\\inbox.json``,
written by whatever step can reach the permits mailbox (none runs unattended yet). Its shape follows
the mail API's own field names, so a collector can save what it gets:

    {"fetchedAtUtc": "2026-12-07T19:25:00Z", "folders": ["Inbox"],
     "emails": [{"receivedDateTime": "...", "subject": "...", "senderName": "...", "hasAttachments": true}]}

Only the subject, the day received and the sender's name are used. Bodies are not read.

An email belongs to a job when its subject carries the job's street number and street name, which is
how certifiers, councils and staff write them ("RE: RFI for Lot 9 - 12 Sample Road, SAMPLETON",
"12 Sample Rd - Section 68 Application"); job numbers are not quoted. An email that fits two jobs in
the draft is left out. An email belongs to an item when its subject matches the item's family rule.
"""
import json
import re
from pathlib import Path

MAIL_FILE = "inbox.json"

# A subject that reads as the outcome, not the asking. NOT_AN_OUTCOME (the drafter's) is applied by
# the caller's family test; these are the words an approval, consent or certificate arrives under.
OUTCOME = r"\b(APPROV(AL|ED)|CONSENT (GRANTED|ISSUED)|DETERMINATION|CERTIFICATE (ISSUED|ATTACHED)|NOTICE OF DETERMINATION)\b"
NOT_OUTCOME = r"\b(APPLICATION|APPLN|REQUEST(ED)?|REQUEST FOR INFORMATION|RFI|QUOTE|FOLLOW ?UP|ETA|RECEIPT|INVOICE|STATEMENT)\b"

_STREET_TYPES = (r"STREET|ST|ROAD|RD|AVENUE|AVE|AV|DRIVE|DR|DRV|COURT|CT|CRT|PLACE|PL|CRESCENT|CRES|CR|"
                 r"LANE|LN|WAY|CLOSE|CL|PARADE|PDE|TERRACE|TCE|BOULEVARD|BVD|BLVD|CIRCUIT|CCT|GROVE|GR|"
                 r"HIGHWAY|HWY|ESPLANADE|ESP|RISE|VIEW|WALK|LOOP|CHASE|ROW|PARKWAY|PKWY")


def _day(stamp):
    return (stamp or "")[:10]


def address_key(address):
    """(street number, street-name words) from a report address, or None when it has no street
    number and name to match on. "Lot 9, (12) Sample Road, SAMPLETON NSW 2000" -> ("12", ["SAMPLE"]).
    The lot number is never the street number."""
    up = re.sub(r"[(),]", " ", (address or "").upper())
    up = re.sub(r"\bLOT\s+\d+\w*\b", " ", up)
    m = re.search(r"\b(\d+[A-Z]?)(?:\s*[-/]\s*\d+[A-Z]?)?\s+((?:[A-Z'][A-Z']*\s+){1,3}?)(?:%s)\b" % _STREET_TYPES, up)
    if not m:
        return None
    words = [w for w in m.group(2).split() if w]
    return (m.group(1), words) if words else None


def subject_fits(subject, key):
    """Does the subject carry this job's street number and street name, as whole words in order?"""
    if not key:
        return False
    number, words = key
    up = re.sub(r"[(),]", " ", (subject or "").upper())
    return bool(re.search(r"(?<![\w/-])%s\s+%s\b" % (re.escape(number), r"\s+".join(map(re.escape, words))), up))


def load(path, since_iso):
    """(emails, note). The file is used only when it was fetched on or after the base report's day,
    as a snapshot is; otherwise the draft goes without it and the note says why. No file: no note,
    since the draft is complete without the mailbox."""
    p = Path(path) if path else None
    if p is None or not p.exists():
        return [], None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        emails = raw["emails"]
        fetched = _day(raw.get("fetchedAtUtc"))
        if not isinstance(emails, list):
            raise ValueError("\"emails\" is not a list")
    except (ValueError, KeyError, TypeError) as exc:
        return [], f"the mailbox file {p.name} could not be read ({exc}); this draft uses OSC only"
    if not fetched or fetched < (since_iso or ""):
        return [], (f"the mailbox file was fetched {fetched or 'at an unknown time'}, before the base report "
                    f"({since_iso}); not used, this draft uses OSC only")
    out = []
    for e in emails:
        if isinstance(e, dict) and e.get("subject") and _day(e.get("receivedDateTime")):
            out.append({"received": _day(e["receivedDateTime"]), "subject": " ".join(str(e["subject"]).split()),
                        "sender": " ".join(str(e.get("senderName") or e.get("sender") or "").split()),
                        "attachments": bool(e.get("hasAttachments"))})
    folders = ", ".join(raw.get("folders") or []) or "folders not stated"
    return out, f"mailbox read {fetched} ({folders}): {len(out)} email(s) on file"


def by_job(emails, addresses):
    """{job_no: [emails]} for {job_no: address}. An email whose subject fits more than one job is
    given to none: a wrong job is worse than a missing email."""
    keys = {job: address_key(addr) for job, addr in addresses.items()}
    out = {job: [] for job in addresses}
    for e in emails:
        fits = [job for job, key in keys.items() if subject_fits(e["subject"], key)]
        if len(fits) == 1:
            out[fits[0]].append(e)
    return out


def for_item(emails, family, asof_iso):
    """The job's emails about one item family, oldest first, none dated after the draft's day."""
    if not family or not emails:
        return []
    hits = []
    for e in emails:
        up = e["subject"].upper()
        if e["received"] <= asof_iso and re.search(family["match"], up) \
                and not (family.get("exclude") and re.search(family["exclude"], up)):
            hits.append(e)
    return sorted(hits, key=lambda e: e["received"])


def looks_like_outcome(subject):
    up = (subject or "").upper()
    return bool(re.search(OUTCOME, up)) and not re.search(NOT_OUTCOME, up)


def words(e):
    """How an email is cited to the officer."""
    who = f" from {e['sender']}" if e.get("sender") else ""
    return f"\"{e['subject']}\"{who}"
