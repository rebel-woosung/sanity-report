#!/usr/bin/env python3
"""Run the sanity analysis over already-fetched data (runs.csv -> result.html) and open it."""

import argparse
import platform
import shutil
import subprocess
from pathlib import Path

import build_result_html
import build_run_data

WSL_CHROME_PATHS = (
    "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
    "/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe",
)


def open_in_browser(path: Path) -> None:
    if not path.is_file():
        return
    if "microsoft" in platform.uname().release.lower():
        chrome = next((p for p in WSL_CHROME_PATHS if Path(p).is_file()), None)
        if chrome is None:
            print("Chrome not found under /mnt/c; skipping browser open.")
            return
        win = subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True).stdout.strip()
        subprocess.Popen([chrome, win], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        opener = "open" if platform.system() == "Darwin" else "xdg-open"
        if shutil.which(opener) is None:
            print(f"'{opener}' not found; skipping browser open.")
            return
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Opened in browser: {path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the sanity result page.")
    parser.add_argument("--no-open", action="store_true", help="Do not open result.html after the run.")
    args = parser.parse_args()

    for step in (build_run_data.main, build_result_html.main):
        rc = step()
        if rc:
            return rc
    if not args.no_open:
        open_in_browser(build_result_html.OUT_HTML)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
