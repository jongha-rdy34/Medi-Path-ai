# v1.2 확대 증상 사전 초안

v1.2 데이터 실험 계획 10절 4단계의 증상 사전 초안입니다. G3(확대 사전 추출 실험)의 입력이며, **운영에는 아직 쓰지 않습니다.** 운영 사전은 계속 `data/mappings/symptoms.csv`(v1.1, 131개)입니다.

> 잠금용 100문장을 쓰는 사람은 문장을 고정하기 전까지 이 폴더를 열지 마세요(계획 규칙).

## 만드는 방법

1. Kaggle "Diseases and Symptoms"(773종, 24만 행, 증상 377개, version 1)를 `data/raw/`에 받습니다. 받는 명령은 `build_symptom_vocab.py` 맨 위에 있습니다.
2. 고유 증상 조합이 **20개 이상**인 질환을 고릅니다: **512종**. 이 질환들이 쓰는 증상 열은 **317개**입니다.
3. 열 317개를 `kaggle773_symptom_map.csv`에서 하나씩 정합니다.

   | 처리 | 열 수 | 뜻 |
   |---|---|---|
   | merge | 101 | 기존 증상 ID로 합침 (예: `sharp chest pain` → `chest_pain`) |
   | new | 203 | 새 증상 ID, 한국어 이름·동의어 초안 |
   | drop | 13 | 뜻이 너무 넓음(`symptoms of eye` 등 10), 묻지 않는 이력(약물·흡연), 증상이 아닌 상태(최근 임신) |

4. `python data/v12/build_symptom_vocab.py` → `symptoms_draft.csv`(334개 = v1.1 131 + 새 203), `diseases_kept.csv`(512종).

스크립트는 이런 경우 결과를 만들지 않고 멈춥니다: 같은 열을 두 번 정함, 기존 ID와 같은 새 ID, 없는 ID로 합침, 위험 요인 3종 사용, **이름·동의어가 다른 증상과 겹침**, 원본 열과 표가 맞지 않음. `data/tests/test_v12_symptom_vocab.py`가 커밋된 표와 결과를 확인합니다.

## 지킨 것

- **v1.1 증상 131개는 ID·이름·동의어를 하나도 바꾸지 않았습니다.** 위급 규칙 12개가 쓰는 ID는 그대로입니다.
- 위급 규칙과 뜻이 겹치는 열은 새 ID를 만들지 않고 기존 ID로 합쳤습니다. 나눠 두면 같은 표현이 새 ID로 잡혀 규칙이 안 켜질 수 있기 때문입니다.
  - 흉통: `sharp chest pain`, `chest tightness`, `burning chest pain`, `hurts to breath` → `chest_pain`
  - 뇌졸중: `difficulty speaking`, `slurring words` → `slurred_speech`, `focal weakness` → `weakness_of_one_body_side`
  - 호흡곤란: `shortness of breath`, `difficulty breathing`, `breathing fast`, `apnea` → `breathlessness`
  - 시야: `diminished vision` → `blurred_and_distorted_vision`, `blindness` → `visual_disturbances`
  - 복통: `sharp/lower abdominal pain` → `abdominal_pain`, `burning/upper abdominal pain` → `stomach_pain`
  - 출혈: `vomiting blood` → `stomach_bleeding`, `hemoptysis` → `blood_in_sputum`, `blood in stool`·`rectal bleeding`·`melena` → `bloody_stool`
- 위험 요인 3종(성 접촉, 비위생적 주사, 가족력)은 쓰지 않습니다. 약물 사용·흡연 이력 열도 같은 이유로 뺐습니다.
- v1.1 증상 중 54개는 773종 데이터에 대응 열이 없습니다(예: `coma`, `acute_liver_failure`). 그대로 둡니다.

## 새로 들어온 범위

v1.1 질환 41종에 없던 분야의 질환이 512종에 들어 있습니다. 예: 치과(충치, 치아 농양, 잇몸 질환), 안과(녹내장, 백내장, 결막염, 망막 박리), 정신건강의학과(우울증, 불안, 공황장애, 조현병), 산부인과(자궁외 임신, 난소 낭종, 질염, 월경 이상), 유방(유선염).

v1.2 기준값에서 E0가 증상 0개로 끝난 표현 중 탈모(`too_little_hair`), 이명(`ringing_in_ear`), 쉰 목소리(`hoarse_voice`), 날파리증(`spots_or_clouds_in_vision`), 손떨림(`abnormal_involuntary_movements`), 기억력 저하(`disturbance_of_memory`), 어깨 통증(`shoulder_pain`), 저림(`paresthesia`)이 새 증상으로 들어왔습니다. 실제로 잡히는지는 G3에서 잽니다.

## 사용자 확정

- 성 관련 민감 증상 12개(고환·음낭·음경 증상, 발기 부전, 조루, 성교통, 성욕 감퇴, 난임)는 사전에 **유지**합니다(2026-12-23). 증상으로만 쓰며, 위험 요인 3종(성 접촉 이력 등)은 계속 쓰지 않습니다.

## 사용자가 정할 것

| 항목 | 증상 | 초안의 처리 |
|---|---|---|
| 위급 규칙 후보 | 실신, 경련 발작, 감각 저하, 입술 부기, 복시, 임신 중 출혈, 눈 돌아감 (7개) | 사전에만 넣음. 규칙 추가는 별도 검토(별표 1 대조 필요) |
| 운영 반영 때 정리 | `frequent_urination`(잦은 소변) | v1.1 잔뇨감의 동의어 "빈뇨·화장실을 자주 감"과 뜻이 겹침. 초안에서는 겹치지 않게 이름을 "잦은 소변"으로 둠 |

한국어 이름과 동의어는 엔지니어링 초안입니다. 의료 용어 검토를 받지 않았습니다.

## 다음

- **진료과 매핑**: 심평원 상병 통계(건강보험심사평가원, 2025-12-31 기준, 공공누리 제1유형)를 `data/raw/hira/`에 두었습니다. 의원급 26개·병원급 48개 표시과목, 상병코드 3자리이고 치과·응급의학과(병원급)가 있습니다. 512종 → KCD 3자리 → 진료과 비율로 매핑 초안을 만드는 것이 다음 단계입니다.
- **G3**: 이 사전으로 개발용 50문장 추출(후보 30/50 × 3회 = 300회)을 돌려 증상 0개 비율과 근거 확인 통과율을 잽니다.
