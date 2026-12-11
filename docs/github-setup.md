# GitHub 저장소 설정 절차

저장소: **https://github.com/jongha-rdy34/Medi-Path-ai** (public, 소유자 `@jongha-rdy34`)

public 저장소라서 GitHub Free에서도 브랜치 보호(룰셋)와 CODEOWNERS를 쓸 수 있습니다.
명령 예시는 [GitHub CLI(`gh`)](https://cli.github.com/) 기준입니다. 먼저 `gh auth login`으로 로그인하세요.
API 본문 필드는 GitHub REST API 명세(github/rest-api-description)에서 확인했습니다.

> **public 저장소 주의**: Kaggle·AI Hub 원본 데이터(`data/raw/`), `.env`, API 키는 절대 커밋하지 않습니다. `.gitignore`가 막고 있고, 5단계의 push protection이 한 번 더 막습니다.

---

## 1단계. 원격 연결과 push

저장소 루트(`SPEC.md`가 있는 폴더)에서 실행합니다.

```bash
git remote add origin https://github.com/jongha-rdy34/Medi-Path-ai.git
```

```bash
git push -u origin main
```

원격에 이미 커밋이 있으면(README 등) 덮어쓰지 말고 합친 뒤 push합니다.

```bash
git pull --rebase origin main
```

## 2단계. 팀원을 collaborator로 초대 · 완료(`ley-21`, 2026-11-11)

```bash
gh api -X PUT repos/jongha-rdy34/Medi-Path-ai/collaborators/<팀원_ID> -f permission=push
```

팀원은 메일 또는 https://github.com/notifications 에서 초대를 수락합니다.

## 3단계. CODEOWNERS 담당자 · 완료(2026-12-10)

`.github/CODEOWNERS`의 A(서비스)·B(데이터·AI) 트랙 담당자는 모두 `@jongha-rdy34`입니다. 팀원 전용·위임 경로는 `@ley-21`, 공동 소유 경로(`contracts/`, `infra/docker-compose.yml`, `SPEC.md`, `AGENTS.md`, `tasks/`)는 두 사람입니다. 예전 A·B 자리표시자는 2026-12-10에 실제 아이디로 바꿨습니다.

CODEOWNERS는 PR을 열면 **리뷰어를 자동으로 지정**만 합니다. `main` 룰셋은 `require_code_owner_review=false`, 필수 승인 0명이라 **머지 조건은 바뀌지 않습니다**(4단계).

문법 확인(0건이면 정상, 기본 브랜치 기준):

```bash
gh api repos/jongha-rdy34/Medi-Path-ai/codeowners/errors --jq '.errors | length'
```

## 4단계. `main` 룰셋 (PR 필수, 승인 0명, `ci-ok` 필수)

**운영 방식(2026-11-11)**: 에이전트는 브랜치만 push하고 보고합니다. 사용자가 변경을 확인한 뒤 PR을 만들어 머지합니다(`AGENTS.md` 3절).
두 명 팀이라 본인 PR을 스스로 승인할 수 없으므로 **필수 승인 수는 0**으로 두고, 사용자 확인이 리뷰 역할을 합니다. 직접 push, 강제 push, 삭제는 룰셋이 막습니다.

웹: **Settings → Rules → Rulesets → New ruleset → New branch ruleset**
- Ruleset name `main-protection`, Enforcement status **Active**
- Target branches: **Include default branch**
- [x] Restrict deletions
- [x] Block force pushes
- [x] Require a pull request before merging → Required approvals **0**
- [x] Require status checks to pass → **Add checks** → `ci-ok`
  - [ ] Require branches to be up to date before merging: **끔**(`strict=false`). 병렬 브랜치가 많아 매번 main을 다시 받게 하지 않습니다.
- 메모: `require_extra_approval_for_unattributed_changes`가 켜져 있습니다(2026-11-12 확인). 승인 0명 설정과 함께 머지가 막히면 끕니다. 첫 PR 머지 결과를 보고 사용자가 결정합니다.
- Bypass list는 비워 둡니다(소유자도 규칙을 따름)

같은 설정을 CLI로 할 때(`POST /repos/{owner}/{repo}/rulesets`):

```bash
gh api -X POST repos/jongha-rdy34/Medi-Path-ai/rulesets --input - <<'JSON'
{
  "name": "main-protection",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": false,
        "required_status_checks": [{ "context": "ci-ok" }]
      }
    }
  ]
}
JSON
```

### 왜 `ci-ok` 하나만 필수인가
CI(`.github/workflows/ci.yml`)는 바뀐 경로의 잡만 실행하고, 마지막 `ci-ok` 잡이 결과를 모읍니다.
경로별 잡을 필수로 등록하면, 그 경로를 안 건드린 PR이 "대기 중"으로 막힐 수 있습니다.
`ci-ok`는 CI가 한 번 실행된 뒤에야 웹 설정 화면의 검색 목록에 나타납니다.

## 5단계. Secret scanning과 push protection 켜기

웹: **Settings → Advanced Security**(또는 Code security) → **Secret Protection**과 **Push protection**을 Enable

CLI(`PATCH /repos/{owner}/{repo}`의 `security_and_analysis`):

```bash
gh api -X PATCH repos/jongha-rdy34/Medi-Path-ai --input - <<'JSON'
{
  "security_and_analysis": {
    "secret_scanning": { "status": "enabled" },
    "secret_scanning_push_protection": { "status": "enabled" }
  }
}
JSON
```

## 6단계. 라벨(모듈 ID)

이슈 1개 = 태스크 1개로 등록하고 모듈 ID 라벨을 답니다(SPEC 7절).

```bash
for m in api-contract platform data-foundation triage-model llm-assistant hospital-search backend-api web-frontend data-pipeline; do gh label create "$m" --repo jongha-rdy34/Medi-Path-ai --force; done
```

## 7단계. agent-skills 플러그인 (두 사람 모두)

저장소의 `.claude/settings.json`에 마켓플레이스와 플러그인이 등록돼 있습니다. clone한 폴더에서 Claude Code를 열고 **폴더 신뢰(trust)** 를 수락한 뒤:

```
/plugin marketplace add addyosmani/agent-skills
/plugin install agent-skills@addy-agent-skills
```

(`enabledPlugins`는 켜기만 하고 설치는 하지 않으므로 각자 한 번 설치해야 합니다. 출처: https://code.claude.com/docs/en/settings-reference.md `enabledPlugins`)

## 8단계. 룰셋 검증 (4단계 설정 후)

`main`에 테스트 커밋을 push해서 확인하지 않습니다.

1. **규칙이 적용됐는지 API로 읽기** (인증 없이 됨)

```bash
curl -s https://api.github.com/repos/jongha-rdy34/Medi-Path-ai/rules/branches/main
```

확인할 것:

| `type` | 기대 값 |
|---|---|
| `deletion` | 있음(브랜치 삭제 금지) |
| `non_fast_forward` | 있음(강제 push 금지) |
| `pull_request` | `required_approving_review_count: 0` |
| `required_status_checks` | `required_status_checks`에 `ci-ok`, `strict_required_status_checks_policy: false` |

2. **`ci-ok` 전에는 머지가 막히는지**: 첫 실제 PR에서 확인합니다. CI가 끝나기 전에는 Merge 버튼이 막히고, `ci-ok`가 통과한 뒤에는 승인 없이 머지되면 정상입니다. 막히면 4단계의 `require_extra_approval_for_unattributed_changes` 메모를 보세요.
