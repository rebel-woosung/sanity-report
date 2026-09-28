#!/usr/bin/env python3
"""Per-build sanity FAIL page (Fail Summary + Fail Cases) -> data/viewer/result.html."""

import csv
import html
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRT_COMMON = HERE.parent / "srt" / "common.py"
RUNS_CSV = HERE / "data" / "runs.csv"
OUT_HTML = HERE / "data" / "viewer" / "result.html"
DETAIL_COLUMNS = ["card", "fails", "time (UTC)", "bin / message", "stage / uart"]
STAGE_NAMES = {
    "boot": "main_boot_stage",
    "sanity": "main_sanity_stage",
    "pcycle": "power_cycle_stage",
    "voltage": "power_cycle_stage (voltage)",
    "gpio_check": "gpio_check_stage",
    "pmic_write_boot": "pmic_write_stage (boot)",
    "pmic_write_sanity": "pmic_write_stage (sanity)",
    "prov_otp_boot": "provisioning_otp_stage (boot)",
    "prov_otp_sanity": "provisioning_otp_stage (sanity)",
    "qg_hbm": "quality_gate_stage (hbm)",
    "qg_loopback": "quality_gate_stage (loopback)",
}

_spec = importlib.util.spec_from_file_location("srt_common", SRT_COMMON)
srt_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(srt_common)

