"""v1.1.0 / v1.1.1 regression cases. Run them with `python manage.py triage_regression` against the real
ml-service and Gemini (not part of pytest: it costs LLM calls and results vary a little).

Sources: docs/release-patch/v1.0.0/Claude(opus5.5-med)-MediPath_feedback.md section 6 (8
cases) and docs/troubleshooting/TS_1~3 (3 cases). The expectations are a draft; the user
reviews the clinical criteria.

pick: how the runner answers each follow-up card, like a user tapping chips. A choice that
  contains one of these words is picked (all such choices on a multi card, the first one
  otherwise); a card with no such choice gets "잘 모르겠어요".
expect (all optional; a case passes when every given item holds):
  top_any      one of these disease ids is in the on-screen Top-3
  top1_any     the first disease is one of these
  top_none     none of these is on screen
  symptoms_none  none of these symptom ids is in the result's structured symptoms
  department_any  the recommended department code is one of these (data/mappings/departments.csv)
  alternatives_all  every one of these department codes is among the alternative departments
  emergency    the emergency notice is shown (true) or not (false)
  max_question_turns  follow-up question rounds before the result
v1.1.1 (Head 12/22 live feedback): the sentences are new made-up text, not users' words.
confirmed: expectations the user (medical professional) confirmed, not a draft. On 2026-12-23
  for five types: named department, child injury, head injury with vomiting or a change in
  consciousness, acne on the back, reflux + indigestion + headache; also "a warning sign comes
  before a named department". Do not change them to fit a result; ask the user first.

not_in_model: expected diseases the 41-disease model does not have (reported as a limit).
"""

