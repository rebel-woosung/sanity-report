#!/usr/bin/env python3
"""CARDS 의 sanity PASS/FAIL 리포트를 전부 받는 래퍼. FAIL은 report/, PASS는 report_pass/ 에 받고 index.csv 는 기존 행에 합칩니다."""

import csv
import importlib.util
import os

CARDS = {
    "52638047", "52636052", "52637052", "52637151",
    "52637123", "52638089", "52637139", "52634022",
    "52639054", "52638097", "52640024", "52638002",
}

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "fetch_fail_logs", os.path.join(HERE, "fetch_fail_logs.py")
)
fl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fl)

fl.SINCE = "2026-01-01"
fl.UNTIL = ""
fl.DEDUP = False
fl.LIMIT = 0
fl.FORCE = False
fl.DRY_RUN = False
fl.TOKEN_FILE = os.path.join(HERE, ".token")

TARGETS = (
    ("FAIL", os.path.join(HERE, "report")),
    ("PASS", os.path.join(HERE, "report_pass")),
)

_collect_runs = fl.collect_runs
_write_index = fl.write_index


def collect_cards(token, since, until, wanted):
    runs, total = _collect_runs(token, since, until, wanted)
    return [r for r in runs if r["card"] in CARDS], total


def merge_index(runs):
    path = os.path.join(fl.REPORT_DIR, "index.csv")
    rows = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = {r["folder"]: r for r in csv.DictReader(fh)}
    for run in runs:
        rows[run["folder"]] = {**rows.get(run["folder"], {}), **run}
    merged = sorted(rows.values(), key=lambda r: (r["folder"].rsplit("_", 1)[-1], r["card"]))
    return _write_index(merged)


fl.collect_runs = collect_cards
fl.write_index = merge_index


if __name__ == "__main__":
    for result, report_dir in TARGETS:
        fl.RESULT = result
        fl.REPORT_DIR = report_dir
        fl.main()
