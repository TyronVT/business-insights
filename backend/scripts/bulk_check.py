"""Upload every file of a corpus to the running app, fetch what it produced, and diff that
against the oracle's prediction (scripts/bulk_oracle.py) and the generator's manifest.

    uv run python scripts/bulk_check.py ../samples/bulk <oracle_dir> <out_dir> [--api URL]

Writes <out_dir>/actual/<file>.json (same shape as the oracle output), <out_dir>/ids.json
(reused on reruns, so files are uploaded once) and <out_dir>/report.json with every mismatch.
"""

import argparse
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Any

import httpx

FINAL = {"DONE", "REJECTED", "FAILED"}
REPORT_KEYS = (
    "status",
    "reason",
    "report_type",
    "headers",
    "column_mapping",
    "row_count",
    "record_count",
    "rejected_count",
)


def upload(client: httpx.Client, path: Path) -> dict[str, Any]:
    with path.open("rb") as fh:
        r = client.post("/api/reports", files={"file": (path.name, fh)})
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    return {"http_status": r.status_code, "id": body.get("id")}


def wait(client: httpx.Client, report_id: str, timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        report = client.get(f"/api/reports/{report_id}").raise_for_status().json()
        if report["status"] in FINAL or time.monotonic() > deadline:
            return report
        time.sleep(1)


def pages(client: httpx.Client, url: str, **params: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        body = client.get(url, params={**params, "page": page, "page_size": 100})
        body = body.raise_for_status().json()
        items += body["items"]
        if len(items) >= body["total"] or not body["items"]:
            return items
        page += 1


def collect(client: httpx.Client, rel: str, sent: dict[str, Any], timeout: float) -> dict:
    actual: dict[str, Any] = {"file": rel, "http_status": sent["http_status"]}
    if sent["id"] is None:
        return (
            actual
            | {k: None for k in REPORT_KEYS}
            | {"records": [], "rejected_rows": [], "dashboard": None}
        )
    report = wait(client, sent["id"], timeout)
    actual |= {k: report.get(k) for k in REPORT_KEYS} | {"id": sent["id"]}
    base = f"/api/reports/{sent['id']}"
    done = report["status"] == "DONE"
    actual["records"] = pages(client, f"{base}/records", sort="row_number") if done else []
    actual["rejected_rows"] = pages(client, f"{base}/rejected-rows")
    actual["dashboard"] = client.get(f"{base}/dashboard").json() if done else None
    return actual


def diff(expected: Any, actual: Any, path: str = "", out: list | None = None) -> list[str]:
    out = [] if out is None else out
    if len(out) > 50:  # enough to diagnose; a shifted list would otherwise flood the report
        return out
    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected is not actual:
            out.append(f"{path}: expected {expected!r}, got {actual!r}")
    elif isinstance(expected, int | float) and isinstance(actual, int | float):
        if not math.isclose(expected, actual, rel_tol=1e-9, abs_tol=1e-6):
            out.append(f"{path}: expected {expected!r}, got {actual!r}")
    elif isinstance(expected, dict) and isinstance(actual, dict):
        for k in sorted(expected.keys() | actual.keys(), key=str):
            if k not in actual:
                out.append(f"{path}.{k}: missing in app (expected {expected[k]!r})")
            elif k not in expected:
                out.append(f"{path}.{k}: unexpected in app ({actual[k]!r})")
            else:
                diff(expected[k], actual[k], f"{path}.{k}", out)
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            out.append(f"{path}: expected {len(expected)} items, got {len(actual)}")
        for i, (e, a) in enumerate(zip(expected, actual, strict=False)):
            diff(e, a, f"{path}[{i}]", out)
    elif expected != actual:
        out.append(f"{path}: expected {expected!r}, got {actual!r}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", type=Path)
    ap.add_argument("oracle", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--timeout", type=float, default=900, help="seconds to wait per report")
    ap.add_argument("--parallel", type=int, default=6, help="reports in flight at once")
    args = ap.parse_args()

    files = sorted(p for p in args.corpus.rglob("*") if p.is_file() and p.name != "manifest.json")
    rels = [str(p.relative_to(args.corpus)) for p in files]
    manifest_path = args.corpus / "manifest.json"
    manifest = {}
    if manifest_path.exists():
        manifest = {e["file"]: e["expect"] for e in json.loads(manifest_path.read_text())}
    args.out.mkdir(parents=True, exist_ok=True)
    ids_path = args.out / "ids.json"
    ids: dict[str, Any] = json.loads(ids_path.read_text()) if ids_path.exists() else {}

    lock = Lock()

    def run(client: httpx.Client, p: Path, rel: str) -> dict[str, Any]:
        if rel not in ids:
            sent = upload(client, p)
            with lock:
                ids[rel] = sent
                ids_path.write_text(json.dumps(ids, indent=1))
        actual = collect(client, rel, ids[rel], args.timeout)
        print(f"{rel}: {actual.get('status') or actual['http_status']}", file=sys.stderr)
        return actual

    # Upload and wait inside each worker, so only a few reports are queued at once: the app
    # fails any report left unfinished for 10 minutes, and a 400-file burst would trip that.
    with (
        httpx.Client(base_url=args.api, timeout=120) as client,
        ThreadPoolExecutor(args.parallel) as pool,
    ):
        actuals = list(pool.map(lambda pr: run(client, *pr), zip(files, rels, strict=True)))

    report: dict[str, Any] = {}
    for rel, actual in zip(rels, actuals, strict=True):
        dest = args.out / "actual" / f"{rel}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(actual, indent=1, default=str))
        problems: dict[str, Any] = {}
        oracle_file = args.oracle / f"{rel}.json"
        if oracle_file.exists():
            expected = json.loads(oracle_file.read_text())
            if expected.get("suspected_bugs"):
                problems["suspected_bugs"] = expected["suspected_bugs"]
            expected.pop("suspected_bugs", None)
            found = diff(expected, {k: v for k, v in actual.items() if k != "id"})
            if found:
                problems["vs_oracle"] = found
        else:
            problems["vs_oracle"] = ["no oracle output for this file"]
        intended = manifest.get(rel, {})
        vs_manifest = [
            f"{k}: intended {intended[k]!r}, got {actual.get(k)!r}"
            for k in ("http_status", "status", "report_type", "record_count", "rejected_count")
            if intended.get(k) is not None and intended[k] != actual.get(k)
        ]
        if vs_manifest:
            problems["vs_manifest"] = vs_manifest
        if actual.get("status") not in FINAL and actual.get("id"):
            problems["stuck"] = f"still {actual.get('status')} after {args.timeout}s"
        if problems:
            report[rel] = problems

    (args.out / "report.json").write_text(json.dumps(report, indent=1, default=str))
    statuses: dict[str, int] = {}
    for a in actuals:
        key = str(a.get("status") or f"HTTP {a['http_status']}")
        statuses[key] = statuses.get(key, 0) + 1
    print(
        json.dumps(
            {
                "files": len(rels),
                "outcomes": statuses,
                "oracle_mismatch": sum("vs_oracle" in v for v in report.values()),
                "manifest_mismatch": sum("vs_manifest" in v for v in report.values()),
                "stuck": sum("stuck" in v for v in report.values()),
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