CSS = """
  :root {
    color-scheme: light;
    --page: #f9f9f7; --surface: #fcfcfb; --text: #0b0b0b; --secondary: #52514e;
    --muted: #898781; --grid: #e1e0d9; --group-border: #c3c2b7; --head-bg: #f2f1ec;
    --fail: #c0362c;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      color-scheme: dark;
      --page: #0d0d0d; --surface: #1a1a19; --text: #ffffff; --secondary: #c3c2b7;
      --muted: #898781; --grid: #2c2c2a; --group-border: #4a4a47; --head-bg: #232321;
      --fail: #f85149;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; padding: 24px 24px 56px; background: var(--page); color: var(--text);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif; font-size: 14px; line-height: 1.5; }
  .wrap { max-width: 1240px; margin: 0 auto; }
  h1 { font-size: 20px; margin: 8px 0 4px; }
  .summary { color: var(--secondary); margin: 0 0 16px; font-size: 13px; }
  .summary b { color: var(--text); font-variant-numeric: tabular-nums; }
  .wrap > input[name="menu"], .failwrap > input { position: absolute; opacity: 0; width: 0; height: 0; }
  .menu { display: flex; gap: 4px; margin: 4px 0 20px; border-bottom: 2px solid var(--grid);
    position: sticky; top: 0; z-index: 5; background: var(--page); }
  .menu label { padding: 10px 18px; cursor: pointer; font-size: 14px; font-weight: 600;
    color: var(--secondary); border-bottom: 2px solid transparent; margin-bottom: -2px; }
  .menu label:hover { color: var(--text); }
  #m-summary:checked ~ .menu label[for="m-summary"],
  #m-fails:checked ~ .menu label[for="m-fails"] { color: var(--text); border-bottom-color: var(--text); }
  section.view { display: none; }
  #m-summary:checked ~ #summary, #m-fails:checked ~ #fails { display: block; }
  .scroll { overflow-x: auto; border: 1px solid var(--grid); border-radius: 10px; }
  table { border-collapse: collapse; width: 100%; background: var(--surface); font-variant-numeric: tabular-nums; }
  thead th { background: var(--head-bg); font-size: 12px; font-weight: 600; color: var(--secondary);
    padding: 10px 12px; white-space: nowrap; border-bottom: 1px solid var(--group-border); text-align: left; }
  td { padding: 9px 12px; border-top: 1px solid var(--grid); }
  .empty { color: var(--muted); }
  .fail { color: var(--fail); font-weight: 600; }

  #summary thead th { text-align: right; }
  #summary thead th:first-child { text-align: left; }
  #summary td.build { background: var(--head-bg); font-weight: 600; white-space: nowrap; }
  #summary td.num { text-align: right; white-space: nowrap; }
  #summary td.ver { text-align: right; white-space: nowrap; color: var(--secondary); line-height: 1.2; }
  #summary tr.total > td { border-top: 2px solid var(--group-border); font-weight: 700; }
  .fail-toggle { font: inherit; color: inherit; background: none; cursor: pointer;
    border: 1px solid color-mix(in srgb, var(--fail) 40%, transparent); border-radius: 4px;
    padding: 0 6px; }
  .fail-toggle:hover, .fail-toggle.open { background: color-mix(in srgb, var(--fail) 12%, transparent); }
  #summary tbody tr.sdetail { display: none; }
  #summary tbody tr.sdetail.open { display: table-row; }
  #summary tr.sdetail > td { padding: 4px 12px 12px 40px; background: var(--head-bg);
    border-top: 0; font-weight: 400; }
  .dtable { border: 1px solid var(--grid); border-radius: 6px; }
  #summary .dtable thead th { text-align: left; padding: 5px 10px; }
  #summary .dtable td { padding: 5px 10px; font-size: 13px; vertical-align: top; }
  #summary .dtable tr.group-start > td { border-top: 2px solid var(--group-border); }
  #summary .dtable td.serial, #summary .dtable td.tests { vertical-align: middle; white-space: nowrap; font-weight: 600; }
  #summary .dtable td.tests { text-align: center; color: var(--secondary); font-weight: 400; }
  #summary .dtable td.nowrap { white-space: nowrap; }

  .fail-layout { display: flex; gap: 20px; align-items: flex-start; }
  .sidebar { flex: none; width: 104px; position: sticky; top: 64px;
    max-height: calc(100vh - 80px); overflow-y: auto; }
  .sgroup + .sgroup { margin-top: 14px; }
  .sgroup-title { font-size: 11px; font-weight: 700; letter-spacing: .06em; color: var(--muted); padding: 0 10px 4px; }
  .sidebar label { display: block; padding: 5px 10px; cursor: pointer; font-size: 13px; font-weight: 600;
    color: var(--secondary); white-space: nowrap; border-left: 2px solid transparent; border-radius: 0 6px 6px 0; }
  .sidebar label:hover { color: var(--text); }
  .sidebar label .cnt { color: var(--muted); font-weight: 400; margin-left: 4px; }
  .fail-main { flex: 1; min-width: 0; }
  .panel { display: none; }
  .panel-head { font-size: 16px; font-weight: 700; margin: 0 0 10px; }
  #fails td { vertical-align: top; }
  #fails tr.group-start > td { border-top: 2px solid var(--group-border); }
  #fails td.serial, #fails td.tests { vertical-align: middle; white-space: nowrap; font-weight: 600; }
  #fails td.tests { text-align: center; color: var(--secondary); font-weight: 400; }
  #fails td.nowrap { white-space: nowrap; }
  #fails td.sub { color: var(--secondary); font-size: 13px; white-space: nowrap; }
  .bin-val { font-weight: 700; }
  .msg { display: block; font-size: 12px; color: var(--secondary); }
  a.log { color: var(--secondary); font-size: 12px; }
  @media (max-width: 720px) {
    body { padding: 16px 16px 40px; }
    .fail-layout { flex-direction: column; gap: 12px; }
    .sidebar { position: static; width: 100%; max-height: none; display: flex; gap: 12px; overflow-x: auto; }
    .sgroup { display: flex; align-items: center; }
    .sgroup + .sgroup { margin-top: 0; }
    .sidebar label { border-left: 0; border-radius: 6px; }
  }
"""


SUMMARY_JS = """
document.getElementById("summary").addEventListener("click", function (e) {
  var btn = e.target.closest(".fail-toggle");
  if (!btn) return;
  var detail = btn.closest("tr").nextElementSibling;
  if (!detail || !detail.classList.contains("sdetail")) return;
  detail.classList.toggle("open");
  btn.classList.toggle("open");
});
"""


def esc(v):
    return html.escape(str(v or ""))


def cell(v):
    v = str(v or "").strip()
    return esc(v) if v else '<span class="empty">&ndash;</span>'


def fmt_ts(ts):
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[9:11]}:{ts[11:13]}"


def load_runs():
    if not RUNS_CSV.is_file():
        return []
    with open(RUNS_CSV, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r.get("card")]


