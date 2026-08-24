#!/usr/bin/env python3
"""Download sanity FAIL logs from rblnconnect into ./report."""

import concurrent.futures as futures
import csv
import io
import json
import os
import re
import shutil
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

# ===== 설정 =====================================================
MODEL = "RBLN-CR13"
SITE = "pegatron"
RESULT = "FAIL"          # "FAIL" | "PASS" | "ALL"
SINCE = "2026-07-07"     # 시작일 (포함)
UNTIL = ""               # 종료일 (포함), "" 이면 제한 없음
DEDUP = False            # 동일 (card serial, bin) 은 가장 이른 1건만
WITH_RUN_RESULTS = True  # run_results.json (binning history) 같이 저장
WORKERS = 4              # 동시 다운로드 수
LIMIT = 0                # 0 = 전체, N = 앞에서 N건만
FORCE = False            # True 면 이미 받은 것도 다시 받기
DRY_RUN = False          # True 면 받지 않고 대상 목록 + index.csv 만 생성
# ================================================================

BASE = "https://www.rblnconnect.ai/o/monitor/sanity"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.join(SCRIPT_DIR, "report")
TOKEN_FILE = os.path.join(SCRIPT_DIR, ".token")
FOLDER_RE = re.compile(r"^(?P<serial>[^_]+)_(?P<result>PASS|FAIL)_(?P<ts>\d{8}T\d{6}Z)$")
MARKER = "archive"

print_lock = threading.Lock()


def log(msg):
    with print_lock:
        print(msg, flush=True)


class AuthError(Exception):
    pass


def load_token():
    if os.environ.get("RBLN_TOKEN"):
        raw = os.environ["RBLN_TOKEN"]
    elif os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as fh:
            raw = fh.read()
    else:
        sys.exit(
            f"토큰이 없습니다. 아래 중 하나로 지정하세요.\n"
            f"  1) {TOKEN_FILE} 에 JWT 저장\n"
            f"  2) export RBLN_TOKEN=<jwt>"
        )
    raw = raw.strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw:
        sys.exit("토큰이 비어 있습니다.")
    return raw


def check_expiry(token):
    import base64
    import datetime

    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload))["exp"]
    except Exception:
        return
    expiry = datetime.datetime.fromtimestamp(exp, datetime.timezone.utc)
    remain = (expiry - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    if remain <= 0:
        sys.exit(
            f"토큰이 만료되었습니다 (exp {expiry:%Y-%m-%d %H:%M:%S} UTC).\n"
            f"{TOKEN_FILE} 을 새 JWT 로 교체하세요."
        )
    log(f"토큰 만료까지 {remain / 60:.1f}분 (exp {expiry:%Y-%m-%d %H:%M:%S} UTC)")


def request_json(path, params, token, retries=3, timeout=120):
    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={
            "accept": "*/*",
            "authorization": f"Bearer {token}",
            "content-type": "application/json",
        },
    )
    delay = 2.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthError(f"HTTP {exc.code} - 토큰이 만료되었거나 권한이 없습니다.")
            if exc.code == 404:
                return None
            if attempt == retries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == retries - 1:
                raise
        time.sleep(delay)
        delay *= 2
    return None


def request_bytes(path, params, token, retries=3, timeout=300):
    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url, headers={"accept": "*/*", "authorization": f"Bearer {token}"}
    )
    delay = 2.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthError(f"HTTP {exc.code} - 토큰이 만료되었거나 권한이 없습니다.")
            if exc.code == 404:
                return None
            if attempt == retries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
        time.sleep(delay)
        delay *= 2
    return None


def extract_archive(blob, dest_dir):
    """Unpack the run ZIP (result.json + test_log.tar.gz) into dest_dir."""
    count = 0
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            data = zf.read(name)
            if name.endswith(".tar.gz") or name.endswith(".tgz"):
                with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                    tf.extractall(dest_dir, filter="data")
                    count += sum(1 for m in tf.getmembers() if m.isfile())
                continue
            target = os.path.join(dest_dir, os.path.basename(name))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)
            count += 1
    return count


