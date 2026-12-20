# 매핑 검수 체크리스트

`disease_department.csv`는 초안(`review_status=draft`)입니다. **사용자가 직접 검수**합니다.
질환 하나를 검수할 때마다 근거 URL을 `source_url`에 넣고 `review_status`를 `reviewed`로 바꾼 뒤 아래 검사를 돌리세요.

```bash
python data/scripts/check_mappings.py   # source_url이 빈 질환은 경고로 표시됩니다
```

근거로 쓸 만한 곳: 서울대학교병원 N의학정보, 국가건강정보포털(질병관리청), 대한의학회 질병 정보. 블로그나 병원 광고 페이지는 근거로 쓰지 않습니다.

## 0. 화면에서 숨길 민감 질환 목록 확정 (먼저 보세요)

`sensitive_diseases.csv`의 질환은 **사용자에게 보이는 질환 Top-3와 설명문에서 빠지고 다음 순위로 채워집니다.** 권장 진료과 점수에는 그대로 포함됩니다(모델은 다시 학습하지 않음). 숨겼다는 사실은 응답·DB·로그 어디에도 남기지 않습니다.

- 초안: `aids`(후천성면역결핍증), `hepatitis_b`, `hepatitis_c`, `hepatitis_d`
- [ ] 목록을 확정해 주세요(추가·삭제). 파일만 고치면 되고 코드는 바꾸지 않습니다.
- 처리 위치: `backend/triage/service.py`의 `build_result()` (ml-service `/predict`는 전체 확률을 그대로 돌려줌)

## 0-2. 국내에서 드문 질환 목록 확정 (`rare_in_korea.csv`) — 사용자 확정 필요

이 목록의 질환은 **화면 Top-3를 정할 때만 점수에 가중치(`RARE_DISEASE_WEIGHT`, 기본 0.5)를 곱해 순위를 낮추고**, 화면에 남으면 그 항목 아래에 짧은 안내를 붙입니다. 확률 원값과 권장 진료과 계산은 바꾸지 않습니다(민감 질환과 같은 원칙). 모델과 `/predict`도 그대로입니다.

- 초안(Kaggle 41종 중):
  | disease_id | 안내 문구 키 | 근거(요약) |
  |---|---|---|
  | `dengue` 뎅기열 | `travel` | 국내 자체 발생 없음, 해외 유입 |
  | `malaria` 말라리아 | `travel_or_border` | 휴전선 인근(인천·경기·강원 북부) 삼일열 + 해외 유입 |
  | `typhoid` 장티푸스 | `travel` | 국내 발생 적고 해외 유입 비중 큼 |
  | `hepatitis_e` E형 간염 | `travel` | 국내 발생 드묾, 해외 유입 보고 |
- 넣지 않은 것: 결핵(국내 발생이 많음), 수두·A형 간염(국내 흔함), B·C·D형 간염(민감 질환으로 이미 숨김)
- 근거는 질병관리청 감염병 포털의 법정감염병 분류입니다. 연도별 신고 건수 URL은 아직 확인하지 못했습니다(이 환경에서 접속 불가). 확정 때 `reason`에 URL을 넣어 주세요.
- 안내 문구(`backend/triage/service.py`의 `RARE_NOTES`)
  - `travel`: "국내에서는 드문 질환입니다. 최근 해외여행(특히 동남아·아프리카 등) 이력이 있다면 의료진에게 꼭 알려 주세요."
  - `travel_or_border`: "국내에서는 드문 질환입니다. 최근 해외여행이나 휴전선 인근 지역(인천·경기·강원 북부) 방문 이력이 있다면 의료진에게 꼭 알려 주세요."
- [x] 목록과 문구를 확정해 주세요(추가·삭제는 파일만 고치면 됩니다. 새 문구 키는 코드에도 추가 필요)
- [x] 가중치 기본값 확정: **0.5** (사용자 확정 2026-11-15, 비교표: `docs/perf/rare-disease-weight.md`)

