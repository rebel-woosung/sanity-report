# Sanity FAIL 로그 다운로더

rblnconnect의 sanity 리포트를 받아 `report/` 아래에 풀어놓는 단일 스크립트입니다.

```bash
python fetch_fail_logs.py
```

대상 모델·사이트·기간 등은 CLI 인자가 아니라 [fetch_fail_logs.py](fetch_fail_logs.py) 상단 `설정` 블록에서 고칩니다.

## 토큰

플랫폼 액세스 토큰(Bearer JWT)이 필요합니다. **수명 20분**이라 실행 직전에 새로 받아야 합니다.

1. https://www.rblnconnect.ai 로그인
2. DevTools → Network → `/o/` 로 필터 → 아무 요청이나 클릭
3. Request Headers의 `authorization: Bearer <JWT>` 에서 JWT만 복사
4. `.token` 파일에 저장 (또는 `export RBLN_TOKEN=<jwt>`)

만료된 토큰이면 실행 시 남은 시간과 함께 바로 중단됩니다.

## 결과물

```
report/
├── index.csv                                 # 전체 목록 (조건 일치분 전부)
└── 267339830000001_FAIL_20260714T073339Z/    # {카드 시리얼}_{결과}_{타임스탬프}
    ├── result.json                           # bin, message, FW 버전, station
    ├── run_results.json                      # binning history
    ├── test_log/                             # 압축 해제된 로그 트리
    └── .complete                             # 완료 마커
```

`index.csv` 컬럼: `date, card, result, bin, message, cp_fw, smc_fw, pgm_version, folder`

`.complete` 가 있는 폴더는 건너뛰므로 중간에 끊겨도 다시 실행하면 이어받습니다. 다시 받으려면 `FORCE=True` 또는 해당 폴더 삭제.

## 특정 카드만 PASS/FAIL 전부 받기

```bash
python fetch_card_logs.py
```

[fetch_card_logs.py](fetch_card_logs.py) 상단 `CARDS`에 넣은 카드 시리얼의 sanity run을 결과와 상관없이 전부 받습니다.
FAIL은 `report/`, PASS는 `report_pass/`에 받고, 각 폴더의 `index.csv`는 덮어쓰지 않고 기존 행에 합칩니다.

## 결과 정리 (build별 Fail Summary / Fail Cases)

`report/`에 받아 둔 **FAIL 리포트만** 집계합니다 (PASS는 보지 않음). `script/srt`의 `result.html`과 같은 형태입니다.

```bash
python fetch_fail_logs.py   # FAIL 리포트 수집 (위 내용)
python main.py              # runs.csv -> result.html 생성 후 브라우저 열기 (--no-open 으로 끄기)
```

1. `build_run_data.py` → `data/runs.csv` — `report/`의 FAIL run 하나당 한 행.
   `run_results.json`의 binning history에서 fail을 낸 `stage`/`uart`를 채우고, `server.log` 경로를 남깁니다.
2. `build_result_html.py` → `data/viewer/result.html`

build 라벨(DVT8, PVT1, …)은 카드 시리얼로 정하며 `script/srt/common.py`의 `build_label`을 그대로 불러 씁니다. build 표를 고칠 때는 srt 쪽만 고치면 됩니다.

### Fail Summary

| 컬럼 | 의미 |
|---|---|
| `fail cards` | FAIL run이 있는 카드 수 |
| `fail runs` | FAIL run 수 |
| `repeat fail` | FAIL run이 2회 이상인 카드 수 |
| `top 3 bins (runs)` | 가장 많이 나온 bin 3개와 run 수 |
| `cp_fw` / `pgm_version` | 그 build의 FAIL run에서 나온 버전 전부 |

### Fail Cases

왼쪽 사이드바에서 build를 골라 봅니다(최신 build가 위, 옆 숫자는 카드 수). 카드마다 FAIL run을 시간순으로 보여주고,
`log` 칸의 `server.log` 링크로 바로 로그를 열 수 있습니다.
