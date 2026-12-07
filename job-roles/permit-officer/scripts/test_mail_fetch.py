#!/usr/bin/env python3
"""mail_fetch.py on a fake Microsoft Graph (no network, no mailbox, synthetic mail only). Stdlib:

  python job-roles\\permit-officer\\scripts\\test_mail_fetch.py

regress_ba_report.py runs it with everything else.
"""
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mail_evidence  # noqa: E402
import mail_fetch as mf  # noqa: E402

CONF = {"PERMITS_MAIL_TENANT_ID": "tenant-x", "PERMITS_MAIL_CLIENT_ID": "client-x",
        "PERMITS_MAIL_CLIENT_SECRET": "s3cret-value", "PERMITS_MAIL_MAILBOX": "box@example.invalid"}
NOW = datetime(2026, 12, 14, 19, 30, tzinfo=timezone.utc)
BOX = mf.GRAPH + "/users/box%40example.invalid"


def msg(n, folder, subject="RE: RFI - 12 Sample Road, SAMPLETON", **more):
    return dict({"id": f"m{n}", "receivedDateTime": f"2026-12-{n:02d}T01:00:00Z", "subject": subject,
                 "from": {"emailAddress": {"name": "Synthetic Certifier", "address": "who@example.invalid"}},
                 "hasAttachments": n % 2 == 0, "parentFolderId": folder, "isDraft": False,
                 "body": {"content": "private words"}}, **more)


class FakeGraph:
    """Answers the calls mail_fetch makes. ``faults``: answers given first, one per request."""

    def __init__(self, messages=None, faults=()):
        self.messages = messages if messages is not None else [
            msg(11, "f-inbox"), msg(10, "f-cert", "12 Sample Rd - Section 68 Application"),
            msg(9, "f-sent", "RE: 12 Sample Road - S68 lodged"), msg(8, "f-del"), msg(7, "f-del-old"),
            msg(6, "f-junk"), msg(5, "f-inbox", isDraft=True), msg(4, "f-inbox", subject=None), msg(3, "f-unknown")]
        self.faults, self.seen = list(faults), []

    def __call__(self, req):
        self.seen.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
        if self.faults:
            f = self.faults.pop(0)
            if isinstance(f, Exception):
                raise f
            return f
        return 200, {}, json.dumps(self.answer(req)).encode()

    def answer(self, req):
        url = req.full_url
        if url.startswith(mf.LOGIN):
            return {"access_token": "tok-1", "expires_in": 3600}
        path = url[len(BOX):].split("?")[0]
        well_known = {"/mailFolders/deleteditems": "f-del", "/mailFolders/junkemail": "f-junk",
                      "/mailFolders/drafts": "f-drafts", "/mailFolders/outbox": "f-outbox"}
        if path in well_known:
            return {"id": well_known[path]}
        if path == "/mailFolders":
            return {"value": [{"id": "f-inbox", "displayName": "Inbox", "childFolderCount": 1},
                              {"id": "f-sent", "displayName": "Sent Items", "childFolderCount": 0},
                              {"id": "f-del", "displayName": "Deleted Items", "childFolderCount": 1},
                              {"id": "f-junk", "displayName": "Junk Email", "childFolderCount": 0}]}
        if path == "/mailFolders/f-inbox/childFolders":
            return {"value": [{"id": "f-cert", "displayName": "Certifiers", "childFolderCount": 0}]}
        if path == "/mailFolders/f-del/childFolders":
            return {"value": [{"id": "f-del-old", "displayName": "Old", "childFolderCount": 0}]}
        if path == "/messages":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            skip, top = int(q.get("$skip", ["0"])[0]), 4
            out = {"value": self.messages[skip:skip + top]}
            if skip + top < len(self.messages):
                out["@odata.nextLink"] = f"{BOX}/messages?$skip={skip + top}"
            return out
        raise AssertionError("unexpected call: " + url)