def device_stats(runs):
    """One dict per failed card: build, its FAIL runs in time order, versions."""
    per_card = {}
    for r in runs:
        per_card.setdefault(r["card"], []).append(r)
    devices = []
    for card, rs in per_card.items():
        rs.sort(key=lambda r: r["ts"])
        devices.append({
            "card": card,
            "build": srt_common.build_label(card),
            "order": srt_common.build_order(card),
            "runs": rs,
            "cp_fw": {r["cp_fw"] for r in rs if r["cp_fw"]},
            "smc_fw": {r["smc_fw"] for r in rs if r["smc_fw"]},
            "pgm": {r["pgm_version"] for r in rs if r["pgm_version"]},
        })
    return devices


def summarize(devices):
    builds = {}
    for d in devices:
        b = builds.setdefault(d["build"], {
            "order": d["order"], "cards": 0, "runs": 0, "repeat": 0, "repeat_devs": [],
            "cp_fw": set(), "smc_fw": set(), "pgm": set(),
        })
        b["order"] = max(b["order"], d["order"])
        b["cards"] += 1
        b["runs"] += len(d["runs"])
        if len(d["runs"]) >= 2:
            b["repeat"] += 1
            b["repeat_devs"].append(d)
        b["cp_fw"] |= d["cp_fw"]
        b["smc_fw"] |= d["smc_fw"]
        b["pgm"] |= d["pgm"]
    return dict(sorted(builds.items(), key=lambda kv: kv[1]["order"], reverse=True))


def stage_name(r):
    code = (r.get("stage") or "").strip()
    prefix = (r.get("message") or "").split(":", 1)[0].strip()
    if code == "boot" and prefix.endswith("_stage"):
        return prefix
    return STAGE_NAMES.get(code, code)


