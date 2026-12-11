# Issue 초안: HospitalFinder에 디자인 토큰 적용 (@ley-21)

**제목**: `HospitalFinder`: 전역 디자인 토큰(--mp-*) 적용과 접근성 보완

**담당**: @ley-21 (`frontend/src/features/hospitals/`는 팀원 전용 폴더라 엔지니어링 agent가 고치지 않았습니다)

## 배경
`feat/web-frontend/ui-polish`에서 화면 전체에 디자인 토큰을 넣었습니다(`frontend/src/styles/tokens.css`, `base.css`, 전역으로 불러옴). 결과 화면과 진료과 바로 고르기 화면에서 `HospitalFinder`만 이전 색·간격이라 어긋나 보입니다. 캡처: `docs/perf/ui-polish/after-m375-3-result.png`, `after-m375-5-department.png`.

## 요청
1. 색을 토큰으로 바꾸기
   - 테두리 `#ddd`/`#eee` → `var(--mp-color-border)`, 지도 배경 `#f2f2f2` → `var(--mp-color-bg)`
   - 흐린 글자 `#555`/`#666` → `var(--mp-color-text-muted)`, 경고 `#b00020` → `var(--mp-color-danger)`
   - 안내 상자 `#fff8e1` → `var(--mp-color-notice-bg)` + 글자 `var(--mp-color-notice-text)` + 테두리 `var(--mp-color-notice-border)`
   - 선택된 병원 `#eef4ff` → `var(--mp-color-primary-soft)`
   - 바깥 상자는 `.mp-card` 클래스 또는 `var(--mp-radius-lg)`, `var(--mp-shadow-1)`
2. 배지 명암비(흰 글자, WCAG 4.5:1 미달)
   | 배지 | 지금 | 명암비 | 제안 |
   |---|---|---|---|
   | 진료 중 `.open` | `#1e9e50` | 3.46 | `#1a7f42`(5.05) 정도로 진하게 |
   | 진료 종료 `.closed` | `#888` | 3.54 | `var(--mp-gray-500)` (6.0) |
   | 모름 `.unknown` | `#bbb` | 1.92 | `var(--mp-gray-500)` 또는 회색 배경 + 진한 글자 |
   | 주말 `.weekend` | `#e08a00` | 2.69 | 노랑 배경 `--mp-color-notice-bg` + `--mp-color-notice-text` |
   | 야간 `.night` | `#4b4bc8` | 6.69 | 그대로 |
3. 터치 영역 44px(`var(--mp-touch-min)`): "내 위치 다시 찾기" 버튼, 진료과·반경 `select`, 체크박스 `label`, 전화번호 링크, 병원 목록 행
4. 버튼은 `.mp-button .mp-button--secondary` 사용 가능. 포커스 표시는 전역 `:focus-visible`이 적용되니 `outline: none`을 두지 말아 주세요.
5. 글자 크기 `var(--mp-font-sm)`/`--mp-font-md`, 간격 `var(--mp-space-*)`

## 수락 기준
- 하드코딩 색이 없거나 토큰으로 대체됨
- 흰 글자 배지 명암비 4.5:1 이상
- 375px에서 누를 수 있는 요소 높이 44px 이상
- 기존 `features/hospitals/__tests__` 통과, 문구·기능 변화 없음
