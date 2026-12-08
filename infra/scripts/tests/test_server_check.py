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
    if [[ "$args" == *" ps "* ]]; then
      printf 'web running \\nbackend running healthy\\nml-service running healthy\\npostgres running healthy\\n'
      exit 0
    fi
    if [[ "$args" == *" exec -T ml-service "* ]]; then exit 0; fi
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

    def run_script(self, script, *args, keys=None, built_key=KEYS["VITE_KAKAO_MAP_JS_KEY"]):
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
            "NO_PROXY": "127.0.0.1",
            "no_proxy": "127.0.0.1",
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
        for name, value in KEYS.items():
            if name != "DOMAIN":
                self.assertNotIn(value, out, f"{name} value leaked into the output")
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


if __name__ == "__main__":
    unittest.main()
