"""Production + pipeline compose files, as `docker compose config` resolves them (T54).

Run from the repository root:  python3 -m unittest discover -s infra/scripts/tests
Needs docker compose and a repository-root .env (CI: cp .env.example .env). Values below are fake.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FAKE = {
    "DOMAIN": "medi-path.example.test",
    "DJANGO_SECRET_KEY": "fake-secret",
    "POSTGRES_PASSWORD": "fake-pg",
    "CONSULT_HASH_KEY": "fake-hash-key",
    "OPS_DOMAIN": "ops.example.test",
    "OPS_PASSWORD_HASH": "ZmFrZS1iY3J5cHQtaGFzaA==",
}
LONG_RUNNING = {"web", "backend", "ml-service", "postgres", "redis", "namenode", "datanode",
                "airflow"}


def compose_config(*files: str) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
        f.write((REPO / ".env.example").read_text(encoding="utf-8"))
        f.write("".join(f"\n{k}={v}" for k, v in FAKE.items()))
    try:
        args = ["docker", "compose", "--env-file", f.name]
        for name in files:
            args += ["-f", str(REPO / "infra" / name)]
        out = subprocess.run([*args, "config", "--format", "json"], cwd=REPO, check=True,
                             capture_output=True, text=True)
        return json.loads(out.stdout)
    finally:
        os.unlink(f.name)


@unittest.skipUnless(shutil.which("docker") and (REPO / ".env").exists(),
                     "needs docker compose and a repository-root .env")
class ProductionWithPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.services = compose_config("docker-compose.prod.yml",
                                      "docker-compose.pipeline.yml")["services"]

    def test_only_caddy_is_public(self):
        for name, svc in self.services.items():
            for port in svc.get("ports", []):
                if name == "web":
                    self.assertIn(port["published"], {"80", "443"})
                    continue
                self.assertEqual(port.get("host_ip"), "127.0.0.1", f"{name} {port}")

    def test_admin_uis_are_local_only(self):
        published = {
            (n, p["target"]) for n, s in self.services.items() for p in s.get("ports", [])
            if n != "web"
        }
        self.assertEqual(published, {("airflow", 8080), ("namenode", 9870)})

    def test_every_service_has_a_memory_limit_within_the_vm(self):
        limits = {n: int(self.services[n]["mem_limit"]) for n in LONG_RUNNING}
        # e2-standard-4: 16 GB. Keep at least 4 GB for the OS, Docker and the page cache.
        self.assertLessEqual(sum(limits.values()), 12 * 1024**3, limits)

    def test_images_are_pinned(self):
        for name, svc in self.services.items():
            image = svc.get("image", "")
            if image and "build" not in svc:
                self.assertRegex(image, r":\d+\.\d+", name)  # postgres versions are major.minor
                self.assertNotIn("latest", image, name)

    def test_redis_is_memory_only_and_capped(self):
        cmd = self.services["redis"]["command"]
        self.assertEqual(cmd[cmd.index("--save") + 1], "")
        self.assertEqual(cmd[cmd.index("--appendonly") + 1], "no")
        self.assertEqual(cmd[cmd.index("--maxmemory") + 1], "64mb")
        self.assertEqual(self.services["backend"]["environment"]["REDIS_URL"],
                         "redis://redis:6379/0")

    def test_ops_site_and_password_hash_only(self):
        web = self.services["web"]
        self.assertEqual(web["environment"]["OPS_DOMAIN"], FAKE["OPS_DOMAIN"])
        targets = {v["target"] for v in web["volumes"]}
        self.assertIn("/etc/caddy/sites/ops.caddy", targets)
        caddy = (REPO / "infra" / "caddy" / "ops.caddy").read_text(encoding="utf-8")
        self.assertRegex(caddy, r"basic_auth \{\s+\{\$OPS_USER\} \{\$OPS_PASSWORD_HASH\}")
        self.assertIn("import /etc/caddy/sites/*.caddy",
                      (REPO / "infra" / "caddy" / "Caddyfile").read_text(encoding="utf-8"))

    def test_pipeline_points_spark_at_hdfs(self):
        env = self.services["airflow"]["environment"]
        self.assertEqual(env["CONSULT_LAKE"], "hdfs://namenode:8020/medipath")
        self.assertEqual(env["POSTGRES_HOST"], "postgres")
        self.assertTrue(env["AIRFLOW__API__BASE_URL"].endswith("/airflow"))
        # task runners must not go out through the public domain (basic auth)
        self.assertEqual(env["AIRFLOW__CORE__EXECUTION_API_SERVER_URL"],
                         "http://localhost:8080/airflow/execution/")


@unittest.skipUnless(shutil.which("docker") and (REPO / ".env").exists(),
                     "needs docker compose and a repository-root .env")
class ProductionAlone(unittest.TestCase):
    def test_no_pipeline_and_no_ops_site_without_the_second_file(self):
        services = compose_config("docker-compose.prod.yml")["services"]
        self.assertFalse({"airflow", "namenode", "datanode"} & set(services))
        mounts = " ".join(str(v) for v in services["web"].get("volumes", []))
        self.assertNotIn("ops.caddy", mounts)
        self.assertNotIn("OPS_DOMAIN", services["web"].get("environment", {}))

if __name__ == "__main__":
    unittest.main()