class Fetch(unittest.TestCase):
    def setUp(self):
        self.waits, mf.RETRY_WAITS = mf.RETRY_WAITS, (0, 0)

    def tearDown(self):
        mf.RETRY_WAITS = self.waits

    def test_every_page_and_folder_is_read_and_the_waste_folders_left_out(self):
        g = FakeGraph()
        got = mf.fetch(CONF, now=NOW, send=g)
        self.assertEqual([(e["receivedDateTime"][8:10], e["folder"]) for e in got["emails"]],
                         [("11", "Inbox"), ("10", "Inbox/Certifiers"), ("09", "Sent Items")])
        self.assertEqual(sorted(got["folders"]), ["Inbox", "Inbox/Certifiers", "Sent Items"])
        self.assertEqual((got["fetchedAtUtc"], got["sinceUtc"]), ("2026-12-14T19:30:00Z", "2026-08-16T00:00:00Z"))

    def test_only_the_five_fields_are_kept_and_bodies_never_asked_for(self):
        g = FakeGraph()
        got = mf.fetch(CONF, now=NOW, send=g)
        self.assertEqual(set(got["emails"][0]), {"receivedDateTime", "subject", "senderName", "hasAttachments", "folder"})
        dump = json.dumps(got)
        for word in ("private", "example.invalid", "tok-1", "s3cret"):
            self.assertNotIn(word, dump)
        first = next(u for m, u, d, h in g.seen if "/messages?" in u)
        select = urllib.parse.parse_qs(urllib.parse.urlparse(first).query)["$select"][0]
        self.assertNotIn("body", select.lower())
        self.assertIn("receivedDateTime ge 2026-08-16T00:00:00Z", urllib.parse.unquote(first))

    def test_the_mailbox_is_only_ever_read(self):
        g = FakeGraph()
        mf.fetch(CONF, now=NOW, send=g)
        posts = [u for m, u, d, h in g.seen if m != "GET"]
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0].startswith(mf.LOGIN + "/tenant-x/"))
        self.assertTrue(all(u.startswith(BOX + "/") for m, u, d, h in g.seen if m == "GET"))

    def test_a_passing_fault_is_tried_again(self):
        for faults in ([urllib.error.URLError("line dropped"), (429, {"Retry-After": "0"}, b"{}")],
                       [(200, {}, b'{"access_token": "t"}'), (503, {}, b"{}"), TimeoutError("slow")]):
            self.assertEqual(len(mf.fetch(CONF, now=NOW, send=FakeGraph(faults=faults))["emails"]), 3)

    def test_a_refusal_stops_at_once_and_never_shows_the_secret(self):
        body = json.dumps({"error": "invalid_client", "error_description": "AADSTS7000215: bad secret"}).encode()
        g = FakeGraph(faults=[(401, {}, body)])
        with self.assertRaises(mf.MailFetchError) as caught:
            mf.fetch(CONF, now=NOW, send=g)
        self.assertEqual(len(g.seen), 1)
        self.assertIn("signing in: HTTP 401 (invalid_client", str(caught.exception))
        self.assertNotIn("s3cret", str(caught.exception))
        denied = json.dumps({"error": {"code": "ErrorAccessDenied", "message": "Access is denied."}}).encode()
        g = FakeGraph(faults=[(200, {}, b'{"access_token": "t"}'), (403, {}, denied)])
        with self.assertRaisesRegex(mf.MailFetchError, "HTTP 403 .ErrorAccessDenied: Access is denied"):
            mf.fetch(CONF, now=NOW, send=g)

    def test_it_gives_up_after_three_tries(self):
        g = FakeGraph(faults=[(503, {}, b"{}")] * 3)
        with self.assertRaisesRegex(mf.MailFetchError, "after 3 tries"):
            mf.fetch(CONF, now=NOW, send=g)

    def test_a_next_page_somewhere_else_is_not_followed(self):
        class Elsewhere(FakeGraph):
            def answer(self, req):
                out = super().answer(req)
                if "/messages" in req.full_url:
                    out["@odata.nextLink"] = "https://elsewhere.invalid/messages"
                return out
        with self.assertRaisesRegex(mf.MailFetchError, "not on Microsoft Graph"):
            mf.fetch(CONF, now=NOW, send=Elsewhere())

    def test_a_failed_fetch_leaves_the_file_as_it_was_and_a_good_one_is_what_the_draft_reads(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("BA_TEST_TMP")) as d:
            path = Path(d) / "mail" / mail_evidence.MAIL_FILE
            said = mf.fetch_to(path, CONF, now=NOW, send=FakeGraph())
            self.assertEqual(said, "mailbox fetched: 3 email(s) of the last 120 days from 3 folder(s)")
            before = path.read_bytes()
            with self.assertRaises(mf.MailFetchError):
                mf.fetch_to(path, CONF, now=NOW, send=FakeGraph(faults=[(403, {}, b"{}")]))
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual([p.name for p in path.parent.iterdir()], [mail_evidence.MAIL_FILE])
            emails, note = mail_evidence.load(path, "2026-12-07")
            self.assertEqual(len(emails), 3)
            self.assertTrue(note.startswith("mailbox read 2026-12-14 ("), note)
            self.assertEqual(len(mail_evidence.by_job(emails, {"90001": "Lot 9, (12) Sample Road, SAMPLETON NSW 2000"})["90001"]), 3)


class Settings(unittest.TestCase):
    def test_not_set_up_is_not_an_error_and_half_set_up_is(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("BA_TEST_TMP")) as d:
            f = Path(d) / "permits-mail.env"
            self.assertIsNone(mf.settings(env={}, env_file=f))
            self.assertIsNone(mf.fetch_to(Path(d) / "x.json", conf={}))
            f.write_text("# from IT\nPERMITS_MAIL_TENANT_ID=t\nPERMITS_MAIL_CLIENT_ID = \"c\"\n", encoding="utf-8")
            with self.assertRaises(mf.MailFetchError) as caught:
                mf.settings(env={}, env_file=f)
            self.assertIn("PERMITS_MAIL_CLIENT_SECRET, PERMITS_MAIL_MAILBOX not set", str(caught.exception))
            got = mf.settings(env={"PERMITS_MAIL_CLIENT_SECRET": "s", "PERMITS_MAIL_MAILBOX": "m",
                                   "PERMITS_MAIL_TENANT_ID": "from-env"}, env_file=f)
            self.assertEqual((got["PERMITS_MAIL_TENANT_ID"], got["PERMITS_MAIL_CLIENT_ID"]), ("from-env", "c"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
