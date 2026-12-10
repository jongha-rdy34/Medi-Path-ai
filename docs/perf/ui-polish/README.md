# 웹 화면 다듬기 (UI-3, 2026-12-10)

브랜치 `feat/web-frontend/ui-polish`. 기능과 문구는 바꾸지 않고 모양만 바꿨습니다.

## 캡처

로컬 스택 + stub AI(E2E와 같은 고정 응답), 병원 목록은 계약 예시의 가짜 데이터입니다. 지도는 이 환경에 Kakao 키가 없어 나오지 않습니다.
`before-*`는 UI-2(진료과 바로 고르기) 상태, `after-*`는 이 브랜치입니다.

| 화면 | 375px 전 | 375px 후 | 1280px 전 | 1280px 후 |
|---|---|---|---|---|
| 1 첫 화면 | [전](before-m375-1-start.png) | [후](after-m375-1-start.png) | [전](before-d1280-1-start.png) | [후](after-d1280-1-start.png) |
| 2 추가 질문 | [전](before-m375-2-questions.png) | [후](after-m375-2-questions.png) | [전](before-d1280-2-questions.png) | [후](after-d1280-2-questions.png) |
| 3 일반 결과 | [전](before-m375-3-result.png) | [후](after-m375-3-result.png) | [전](before-d1280-3-result.png) | [후](after-d1280-3-result.png) |
| 4 위급 | [전](before-m375-4-emergency.png) | [후](after-m375-4-emergency.png) | [전](before-d1280-4-emergency.png) | [후](after-d1280-4-emergency.png) |
| 5 진료과 바로 고르기 | [전](before-m375-5-department.png) | [후](after-m375-5-department.png) | [전](before-d1280-5-department.png) | [후](after-d1280-5-department.png) |

## 디자인 토큰

`frontend/src/styles/tokens.css`(전역 CSS 변수 `--mp-*`, `main.ts`에서 불러옴), 공통 클래스는 `frontend/src/styles/base.css`(`.mp-card`, `.mp-button--primary/--secondary`, `.mp-sr-only`, `:focus-visible`).

| 종류 | 값 |
|---|---|
| 색 | 주색 1개(`#1f5fbf`, 진한 `#174a96`, 연한 `#e8f0fc`), 회색 8단계, 위급 빨강 `#b3261e`, 안내 노랑(배경 `#fff4cc`, 글자 `#5c4400`) |
| 간격 | 4·8·12·16·24·32px |
| 글자 | 13·14·16·18·22px, 줄 간격 1.55, 시스템 한글 글꼴 |
| 모서리·그림자 | 6·10·14px·알약형, 그림자 2개(카드, 아래 고정 입력창) |
| 기타 | 터치 최소 44px, 포커스 링, 본문 최대 폭 640px |

명암비(WCAG 2.1 계산): 흰 배경 위 주색 6.1:1, 페이지 배경 위 흐린 글자 5.6:1, 빨강 위 흰 글자 6.5:1, 노랑 위 안내 글자 8.4:1, 연한 파랑 위 진한 파랑 7.5:1. 모두 4.5:1 이상입니다.
다크 모드는 선택 사항이라 하지 않았습니다.

## 바뀐 화면

- 머리말: 로고 마크 + MediPath + 한 줄 소개. 데스크톱은 가운데 640px.
- 대화: 말풍선 모양, 화면 읽기용 접두어("내 메시지:", "MediPath:").
- 입력창: 카드 안에 넣고, 대화가 시작되면 화면 아래에 붙음(sticky). 진행 단계와 오류 문구는 입력창 위로 옮겨 아래 고정 입력창에 가려지지 않게 함.
- 질문 카드·선택지: 카드마다 제목, 알약형 선택지(44px), 고른 것은 ✓와 주색.
- 진행 3단계: 번호 원과 완료·진행 표시.
- 결과: 카드 묶음, 권장 진료과 카드 강조, 가능성 표시는 토큰 색.
- 위급 배너: 화면에서 가장 눈에 띄게. 경고 아이콘, 큰 흰색 **119 전화** 버튼(높이 60px), 응급실 찾기는 테두리 버튼. 넓은 화면에서는 나란히.
- 의료 고지: 작고 흐린 글자.
- 진료과 바로 고르기: 카드 + 격자 버튼, 안내는 노란 상자(role="note"), 119 링크는 빨강.

## 접근성 점검(브라우저에서 직접 확인)

- 키보드 Tab: 버튼·링크는 2px 주색 outline, 입력창은 포커스 링(box-shadow).
- 첫 화면·질문 화면에서 보이는 버튼·링크 중 높이 44px 미만 없음. 선택지 44px, `aria-pressed` 있음.
- 진행 단계 `aria-live="polite"` 유지. 진행 단계는 처리 중에만 화면에 있습니다(기존 동작 그대로).
- 자동 점검 도구(axe)는 이 환경에 없어 돌리지 않았습니다.
- 팀원 컴포넌트 `HospitalFinder`(features/hospitals)는 고치지 않았습니다. 토큰 적용 요청: `docs/review/ui-tokens-hospitalfinder-issue.md`.

## 검증

vitest 65 통과, lint·vue-tsc 0 오류, build 성공, E2E 4 통과(Playwright, stub AI).
