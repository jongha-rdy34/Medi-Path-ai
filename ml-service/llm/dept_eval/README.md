# v1.2 진료과 평가 도구 (E0 · E1)

v1.2 데이터 실험 계획 6·7·10.1절의 G1·G2를 돌리는 도구입니다. 운영 코드·모델·매핑·프롬프트는 바꾸지 않습니다.

| 단계 | 어디서 | LLM 호출 | 하는 일 |
|---|---|---|---|
| 수집 `python -m llm.dept_eval collect` | ml-service | 있음 | E0(지금 추출) 또는 E1(Gemini에게 진료과 직접 질문)의 응답 원본을 `runs/<문장 파일>/responses.jsonl`에 저장 |
| 채점 `python manage.py dept_eval` | backend | **없음** | E0 응답을 지금 흐름(분류 모델, 매핑, 위급 규칙)에 다시 넣어 1순위 진료과를 계산하고, E1과 함께 지표 계산 |

- **E0**: 서비스와 같은 설정(`app.main.load_llm`: 프롬프트, 후보 30개, 모델·대체 모델, 재시도, 시간 제한)으로 첫 문장만 추출합니다. 채점할 때 추가 질문 카드는 모두 "잘 모르겠어요"로 답합니다. 새 정보가 없는 답이라 결과는 첫 문장으로만 정해지고, ml-service도 이런 답은 LLM에 보내지 않습니다.
- **E1**: 같은 모델, 같은 temperature(0)로 문장과 진료과 코드표(`data/mappings/departments.csv`)만 보내고, JSON으로 1순위 코드, 대안 최대 2개, 위급 여부를 받습니다. 프롬프트는 `direct.py`에 있고 테스트가 해시로 고정합니다(2026-12-23). 결과를 보고 고치지 않습니다.
- **반복**: 문장마다 3회(`--reps`). 반복 번호가 키에 들어가므로 같은 문장도 매번 실제로 호출합니다.
- **이어서 실행**: 끊기면 같은 명령을 다시 실행합니다. 끝난 항목은 건너뜁니다. 실패한 항목은 다음 실행 때 다시 묻습니다. 추출 프롬프트·사전·필터가 바뀌면(v1.1.1 등) E0 키가 바뀌어 다시 잽니다.
- **호출 상한**: 재시도와 대체 모델 호출까지 모든 API 호출을 같은 출력 폴더의 `calls.json`에 누적해 셉니다. `--max-calls`(기본 300)에 닿으면 멈춥니다. 실행 전에 예정 호출 수를 출력합니다(`--dry-run`이면 출력만 하고 끝).
- **속도**: 호출 시작 간격은 4초 이상(기본 4.5초)입니다. 429가 3번 이어지면 멈춥니다.
- **실제 응답 모델**: 응답마다 `served_model`을 기록합니다. 대체 모델(3.1) 응답 수와, 대체 응답이 없는 문장만의 결과를 따로 보고합니다.
- **잠금용 문장**: `--cases`로 `dev50.jsonl`이 아닌 파일을 주면 비공개로 다룹니다. 문장, 근거 조각(evidence), 위급 이유 문장, E1의 원문 응답을 파일과 화면 어디에도 남기지 않습니다. 채점 결과에도 번호, 진료과 코드, 개수만 남습니다. xlsx 시트는 `python -m llm.dept_eval convert --xlsx <파일> --sheet 잠금용100 --out <PC 경로>.jsonl`로 바꿉니다(개수만 출력).
- 키는 `--env-file`로 지정한 `.env`에서 `GEMINI_API_KEY`, `GOOGLE_GEMINI_BASE_URL` 등 LLM 설정 이름만 읽습니다. 값은 출력하지 않습니다.

## 개발용 50문장

`dev50.jsonl`은 `medipath-v1.2-평가문장.xlsx`의 `개발용50` 시트를 `convert`로 바꾼 파일입니다(가상 문장, 정답은 2026-12-23 사용자 확정). 12개 분야, 위급 6문장. 개발용이라 **일반화 성능이 아닙니다**.

## 실행 (Windows PowerShell, 사용자 PC)

저장소 루트의 `.env`에 `GEMINI_API_KEY=<GMS 키>`, `GOOGLE_GEMINI_BASE_URL=<GMS 주소>`가 있어야 합니다. 운영 서버에서는 돌리지 않습니다.

```powershell
cd ml-service
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m llm.dept_eval collect --arm e0 --dry-run
.\.venv\Scripts\python.exe -m llm.dept_eval collect --arm e0 --env-file ..\.env --limit 5 --reps 1
.\.venv\Scripts\python.exe -m llm.dept_eval collect --arm e1 --env-file ..\.env --limit 5 --reps 1
.\.venv\Scripts\python.exe -m llm.dept_eval collect --arm e0 --env-file ..\.env
.\.venv\Scripts\python.exe -m llm.dept_eval collect --arm e1 --env-file ..\.env
```

시험 실행(5문장 × 1회 × 2방식 = 10회)의 응답은 G1·G2의 1회차로 그대로 쓰이므로 합계는 300회를 넘지 않습니다. 결과는 `ml-service\llm\dept_eval\runs\dev50\`에 쌓입니다.

채점은 LLM을 부르지 않습니다. ml-service 서버(모델 파일 `ml-service/models/dropout-2026.11.0.joblib` 필요, 키 불필요)를 띄우고 backend에서 실행합니다.

```powershell
cd ml-service; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8001
cd backend; py -3.12 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py dept_eval --runs ..\ml-service\llm\dept_eval\runs\dev50
```

`runs\dev50\score.md`, `score.json`이 생깁니다. 채점은 DB에 아무것도 쓰지 않습니다.

## G3: 확대 사전 추출 (bash, 사용자 PC)

E0 추출을 그대로 쓰고 사전만 `data/v12/symptoms_draft.csv`(331개, 위험 요인 제외)로 바꿉니다. 후보 k=30과 k=50을 각각 3회 돌립니다(150회 + 150회). 출력 폴더가 다르므로(`runs/dev50-g3-k30`, `runs/dev50-g3-k50`) 서로, 그리고 G1 결과와 섞이지 않습니다. **한 번에 하나씩** 실행합니다.

```bash
cd ml-service
python -m llm.dept_eval collect --arm e0 --vocab ../data/v12/symptoms_draft.csv --k 30 --env-file ../.env --dry-run
python -m llm.dept_eval collect --arm e0 --vocab ../data/v12/symptoms_draft.csv --k 30 --env-file ../.env
python -m llm.dept_eval collect --arm e0 --vocab ../data/v12/symptoms_draft.csv --k 50 --env-file ../.env
```

비교 보고(LLM 호출 없음). G1 E0 결과 폴더를 함께 넣으면 같은 표에 나옵니다.

```bash
python -m llm.dept_eval report ../docs/perf/v1.2-baseline llm/dept_eval/runs/dev50-g3-k30 llm/dept_eval/runs/dev50-g3-k50 --out ../docs/perf/v1.2-g3
```

지표: 증상 0개 비율, 근거 확인 통과율(남은 증상 / (남은 증상 + 근거 문제로 버린 증상)), 새 증상 ID 비율, 3회 같은 증상 집합, 위급 문장에서 규칙 켜짐·규칙 OR LLM 다수결, 비위급 문장에서 규칙 켜짐. 진료과 정확도는 재지 않습니다. 지금 분류 모델은 새 증상을 모르므로, 정확도 비교는 모델을 다시 학습한 뒤(E3/E4)에 합니다.