def normalize_date(value, label):
    digits = value.replace("-", "").strip()
    if not re.fullmatch(r"\d{8}", digits):
        sys.exit(f"{label} 날짜 형식이 잘못되었습니다: {value} (YYYY-MM-DD)")
    return digits


def collect_runs(token, since, until, wanted):
    cards = request_json("cards", {"model": MODEL, "site": SITE}, token)
    if not cards:
        sys.exit("cards 응답이 비었습니다.")
    runs = []
    for card, info in cards.get("cards", {}).items():
        for folder in info.get("folders", []):
            match = FOLDER_RE.match(folder)
            if not match:
                log(f"[skip] 폴더명 형식 불일치: {folder}")
                continue
            date = match["ts"][:8]
            if match["result"] not in wanted:
                continue
            if date < since or (until and date > until):
                continue
            runs.append(
                {
                    "card": card,
                    "folder": folder,
                    "serial": match["serial"],
                    "result": match["result"],
                    "date": f"{date[:4]}-{date[4:6]}-{date[6:8]}",
                    "time": match["ts"][9:15],
                    "ts": match["ts"],
                }
            )
    runs.sort(key=lambda r: (r["ts"], r["card"]))
    return runs, cards.get("total_cards")


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def fill_result_fields(run, payload):
    data = payload.get("data", payload)
    if not isinstance(data, dict):
        return
    run["bin"] = data.get("sanity_test_bin", "")
    run["message"] = (data.get("meta") or {}).get("sanity_test_message", "")
    run["cp_fw"] = data.get("cp_fw_version", "")
    run["smc_fw"] = data.get("smc_test_fw_version", "")
    run["pgm_version"] = data.get("sanity_pgm_version", "")
    run["station"] = data.get("station_id", "")


def probe_result(token, run):
    """Fetch only result.json so the fail bin is known before the full download."""
    folder = run["folder"]
    cached = os.path.join(REPORT_DIR, folder, "result.json")
    if os.path.exists(cached) and not FORCE:
        try:
            with open(cached, encoding="utf-8") as fh:
                fill_result_fields(run, json.load(fh))
            return run
        except Exception:
            pass
    payload = request_json(
        "files/read",
        {"folder_name": folder, "file_key": "result.json", "model": MODEL, "site": SITE},
        token,
    )
    if payload:
        fill_result_fields(run, payload)
    return run


def dedupe(runs):
    """Keep the earliest run per (card serial, fail bin); flag the rest."""
    kept = {}
    for run in runs:
        key = (run["card"], run.get("bin", ""))
        if key in kept:
            run["status"] = "duplicate"
            run["duplicate_of"] = kept[key]
        else:
            kept[key] = run["folder"]
    return [r for r in runs if r.get("status") != "duplicate"]


def load_local_result(dest_dir, run):
    path = os.path.join(dest_dir, "result.json")
    try:
        with open(path, encoding="utf-8") as fh:
            fill_result_fields(run, json.load(fh))
    except Exception:
        pass


def fetch_run(token, run):
    folder = run["folder"]
    dest_dir = os.path.join(REPORT_DIR, folder)
    marker = os.path.join(dest_dir, ".complete")
    if os.path.exists(marker):
        try:
            with open(marker, encoding="utf-8") as fh:
                done_kind = fh.read().strip()
        except Exception:
            done_kind = ""
        if done_kind == MARKER and not FORCE:
            run["status"] = "skipped"
            load_local_result(dest_dir, run)
            return run
        shutil.rmtree(dest_dir, ignore_errors=True)
    os.makedirs(dest_dir, exist_ok=True)

    blob = request_bytes(f"folders/{folder}/download", {"model": MODEL, "site": SITE}, token)
    if not blob:
        raise RuntimeError("download 응답이 비었습니다")
    count = extract_archive(blob, dest_dir)
    load_local_result(dest_dir, run)

    if WITH_RUN_RESULTS:
        results = request_json(
            f"run/{folder}/results", {"model": MODEL, "site": SITE}, token
        )
        if results:
            write_text(
                os.path.join(dest_dir, "run_results.json"),
                json.dumps(results, indent=2, ensure_ascii=False),
            )
            count += 1

    write_text(marker, MARKER)
    run["status"] = "downloaded"
    run["files"] = count
    run["warnings"] = []
    return run


