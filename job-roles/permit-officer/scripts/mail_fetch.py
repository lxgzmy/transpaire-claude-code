#!/usr/bin/env python3
"""Fetch the permits mailbox file the BA draft reads (issue #136). Read-only, unattended, stdlib only.

  python job-roles\\permit-officer\\scripts\\mail_fetch.py            # write state\\mail\\inbox.json
  python job-roles\\permit-officer\\scripts\\mail_fetch.py --check    # can the mailbox be read? writes nothing

It asks Microsoft Graph for the mailbox's emails of the last DAYS days in every folder except Deleted
Items, Junk Email, Drafts and Outbox, and saves, per email, the subject, the time received, the
sender's name, whether it has attachments and the folder it sits in. Bodies, addresses and recipients
are never asked for. The file's shape is mail_evidence.py's.

It signs in as an app, with nobody at the keyboard, so IT must first register that app with read-only
mail permission limited to the permits mailbox. Its four settings live in the git-ignored
``job-roles\\permit-officer\\permits-mail.env`` (``permits-mail.env.example`` lists them); a real
environment variable beats the file, and PERMITS_MAIL_ENV_FILE names another file. Without settings
there is nothing to fetch with: the weekly run says so and drafts from OSC alone, as before.

Only GET requests are made to the mailbox. Nothing here can send, move, mark or delete an email.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(os.path.abspath(__file__)).parent
sys.path.insert(0, str(HERE))
import mail_evidence  # noqa: E402

ENV_FILE = HERE.parent / "permits-mail.env"
SETTINGS = ("PERMITS_MAIL_TENANT_ID", "PERMITS_MAIL_CLIENT_ID", "PERMITS_MAIL_CLIENT_SECRET", "PERMITS_MAIL_MAILBOX")
LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
# An open item can be months old, and it is dated from the oldest email about it.
DAYS = 120
PAGE = 100
# A mailbox that answers with more pages than this is not the one expected; stop, do not loop.
MAX_PAGES = 200
# Folders whose mail is no evidence of anything sent or received. Asked for by Graph's own names.
LEFT_OUT = ("deleteditems", "junkemail", "drafts", "outbox")
RETRY_WAITS = (2, 8)
TIMEOUT = 60


class MailFetchError(RuntimeError):
    pass


def settings(env=None, env_file=None):
    """The four settings, or None when none is set (not set up, which is not an error). Some but not
    all set is a mistake worth saying: MailFetchError names what is missing, never a value."""
    env = os.environ if env is None else env
    path = Path(env_file or env.get("PERMITS_MAIL_ENV_FILE") or ENV_FILE)
    got = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                got[k.strip()] = v.strip().strip('"').strip("'")
    got.update({k: env[k] for k in SETTINGS if env.get(k)})
    have = {k: got[k] for k in SETTINGS if got.get(k)}
    if not have:
        return None
    missing = [k for k in SETTINGS if k not in have]
    if missing:
        raise MailFetchError("the mailbox settings are incomplete: " + ", ".join(missing) + " not set")
    return have


def _send(req):
    """One request: (status, headers, body bytes). Split out so tests answer in its place."""
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _why(status, body):
    """Graph's own error code and message, cut short. Never the request, which may carry the secret."""
    try:
        err = json.loads(body.decode("utf-8", "replace"))
        err = err.get("error", err)
        if isinstance(err, dict):
            words = f"{err.get('code', '')}: {err.get('message', '')}".strip(": ")
        else:
            words = f"{err}: {json.loads(body).get('error_description', '')}"
    except (ValueError, AttributeError):
        words = ""
    return f"HTTP {status}" + (f" ({' '.join(words.split())[:200]})" if words else "")


def _call(req, send, what):
    """A request with a passing fault tried again (throttling, a busy service, a dropped line)."""
    last = ""
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            status, headers, body = send(req)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = f"no answer ({getattr(exc, 'reason', exc)})"
        else:
            if status == 200:
                try:
                    return json.loads(body.decode("utf-8"))
                except ValueError:
                    raise MailFetchError(f"{what}: the answer was not JSON")
            last = _why(status, body)
            if status not in (429, 500, 502, 503, 504):
                raise MailFetchError(f"{what}: {last}")
            wait = headers.get("Retry-After") or headers.get("retry-after")
            if attempt < len(RETRY_WAITS) and wait and str(wait).isdigit():
                time.sleep(min(int(wait), 60))
                continue
        if attempt < len(RETRY_WAITS):
            time.sleep(RETRY_WAITS[attempt])
    raise MailFetchError(f"{what}: {last} after {len(RETRY_WAITS) + 1} tries")


def token(conf, send=_send):
    form = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": conf["PERMITS_MAIL_CLIENT_ID"],
                                   "client_secret": conf["PERMITS_MAIL_CLIENT_SECRET"],
                                   "scope": "https://graph.microsoft.com/.default"}).encode()
    url = f"{LOGIN}/{urllib.parse.quote(conf['PERMITS_MAIL_TENANT_ID'])}/oauth2/v2.0/token"
    got = _call(urllib.request.Request(url, data=form, method="POST"), send, "signing in")
    if not got.get("access_token"):
        raise MailFetchError("signing in: no access token in the answer")
    return got["access_token"]


