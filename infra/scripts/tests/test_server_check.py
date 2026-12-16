"""server-check.sh and check-public-apis.sh against a fake HTTP server and a fake `docker`.

Run from the repository root:  python3 -m unittest discover -s infra/scripts/tests
No real API is called; keys below are fake and must never appear in the output.
"""

import os
import subprocess
import tempfile
import textwrap
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KEYS = {
    "DOMAIN": "medi-path.example.test",
    "DJANGO_SECRET_KEY": "fake-django-secret-123",
    "POSTGRES_PASSWORD": "fake-pg-password-456",
    "GEMINI_API_KEY": "fake-gemini-key-789",
    "DATA_GO_KR_SERVICE_KEY": "fake-data-go-kr-key-abc",
    "KAKAO_REST_API_KEY": "fake-kakao-rest-key-def",
    "VITE_KAKAO_MAP_JS_KEY": "fake-kakao-js-key-ghi",
}
OK_XML = "<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header></response>"
ERR_XML = "<response><header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg></header></response>"


class Scenario:
    nmc_fail = False
    hira_slow = False
    sdk_code = 200
    sdk_referer = None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        status, body, ctype = 200, b"ok", "text/plain"
        if path == "/nmc":
            body = (ERR_XML if Scenario.nmc_fail else OK_XML).encode()
        elif path == "/hira":
            if Scenario.hira_slow:
                time.sleep(2)  # longer than PUBLIC_API_TIMEOUT=1
            body = OK_XML.encode()
        elif path == "/er":
            body = OK_XML.encode()
        elif path == "/v2/maps/sdk.js":
            Scenario.sdk_referer = self.headers.get("Referer")
            status, body, ctype = Scenario.sdk_code, b"/* sdk */", "application/javascript"
        elif path in ("/v2/local/geo/coord2regioncode.json", "/v1beta/models", "/api/health", "/"):
            body, ctype = b"{}", "application/json"
        else:
            status = 404
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except BrokenPipeError:
            pass  # the script's curl already gave up (timeout scenario)

    def log_message(self, *args):
        pass


FAKE_DOCKER = textwrap.dedent(
    """\
    #!/usr/bin/env bash
    # fake `docker compose ...` for server-check tests
    args="$*"
    if [[ "$args" == *"pipeline.yml"* && "$args" == *" ps "* && "$FAKE_PIPELINE" != "1" ]]; then
      exit 0
    fi
    if [[ "$args" == *" ps "* ]]; then
      printf 'web running \\nbackend running healthy\\nml-service running healthy\\npostgres running healthy\\n'
      [[ "$FAKE_NO_REDIS" == "1" ]] || printf 'redis running healthy\\n'
      if [[ "$args" == *"pipeline.yml"* ]]; then
        printf 'namenode running healthy\\ndatanode running healthy\\nairflow running healthy\\n'
      fi
      exit 0
    fi
    if [[ "$1" == "stats" ]]; then
      printf 'medipath-backend-1 110MiB / 512MiB 0.5%%\\n'
      exit 0
    fi
    if [[ "$args" == *" exec -T ml-service "* ]]; then exit 0; fi
    if [[ "$args" == *" exec -T web "* && "$args" == *"grep -rqE"* ]]; then
      [[ "$FAKE_BUNDLE_HAS_NAME" == "1" ]] && exit 0
      exit 1
    fi
    if [[ "$args" == *" exec -T web "* ]]; then
      given="$(cat)"
      [[ -n "$FAKE_BUILT_KEY" && "$given" == "$FAKE_BUILT_KEY" ]] && exit 0
      exit 1
    fi
    exit 0
    """
)


class ServerCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"
        cls.tmp = tempfile.TemporaryDirectory()
        bin_dir = Path(cls.tmp.name) / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        cls.bin_dir = bin_dir

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.tmp.cleanup()

    def setUp(self):
        Scenario.nmc_fail = Scenario.hira_slow = False
        Scenario.sdk_code, Scenario.sdk_referer = 200, None

    def run_script(
        self,
        script,
        *args,
        keys=None,
        built_key=KEYS["VITE_KAKAO_MAP_JS_KEY"],
        bundle_name=False,
        extra_env=None,
    ):
        env_file = Path(self.tmp.name) / "test.env"
        env_file.write_text("".join(f"{k}={v}\n" for k, v in (keys or KEYS).items()))
        env = {
            **os.environ,
            "PATH": f"{self.bin_dir}:{os.environ['PATH']}",
            "ENV_FILE": str(env_file),
            "SITE_URL": self.base,
            "KAKAO_API_BASE": self.base,
            "GEMINI_API_BASE": self.base,
            "NMC_CLINIC_LIST_URL": f"{self.base}/nmc",
            "HIRA_HOSP_LIST_URL": f"{self.base}/hira",
            "NMC_ER_BEDS_URL": f"{self.base}/er",
            "PUBLIC_API_TIMEOUT": "1",
            "FAKE_BUILT_KEY": built_key,
            "FAKE_BUNDLE_HAS_NAME": "1" if bundle_name else "0",
            "NO_PROXY": "127.0.0.1",
            "no_proxy": "127.0.0.1",
            **(extra_env or {}),
        }
        res = subprocess.run(
            ["bash", str(REPO / "infra/scripts" / script), *args],
            check=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        out = res.stdout + res.stderr
        for name, value in {**KEYS, **(keys or {})}.items():
            secret = value.strip().strip('"').strip("'")
            if name != "DOMAIN" and len(secret) > 3 and secret != "change-me":  # public placeholder
                self.assertNotIn(secret, out, f"{name} value leaked into the output")
        return res.returncode, out

    def test_all_good(self):
        rc, out = self.run_script("server-check.sh")
        self.assertEqual(rc, 0, out)
        self.assertIn("필수 실패 0건 / 선택 경고 0건", out)
        self.assertIn("빌드된 화면(web /srv)에 지도 키가 들어가 있음", out)
        self.assertEqual(Scenario.sdk_referer, f"https://{KEYS['DOMAIN']}/")

    def test_slow_optional_api_is_only_a_warning(self):
        Scenario.hira_slow = True

        rc, out = self.run_script("check-public-apis.sh")
        self.assertEqual(rc, 0, out)
        self.assertIn("필수 실패 0건 / 선택 경고 1건", out)

        rc, out = self.run_script("server-check.sh")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  공공데이터포털 선택 API 1건 실패", out)
        self.assertIn("필수 실패 0건 / 선택 경고 1건", out)

    def test_required_public_api_failure_fails(self):
        Scenario.nmc_fail = True

        rc, out = self.run_script("check-public-apis.sh")
        self.assertEqual(rc, 1, out)
        self.assertIn("필수 실패 1건", out)

        rc, out = self.run_script("server-check.sh")
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  공공데이터포털 필수(NMC 병·의원)", out)

    def test_map_sdk_rejected_points_to_the_console_domain(self):
        Scenario.sdk_code = 401

        rc, out = self.run_script("server-check.sh")

        self.assertEqual(rc, 1, out)
        self.assertIn("Kakao 지도 SDK HTTP 401: 도메인 등록 또는 키 불일치", out)
        self.assertIn(f"https://{KEYS['DOMAIN']} 이 정확히 있는지", out)

    def test_key_missing_from_the_build_suggests_a_rebuild(self):
        rc, out = self.run_script("server-check.sh", built_key="some-other-key")

        self.assertEqual(rc, 1, out)
        self.assertIn("빌드된 화면에 지도 키가 없음", out)
        self.assertIn("up -d --build", out)

    def test_key_missing_from_env(self):
        keys = {k: v for k, v in KEYS.items() if k != "VITE_KAKAO_MAP_JS_KEY"}

        rc, out = self.run_script("server-check.sh", keys=keys)

        self.assertEqual(rc, 1, out)
        self.assertIn("VITE_KAKAO_MAP_JS_KEY가 .env에 없음", out)
        self.assertIn(".env에 Kakao JavaScript 키를 넣고 다시 빌드", out)

    def test_local_mode_skips_external_calls(self):
        Scenario.nmc_fail = True
        Scenario.sdk_code = 401

        rc, out = self.run_script("server-check.sh", "--local")

        self.assertEqual(rc, 0, out)
        self.assertIn("(--local: 외부 API 점검 생략)", out)


class EnvValueTest(ServerCheckTest):
    """.env values: format problems are reported without printing the value (2026-12-08)."""

    def check_with(self, **changes):
        keys = {**KEYS, **changes}
        return self.run_script("server-check.sh", "--local", keys=keys)

    def test_variable_name_inside_the_value(self):
        # What happened on the server: the line was VITE_KAKAO_MAP_JS_KEY=VITE_KAKAO_MAP_JS_KEY=<key>
        rc, out = self.check_with(VITE_KAKAO_MAP_JS_KEY="VITE_KAKAO_MAP_JS_KEY=abcd1234ef")

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  VITE_KAKAO_MAP_JS_KEY 값이 변수 이름으로 시작함", out)
        self.assertIn("up -d --build", out)

    def test_name_prefix_alone_is_caught(self):
        rc, out = self.check_with(GEMINI_API_KEY="GEMINI_xyz987654")

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  GEMINI_API_KEY 값이 변수 이름으로 시작함", out)

    def test_quotes_and_spaces(self):
        rc, out = self.check_with(
            KAKAO_REST_API_KEY='"rest-key-777"', DJANGO_SECRET_KEY="secret-888 "
        )

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  KAKAO_REST_API_KEY 값에 따옴표가 있음", out)
        self.assertIn("FAIL  DJANGO_SECRET_KEY 값 앞뒤에 공백이 있음", out)

    def test_example_value_left_in_place(self):
        rc, out = self.check_with(POSTGRES_PASSWORD="change-me")

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  POSTGRES_PASSWORD 예시 값(change-me)이 그대로 있음", out)

    def test_extra_equals_sign(self):
        rc, out = self.check_with(KAKAO_REST_API_KEY="abc=def123")

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  KAKAO_REST_API_KEY 값 안에 =가 또 있음", out)

    def test_public_data_key_may_end_with_base64_padding(self):
        # data.go.kr "Decoding" keys are base64 and can end with == (not an error).
        rc, out = self.check_with(DATA_GO_KR_SERVICE_KEY="AbC+dEf/GhIjKlMn==")

        self.assertEqual(rc, 0, out)
        self.assertIn("OK    DATA_GO_KR_SERVICE_KEY 형식 정상", out)

    def test_domain_without_scheme_or_slash(self):
        rc, out = self.check_with(DOMAIN="https://medi-path.example.test/")

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  DOMAIN은 https:// 와 끝의 / 없이", out)

    def test_variable_name_inside_the_built_bundle(self):
        rc, out = self.run_script("server-check.sh", "--local", bundle_name=True)

        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  빌드된 화면의 지도 키 자리에 변수 이름(VITE_…)이 들어가 있음", out)
        self.assertIn("up -d --build", out)

    # The inherited scenario tests run again here; skip them to keep this class focused.
    test_all_good = test_slow_optional_api_is_only_a_warning = None
    test_required_public_api_failure_fails = test_map_sdk_rejected_points_to_the_console_domain = (
        None
    )
    test_key_missing_from_the_build_suggests_a_rebuild = test_key_missing_from_env = None
    test_local_mode_skips_external_calls = None


if __name__ == "__main__":
    unittest.main()


class ServerResourcesTest(ServerCheckTest):
    """2026-12-16: disk, memory and the pipeline containers (T54) are part of the check."""

    def test_disk_memory_and_container_memory_are_listed(self):
        rc, out = self.run_script("server-check.sh", "--local")
        self.assertEqual(rc, 0, out)
        self.assertIn("디스크·메모리", out)
        self.assertRegex(out, r"CPU \d+개, 메모리 전체 \d+MiB")
        self.assertRegex(out, r"디스크 / \d+% 사용")
        self.assertIn("medipath-backend-1 110MiB / 512MiB", out)

    def test_redis_is_a_required_container(self):
        rc, out = self.run_script("server-check.sh", "--local", extra_env={"FAKE_NO_REDIS": "1"})
        self.assertNotEqual(rc, 0)
        self.assertIn("FAIL  redis: 실행 중이 아님", out)

    def test_pipeline_containers_are_checked_when_it_is_on(self):
        rc, out = self.run_script("server-check.sh", "--local", extra_env={"FAKE_PIPELINE": "1"})
        self.assertEqual(rc, 0, out)
        for svc in ("namenode", "datanode", "airflow"):
            self.assertIn(f"OK    {svc}: running healthy", out)

    def test_pipeline_off_is_not_a_failure(self):
        rc, out = self.run_script("server-check.sh", "--local")
        self.assertEqual(rc, 0, out)
        self.assertIn("파이프라인 꺼짐", out)

    def test_full_disk_is_a_warning_with_cleanup_hint(self):
        rc, out = self.run_script("server-check.sh", "--local", extra_env={"DISK_WARN_PCT": "0"})
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"WARN  디스크 / \d+% 사용")
        self.assertIn("docker builder prune", out)
