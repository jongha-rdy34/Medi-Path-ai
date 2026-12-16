# 배포 가이드: GCP Compute Engine (서울) 한 대에 올리기

처음 GCP를 쓰는 사람도 위에서부터 따라 하면 되도록 썼습니다. 회색 상자의 명령은 **그대로 복사해서 실행**합니다. `<...>`로 표시한 곳만 자기 값으로 바꿉니다.

- 구성: VM 1대(`e2-standard-4`, 4 vCPU·16GB, Ubuntu 24.04 LTS, 디스크 30GB, 리전 `asia-northeast3` 서울. 2026-12-11에 e2-standard-2에서 변경) 위에서 docker compose로 운영 컨테이너 5개를 띄우고, 데이터 파이프라인 컨테이너 3개(12절)를 덧붙입니다.
  - `web`(Caddy): 80·443만 외부에 열고, 빌드된 화면을 보여 주며 `/api/*`를 백엔드로 넘깁니다. HTTPS 인증서를 자동으로 받습니다.
  - `backend`(Django + gunicorn), `ml-service`(FastAPI), `postgres`, `redis`(상담 중 임시 저장, 디스크 저장 없음·64MB): 외부에 열지 않습니다.
  - `trainer`: 분류 모델을 한 번 학습해 `models` 볼륨에 저장합니다(필요할 때만 실행).
- 파일: `infra/docker-compose.prod.yml`, `infra/caddy/Caddyfile`, `infra/caddy/Dockerfile`, 점검 `infra/scripts/server-check.sh`
- 도메인: 무료 DuckDNS. 이 프로젝트는 **`medi-path.duckdns.org`**(고정 외부 IP `34.64.50.79`에 연결됨, 2026-12-08). 다른 이름을 쓰면 아래 `medi-path`를 바꿉니다.

## 0. 준비물

| 항목 | 어디서 | 비고 |
|---|---|---|
| GCP VM과 외부 IP | GCP 콘솔 → Compute Engine | 아래 1단계 |
| DuckDNS 도메인과 토큰 | https://www.duckdns.org (GitHub·Google 로그인) | `medi-path.duckdns.org`(만들어져 있음) |
| Gemini API 키 | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| 공공데이터포털 키(Decoding) | `docs/api-keys.md` | `DATA_GO_KR_SERVICE_KEY` |
| Kakao REST·JavaScript 키 | https://developers.kakao.com → 내 애플리케이션 → 앱 키 | `KAKAO_REST_API_KEY`, `VITE_KAKAO_MAP_JS_KEY` |

## 1. VM 만들기 (GCP 콘솔)

> 이 프로젝트의 VM은 2026-12-08에 만들어졌습니다(서울, Ubuntu 24.04.5 LTS, 고정 외부 IP `34.64.50.79`, HTTP·HTTPS 허용, `medi-path.duckdns.org` 연결). 그 경우 1단계는 건너뛰고 2단계부터 합니다.

1. Compute Engine → VM 인스턴스 → **인스턴스 만들기**
2. 이름 `medipath`, 리전 `asia-northeast3 (서울)`, 머신 `e2-standard-4`(파이프라인까지 띄우는 사양. 이미 e2-standard-2로 만들었다면 12-1)
3. 부팅 디스크: **Ubuntu 24.04 LTS (x86/64)**, 크기 **30GB**
4. 방화벽: **HTTP 트래픽 허용**, **HTTPS 트래픽 허용** 둘 다 체크
5. 만들기 → 목록의 **외부 IP**를 적어 둡니다.
6. (권장) VPC 네트워크 → IP 주소 → 이 VM의 외부 IP를 **고정 주소로 승격**합니다. 승격하지 않으면 VM을 껐다 켤 때 IP가 바뀌어 DuckDNS를 다시 맞춰야 합니다. 고정 IP 요금은 GCP 가격표를 확인하세요.
7. DuckDNS에서 `medi-path` 도메인의 **current ip**에 외부 IP를 넣고 update ip를 누릅니다.

VM 접속: 목록의 **SSH** 버튼(브라우저 창)을 누릅니다. 아래 명령은 모두 그 창에서 실행합니다.

## 2. 서버 초기화: Docker 설치