def render_summary(builds):
    labels = ["build", "fail cards", "fail runs", "repeat fail", "cp_fw", "smc_fw", "pgm_version"]
    ver_keys = ["cp_fw", "smc_fw", "pgm"]
    num_keys = ["cards", "runs", "repeat"]

    def ver(s):
        return "<br>".join(esc(v) for v in sorted(s)) or '<span class="empty">&ndash;</span>'

    def num_cell(k, b):
        v = b[k]
        if k == "repeat" and v:
            v = f'<button type="button" class="fail-toggle">{v}</button>'
        return f'<td class="num{" fail" if k == "cards" else ""}">{v}</td>'

    def detail(devs, show_build):
        if not devs:
            return ""
        head = "".join(f"<th>{h}</th>" for h in
                       (["build"] if show_build else []) + DETAIL_COLUMNS)
        rows = []
        for d in sorted(devs, key=lambda d: d["runs"][0]["ts"]):
            rows.append(render_device(d, show_build))
        return (f'<tr class="sdetail"><td colspan="{len(labels)}">'
                f'<table class="dtable"><thead><tr>{head}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></td></tr>')

    def row(name, b, tag=""):
        nums = "".join(num_cell(k, b) for k in num_keys)
        vers = "".join('<td class="ver"></td>' if tag == "total"
                       else f'<td class="ver">{ver(b[k])}</td>' for k in ver_keys)
        return (f'<tr class="{tag}"><td class="build">{esc(name)}</td>{nums}{vers}</tr>'
                + detail(b["repeat_devs"], tag == "total"))

    body = [row(n, b) for n, b in builds.items()]
    if builds:
        total = {k: sum(b[k] for b in builds.values()) for k in num_keys}
        total["repeat_devs"] = [d for b in builds.values() for d in b["repeat_devs"]]
        body.append(row("Total", total, "total"))
    head = "".join(f"<th>{esc(h)}</th>" for h in labels)
    return (f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def build_family(name):
    for prefix in ("MP", "PVT", "DVT"):
        if name.upper().startswith(prefix):
            return prefix
    return "Week"


def run_cells(r):
    when = f'<td class="nowrap">{esc(fmt_ts(r["ts"]))}</td>'
    stage = cell(stage_name(r)) + (f'<span class="msg">{esc(r["uart"])}</span>' if r["uart"] else "")
    bin_html = (f'<span class="bin-val fail">{cell(r["bin"])}</span>'
                f'<span class="msg">{esc(r["message"])}</span>')
    return when + f"<td>{bin_html}</td><td>{stage}</td>"


def render_device(d, show_build=False):
    rs = d["runs"]
    out = []
    for i, r in enumerate(rs):
        dev = ""
        if i == 0:
            span = f' rowspan="{len(rs)}"' if len(rs) > 1 else ""
            lead = f'<td class="serial"{span}>{esc(d["build"])}</td>' if show_build else ""
            dev = (lead + f'<td class="serial"{span}>{esc(d["card"])}</td>'
                   f'<td class="tests"{span}>{len(rs)}</td>')
        out.append(f'<tr class="{"group-start" if i == 0 else ""}">{dev}{run_cells(r)}</tr>')
    return "".join(out)


def render_fails(devices):
    by_build = {}
    for d in devices:
        by_build.setdefault(d["build"], []).append(d)
    ordered = sorted(by_build.items(), key=lambda kv: max(x["order"] for x in kv[1]), reverse=True)

    head = "".join(f"<th>{h}</th>" for h in DETAIL_COLUMNS)
    radios, panels, families, css = [], [], {}, []
    for i, (name, devs) in enumerate(ordered):
        devs.sort(key=lambda d: d["runs"][0]["ts"])
        radios.append(f'<input type="radio" name="wk" id="wk{i}"{" checked" if i == 0 else ""}>')
        families.setdefault(build_family(name), []).append(
            f'<label for="wk{i}">{esc(name)}<span class="cnt">{len(devs)}</span></label>')
        rows = "".join(render_device(d) for d in devs)
        panels.append(f'<div class="panel" id="p{i}"><div class="panel-head">{esc(name)}</div>'
                      f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
                      f'<tbody>{rows}</tbody></table></div></div>')
        css.append(f'#wk{i}:checked ~ .fail-layout #p{i} {{ display: block; }}')
        css.append(f'#wk{i}:checked ~ .fail-layout label[for="wk{i}"] '
                   '{ color: var(--text); background: var(--head-bg); border-left-color: var(--text); }')
    sidebar = "".join(
        f'<div class="sgroup"><div class="sgroup-title">{esc(f)}</div>{"".join(ls)}</div>'
        for f, ls in families.items())
    markup = (f'<div class="failwrap">{"".join(radios)}<div class="fail-layout">'
              f'<nav class="sidebar">{sidebar}</nav><div class="fail-main">{"".join(panels)}</div>'
              f'</div></div>')
    n_runs = sum(len(d["runs"]) for d in devices)
    counts = (f"<b>{n_runs}</b> fail runs &middot; <b>{len(devices)}</b> cards &middot; "
              f"<b>{len(ordered)}</b> builds")
    return markup, "\n  ".join(css), counts


def render_html(runs, devices, builds):
    fail_markup, fail_css, fail_counts = render_fails(devices)
    dates = sorted(r["ts"] for r in runs)
    span = f"{fmt_ts(dates[0])[:10]} ~ {fmt_ts(dates[-1])[:10]}" if dates else "-"
    summary_counts = (f"<b>{len(builds)}</b> builds &middot; <b>{len(devices)}</b> fail cards &middot; "
                      f"<b>{len(runs)}</b> fail runs ({span})")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sanity Fail Result</title>
<style>{CSS}
  {fail_css}
</style>
</head>
<body>
  <div class="wrap">
    <input type="radio" name="menu" id="m-summary" checked>
    <input type="radio" name="menu" id="m-fails">
    <nav class="menu">
      <label for="m-summary">Fail Summary</label>
      <label for="m-fails">Fail Cases</label>
    </nav>
    <section id="summary" class="view">
      <h1>Sanity Fail Summary</h1>
      <p class="summary">{summary_counts}</p>
      {render_summary(builds)}
    </section>
    <section id="fails" class="view">
      <h1>Sanity Fail Cases</h1>
      <p class="summary">{fail_counts}</p>
      {fail_markup}
    </section>
  </div>
<script>{SUMMARY_JS}</script>
</body>
</html>
"""


def main():
    runs = load_runs()
    if not runs:
        print(f"runs.csv 가 없거나 비었습니다: {RUNS_CSV} (build_run_data.py 먼저 실행)")
        return 1
    devices = device_stats(runs)
    builds = summarize(devices)
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(render_html(runs, devices, builds), encoding="utf-8")
    print(f"Wrote result.html [{len(builds)} builds, {len(devices)} fail cards, "
          f"{len(runs)} fail runs] to {OUT_HTML}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
