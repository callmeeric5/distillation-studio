import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from plan import MODEL, PROJECTS, plan


class Planning(unittest.TestCase):
    def test_scoped_backend(self):
        for folder in ("api/projects", "backend"):
            for name in PROJECTS:
                path = (
                    "pacman" if folder == "api/projects" and name == "pac_man" else name
                )
                result = plan([f"{folder}/{path}/src/recovery/module.py"])
                self.assertEqual(result["images"], ["api"])
                self.assertEqual(result["projects"], [name])
                self.assertFalse(result["frontend"] or result["compose"])

    def test_transcendence_checkout(self):
        result = plan(["backend/ft_transcendence/demo.py"])
        self.assertEqual(result["images"], ["api"])
        self.assertEqual(result["projects"], ["transcendence"])

    def test_combined(self):
        result = plan(
            ["api/projects/order_recovery_agent/router.py", "frontend/src/App.tsx"]
        )
        self.assertEqual(result["projects"], ["order_recovery_agent"])
        self.assertEqual(result["images"], ["api", "frontend"])
        self.assertTrue(result["frontend"])

    def test_test_only_and_offline(self):
        result = plan(
            [
                "api/projects/tap/test_service.py",
                "backend/rag/tests/test_main.py",
                "backend/order_recovery_agent/evals/run.py",
            ]
        )
        self.assertEqual(result["projects"], ["order_recovery_agent", "rag", "tap"])
        self.assertEqual(result["images"], [])

    def test_shared_or_unknown(self):
        for path in (
            "api/requirements.txt",
            "api/projects/registry.py",
            "api/main.py",
            "backend/new_project/service.py",
            "api/Dockerfile",
            ".dockerignore",
        ):
            result = plan([path])
            self.assertEqual(set(result["projects"]), PROJECTS)
            self.assertEqual(result["images"], ["api"])

    def test_workflow_and_scheduled_regression(self):
        for result in (plan([".github/workflows/cd.yml"]), plan([], full=True)):
            self.assertEqual(set(result["projects"]), PROJECTS)
            self.assertTrue(result["frontend"] and result["compose"])
            self.assertFalse(result["infra"] or result["images"])

    def test_model_consumers(self):
        result = plan(["model_services/call_me_maybe/app/main.py"])
        self.assertEqual(MODEL, "qwen3-0.6b")
        self.assertEqual(result["images"], [MODEL])
        self.assertEqual(
            result["projects"], ["call_me_maybe", "order_recovery_agent", "rag", "transcendence"]
        )

    def test_frontend_and_infrastructure(self):
        result = plan(["frontend/src/data/projects.ts"])
        self.assertEqual(result["images"], ["frontend"])
        self.assertFalse(result["projects"] or result["infra"])
        self.assertTrue(plan(["docker-compose.yml"])["infra"])
        self.assertFalse(plan(["docker-compose.local.yml"])["infra"])


class Deployment(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / ".env"
        self.original = "API_IMAGE_TAG=old\nFRONTEND_IMAGE_TAG=keep\nEXTRA=unchanged\n"
        self.config.write_text(self.original)
        docker = self.root / "docker"
        docker.write_text("""#!/bin/sh
echo "$*" >> commands
case "$*" in
  *" pull"*) exit "${PULL_RESULT:-0}" ;;
  *"ps -q"*) echo model-id ;;
  "inspect "*) echo healthy ;;
esac
""")
        docker.chmod(0o700)

    def deploy(self, *services, infra=False, fail=False):
        result = subprocess.run(
            [
                "bash",
                str(Path(__file__).with_name("deploy.sh").resolve()),
                "a" * 40,
                str(infra).lower(),
                *services,
            ],
            cwd=self.root,
            check=False,
            env={
                **os.environ,
                "PATH": f"{self.root}:/usr/bin:/bin",
                "PULL_RESULT": str(int(fail)),
            },
        )
        self.assertEqual(result.returncode == 0, not fail)
        return (self.root / "commands").read_text()

    def test_api_only(self):
        commands = self.deploy("api")
        self.assertIn(" pull api\n", commands)
        self.assertIn(" up -d --no-deps api\n", commands)
        self.assertIn("nginx -s reload", commands)
        self.assertNotIn("remove-orphans", commands)
        self.assertIn("API_IMAGE_TAG=" + "a" * 40, self.config.read_text())
        self.assertIn(
            "FRONTEND_IMAGE_TAG=keep\nEXTRA=unchanged", self.config.read_text()
        )

    def test_frontend_only(self):
        commands = self.deploy("frontend")
        self.assertIn(" up -d --no-deps frontend\n", commands)
        self.assertIn("API_IMAGE_TAG=old", self.config.read_text())
        self.assertNotIn("reload", commands)

    def test_model_only(self):
        commands = self.deploy(MODEL)
        self.assertIn(f" pull {MODEL}\n", commands)
        self.assertIn(f" up -d --no-deps {MODEL}\n", commands)
        self.assertIn(f" ps -q {MODEL}\n", commands)
        self.assertIn("inspect", commands)
        self.assertEqual(
            self.config.read_text(),
            self.original + "CALL_ME_MAYBE_MODEL_IMAGE_TAG=" + "a" * 40 + "\n",
        )

    def test_multiple_services(self):
        commands = self.deploy("api", "frontend")
        self.assertIn(" pull api frontend\n", commands)
        self.assertIn(" up -d --no-deps api frontend\n", commands)
        self.assertNotIn("reload", commands)

    def test_infrastructure(self):
        commands = self.deploy(infra=True)
        self.assertIn(" up -d --remove-orphans", commands)
        self.assertIn("inspect", commands)
        self.assertEqual(self.config.read_text(), self.original)

    def test_failed_pull_preserves_tags(self):
        self.assertNotIn(" up ", self.deploy("api", fail=True))
        self.assertEqual(self.config.read_text(), self.original)
