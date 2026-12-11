# MediPath (메디패스)

**증상에서 진료까지, 더 나은 의료 선택의 시작**

MediPath: AI-Powered Symptom Triage & Hospital Navigation.
증상을 자연어로 입력하면 가능성 있는 질환 Top-3, 권장 진료과, 주변 병원을 안내하는 웹 서비스입니다. (포트폴리오 프로젝트, 2인 팀)

> **의료 고지**: MediPath의 결과는 의학적 진단이 아니며 참고용 안내입니다. 정확한 진단과 치료는 의료진에게 받으세요.
> 가슴 통증, 호흡곤란, 의식 저하 같은 위급 증상이 있으면 바로 119에 전화하세요.

## 스크린샷

375px 휴대폰 화면(2026-12-10, 화면 다듬기 후). 로컬 스택 + **stub AI**(E2E와 같은 고정 응답)로 찍어 질환·문장은 예시 값입니다. 화면에는 확률 숫자 대신 "가능성 높음·보통·낮음"만 보여 줍니다. 1280px와 다듬기 전 화면: `docs/perf/ui-polish/`. 실제 Gemini로 찍은 이전 화면과 시연 대본: `docs/perf/demo-main-knee.png` 등, `docs/demo/scenarios.md`, `docs/perf/demo-stability.md`.

| 첫 화면 | 추가 질문 카드 | 일반 결과 → 주변 병원 | 위급: 119·응급실 안내 | 진료과 바로 고르기 |
|---|---|---|---|---|
| <img src="docs/perf/ui-polish/after-m375-1-start.png" width="160" alt="첫 화면: 증상 입력창과 진료과를 이미 알고 있다면 버튼들"> | <img src="docs/perf/ui-polish/after-m375-2-questions.png" width="160" alt="질문별 카드와 선택지, 답변 보내기 버튼"> | <img src="docs/perf/ui-polish/after-m375-3-result.png" width="160" alt="가능성 있는 질환, 권장 진료과, 주변 병원"> | <img src="docs/perf/ui-polish/after-m375-4-emergency.png" width="160" alt="큰 119 전화 버튼과 응급실 찾기, 병원 목록 없음"> | <img src="docs/perf/ui-polish/after-m375-5-department.png" width="160" alt="진료과 주변 병원과 119 안내"> |

> 캡처의 **병원 목록은 가짜 데이터**입니다(계약 예시를 진료과에 맞춰 바꾼 값, 위치도 테스트 좌표). 이 환경에서는 공공데이터·Kakao API에 접근할 수 없어 지도도 표시되지 않았습니다.

## 실행

```bash
cp .env.example .env
docker compose --env-file .env -f infra/docker-compose.yml --profile core up --build
```

- 프론트엔드: http://localhost:5173
- 백엔드 상태: http://localhost:8000/api/health
- ml-service 상태: http://localhost:8001/health

배포(GCP 서울 VM, HTTPS): `docs/deploy.md`

## 문서
- `SPEC.md`: 무엇을 만드는지, 모듈 경계, 안전 원칙
- `tasks/plan.md`, `tasks/todo.md`: 일정과 태스크
- `AGENTS.md`: 사람과 AI 에이전트가 따르는 작업 규칙
- `contracts/`: API 계약(OpenAPI)
- `data/README.md`: 데이터 출처와 처리 방식