Docker 공식 문서(docs.docker.com/engine/install/ubuntu)의 apt 저장소 방식입니다.

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
```

```bash
sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
```

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
```

```bash
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

```bash
sudo usermod -aG docker $USER
```

SSH 창을 닫고 다시 연 뒤 확인합니다(`docker` 앞에 sudo가 필요 없어야 합니다).

```bash
docker compose version
```

## 3. 저장소와 `.env`

```bash
git clone https://github.com/jongha-rdy34/Medi-Path-ai.git ~/medipath && cd ~/medipath
```

```bash
cp .env.example .env && chmod 600 .env
```

비밀값 두 개는 서버에서 만들어 넣습니다(출력되는 값을 `.env`에 붙여 넣기).

```bash
python3 -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50)); print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(24))"
```

```bash
nano .env
```

`.env`에서 바꿀 줄(나머지는 그대로 둡니다):

| 키 | 값 |
|---|---|
| `DOMAIN` | `medi-path.duckdns.org` (https 없이) |
| `DJANGO_SECRET_KEY` | 위에서 만든 값 |
| `POSTGRES_PASSWORD` | 위에서 만든 값 |
| `GEMINI_API_KEY` | Gemini 키 |
| `DATA_GO_KR_SERVICE_KEY` | 공공데이터포털 일반 인증키(Decoding) |
| `KAKAO_REST_API_KEY` | Kakao REST API 키(서버 전용) |
| `VITE_KAKAO_MAP_JS_KEY` | Kakao JavaScript 키(화면 지도용, 빌드할 때 화면에 들어감) |

한 줄에 `이름=값` 하나만, 따옴표·공백 없이 씁니다(값은 아래 예처럼 가짜로 표시).

- 올바른 예: `VITE_KAKAO_MAP_JS_KEY=0a1b2c3d4e5f...`
- 잘못된 예: `VITE_KAKAO_MAP_JS_KEY=VITE_KAKAO_MAP_JS_KEY=0a1b2c3d...`(이름이 값에 또 들어감), `GEMINI_API_KEY="AIza..."`(따옴표), `KAKAO_REST_API_KEY= abc...`(공백)

`bash infra/scripts/server-check.sh` 가 이런 형식 오류를 값은 보여 주지 않고 찾아 줍니다. `VITE_`로 시작하는 키는 화면에 빌드되어 들어가므로, 고친 뒤 반드시 다시 빌드합니다(7단계 명령).

`DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_HOST`는 운영 compose가 덮어쓰므로 고치지 않아도 됩니다. 저장은 `Ctrl+O` → Enter → `Ctrl+X`.

## 4. 모델 학습 (처음 한 번)

Kaggle 데이터를 받아 기본 모델(`dropout-2026.11.0`)을 학습하고 `models` 볼륨에 저장합니다. 시드가 고정이라 다시 해도 같은 모델이 나옵니다. 몇 분 걸립니다.

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml --profile train run --rm trainer
```