## 0-4. 질환별 필수 조건 (`disease_requirements.csv`, v1.1.0) — 사용자 확정 필요

이 파일의 질환은 **필수 증상이 하나도 없으면 화면 Top-3와 권장 진료과 계산에서 빠집니다.** 모델과 `/predict`는 그대로이고(재학습 없음), 남은 후보가 하나도 없으면 원래 순위를 그대로 씁니다. 위급 판정(`ml-service/safety/red_flags.yaml`)과는 별개입니다.

- 규칙: `any_of` 중 하나가 있거나, `long_any_of` 중 하나가 `min_days`일 이상 이어지면 통과
- 초안: 결핵(기침 14일 이상·객혈·체중 감소), 간염·담즙정체·황달(황달 징후), 경추증(목 통증), 뇌출혈(한쪽 마비·의식 변화·말 어눌함), 심근경색(흉통·호흡곤란), 이석증(어지럼·균형 이상), 뎅기열·말라리아·장티푸스(열·오한), 수두(발진·붉은 반점·가려움), 고혈압(흉통·균형 상실, 12/20 운영 1순위 13/57건)
- 근거: Claude 피드백 2-1, TS_2, 회귀 케이스(`backend/triage/regression_cases.py`)
- 처리 위치: `backend/triage/service.py`의 `plausible()`
- [ ] 질환과 조건을 확정해 주세요. 파일만 고치면 되고 코드는 바꾸지 않습니다.

## 0-5. 주증상 진료과와 "낮음" 후보 숨김 (v1.1.0) — 사용자 확정 필요

진료과가 결과 화면의 메인이 되면서, 작은 질환 확률을 합한 진료과가 사용자의 주증상과 어긋나지 않게 했습니다.

- **주증상 진료과** (`symptom_department.csv`, 모두 `draft`): 첫 번째로 파악한 증상(주증상)이 이 표에 있으면 그 진료과를 권장합니다.
  다만 1순위 질환이 "보통" 이상이고 그 질환의 근거 증상에 주증상이 들어 있으면 모델의 진료과를 그대로 씁니다(예: 두통+콧물+기침 → 감기 → 내과).
  - 어지럼·균형 상실·비틀거림 → 신경과(대체 이비인후과), 빙빙 도는 어지럼 → 이비인후과(대체 신경과)
  - 두통 → 신경과(대체 가정의학과)
  - 허리·등·뒷목·관절·무릎·고관절 통증, 움직임 뻣뻣함, 걸을 때 통증 → 정형외과(대체 재활의학과), 관절 부기 → 정형외과(대체 내과)
  - 근거: 12/20 운영 피드백(이석증 → 내과 안내, 실제 신경과 2건), 회귀 C6
- **"낮음" 후보 숨김**: 가능성 "낮음" 후보 가운데 국내에서 드문 질환(`rare_in_korea.csv`)과, 사용자가 말한 증상 중 모델상 뒷받침하는 것이 없는 질환은 화면에 보이지 않습니다(말라리아·치핵·편두통 사례). 진료과 계산에는 그대로 들어갑니다.
- 처리 위치: `backend/triage/service.py`의 `main_symptom_department()`, `hide_low()`
- [ ] 증상별 진료과를 확정해 주세요. 파일만 고치면 됩니다.

## 0-1. 심평원 ↔ NMC 진료과 코드 대응 (`departments.csv`의 `nmc_code`)

근거: `prototypes/kakao-hospital-search/nmc_department_codes.csv`(NMC 활용가이드 CODE_MST D000, 25개). 이름이 같은 것끼리 짝지었습니다.
빈칸이면 NMC에 대응 진료과가 없어 병원 검색이 진료과 조건 없이 실행됩니다(`filter_applied: false`).

이름이 달라 확인이 필요한 것(옛 명칭으로 보이는 것):

