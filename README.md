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
