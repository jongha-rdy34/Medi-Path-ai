# features/hospitals — `<HospitalFinder>` (T21 PR 4, @ley-21)

결과 화면에 한 줄로 끼우는 병원 찾기 컴포넌트입니다. 프로토타입(`prototypes/kakao-hospital-search/public/index.html`)의 지도·목록을 Vue로 옮겼습니다.

```vue
<HospitalFinder :department="권장 진료과 코드(심평원, 예 '01')" />
```

- 받는 값은 `department` 하나뿐입니다. 진료과 드롭다운의 초기값이고, 사용자가 바꿀 수 있습니다.
- 루트 요소는 `data-test="hospital-finder"`, `data-department`를 유지합니다(결과 화면 테스트·e2e가 사용).
- 위급 결과에서는 결과 화면이 이 컴포넌트를 넣지 않습니다(119·응급실 안내로 대체).

| 파일 | 역할 |
|---|---|
| `HospitalFinder.vue` | 위치 권한 → `GET /api/hospitals` → 목록 + 지도. 진료과·반경·지금 진료 중·야간·주말 |
| `api.ts`, `types.ts` | 계약(`contracts/openapi.yaml` `searchHospitals`) 호출과 타입 |
| `kakaoMap.ts` | 카카오 지도 SDK 래퍼(지도, 내 위치, 반경 원, 마커, 말풍선, 지도 클릭) |
| `departments.ts` | 진료과 목록(`data/mappings/departments.csv` 복사본, 테스트가 일치 확인) |
| `format.ts` | 거리, 요일별 진료시간, "진료 중" 배지 |

## 동작
- 위치를 허용하면 그 위치로 검색합니다. 거부·실패하면 이유를 보여 주고, **지도를 누르면 그 지점 기준으로** 검색합니다. 위치를 모르면 검색하지 않습니다(엉뚱한 기본 위치 결과를 보여 주지 않음).
- 위치는 이번 검색에만 쓰고 저장하지 않습니다(localStorage 등 없음).
- 지도를 못 불러와도(키 없음, SDK 차단) 목록은 동작합니다.
- 서버 안내(`notice`), 진료과 조건을 못 건 경우의 안내(`department.message`), "12:00 기준"을 목록 위에 보여 줍니다.

## 키
`VITE_KAKAO_MAP_JS_KEY`(카카오 **JavaScript** 키). 브라우저에 보이는 키라 카카오 콘솔의 JavaScript SDK 도메인에 접속 주소를 포트까지 등록해 보호합니다(`http://localhost:5173`). docker compose는 루트 `.env` 값을 넘깁니다.

## 테스트
```bash
cd frontend && npm run test    # 지도 SDK와 API는 가짜로 대체
```

## 화면으로 확인 (데모 페이지)
결과 화면에 연결하지 않고도 컴포넌트만 띄워 볼 수 있습니다. `demo.html`은 개발 서버 전용이라 배포 빌드에 들어가지 않습니다.

1. 카카오 콘솔 JavaScript SDK 도메인에 `http://localhost:5173` 등록
2. 백엔드: `cd backend && set -a; source .env; set +a` 후 `DJANGO_SETTINGS_MODULE=config.test_settings python manage.py runserver`
3. 프론트: `cd frontend && npm ci && VITE_KAKAO_MAP_JS_KEY=<JavaScript 키> npm run dev`
4. http://localhost:5173/src/features/hospitals/demo.html?department=01 (진료과 코드는 바꿔 가며)

## 가까운 응급실 (T60)
- `NearbyEmergencyRooms.vue`: 위급 결과에서 119 배너 바로 아래에 나옵니다(`ResultView.vue` 두 줄). 현재 위치로 `GET /api/emergency-rooms`(계약 0.8.0)를 불러 가까운 순으로 보여 줍니다.
- 병상 표시는 `bed_status`만 봅니다: 남은 병상 N, 만석, 과밀(음수는 숫자로 보여 주지 않음), 병상 정보 없음. 병원이 입력한 시각과 응급실 전화(번호를 글자로도 표시)를 함께 보여 줍니다.
- 운영 서버처럼 수집(Kafka·Flink)이 없어 API가 503 `emergency_source_unavailable`이면 **카드를 숨깁니다**(위의 119 배너는 그대로). 위치를 묻기 전에 고정 좌표(0, 0)로 데이터가 있는지 먼저 확인하므로, 데이터가 없으면 위치 권한 요청도 뜨지 않습니다.
- 안내 문구(실시간과 다를 수 있음, 방문 전 확인, 119)는 항상, `stale`이면 경고를 더합니다. 위치 거부·오류·결과 없음에도 119 안내를 남깁니다.
