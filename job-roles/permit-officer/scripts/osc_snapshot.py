#!/usr/bin/env python3
"""Snapshot the pilot jobs from the production OnSite Companion (read-only).

The weekly BA report draft (``ba_report_draft.py``) works from one JSON per
job. This script writes those files with the same queries the role's field
map documents (``reference/osc-field-map.md``), through the ``osc_mcp``
client package the ``osc-api-prod`` MCP server itself uses — same
credentials (``production.env`` beside that package, never in git), same
host, GET requests only. Nothing here can write: apart from the client's
own token request (a POST to /api/Token), every call it sends is a GET.

It must run under the MCP server's virtual environment, which has ``httpx``
(the repo's Python has no third-party packages):

  "shared\\mcp\\osc-api\\.venv\\Scripts\\python.exe" job-roles\\permit-officer\\scripts\\osc_snapshot.py
        --jobs 26029,26052,26001
        --out runtime\\permit-officer\\state\\snapshots
        [--report runtime\\permit-officer\\state\\report\\report.json]

--report also saves what the BA report itself is built from (issue #138): every Pre-Construction job
lodged for building approval whose site start is not ticked, with its activities, the times of the
messages and alerts on its two engineering steps, its site address and its marketer. osc_report.py
turns that file into the report's rows. Message and alert text is not kept, only the times.

Before saving anything it checks the connection is the live system (the
newest job in OSC is recent or an activity was ticked recently), because a frozen copy once produced a week of
stale drafts. Every snapshot is live client data: it goes to the git-ignored
runtime folder only, and this script prints job numbers, counts and dates —
never names, addresses or document titles.
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "shared" / "mcp" / "osc-api"))
sys.path.insert(0, str(HERE))
import osc_report  # noqa: E402
import safe_files  # noqa: E402

try:
    import httpx  # noqa: E402
    from osc_mcp.client import OSCClient, OSCError  # noqa: E402
    from osc_mcp.config import ConfigError, load_config  # noqa: E402
except ImportError as exc:  # pragma: no cover - environment guard
    sys.exit(f"cannot import the OSC client ({exc}); run this under "
             "shared\\mcp\\osc-api\\.venv\\Scripts\\python.exe")

# A GET that times out, loses its connection or meets a busy or briefly unavailable server is tried
# again after these waits (seconds); anything else stops the snapshot at once. Only GETs are sent,
# so a retry can never repeat a change.
RETRY_WAITS = (2, 5)
TRANSIENT_STATUS = {429, 500, 502, 503, 504}
# Requests in flight at once: the jobs are read side by side, gently.
PARALLEL = 4

JOB_SELECT = "jobID,contractNumber,clientName,siteAddress,workflowStatusName"
ACTIVITY_SELECT = ("jobActivityID,sequence,description,completionDate,completionDateLastUpdatedOnUtc,"
                   "isNotApplicable,serviceProvider,user,hasAlerts")
ALERT_SELECT = "alertID,subject,createdBy,createdOnUtc"
DOCUMENT_SELECT = "documentID,description,extension,version,attachedOnUtc,documentTypeID"
PRE_CONSTRUCTION = "3. Pre-Construction"
PAGE = 50  # the Jobs collection silently drops rows past one page: always page, with a fixed order


class SnapshotError(RuntimeError):
    pass


_slots = None


async def _get(client, path, query, body=None, what=""):
    """GET only. A passing fault is retried (RETRY_WAITS); anything else raises, so a half snapshot is
    never saved."""
    for attempt, wait in enumerate((*RETRY_WAITS, None), 1):
        try:
            async with _slots:
                result = await client.request("GET", path, params=query, json_body=body)
        except httpx.TransportError as exc:
            if wait is None:
                raise SnapshotError(f"{what or path}: no answer after {attempt} tries ({type(exc).__name__})")
            print(f"{what or path}: {type(exc).__name__}, trying again in {wait} s")
            await asyncio.sleep(wait)
            continue
        if result.get("ok"):
            break
        if result.get("status") in TRANSIENT_STATUS and wait is not None:
            print(f"{what or path}: HTTP {result.get('status')}, trying again in {wait} s")
            await asyncio.sleep(wait)
            continue
        raise SnapshotError(f"{what or path}: HTTP {result.get('status')} {result.get('error') or ''}".strip()
                            + (f" after {attempt} tries" if attempt > 1 else ""))
    data = result.get("data")
    if isinstance(data, dict) and "value" in data:
        return data["value"]
    return data


def _utc(stamp):
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def live_check(client, stale_after_days):
    rows = await _get(client, "/api/Jobs",
                      {"$orderby": "createdOnUtc desc", "$top": 1, "$select": "contractNumber,createdOnUtc"},
                      {"shouldShowMyJobsOnly": False}, "newest job")
    created = rows[0].get("createdOnUtc") if rows else None
    if not created:
        raise SnapshotError("OnSite Companion returned no job to date-check; not saving.")
    dt = _utc(created)
    age = (datetime.now(timezone.utc) - dt).days
    live = {"newest_job_created": dt.date().isoformat(), "age_days": age}
    if age <= stale_after_days:
        return live
    # A quiet month for new jobs is not a frozen copy (7 Dec 2026: newest job 31 days old, activities
    # ticked that morning), so an old newest job is checked against the last activity anyone ticked.
    # A frozen copy has neither. The write gate judges the same way (osc_mcp/gate.py, live_check).
    rows = await _get(client, "/api/JobActivities",
                      {"$orderby": "completionDateLastUpdatedOnUtc desc", "$top": 1,
                       "$select": "completionDateLastUpdatedOnUtc"}, None, "latest activity tick")
    ticked = rows[0].get("completionDateLastUpdatedOnUtc") if rows else None
    if not ticked:
        raise SnapshotError(f"newest job in OSC was created {age} days ago and no activity has a tick date — "
                            "this looks like a frozen copy; not saving.")
    idle = (datetime.now(timezone.utc) - _utc(ticked)).days
    if idle > stale_after_days:
        raise SnapshotError(f"newest job in OSC was created {age} days ago and the last activity was ticked "
                            f"{idle} days ago — this looks like a frozen copy; not saving.")
    live.update(last_activity_ticked=_utc(ticked).date().isoformat(), idle_days=idle)
    return live


async def snapshot_job(client, jobno):
    jobs = await _get(client, "/api/Jobs",
                      {"$filter": f"contractNumber eq '{jobno}'", "$top": 2, "$select": JOB_SELECT},
                      {}, f"job {jobno}")
    if not jobs:
        return None
    if len(jobs) > 1:
        raise SnapshotError(f"job {jobno}: contract number matches {len(jobs)} jobs; not saving.")
    job = jobs[0]
    job_id = job["jobID"]
    activities, alerts, documents = await asyncio.gather(
        _get(client, "/api/JobActivities",
             {"$filter": f"jobID eq {job_id}", "$orderby": "sequence", "$top": 300,
              "$select": ACTIVITY_SELECT}, None, f"job {jobno} activities"),
        _get(client, "/api/Jobs/Alerts",
             {"$filter": f"jobID eq {job_id}", "$orderby": "createdOnUtc desc", "$top": 200,
              "$select": ALERT_SELECT}, {}, f"job {jobno} alerts"),
        _get(client, "/api/Jobs/Documents",
             {"$filter": f"jobID eq {job_id}", "$orderby": "attachedOnUtc desc", "$top": 500,
              "$select": DOCUMENT_SELECT}, {}, f"job {jobno} documents"))
    site = job.get("siteAddress") or {}
    return {
        "retrievedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "contractNumber": str(job.get("contractNumber") or jobno),
        "jobID": job_id,
        "clientName": job.get("clientName"),
        "state": site.get("state"),
        "workflowStatusName": job.get("workflowStatusName"),
        "activities": activities,
        "alerts": alerts,
        "documents": documents,
    }


async def report_data(client):
    """What the BA report is built from: see the module text. Raises rather than save a part."""
    fields = await _get(client, "/api/Jobs/CustomFieldSchemas", {"$top": 500}, None, "job custom fields")
    labels = {str(f.get("customFieldID")): f.get("label") for f in fields or []}
    marketer = osc_report.marketer_field({"customFields": labels})
    jobs, skip = [], 0
    while True:
        page = await _get(client, "/api/Jobs",
                          {"$filter": f"workflowStatusName eq '{PRE_CONSTRUCTION}'", "$orderby": "createdOnUtc desc",
                           "$top": PAGE, "$skip": skip}, {"shouldShowMyJobsOnly": False}, "pre-construction jobs")
        jobs += page or []
        if not page or len(page) < PAGE:
            break
        skip += PAGE

    async def one(job):
        acts = await _get(client, "/api/JobActivities",
                          {"$filter": f"jobID eq {job['jobID']}", "$orderby": "sequence", "$top": 300,
                           "$select": ACTIVITY_SELECT + ",bookedStartDate"}, None,
                          f"job {job.get('contractNumber')} activities")
        site = {k: v for k, v in (job.get("siteAddress") or {}).items() if not k.endswith("Utc")}
        values = [{"customFieldID": v.get("customFieldID"), "value": v.get("value")}
                  for v in job.get("customFieldValues") or [] if str(v.get("customFieldID")).lower() == marketer]
        return {"job": {"jobID": job["jobID"], "contractNumber": str(job.get("contractNumber") or ""),
                        "siteAddress": site, "customFieldValues": values}, "activities": acts or []}

    async def threads(rec):
        for a in rec["activities"]:
            if not (a.get("description") or "").startswith(tuple(osc_report.THREAD.values())):
                continue
            aid = a["jobActivityID"]
            messages, alerts = await asyncio.gather(
                _get(client, f"/api/JobActivities/{aid}/Messages", {"$top": 100}, None, "activity messages"),
                _get(client, "/api/JobActivities/Alerts",
                     {"$filter": f"jobActivityID eq {aid}", "$orderby": "createdOnUtc desc", "$top": 100,
                      "$select": "createdOnUtc"}, {}, "activity alerts"))
            a["_messages"] = [{"createdOnUtc": m.get("createdOnUtc")} for m in messages or []]
            a["_alerts"] = [{"createdOnUtc": m.get("createdOnUtc")} for m in alerts or []]

    recs = await asyncio.gather(*(one(j) for j in jobs))
    listed = [r for r in recs if osc_report.is_listed(r)]
    await asyncio.gather(*(threads(r) for r in listed))
    return {"retrievedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "preConstructionJobs": len(recs), "customFields": {i: label for i, label in labels.items() if i.lower() == marketer},
            "jobs": listed}


async def run(jobs, out_dir, report_path=None):
    global _slots
    _slots = asyncio.Semaphore(PARALLEL)  # one per run: a semaphore belongs to the event loop it serves
    try:
        config = load_config()
    except ConfigError as exc:
        raise SnapshotError(f"OSC is not configured on this checkout ({exc}); see shared/mcp/osc-api/README.md")
    client = OSCClient(config)
    try:
        live = await live_check(client, config.stale_after_days)
        print(f"source: {config.environment} (target {config.target_fingerprint()}), "
              f"newest job created {live['newest_job_created']} ({live['age_days']} days ago)"
              + (f", last activity ticked {live['last_activity_ticked']} ({live['idle_days']} days ago)"
                 if "idle_days" in live else ""))
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        missing, snaps = [], []
        report = await report_data(client) if report_path else None
        # Every job is read before any file is written, so a run that stops part-way never leaves
        # fresh files beside last week's (the drafter also refuses a snapshot older than its base).
        # The live check above fetched the token, so the jobs can be read side by side.
        for jobno, snap in zip(jobs, await asyncio.gather(*(snapshot_job(client, j) for j in jobs))):
            if snap is None:
                missing.append(jobno)
                print(f"{jobno}: not found in OSC — no snapshot written")
                continue
            snap["source"] = {"environment": config.environment, "target": config.target_fingerprint(),
                              "newest_job_created": live["newest_job_created"]}
            snaps.append((jobno, snap))
        for jobno, snap in snaps:
            path = out_dir / f"{jobno}.json"
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(snap, indent=2), encoding="utf-8")
            safe_files.replace(tmp, path)  # the share may hold a just-written file for a moment
            done = sum(1 for a in snap["activities"] if a.get("completionDate"))
            print(f"{jobno}: {snap['state']} {snap['workflowStatusName']} — "
                  f"{len(snap['activities'])} activities ({done} complete), {len(snap['alerts'])} alerts, "
                  f"{len(snap['documents'])} documents -> {path}")
        if report is not None:
            report["source"] = {"environment": config.environment, "target": config.target_fingerprint()}
            path = Path(report_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(report), encoding="utf-8")
            safe_files.replace(tmp, path)
            print(f"report: {len(report['jobs'])} jobs listed of {report['preConstructionJobs']} in "
                  f"{PRE_CONSTRUCTION} -> {path}")
        return missing
    finally:
        await client.aclose()


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", required=True, help="comma-separated contract numbers")
    ap.add_argument("--out", required=True, help="snapshot folder (runtime only)")
    ap.add_argument("--report", help="also save the BA report's own data to this file (runtime only)")
    args = ap.parse_args(argv)
    jobs = [j.strip() for j in args.jobs.split(",") if j.strip()]
    out = Path(args.out)
    if "runtime" not in {p.lower() for p in out.resolve().parts}:
        sys.exit("--out must be under a runtime\\ folder (live client data never goes anywhere else)")
    if args.report and "runtime" not in {p.lower() for p in Path(args.report).resolve().parts}:
        sys.exit("--report must be under a runtime\\ folder (live client data never goes anywhere else)")
    try:
        missing = asyncio.run(run(jobs, out, args.report))
    except SnapshotError as exc:
        sys.exit(f"stopped: {exc}")
    except OSCError as exc:
        sys.exit(f"stopped: OSC request failed ({exc}); nothing saved for the job in progress")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