| 심평원 | NMC | 확인할 점 |
|---|---|---|
| 07 흉부외과 | D007 흉부외과 | 이름은 같지만 현재 명칭은 "심장혈관흉부외과"입니다. NMC 코드가 같은 과를 가리키는지 |
| 15 비뇨의학과 | D014 비뇨기과 | 개명 전 명칭으로 보임 |
| 17 방사선종양학과 | D019 치료방사선과 | 개명 전 명칭으로 보임 |
| 18 병리과 | D021 해부병리과 | 개명 전 명칭으로 보임 |
| 19 진단검사의학과 | D020 임상병리과 | 개명 전 명칭으로 보임 |

- 대응 없음(빈칸): 00 일반의, 20 결핵과, 25 직업환경의학과, 26 예방의학과
- NMC에만 있음: D034 구강악안면외과(우리 표에 없음, 치과 계열이라 MVP 범위 밖)
- [x] 위 대응을 확인해 주세요. `python data/scripts/check_mappings.py`가 형식·중복·코드표 존재를 검사합니다.

## 0-3. AI Hub 대조 → GPT 교차 검증 → 사람 최종 판단 (2026-12-09)

AI Hub 「초거대 AI 헬스케어 질의응답 데이터」 답변의 진료과 분포로 우리 매핑(`disease_department.csv`)을 대조합니다. **데이터와 원문은 저장소에 두지 않고**(Colab·Drive), 집계만 봅니다.

절차
1. [x] Colab에서 `notebooks/aihub_01_download_and_tables.ipynb` 실행 → `aihub_mapping_check.md`, `gpt_crosscheck_table.md`, `unmapped_aihub_departments.csv` 생성
2. [x] `unmapped_aihub_departments.csv`에 나온 세분 진료과를 `aihub_department_to_hira.csv`에 추가(애매하면 `review=check`)하고 다시 실행 · _2026-12-10 31개 추가(`kind`: typo/variant/compound/invalid). 다시 실행은 사용자_
3. [x] `aihub_mapping_check.md`(41개 질환 집계 요약)를 `docs/perf/aihub-mapping-check.md`에 붙여 커밋 · _2026-12-10 요약만. 다시 실행하면 표 전체로 바꿈_
4. [ ] 불일치(N)·대안 일치(alt)·AI Hub 최다 비율 0.6 미만·매칭 없음 항목을 GPT로 교차 검증(`docs/review/gpt-crosscheck-prompt.md`)
5. [ ] 아래 표에 GPT 의견을 옮기고, 사람이 최종 진료과를 정한 뒤 `disease_department.csv`를 고침(근거 URL 포함)

주의: AI Hub 라벨에도 잡음이 있습니다(샘플에 "HIV 감염 → 피부과"). AI Hub 최다 진료과가 곧 정답은 아닙니다.

