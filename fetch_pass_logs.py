#!/usr/bin/env python3
"""최근 PASS 리포트를 report_pass/ 에 받는 래퍼. 설정 외에는 fetch_fail_logs.py 를 그대로 씁니다."""

import importlib.util
import os

RECENT = 200

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "fetch_fail_logs", os.path.join(HERE, "fetch_fail_logs.py")
)
fl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fl)

fl.RESULT = "PASS"
fl.SINCE = "2026-01-01"
fl.UNTIL = ""
fl.DEDUP = False
fl.LIMIT = 0
fl.FORCE = False
fl.DRY_RUN = False
fl.REPORT_DIR = os.path.join(HERE, "report_pass")
fl.TOKEN_FILE = os.path.join(HERE, ".token")

_collect_runs = fl.collect_runs


def collect_recent(token, since, until, wanted):
    runs, total = _collect_runs(token, since, until, wanted)
    if RECENT:
        runs = runs[-RECENT:]
    return runs, total


fl.collect_runs = collect_recent


if __name__ == "__main__":
    fl.main()
