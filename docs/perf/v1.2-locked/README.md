# v1.2 잠금용 100문장 평가: 실행 순서 (사용자 PC)

잠금용 문장은 저장소·서버·채팅 어디에도 올리지 않습니다. 아래 명령은 모두 **사용자 PC**에서 실행하고, 문장 파일과 응답 폴더는 저장소 **밖**(예: `~/medipath-locked/`)에 둡니다. 결과는 개수와 비율만 나옵니다.

## 비교할 방식 (확정)

| 방식 | 진료과 | 위급 |
|---|---|---|
| A. 재학습 모델 + 확신 < 0.3이면 E1 | 모델, 확신이 낮거나 증상 0개면 LLM | 규칙 OR (**E1을 부른 응답만**) E1, 위급이면 24 |
| B. E1 진료과 + 위급 규칙 | LLM | 규칙 OR LLM, 위급이면 24 |
| (참고) 지금 모델만, 재학습 모델만, 확신 0.5·0.7 | | |

기준 τ=0.3은 개발용 50문장에서 정했습니다. 후보 A의 위급은 E1을 실제로 부른 응답에만 E1 판단을 더합니다(2026-12-24 수정, 개발용 k30: 96% / 82%, 위급 놓침 1, E1 호출 19.3%; 이전 방식은 96% / 84%, 놓침 0). `e3.md`의 "(참고)" 행이 이전 방식입니다. 잠금용 결과를 보고 τ를 바꾸지 않습니다.

## 0. 준비

```bash
cd ~/Medi-Path-ai && git pull
```

```bash
cd ml-service && python -m pip install -r requirements.txt
```

773종 원본 데이터를 `data/raw/kaggle_diseases_symptoms_773/`에 받습니다(`data/v12/build_symptom_vocab.py` 맨 위의 명령). 받은 뒤 모델을 학습합니다(약 4분).

```bash
python -m triage.train_v12
```

## 1. 문장 변환 (개수만 출력)

```bash
python -m llm.dept_eval convert --xlsx ~/medipath-locked/평가문장.xlsx --sheet 잠금용100 --out ~/medipath-locked/locked100.jsonl
```

## 2. 응답 수집 (LLM 호출)

각 명령을 먼저 `--dry-run`으로 돌려 호출 수를 확인합니다. 두 명령은 **동시에 돌리지 않습니다.**

G3: 확대 사전 추출 (e0, 100문장 × 3회 = 300회)

```bash
python -m llm.dept_eval collect --arm e0 --cases ~/medipath-locked/locked100.jsonl --vocab ../data/v12/symptoms_draft.csv --k 30 --out ~/medipath-locked/g3-k30 --env-file ../.env
```

G2: LLM 진료과 (e1, 300회)

```bash
python -m llm.dept_eval collect --arm e1 --cases ~/medipath-locked/locked100.jsonl --out ~/medipath-locked/e1 --env-file ../.env
```

G1: 지금 사전 추출 (e0, 300회, **선택**). 지금 모델과 비교할 때만 필요합니다.

```bash
python -m llm.dept_eval collect --arm e0 --cases ~/medipath-locked/locked100.jsonl --out ~/medipath-locked/g1 --env-file ../.env
```

**크레딧**: 개발용 때 305회에 약 2,820을 썼습니다(1회 약 9). G3와 G2를 합친 600회는 약 5,500, G1까지 넣으면 약 8,300입니다. 중단 기준은 누적 15,000 또는 잔액 8,000 미만입니다. 수집 전에 잔액을 확인하고, 부족하면 G1을 뺍니다.

## 3. 채점 (LLM 호출 없음)

```bash
python -m triage.v12_eval --cases ~/medipath-locked/locked100.jsonl --e1-runs ~/medipath-locked/e1 --g3-runs ~/medipath-locked/g3-k30 --g1-runs none --out ~/medipath-locked/score
```

G1을 수집했다면 `--g1-runs ~/medipath-locked/g1`로 바꿉니다. 추출 품질 표(증상 0개 비율, 위급 규칙 적중)는 아래 명령으로 봅니다.

```bash
python -m llm.dept_eval report ~/medipath-locked/g3-k30 --cases ~/medipath-locked/locked100.jsonl --out ~/medipath-locked/extract
```

`score/e3.md` 맨 위의 "채점 문장 n / 100"과 문장별 응답 수를 먼저 확인하세요. 빠진 문장이나 3회가 안 되는 문장이 있으면 **경고**가 나오고, 그때는 같은 collect 명령을 다시 돌려 마저 수집합니다(이미 받은 응답은 건너뜁니다). `score/e3.md`에는 문장, 근거 조각, 문장 번호가 들어가지 않습니다. `extract/extract.md`에는 번호와 개수만 들어가고 문장·근거 조각은 들어가지 않습니다. 이 두 파일만 공유하면 됩니다.

## 4. 판단 기준 (확정: 사용자, 2026-12-23, 수집 전)

모델 교체 기준이므로 수집 전에 확정했습니다(AGENTS.md 5절). 잠금용 결과를 본 뒤에는 바꾸지 않습니다.

- **위급 놓침이 0이 아닌 방식은 채택하지 않습니다.**
- A와 B의 다수결 정확도(정답만) 차이가 5%p 이내이면 A를 우선합니다. 모델이 진료과를 맡는 몫이 크고, LLM 장애에도 덜 흔들리기 때문입니다.
- B가 5%p 넘게 높으면 B 구조를 따로 검토합니다(계획 9절).
- 어느 쪽이든 운영 반영은 사전·모델·진료과 매핑을 함께 바꾸는 별도 PR로 하고, 회귀 26건을 다시 돌립니다. 진료과 매핑 초안은 사용자 검토를 먼저 받습니다.
