#!/usr/bin/env python3
"""Flatten the downloaded FAIL reports in ./report into one per-run table: data/runs.csv."""

import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORT_DIR = HERE / "report"
DATA_DIR = HERE / "data"
OUT_CSV = DATA_DIR / "runs.csv"
FOLDER_RE = re.compile(r"^(?P<serial>[^_]+)_(?P<result>PASS|FAIL)_(?P<ts>\d{8}T\d{6}Z)$")
PASS_BINS = {"1-1", ""}

COLUMNS = [
    "ts", "card", "internal_serial", "bin", "message", "stage", "uart",
    "cp_fw", "smc_fw", "pgm_version", "station", "log", "folder",
]


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_index_cards():
    path = REPORT_DIR / "index.csv"
    if not path.is_file():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return {r["folder"]: r.get("card", "") for r in csv.DictReader(fh)}


def fail_step(run_results, fail_bin):
    """(stage, uart_id) of the binning-history row that produced the fail bin."""
    rows = []
    for card in (run_results or {}).get("cards", []):
        if card.get("id") == "binning":
            table = card.get("table") or {}
            cols = table.get("columns", [])
            rows = [dict(zip(cols, r)) for r in table.get("rows", [])]
    failed = [r for r in rows if str(r.get("bin", "")) not in PASS_BINS]
    exact = [r for r in failed if str(r.get("bin", "")) == fail_bin]
    pick = (exact or failed or [None])[-1]
    return (pick.get("stage", ""), pick.get("uart_id", "")) if pick else ("", "")


def make_row(run_dir, index_card):
    m = FOLDER_RE.match(run_dir.name)
    data = read_json(run_dir / "result.json") or {}
    fail_bin = data.get("sanity_test_bin", "")
    message = (data.get("meta") or {}).get("sanity_test_message", "")
    stage, uart = fail_step(read_json(run_dir / "run_results.json"), fail_bin)
    if not stage and ":" in message:
        prefix = message.split(":", 1)[0].strip()
        if prefix.endswith("_stage"):
            stage = prefix
    log = run_dir / "test_log" / "log" / "server.log"
    return {
        "ts": m["ts"],
        "card": str(data.get("card_serial_number") or index_card or "").strip(),
        "internal_serial": m["serial"],
        "bin": fail_bin,
        "message": message,
        "stage": stage,
        "uart": uart,
        "cp_fw": data.get("cp_fw_version", ""),
        "smc_fw": data.get("smc_test_fw_version", ""),
        "pgm_version": data.get("sanity_pgm_version", ""),
        "station": data.get("station_id", ""),
        "log": str(log.relative_to(HERE)) if log.is_file() else "",
        "folder": run_dir.name,
    }


def collect():
    if not REPORT_DIR.is_dir():
        return []
    cards = load_index_cards()
    rows = []
    for d in sorted(REPORT_DIR.iterdir()):
        m = FOLDER_RE.match(d.name)
        if d.is_dir() and m and m["result"] == "FAIL":
            rows.append(make_row(d, cards.get(d.name, "")))
    return sorted(rows, key=lambda r: (r["ts"], r["card"]))


def main():
    rows = collect()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote runs.csv [{len(rows)} FAIL runs, {len({r['card'] for r in rows})} cards] to {OUT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