| 질환 | 우리 진료과 | AI Hub 최다(비율) | GPT 의견(진료과·확신도) | 최종 |
|---|---|---|---|---|
| 질환 | 처음 방문할 진료과 | 대안 | 근거 | 확신도 | 우리 진료과 판단 |
|---|---|---|---|---|---|
| 곰팡이 감염 / Fungal infection | 피부과 | 내과 | **피부·손발톱의 표재성 감염이라는 전제**에서는 가려움·각질·손발톱 변화 등을 평가하는 피부과가 적절합니다. 내과 비율이 높더라도 감염 부위를 우선해야 하며, 장기·전신 진균감염까지 포함한 명칭이라면 내과가 적절합니다. [서울아산병원](https://www.amc.seoul.kr/asan/healthinfo/disease/diseaseDetail.do?contentId=31546) | 보통 | 유지 |
| 알레르기 / Allergy | 내과 | 이비인후과, 피부과 | 부위가 명시되지 않은 성인 알레르기는 내과에서 전반적으로 평가하고, 콧물·재채기 중심이면 이비인후과, 발진·가려움 중심이면 피부과도 적절합니다. 따라서 포괄적인 ‘알레르기’를 이비인후과로 고정하는 것은 범위가 좁습니다. [서울아산병원](https://www.amc.seoul.kr/asan/departments/deptDetail.do?hpCd=D173&moduleMenuId=2649) | 보통 | 변경 권장 |
| 역류성 식도염 / GERD | 내과 | 가정의학과 | 속쓰림·신물 역류 등 식도·위장 증상을 평가하는 내과가 적절합니다. 데이터의 가정의학과도 타당한 초진 경로이므로, 그 비율만으로 내과를 변경할 이유는 없습니다. [서울아산병원](https://www.amc.seoul.kr/asan/healthinfo/disease/diseaseDetail.do?contentId=31526) | 높음 | 유지 |
| 만성 담즙정체 / Chronic cholestasis | 내과 | 가정의학과 | 황달·가려움·간담도 검사 이상에 대해 간질환과 담도 폐쇄 등의 원인을 구분해야 하므로 내과가 우선입니다. ‘만성 담즙정체’는 원인이 다양한 상태명으로, 담낭염과 동일하게 취급하면 안 됩니다. [분당서울대학교병원](https://www.snubh.org/dh/main/index.do?DP_CD=RDC&MENU_ID=003005) | 높음 | 유지 |
| 후천성 면역결핍증 / AIDS | 내과 | 가정의학과 | 발열·체중감소·반복 감염 등 전신 증상과 HIV 관련 검사·치료를 연결하는 내과가 적절합니다. 피부과 비율이 높아도 발진 등 피부 증상의 진료와 전신 감염 관리는 구분해야 합니다. [서울아산병원](https://www.amc.seoul.kr/asan/departments/deptDetail.do?hpCd=D004&moduleMenuId=4268&type=K) | 높음 | 유지 |
| 위장염 / Gastroenteritis | 내과 | 가정의학과 | 설사·구토·복통과 탈수 여부를 평가하는 내과가 일반적인 성인 초진 경로입니다. 수분 섭취가 불가능하거나 심한 탈수·의식저하가 있으면 응급의학과로 안내합니다. [서울아산병원](https://ent.amc.seoul.kr/asan/healthinfo/disease/diseaseDetail.do?contentId=31725) | 높음 | 유지 |
| 경추증 / Cervical spondylosis | 정형외과 | 신경외과, 재활의학과 | 퇴행성 경추 변화에 따른 목·어깨 통증과 팔 저림은 정형외과에서 처음 평가받기 적절합니다. 신경 압박이 의심되면 신경외과, 보존적 치료가 중심이면 재활의학과도 가능합니다. [서울대학교병원](https://search.snuh.org/m/search/search.jsp?detailView=none&searchTarget=re_doctor&wnquery=%EC%B2%99%EC%B6%94%EC%A7%88%ED%99%98) | 높음 | 유지 |
| 뇌출혈 / Cerebral hemorrhage | **응급의학과** | 신경외과, 신경과 — 응급실 협진 | 갑작스러운 심한 두통·한쪽 마비·언어장애·의식저하는 **119를 통해 즉시 응급실로 가야 하는 증상**입니다. 데이터에 신경외과·신경과·재활의학과가 많아도 급성 의심 단계의 초진 경로를 대신하지 않습니다. [질병관리청](https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5495) | 높음 | 유지 |
| 황달 / Jaundice | 내과 | 가정의학과 | 눈 흰자·피부가 노래지는 증상은 간·담도 질환 등을 확인해야 하므로 성인은 내과가 우선입니다. 황달은 증상명이며, 신생아 황달의 진료 경로를 성인에게 적용하면 안 됩니다. [서울대학교병원](https://www.snuh.org/m/reservation/meddept/IMG/mainDoctor.do) | 높음 | 유지 |
| 수두 / Chickenpox | 내과 | 피부과, 가정의학과 | 성인은 발열·전신 증상과 수포성 발진을 함께 평가할 수 있는 내과를 우선 선택하겠습니다. 다만 피부과도 공식적으로 수두를 진료하므로 기존 배정을 오류라고 단정하기 어렵고, 데이터의 근소한 차이도 우열의 근거가 되지 않습니다. [서울아산병원](https://www.amc.seoul.kr/asan/healthinfo/disease/diseaseDetail.do?contentId=31614) | 보통 | 애매 |
| A형 간염 / Hepatitis A | 내과 | 가정의학과 | 피로·식욕부진·구역·황달 등의 증상에 대해 간기능과 A형 간염 검사가 필요하므로 내과가 적절합니다. 데이터의 유사 명칭인 ‘급성 A형 간염’은 임상적으로 직접 관련된 항목입니다. [서울대학교병원](https://www.snuh.org/health/nMedInfo/nView.do?medid=AA000326) | 높음 | 유지 |
| D형 간염 / Hepatitis D | 내과 | — | 피로·구역·황달 등 간염 증상을 평가하고, B형 간염과의 동반 감염 및 간 손상 정도를 확인해야 하므로 내과가 적절합니다. 피부염·각막염처럼 철자가 비슷한 항목은 진료과 판단의 근거가 아닙니다. [서울대학교병원](https://www.snuh.org/health/nMedInfo/nView.do?category=DIS&medid=AA000329) | 높음 | 유지 |
| E형 간염 / Hepatitis E | 내과 | 가정의학과 | 피로·식욕감소·구토·복통·황달·짙은 소변 등 간염 증상과 간기능 이상을 평가하는 내과가 적절합니다. 유사 명칭 검색 결과보다 간염이라는 질환의 성격을 기준으로 판단해야 합니다. [질병관리청](https://www.kdca.go.kr/bbs/kdca/55/307089/download.do#page=74) | 높음 | 유지 |
| 알코올성 간염 / Alcoholic hepatitis | 내과 | — | 황달·식욕부진·복통 등과 간 손상 정도를 평가하는 내과가 우선입니다. 음주 관련 질환이더라도 간염의 첫 진료는 내과이며, 의식저하·출혈 등 중증 징후가 있으면 응급의학과로 안내합니다. [서울아산병원](https://jeh.asanfoundation.or.kr/asan/healthinfo/disease/diseaseDetail.do?contentId=31671) | 높음 | 유지 |
| 감기 / Common cold | 내과 | 이비인후과, 가정의학과 | 성인의 기침·발열·몸살 등은 내과에서 처음 평가
| `drug_reaction` 약물 이상반응 | 14 피부과(대안 01, 24) | (실행 후) | | [ ] |
| (실행 후 불일치·애매 항목 추가) | | | | [ ] |

`aihub_department_to_hira.csv`에서 `review=check`인 대응(알레르기내과, 혈관외과, 소아외과, 구강악안면외과, 2026-12-10 추가: 소아정형외과·소아내분비대사과·소아정신과·소아신경과·신생아과 → 11, 안경 → 제외 또는 12)도 이때 확정합니다.

**최종 칸 기록 방법**: 위 GPT 의견표 각 행의 마지막 칸에 `최종: 유지` 또는 `최종: 01로 변경`처럼 적어 주세요. 엔지니어링 agent는 "최종"이 적힌 변경만 `disease_department.csv`에 반영합니다(2026-12-10 기준 기록 없음 → 변경 없음).

## 1. 판단이 갈리는 항목 (먼저 보세요)

| 질환 ID | 초안 1순위 | 대안 | 검토할 점 |
|---|---|---|---|
| `heart_attack` | 24 응급의학과 | 01 내과 | 응급 안내(T15)와 연결됩니다. 진료과 대신 "응급실"로 보여 줄지 |
| `paralysis_brain_hemorrhage` | 24 응급의학과 | 06 신경외과, 02 신경과 | 위와 같음 |
| `hypoglycemia` | 01 내과 | 24 응급의학과 | 의식 저하가 있으면 응급. 위급 신호 규칙(T15)과 맞출 것 |
| `allergy` | 13 이비인후과 | 01 내과, 14 피부과 | Kaggle 증상(재채기, 눈물, 오한) 기준으로 정했습니다. 내과(알레르기)가 더 맞는지 |
| `arthritis` | 05 정형외과 | 01 내과 | 류마티스 관절염이면 내과(류마티스)가 1순위입니다 |
| `chicken_pox` | 14 피부과 | 11 소아청소년과, 01 내과 | 환자 나이에 따라 다릅니다. 나이를 묻지 않는 지금은 무엇을 1순위로 둘지 |
| `impetigo` | 14 피부과 | 11 소아청소년과 | 위와 같음 |
| `drug_reaction` | 14 피부과 | 01 내과 | 호흡곤란을 동반하면 응급입니다(아나필락시스) |
| `cervical_spondylosis` | 05 정형외과 | 06 신경외과, 21 재활의학과 | 팔 저림 같은 신경 증상이 있으면 신경외과 |
| `bppv` | 13 이비인후과 | 02 신경과 | 일반적인 배정이지만 근거를 확인할 것 |
| `tuberculosis` | 01 내과 | 20 결핵과 | 결핵과 의원은 드물어 내과를 1순위로 했습니다 |
| `varicose_veins` | 04 외과 | 07 흉부외과 | 혈관외과는 외과 소속인 경우가 많습니다 |

## 2. 나머지 질환 (근거 URL만 채우면 됨)

- [ ] `fungal_infection` 14 피부과
- [ ] `gerd` 01 내과
- [ ] `chronic_cholestasis` 01 내과
- [ ] `peptic_ulcer` 01 내과
- [ ] `aids` 01 내과
- [ ] `diabetes` 01 내과 (대안 23)
- [ ] `gastroenteritis` 01 내과 (대안 23)
- [ ] `bronchial_asthma` 01 내과
- [ ] `hypertension` 01 내과 (대안 23)
- [ ] `migraine` 02 신경과
- [ ] `jaundice` 01 내과
- [ ] `malaria` 01 내과
- [ ] `dengue` 01 내과
- [ ] `typhoid` 01 내과
- [ ] `hepatitis_a` ~ `hepatitis_e`, `alcoholic_hepatitis` 01 내과
- [ ] `common_cold` 01 내과 (대안 23, 13)
- [ ] `pneumonia` 01 내과
- [ ] `hemorrhoids` 04 외과
- [ ] `hypothyroidism`, `hyperthyroidism` 01 내과
- [ ] `osteoarthritis` 05 정형외과 (대안 21)
- [ ] `acne`, `psoriasis` 14 피부과
- [ ] `urinary_tract_infection` 15 비뇨의학과 (대안 01)

## 3. 증상 사전(`symptoms.csv`)에서 볼 것

- [ ] 한국어 이름과 동의어가 일상 표현에 맞는지(LLM이 이 표현으로 증상 ID를 고릅니다)
- [ ] `stomach_pain`(윗배), `abdominal_pain`(복통), `belly_pain`(배꼽 주위)의 구분이 자연스러운지
- [ ] 위험 요인 3종(`extra_marital_contacts`, `receiving_unsterile_injections`, `family_history`)은 수집 보류 중입니다(SPEC 6절). 사전에는 남겨 두되 LLM이 쓰지 않습니다

## 4. 진료과 코드 표기

- `departments.csv`의 07은 출처(KR Core v1.0.2) 표기대로 "흉부외과"입니다. 현재 명칭은 "심장혈관흉부외과"이니 화면에 어떤 이름을 보여 줄지 정해 주세요.