def _get(url, tok, send, what):
    req = urllib.request.Request(url, method="GET", headers={"Authorization": f"Bearer {tok}",
                                                             "Accept": "application/json"})
    return _call(req, send, what)


def _pages(url, tok, send, what):
    rows, pages = [], 0
    while url:
        if not url.startswith(GRAPH + "/"):
            raise MailFetchError(f"{what}: the next page is not on Microsoft Graph")
        pages += 1
        if pages > MAX_PAGES:
            raise MailFetchError(f"{what}: more than {MAX_PAGES} pages; stopped")
        got = _get(url, tok, send, what)
        rows += got.get("value") or []
        url = got.get("@odata.nextLink")
    return rows


def folders(box, tok, send=_send):
    """{folder id: path name} for the whole mailbox ("Inbox", "Inbox/Certifiers"), and the ids left out
    (LEFT_OUT and everything under them)."""
    names, out = {}, set()
    skip = set()
    for well_known in LEFT_OUT:
        try:
            skip.add(_get(f"{box}/mailFolders/{well_known}?$select=id", tok, send, "reading the folders")["id"])
        except MailFetchError as exc:
            if "HTTP 404" not in str(exc):  # a mailbox without that folder has nothing to leave out
                raise

    def walk(url, parent, hidden):
        for f in _pages(url, tok, send, "reading the folders"):
            name = (parent + "/" if parent else "") + " ".join(str(f.get("displayName") or "?").split())
            gone = hidden or f["id"] in skip
            names[f["id"]] = name
            if gone:
                out.add(f["id"])
            if f.get("childFolderCount"):
                walk(f"{box}/mailFolders/{f['id']}/childFolders?$top={PAGE}&$select=id,displayName,childFolderCount",
                     name, gone)

    walk(f"{box}/mailFolders?$top={PAGE}&$select=id,displayName,childFolderCount", "", False)
    return names, out


def fetch(conf, now=None, days=DAYS, send=_send):
    """The mailbox file's content: {"fetchedAtUtc", "folders", "sinceUtc", "emails": [...]}, newest first."""
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")
    tok = token(conf, send)
    box = f"{GRAPH}/users/{urllib.parse.quote(conf['PERMITS_MAIL_MAILBOX'])}"
    names, left_out = folders(box, tok, send)
    query = urllib.parse.urlencode({
        "$select": "receivedDateTime,subject,from,hasAttachments,parentFolderId,isDraft",
        "$filter": f"receivedDateTime ge {since}", "$orderby": "receivedDateTime desc", "$top": PAGE},
        quote_via=urllib.parse.quote, safe="$,")
    emails, used = [], {}
    for m in _pages(f"{box}/messages?{query}", tok, send, "reading the emails"):
        fid = m.get("parentFolderId")
        if fid in left_out or fid not in names or m.get("isDraft") or not m.get("subject") \
                or not m.get("receivedDateTime"):
            continue
        folder = names[fid]
        used[folder] = used.get(folder, 0) + 1
        emails.append({"receivedDateTime": m["receivedDateTime"], "subject": m["subject"],
                       "senderName": ((m.get("from") or {}).get("emailAddress") or {}).get("name") or "",
                       "hasAttachments": bool(m.get("hasAttachments")), "folder": folder})
    return {"fetchedAtUtc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sinceUtc": since,
            "folders": sorted(used, key=lambda n: (-used[n], n)), "emails": emails}


def write(content, path):
    """The file, whole or not at all: a fetch that fails part-way leaves last week's file as it was."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def fetch_to(path, conf=None, now=None, days=DAYS, send=_send):
    """Fetch and write. Returns a line for the run's summary, or None when the mailbox is not set up.
    MailFetchError when it is set up and could not be read; the file is then untouched."""
    conf = settings() if conf is None else conf
    if not conf:
        return None
    content = fetch(conf, now=now, days=days, send=send)
    write(content, path)
    return (f"mailbox fetched: {len(content['emails'])} email(s) of the last {days} days from "
            f"{len(content['folders'])} folder(s)")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(HERE.parents[2] / "runtime" / "permit-officer" / "state" / "mail"
                                         / mail_evidence.MAIL_FILE), help="the file to write")
    ap.add_argument("--days", type=int, default=DAYS, help=f"how far back to read (default {DAYS})")
    ap.add_argument("--check", action="store_true", help="read the mailbox and say what was found; write nothing")
    args = ap.parse_args(argv)
    try:
        conf = settings()
        if not conf:
            print(f"The mailbox is not set up: no settings in {ENV_FILE.name} or the environment. Nothing fetched.")
            return 2
        if args.check:
            got = fetch(conf, days=args.days)
            print(f"The mailbox can be read: {len(got['emails'])} email(s) of the last {args.days} days.")
            for name in got["folders"]:
                print(f"  {name}: {sum(1 for e in got['emails'] if e['folder'] == name)}")
            return 0
        print(fetch_to(args.out, conf, days=args.days) + f" -> {args.out}")
        return 0
    except MailFetchError as exc:
        print(f"The mailbox was not fetched: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
