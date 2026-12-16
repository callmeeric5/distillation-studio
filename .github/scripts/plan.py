"""Plan checks and releases from tracked paths. Unknown backend code gets full checks."""

import json
import os
import subprocess
from pathlib import PurePosixPath

PROJECTS = {
    "a_maze_ing",
    "agent_smith",
    "call_me_maybe",
    "codexion",
    "fly_in",
    "transcendence",
    "order_recovery_agent",
    "pac_man",
    "push_swap",
    "rag",
    "tap",
    "trace_ops_agent",
}
MODEL = "call-me-maybe-model"


def plan(paths, full=False):
    projects = set()
    images = set()
    compose = infra = frontend = False
    for path in paths:
        parts = PurePosixPath(path).parts
        if parts[-1] == "AGENTS.md" or path == "README.md":
            continue
        if path.startswith((".github/workflows/", ".github/scripts/")):
            full = True
        elif path == "docker-compose.yml" or path.startswith("deploy/"):
            compose = infra = True
        elif path == "docker-compose.local.yml":
            compose = True
        elif path == "pytest.ini":
            projects.update(PROJECTS)
        elif parts[0] == "frontend":
            frontend = True
            images.add("frontend")
        elif parts[0] == "model_services":
            projects.update({"rag", "call_me_maybe", "order_recovery_agent", "transcendence"})
            if path.startswith("model_services/call_me_maybe/"):
                if not parts[-1].startswith("test_") and "tests" not in parts:
                    images.add(MODEL)
            else:
                projects.update(PROJECTS)
        elif parts[0] in {"api", "backend"} or path == ".dockerignore":
            project = ""
            if len(parts) >= 3 and parts[0] == "backend":
                project = "transcendence" if parts[1] == "ft_transcendence" else parts[1]
            elif len(parts) >= 4 and parts[:2] == ("api", "projects"):
                project = "pac_man" if parts[2] == "pacman" else parts[2]
            if project in PROJECTS:
                projects.add(project)
            else:
                projects.update(PROJECTS)
            if (parts[0] == "backend" and parts[2:3] == ("tests",)) or (
                parts[:2] == ("api", "projects")
                and len(parts) == 4
                and parts[-1].startswith("test_")
                and path.endswith(".py")
            ):
                continue
            if path.startswith("backend/order_recovery_agent/") and not (
                path == "backend/order_recovery_agent/__init__.py"
                or path.startswith("backend/order_recovery_agent/src/recovery/")
                and path.endswith((".py", "/schema.sql"))
            ):
                continue
            images.add("api")

    return {
        "projects": sorted(PROJECTS if full else projects),
        "frontend": full or frontend,
        "compose": full or compose,
        "infra": infra,
        "images": sorted(images),
    }


if __name__ == "__main__":
    base = os.environ.get("BASE_SHA", "")
    if os.environ["GITHUB_EVENT_NAME"] == "schedule":
        result = plan([], full=True)
    elif not base or base == "0" * 40:
        # A first checkout has no published baseline. Treat every input as new.
        paths = subprocess.check_output(["git", "ls-files", "-z"])
        result = plan(os.fsdecode(paths).split("\0")[:-1], full=True)
    else:
        paths = subprocess.check_output(
            ["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD"]
        )
        result = plan(os.fsdecode(paths).split("\0")[:-1])
    for key, value in result.items():
        print(f"{key}={json.dumps(value, separators=(',', ':'))}")
