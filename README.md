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

카드 목록은 항상 **Build From~To 범위의 build**를 이어서 보여줍니다(최신 build가 위). 카드마다 FAIL run을
시간순으로 보여주고, `log` 칸의 `server.log` 링크로 바로 로그를 열 수 있습니다. 왼쪽 사이드바 build 버튼은
From / To의 **빠른 선택 버튼**입니다 — build를 누르면 From = To = 그 build, **전체**를 누르면 처음~끝(기본).
현재 범위와 같은 버튼(From = To인 build, 또는 처음~끝이면 **전체**)이 강조되고, 옆 숫자는 카드 수입니다.

표 위 필터 줄 (`script/srt` Fail Cases와 같은 방식, Vector 필터만 없음):

- **Build From / To** — `build_order` 순서로 범위를 정합니다. 범위 밖 build는 카드 목록에서 빠집니다. 사이드바 build 목록은 필터와 상관없이 항상 그대로 보이고,
  옆 숫자만 Fail 유형 · 검색 조건에 맞는 카드 수로 바뀝니다(0이면 흐리게).
- **Fail 유형** — bin 코드별 건수 상위 30개(30위 동점 포함, `TOP_FAIL_TYPES`)를 대표 증상과 함께
  보여주고(`f8-5 · CORE0 check failed (67)`), 나머지는 `그 외 N종`으로 묶습니다. 대표 증상은 그 bin에서 가장
  흔한 message에서 stage 접두어 · 괄호 안 상세 · CL 번호(`CLx`)를 뺀 문장입니다. 목록은 실행할 때마다 다시 셉니다.
  build를 고르면(사이드바 클릭 또는 Build From / To) 목록과 건수가 **그 build 범위의 fail run만으로** 다시
  만들어집니다 — 범위 안 상위 30개 + `그 외`. 고른 유형이 새 범위에 없으면 `전체`로 돌아갑니다.
  (대표 증상 문구는 전체 데이터 기준으로 고정)
- **검색** — card serial · bin · message 글자 일부.

거르는 단위는 카드입니다. run 하나라도 맞으면 카드가 남고, 맞지 않는 run 행은 흐리게 표시됩니다.

DVT 라벨이 없는 week 11 · 13 · 21 · 25 build는 Fail Cases(사이드바 · 필터 · 건수)에서 뺍니다
(`FAIL_CASES_SKIP_BUILDS`). Fail Summary 표에는 그대로 남습니다.