공개 데이터라 보통 인증이 필요 없습니다. Kaggle이 인증을 요구하면 둘 중 하나를 한 뒤 다시 실행합니다.
- `.env`의 `KAGGLE_API_TOKEN=`에 토큰 넣기(https://www.kaggle.com/settings/api)
- 또는 `kaggle.json`을 서버의 `~/.kaggle/kaggle.json`에 두고 권한을 600으로: `mkdir -p ~/.kaggle && chmod 700 ~/.kaggle && nano ~/.kaggle/kaggle.json && chmod 600 ~/.kaggle/kaggle.json`

모델은 볼륨에 남으므로 **재배포 때 다시 학습하지 않습니다.** 학습 코드나 데이터가 바뀌었을 때만 위 명령을 다시 실행합니다.

## 5. 실행과 확인

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build
```

처음에는 이미지 빌드에 5~10분 걸립니다. 1~2분 뒤 확인합니다.

```bash
curl https://$(grep ^DOMAIN= .env | cut -d= -f2)/api/health
```

`{"status": "ok"}`가 나오면 성공입니다. 전체 점검(키 존재, 컨테이너, health, 지도, 외부 API 1회씩). 마지막 줄이 `필수 실패 0건`이면 정상입니다. `선택 경고`는 T60 이후용 API(심평원 병원정보, 응급실 병상) 실패라 MVP 동작에 영향이 없습니다:

```bash
bash infra/scripts/server-check.sh
```

브라우저(휴대폰 LTE 포함)에서 `https://medi-path.duckdns.org` 를 열어 시연 대본(`docs/demo/scenarios.md`)대로 확인합니다.

## 6. Kakao 콘솔에 배포 도메인 등록

지도는 등록된 도메인에서만 뜹니다. 이 프로젝트에서는 팀원이 맡았습니다(GitHub Issue #25: 도메인 등록과 배포용 Kakao 키 전달).

1. https://developers.kakao.com → 내 애플리케이션 → 앱 선택 → **플랫폼 → Web → 사이트 도메인**
2. `https://medi-path.duckdns.org` 를 **정확히** 추가합니다(https 포함, 끝에 `/` 없음, 포트 없음).
3. 저장 후 몇 분 뒤 화면을 새로 고칩니다.

## 7. 업데이트 (새 코드 배포)

```bash
cd ~/medipath && git pull && docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml up -d --build
```

지금 운영 서버는 파이프라인(12절)을 켜 두었으므로 **파일 두 개**로 실행합니다. 파이프라인을 끈 서버라면 `-f infra/docker-compose.pipeline.yml`을 뺍니다. 켜 둔 서버에서 파일 하나로 `up`을 하면 `web`이 관리 도메인 설정 없이 다시 만들어져 Airflow·HDFS 화면이 열리지 않습니다.

DB 데이터(`postgres-data`), 모델(`models`), 인증서(`caddy-data`)는 볼륨에 남습니다. `VITE_KAKAO_MAP_JS_KEY`를 바꿨다면 화면을 다시 빌드해야 하므로 같은 명령을 실행합니다.

## 8. 운영: 로그, 재시작, 백업

| 할 일 | 명령 |
|---|---|
| 상태 | `docker compose --env-file .env -f infra/docker-compose.prod.yml ps` |
| 로그(전체, 최근 100줄) | `docker compose --env-file .env -f infra/docker-compose.prod.yml logs --tail 100` |
| 로그(한 서비스, 따라가기) | `docker compose --env-file .env -f infra/docker-compose.prod.yml logs -f backend` |
| 한 서비스 재시작 | `docker compose --env-file .env -f infra/docker-compose.prod.yml restart backend` |
| 전체 중지(데이터 유지) | `docker compose --env-file .env -f infra/docker-compose.prod.yml down` |

파이프라인을 켠 서버(지금 운영 서버)에서는 위 명령마다 `-f infra/docker-compose.prod.yml` 뒤에 `-f infra/docker-compose.pipeline.yml`을 붙입니다(그래야 `ps`·`logs`에 airflow·namenode·datanode도 나오고, `down`이 모두 멈춥니다).

로그에는 원문 증상과 좌표가 남지 않습니다(SPEC 6절. Caddy는 접근 로그를 켜지 않았습니다).

DB 백업(홈 폴더에 날짜별 파일):

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/medipath-db-$(date +%F).sql
```

복원(주의: 같은 DB에 덮어씀):

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml exec -T postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' < ~/medipath-db-<날짜>.sql
```

## 9. 비용 절약: 서버 중지·시작

쓰지 않는 기간에는 GCP 콘솔 → VM 인스턴스 → 이 VM → **중지**합니다. 중지하면 머신 요금은 멈추고 디스크(30GB) 요금만 남습니다. 다시 쓸 때 **시작**을 누르면 컨테이너는 `restart: unless-stopped`라 자동으로 다시 뜹니다.

- 외부 IP를 고정 주소로 승격하지 않았다면 시작할 때 IP가 바뀝니다. DuckDNS의 IP를 새 값으로 바꾸거나 서버에서 다음을 실행합니다(토큰은 DuckDNS 첫 화면).

```bash
curl "https://www.duckdns.org/update?domains=medi-path&token=<토큰>&ip="
```

- 발표(12/24) 전날 시작해 두고, 위 5단계의 점검을 한 번 더 돌립니다.

## 10. 문제 해결

| 증상 | 확인할 것 |
|---|---|
| `https://도메인`이 열리지 않음(443) | VM에 **HTTPS 트래픽 허용**이 켜져 있는지(VM 수정 → 방화벽). `docker compose ... ps`에서 `web`이 running인지. `curl -I http://<외부IP>`가 응답하는지 |
| 인증서 오류(인증서 발급 실패) | DuckDNS의 IP가 VM 외부 IP와 같은지. **80번 포트**도 열려 있어야 합니다(HTTP 트래픽 허용). `logs web`에서 `acme` 오류를 확인. 여러 번 실패하면 발급 한도에 걸리니 원인을 고친 뒤 1시간쯤 기다려 `restart web` |
| 화면은 뜨는데 `/api`가 502 | `logs backend`, `logs ml-service`. 처음에는 DB·모델 준비로 1~2분 걸립니다. 모델 파일이 없으면 4단계를 실행 |
| 결과에서 "증상 분석이 잠시 어렵습니다" | `GEMINI_API_KEY` 확인, Gemini 무료 한도(하루 500회, 분당 15회). `logs ml-service`의 `llm_unavailable cause=...` |
| 브라우저 개발자 도구에서 지도 요청이 `sdk.js?appkey=VITE_…` 로 보임 | `.env` 값 오류: `VITE_KAKAO_MAP_JS_KEY=VITE_KAKAO_MAP_JS_KEY=…`처럼 이름이 값에 들어감. `nano .env`로 `VITE_KAKAO_MAP_JS_KEY=<JavaScript 키>` 한 줄로 고친 뒤 `docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build`. `server-check.sh`가 "값이 변수 이름으로 시작함", "빌드된 화면의 지도 키 자리에 변수 이름" 으로 알려 줌(2026-12-08 실제 사례) |
| 지도가 안 뜸("지도를 불러오지 못했어요") | `bash infra/scripts/server-check.sh`의 "4. 지도" 줄을 위에서부터 봅니다. ① `VITE_KAKAO_MAP_JS_KEY가 .env에 없음` → `.env`에 Kakao **JavaScript** 키를 넣고 7단계로 다시 빌드 ② `빌드된 화면에 지도 키가 없음` → 키를 넣기 전에 빌드한 것: `docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build` ③ `Kakao 지도 SDK HTTP 401/403` → 6단계 Kakao 콘솔의 Web 사이트 도메인에 `https://medi-path.duckdns.org` 가 정확히 있는지, 같은 앱의 JavaScript 키인지 확인(Issue #25) ④ 모두 OK인데도 안 뜨면 휴대폰 브라우저 대신 PC 브라우저 개발자 도구 콘솔의 오류 문구를 확인합니다. 목록은 지도 없이도 보입니다 |
| 병원 목록 오류 | `bash infra/scripts/check-public-apis.sh` 로 공공데이터 키 확인(일반 인증키 **Decoding**). **필수**는 국립중앙의료원 병·의원 하나이고, 심평원 병원정보·응급실 병상은 **선택(T60 이후)**이라 실패해도 `WARN`만 납니다(심평원은 응답이 20초를 넘기는 일이 있음). `KAKAO_REST_API_KEY` 확인(좌표 → 지역 변환) |
| 디스크 부족 | `docker system df`, 오래된 이미지 정리 `docker image prune -f` |

## 11. 한 번에 보기 (서버에서 할 명령 순서)

```text
1. GCP: VM 만들기(서울, e2-standard-4, Ubuntu 24.04, 30GB, HTTP·HTTPS 허용) → 외부 IP 고정 → DuckDNS에 IP 등록 (이 프로젝트는 완료: 34.64.50.79 → medi-path.duckdns.org)
2. SSH → Docker 설치(2단계 명령 5개) → 다시 접속
3. git clone https://github.com/jongha-rdy34/Medi-Path-ai.git ~/medipath && cd ~/medipath
4. cp .env.example .env && chmod 600 .env → 비밀값 생성 → nano .env (DOMAIN과 키 7개)
5. docker compose --env-file .env -f infra/docker-compose.prod.yml --profile train run --rm trainer
6. docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build
7. bash infra/scripts/server-check.sh
8. Kakao 콘솔에 https://medi-path.duckdns.org 등록(팀원, Issue #25)
9. 휴대폰 LTE로 https://medi-path.duckdns.org 접속, 시연 대본대로 확인
10. 파이프라인(T54): .env에 OPS_*·CONSULT_HASH_KEY·AIRFLOW_UID → 12-3 켜기 명령(파일 두 개). e2-standard-2로 만든 VM이면 먼저 12-1
11. 업데이트: 7단계 명령(파일 두 개) / 쉴 때: VM 중지
```

## 12. 데이터 파이프라인 (T54): Airflow + Spark + HDFS

상담 기록(`consult_log`, 피드백, 동의한 원문)을 매일 01:00(서울)에 전날 하루치로 모아 HDFS에 날짜별 Parquet으로 저장하고, Spark로 집계해 마크다운 리포트를 만듭니다. 같은 Airflow에 T53 재학습 DAG(`retrain_triage`, 수동 실행)도 들어 있습니다.

- 파일: `infra/docker-compose.pipeline.yml`(운영 compose에 **덧붙여** 씁니다), `infra/caddy/ops.caddy`, DAG `pipeline/airflow/dags/daily_consult_report.py`, 코드 `pipeline/consult/`
- 컨테이너: `namenode`·`datanode`(apache/hadoop:3.5.0), `airflow`(Airflow 3.4.0 + PySpark 4.3.0 local 모드), `hdfs-init`(처음 한 번 볼륨 권한만 맞추고 종료)
- VM: **e2-standard-4(16GB)** 가 필요합니다(2026-12-11 회의 결정). 컨테이너별 메모리 상한과 실측값은 `docs/perf/server-memory.md`.
- 외부에 열리는 포트는 여전히 80·443뿐입니다. Airflow(8080)·HDFS 화면(9870)은 서버 안 `127.0.0.1`에만 열리고, 밖에서는 **관리 도메인 + 비밀번호(basic auth)** 로만 들어갑니다.

### 12-1. VM 사양 바꾸기 (한 번)

GCP 콘솔 → VM 인스턴스 → `medipath` → **중지** → 수정 → 머신 유형 `e2-standard-4` → 저장 → **시작**. 고정 IP라 DuckDNS는 그대로입니다. 확인:

```bash
nproc && free -g
```

`4`와 `Mem: 15` 안팎이 나오면 됩니다.

### 12-2. 관리 도메인과 `.env` (한 번)

1. DuckDNS에서 도메인을 하나 더 만듭니다(예: `medi-path-ops`). current ip는 같은 외부 IP(`34.64.50.79`).
2. 관리 화면 비밀번호를 정하고 해시를 만듭니다(비밀번호 원문은 어디에도 저장하지 않습니다). `<비밀번호>`만 바꿉니다.

```bash
docker run --rm caddy:2.10.2-alpine caddy hash-password --plaintext '<비밀번호>' | tr -d '\n' | base64 -w0; echo
```

3. `nano .env`에서 아래 줄을 채웁니다.

| 키 | 값 |
|---|---|
| `OPS_DOMAIN` | `medi-path-ops.duckdns.org` (https 없이) |
| `OPS_USER` | `admin` (원하면 변경) |
| `OPS_PASSWORD_HASH` | 2번 출력 한 줄(base64라 `$`가 없어 따옴표가 필요 없음) |
| `CONSULT_HASH_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` 출력(세션 해시 키, `DJANGO_SECRET_KEY`와 다른 값) |
| `AIRFLOW_UID` | `id -u` 출력(저장소 폴더 쓰기 권한) |

### 12-3. 켜기·끄기

켜기(서비스 + 파이프라인 함께. 처음에는 Airflow 이미지 빌드로 5~10분):

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml up -d --build
```

끄기(파이프라인만 멈춤, 서비스와 데이터는 그대로):

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml stop airflow datanode namenode
```

파이프라인 없이 서비스만 다시 띄울 때는 7단계 명령(파일 하나)을 그대로 씁니다. 이때 관리 도메인 사이트도 꺼집니다. **같은 서버에서 두 방식을 섞지 않습니다**: 파이프라인을 켠 뒤 업데이트할 때도 위 "켜기" 명령(파일 두 개)을 씁니다.

상태: `docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml ps` 에서 8개가 `healthy`/`running`이면 됩니다(`hdfs-init`은 `exited (0)`이 정상).

### 12-4. 관리 화면 접속

| 화면 | 주소 |
|---|---|
| Airflow | `https://<OPS_DOMAIN>/airflow/` |
| HDFS NameNode | `https://<OPS_DOMAIN>/` (Utilities → Browse the file system → `/medipath`) |

브라우저가 아이디·비밀번호를 물으면 `OPS_USER`와 12-2에서 정한 비밀번호를 넣습니다. Airflow 안에서는 따로 로그인하지 않습니다.

SSH 터널로도 들어갈 수 있습니다(관리 도메인 없이, 내 PC에서): `gcloud compute ssh medipath -- -L 8080:127.0.0.1:8080 -L 9870:127.0.0.1:9870` 후 `http://localhost:8080/airflow/`.

### 12-5. 리포트와 데이터 위치(HDFS)

```text
/medipath/consult/dt=YYYY-MM-DD/           상담 기록(마스킹된 근거 30자 이내, 원문·좌표·IP 없음)  180일
/medipath/feedback/dt=.../                 1~5점, 방문 진료과, 마스킹된 앱 의견                      180일
/medipath/opinions/dt=.../                 마스킹된 앱 의견 문장 + 유형                               180일
/medipath/confirmed_labels/dt=.../         사람이 확인한 라벨(4~5점 또는 방문 진료과, 재학습 후보)     180일
/medipath/review/dt=.../                   누락 증상 후보(동의 원문 기반, 사람 검토용)                 30일
/medipath/reports/dt=.../report.md         일일 리포트(+ stats.json)                                  180일
```

리포트 보기(서버에서):

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml exec namenode hdfs dfs -cat /medipath/reports/dt=$(TZ=Asia/Seoul date -d yesterday +%F)/report.md
```

다른 날짜를 다시 만들기: Airflow → `daily_consult_report` → Trigger(▶) → Configuration JSON에 `{"day": "2026-12-10"}`.

보존 기간 정리는 DAG의 `purge` 태스크가 매일 합니다(Postgres: 상담 기록 180일, 동의 원문 30일. HDFS: 위 표). 수동으로는 `docker compose ... exec backend python manage.py purge_consult_data`.

### 12-6. 백업

Postgres는 8단계와 같습니다. HDFS는 날짜 폴더째 서버 홈으로 내려받습니다.

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml exec namenode bash -c 'rm -rf /tmp/medipath && hdfs dfs -get /medipath /tmp/medipath && tar czf - -C /tmp medipath' > ~/medipath-hdfs-$(date +%F).tgz
```

HDFS는 복제 1개(단일 노드)라 볼륨(`hdfs-namenode`, `hdfs-datanode`)이 지워지면 데이터도 없어집니다. `down -v`는 쓰지 않습니다.

### 12-7. 시연 데이터(가짜)

발표 전 화면을 채울 때만 씁니다. 모든 행이 `source=simulated`로 표시되고, 지울 때도 그 행만 지웁니다.

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml exec backend python manage.py simulate_consults --days 5 --per-day 150
```

지우기: 같은 명령에 `--clear --days 0`.

| 증상 | 확인할 것 |
|---|---|
| `airflow`가 계속 starting | 처음 DB 준비로 1~2분. `logs airflow`. 메모리 부족이면 `docker stats`에서 3GiB 근처인지 |
| DAG의 `store` 실패 `Connection refused ... namenode` | `ps`에서 namenode·datanode가 떠 있는지. `exec namenode hdfs dfsadmin -report`의 `Live datanodes (1)` |
| `store` 실패 `password authentication failed` | `.env`의 `POSTGRES_PASSWORD`를 바꾼 뒤 DB를 다시 만들지 않은 경우. 처음 만들 때의 비밀번호로 되돌립니다 |
| 관리 도메인 401이 계속 | `OPS_PASSWORD_HASH`가 12-2 명령의 출력 그대로인지(줄바꿈·공백 없이). 바꾼 뒤 `up -d` |

