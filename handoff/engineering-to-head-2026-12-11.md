# 인계장: 엔지니어링 agent → Head (2026-12-11)

> 2026-12-11 팀 회의 결정에 따라 엔지니어링 agent는 **사용자에게 직접 보고**합니다. 이 문서는 Head가 상황을 따라잡기 위한 기록이며, Head에게 메시지로 보내지 않았습니다.

## 1. 회의 결정 요약 (사용자 확정)
- T50 BERT 폐기(일반인 59문장 0.627 vs 현재 0.966), T51 닫음. RAG·Agent는 새로 만들지 않음(기존 매핑이 그 역할).
- Elasticsearch·Logstash 제외. T60 응급실 실시간(API → Producer → Kafka → Flink → PostgreSQL)은 @ley-21 담당, 엔지니어링 agent는 건드리지 않음.
- 응답 기록은 Kafka 없이 결과 확정 시 Django가 1건 저장(팀원 순서도 안 B).
- HDFS·Airflow·Spark는 배포 서버(GCP e2-standard-4, 16GB)에 올림.
- 개인정보 원칙 변경: 원문 전체는 기본 미저장, 근거 조각(30자)은 마스킹 후 저장, 동의 원문은 마스킹 후 30일, 앱 의견은 마스킹 후 저장·HDFS 분석, 좌표·IP·숨긴 민감 질환명은 어디에도 저장하지 않음, 저장분은 LLM에 보내지 않음.
- 엔지니어링 agent 담당: A '잘 모르겠어요'(12/12), B 증상 추출 근거(12/14), C 상담 기록 일 단위 배치 T54(12/16), D 피드백(12/18). 기능 동결 12/19.

## 2. 완료해서 push한 브랜치 (머지는 사용자)
| 브랜치 | 내용 | 검증 |
|---|---|---|
| `docs/planning/meeting-1211-decisions` | 위 결정을 AGENTS.md 4절·SPEC 6절·plan·todo·T50 문서에 반영, 이 인계장 | 문서만 |
| `feat/web-frontend/dont-know-option` | 모든 추가 질문 카드에 "잘 모르겠어요"(다른 선택 지움, LLM의 "모름"류와 합침, `질문 → 잘 모르겠어요`로 전송). ml-service는 추출 전에 그 조각을 뺌 | vitest 71, lint, build, E2E 4, ml-service 130. 실제 Gemini 4/4(처리 전 3/4: "설사나 구토가 있나요? → 잘 모르겠어요"에서 설사·구토 추출) |
| `feat/llm-assistant/symptom-evidence` | 증상마다 입력 근거 조각(evidence) 요구, 입력에 없으면 버리고 원인 코드만 로그. ml-service 계약 0.6.0(추가만). 백엔드는 evidence를 메모리에만 둠 | ml-service 134, backend 174, redocly. T13: F1 0.961 → 0.954, 정밀도 동일, 버려진 증상 0(`docs/perf/symptom-evidence.md`) |

머지 순서: A를 B보다 먼저(`ml-service/llm/gemini.py` 같은 곳을 고침). 결정 문서 브랜치는 순서 무관.

## 3. C·D 사용자 승인 내용 (2026-12-11)
- 동의 전 원문 보관: **Redis 컨테이너 추가**(영속화 끔, 메모리 상한 64MB, TTL 30분). 동의하면 DB로 옮기고 거절·만료 시 버림.
- `consult_log`·`consult_feedback` 보관 기간 **180일**.
- 테이블 3개(`consult_log`, `consult_feedback`, `consented_text`)는 초안대로. 변경 한 가지: **`helpful`은 예/아니오가 아니라 1~5점**.
  - 엔지니어링 agent 가정(구현 시 보고): 1~2점 = "도움 안 됨"(동의 원문 질문 표시, 오류 분석 대상), 4~5점 = 확인된 피드백(재학습 입력 후보), 3점 = 중립.
- D의 재학습 연결은 C를 먼저 끝내고, 빠듯하면 발표에서 "향후 계획"으로 돌릴지 보고.

## 4. 다음 작업 (엔지니어링 agent)
1. C(T54) `feat/data-pipeline/T54-consult-log-batch`: 상담 로그 저장, 서버 Airflow + Spark(local) + HDFS 단일 노드, `daily_consult_report` DAG(매일 01시 KST), 시뮬레이터 시연 데이터, `docs/deploy.md`.
2. D: 피드백 화면·API, 동의 원문(Redis → DB, 30일 삭제), 확인된 피드백만 재학습 선택 입력(표본 하한).
3. 끝나면 서버에서 사람이 실행할 명령 10줄 이내로 사용자에게 보고.

## 5. 참고
- Head는 이전에 HospitalFinder 토큰 Issue를 GitHub에 올렸음(UI-3 후속).
- 이 세션의 컨테이너가 2026-12-11에 교체돼 이전 로컬 상태(가상환경, 캐시)는 없음. 원격 브랜치는 모두 그대로.