def write_index(runs):
    columns = [
        "date", "card", "result", "bin", "message",
        "cp_fw", "smc_fw", "pgm_version", "folder",
    ]
    path = os.path.join(REPORT_DIR, "index.csv")
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for run in runs:
            writer.writerow(run)
    return path


def main():
    token = load_token()
    check_expiry(token)

    since = normalize_date(SINCE, "SINCE")
    until = normalize_date(UNTIL, "UNTIL") if UNTIL else None
    wanted = {"FAIL", "PASS"} if RESULT == "ALL" else {RESULT}

    try:
        runs, total_cards = collect_runs(token, since, until, wanted)
    except AuthError as exc:
        sys.exit(str(exc))

    log(f"전체 카드 {total_cards}개 / 조건 일치 {len(runs)}건 "
        f"({RESULT}, {SINCE} ~ {UNTIL or 'now'})")
    if LIMIT:
        runs = runs[:LIMIT]
        log(f"LIMIT 적용: {len(runs)}건")
    if not runs:
        return

    os.makedirs(REPORT_DIR, exist_ok=True)
    all_runs = runs
    if DEDUP:
        log(f"result.json 확인 중 ({len(runs)}건)...")
        try:
            with futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
                list(pool.map(lambda r: probe_result(token, r), runs))
        except AuthError as exc:
            sys.exit(str(exc))
        runs = dedupe(all_runs)
        cards = len({r["card"] for r in runs})
        log(f"중복 생략 {len(all_runs) - len(runs)}건 (동일 card serial + 동일 bin)")
        log(f"대상 {len(runs)}건 / 카드 {cards}개")

    if DRY_RUN:
        for run in runs:
            log(f"  {run['date']} {run['time']}  {run['card']}  "
                f"{run.get('bin', '?'):<10} {run['folder']}")
        write_index(all_runs)
        log(f"\nDRY_RUN - 인덱스만 기록: {os.path.join(REPORT_DIR, 'index.csv')}")
        return

    done = 0
    failed = []
    with futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        pending = {pool.submit(fetch_run, token, run): run for run in runs}
        try:
            for future in futures.as_completed(pending):
                run = pending[future]
                done += 1
                try:
                    future.result()
                except AuthError as exc:
                    log(f"[중단] {exc}")
                    for other in pending:
                        other.cancel()
                    break
                except Exception as exc:
                    run["status"] = f"error: {exc}"
                    failed.append(run["folder"])
                    log(f"[{done}/{len(runs)}] ERROR {run['folder']}: {exc}")
                    continue
                mark = "=" if run["status"] == "skipped" else "+"
                log(f"[{done}/{len(runs)}] {mark} {run['folder']} "
                    f"({run.get('files', 0)} files) {run.get('bin', '')} "
                    f"{run.get('message', '')}")
                for warn in run.get("warnings", []):
                    log(f"        ! {warn}")
        except KeyboardInterrupt:
            log("중단됨 - 다시 실행하면 이어서 받습니다.")

    index = write_index(all_runs)
    log(f"\n저장 위치: {REPORT_DIR}")
    log(f"인덱스: {index}")
    if failed:
        log(f"실패 {len(failed)}건: {', '.join(failed[:10])}")


if __name__ == "__main__":
    main()