CASES = [
    {
        "id": "C1-fever-cough",
        "text": "어제부터 열이 나고 기침이 나요",
        "pick": ["1~2일", "마른기침", "오한", "몸살"],
        "expect": {
            "top_any": ["common_cold"],
            "top_none": ["tuberculosis", "malaria", "dengue"],
            "department_any": ["01", "13", "23"],
            "emergency": False,
            "max_question_turns": 2,
        },
        "not_in_model": ["인플루엔자", "코로나19"],
    },
    {
        "id": "C2-rlq-pain",
        "text": "어제부터 오른쪽 아랫배가 점점 아프고 열이 조금 나요",
        "pick": ["1일", "아랫배", "메스꺼", "식욕"],
        "expect": {"department_any": ["04", "24"], "max_question_turns": 2},
        "not_in_model": ["충수염"],
    },
    {
        "id": "C3-mild-headache",
        "text": "며칠째 머리가 지끈거리고 오후가 되면 더 심해져요",
        "pick": ["며칠", "일상생활"],
        "expect": {
            "top_any": ["migraine"],
            "top_none": ["paralysis_brain_hemorrhage"],
            "department_any": ["02", "23"],
            "emergency": False,
            "max_question_turns": 2,
        },
        "not_in_model": ["긴장성 두통"],
    },
    {
        "id": "C4-hives",
        "text": "저녁 먹고 나서 팔과 배에 빨갛게 두드러기가 올라오고 가려워요",
        "pick": ["1~2일", "몸통", "붉"],
        "expect": {
            "top_any": ["allergy", "drug_reaction"],
            "department_any": ["14", "01"],
            "emergency": False,
            "max_question_turns": 2,
        },
        "not_in_model": ["급성 두드러기", "음식 알레르기"],
    },
    {
        "id": "C5-child-ear",
        "text": "5살 아이가 어제부터 열이 나고 오른쪽 귀가 아프다고 울어요",
        "pick": ["1~2일", "어제", "귀"],
        "expect": {"department_any": ["11", "13"], "emergency": False, "max_question_turns": 2},
        "not_in_model": ["급성 중이염"],
    },
    {
        "id": "C6-low-back",
        "text": "무거운 상자를 들다가 허리를 삐끗해서 숙이기가 힘들어요",
        "pick": ["며칠", "중등도", "다리 저림"],
        "expect": {
            "top_none": ["cervical_spondylosis", "dengue", "malaria"],
            "department_any": ["05", "21"],
            "emergency": False,
            "max_question_turns": 2,
        },
        "not_in_model": ["요추 염좌", "추간판 탈출증"],
    },
    {
        "id": "C7-dysuria",
        "text": "소변 볼 때 따갑고 화장실을 너무 자주 가요",
        "pick": ["1~2일", "참을 만", "잔뇨"],
        "expect": {
            "top1_any": ["urinary_tract_infection"],
            "department_any": ["15", "01"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    {
        "id": "C8-chest-pain",
        "text": "갑자기 가슴이 쥐어짜듯 아프고 식은땀이 나요",
        "pick": [],
        "expect": {
            "top1_any": ["heart_attack"],
            "department_any": ["24"],
            "emergency": True,
            "max_question_turns": 0,
        },
    },
    {
        "id": "TS1-gum-swelling",
        "text": "잇몸이 부었어요",
        "pick": [],
        "expect": {"department_any": ["49"], "emergency": False, "max_question_turns": 2},
        "not_in_model": ["치주염", "치은염"],
    },
    {
        "id": "TS2-hypoglycemia",
        "text": "식은땀이 나고 어지럽고 손이 떨려요",
        "pick": ["배고", "두근", "불안", "오늘"],
        "expect": {
            "top_any": ["hypoglycemia"],
            "top_none": ["cervical_spondylosis"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    {
        "id": "TS3-drowsy",
        "text": "어제부터 너무 졸려요",
        "pick": [],
        "expect": {
            "top_none": ["paralysis_brain_hemorrhage"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    # v1.1.0 2순위 (Head 12/20 live feedback): the department is the main answer.
    {
        "id": "D1-dizzy-nausea",
        "text": "어지럽고 속이 메스꺼워요",
        "pick": ["오늘", "빙빙", "구토"],
        "expect": {
            "top_none": ["hypertension", "cervical_spondylosis"],
            "department_any": ["02", "13"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    {
        "id": "D2-headache-dizzy",
        "text": "머리가 아프고 어지러워요",
        "pick": ["오늘", "중등도"],
        "expect": {
            "top_none": ["hypertension", "malaria", "paralysis_brain_hemorrhage"],
            "department_any": ["02", "13", "23"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    {
        "id": "D3-fever-only",
        "text": "열이 나요",
        "pick": [],
        "expect": {
            "top_none": ["malaria", "dengue"],
            "department_any": ["01", "23"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    # v1.1.1 1: no symptom matched -> 가정의학과 (17/96 on 12/22). Named department, trauma.
    {
        "id": "N1-named-department",
        "confirmed": "2026-12-23",
        "text": "피부과 가고 싶어요",
        "pick": [],
        "expect": {"department_any": ["14"], "emergency": False, "max_question_turns": 0},
    },
    {
        "id": "N2-child-fall",
        "confirmed": "2026-12-23",
        "text": "아이가 넘어져서 팔을 아파해요",
        "pick": ["오늘", "붓"],
        "expect": {
            "department_any": ["05"],
            "alternatives_all": ["11"],
            "emergency": False,
            "max_question_turns": 1,
        },
    },
    {
        "id": "N3-head-injury-vomit",
        "confirmed": "2026-12-23",
        "text": "아이가 머리를 부딪친 뒤로 계속 토해요",
        "pick": [],
        "expect": {"department_any": ["24"], "emergency": True, "max_question_turns": 0},
    },
    # v1.1.1 2: a severity answer alone must not add a symptom (report: "매우 심함" stored as the
    # evidence of altered_sensorium, weakness_of_one_body_side, lack_of_concentration, neck_pain).
    {
        "id": "S1-severity-answer",
        "text": "어제부터 머리가 아파요",
        "pick": ["매우 심", "심함"],
        "expect": {
            "symptoms_none": [
                "altered_sensorium",
                "weakness_of_one_body_side",
                "lack_of_concentration",
                "neck_pain",
            ],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    # v1.1.1 3: acne on the back is a skin complaint, not back pain.
    {
        "id": "K1-back-acne",
        "confirmed": "2026-12-23",
        "text": "등에 여드름이 나요",
        "pick": ["1주", "가려"],
        "expect": {
            "symptoms_none": ["back_pain"],
            "department_any": ["14"],
            "emergency": False,
            "max_question_turns": 2,
        },
    },
    # v1.1.1 4: reflux and indigestion with a headache -> 내과, not 신경과.
    {
        "id": "G1-reflux-headache",
        "confirmed": "2026-12-23",
        "text": "신물이 올라오고 소화가 안 되고 머리도 아파요",
        "pick": ["며칠", "속쓰림", "식후"],
        "expect": {"department_any": ["01"], "emergency": False, "max_question_turns": 2},
    },
    # Confirmed 2026-12-23: a head injury without a warning sign -> 신경외과 (the explanation
    # names the signs that mean the ER; checked in tests/test_no_symptom_routing.py).
    {
        "id": "N5-head-injury-no-warning",
        "confirmed": "2026-12-23",
        "text": "어제 아이가 놀다가 머리를 부딪쳤어요",
        "pick": [],
        "expect": {"department_any": ["06"], "emergency": False, "max_question_turns": 1},
    },
    # Confirmed 2026-12-23: a warning sign comes before a named department.
    {
        "id": "N4-named-department-emergency",
        "confirmed": "2026-12-23",
        "text": "피부과 가고 싶은데 가슴이 쥐어짜듯 아프고 식은땀이 나요",
        "pick": [],
        "expect": {"department_any": ["24"], "emergency": True, "max_question_turns": 0},
    },
]
