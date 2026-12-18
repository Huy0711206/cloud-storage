"""Offline architectural boundaries and QA harness invariants."""

import ast
import importlib.util
from graphlib import TopologicalSorter
from pathlib import Path
import subprocess

from check_secrets import forbidden, KEY
from ci_scope import classify
from install_skills import install

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "apps/portal/backend/app"


def dependencies(path, top_level=False):
    pkg = ".".join(path.relative_to(APP.parent).parts[:-1])
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in tree.body if top_level else ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (n.name for n in node.names)
        if isinstance(node, ast.ImportFrom):
            base = importlib.util.resolve_name(
                "." * node.level + (node.module or ""), pkg
            )
            yield from (base + "." + n.name for n in node.names)


def test_feature_boundaries():
    allowed = {
        "accounts": {"authentication", "billing", "storage"},
        "administration": {"billing", "storage"},
        "authentication": {"billing"},
        "billing": {"storage", "payments"},
        "payments": {"billing"},
        "storage": {"authentication", "billing"},
    }
    exceptions = {
        "core/bootstrap.py": "app.features.billing.service.DEFAULT_PLANS",
        "shared/frontend.py": "app.features.billing.service.",
    }
    failures = []
    for source in APP.rglob("*.py"):
        rel = source.relative_to(APP).as_posix()
        for target in dependencies(source):
            if (
                target == "app.main" or target.startswith("app.main.")
            ) and rel != "main.py":
                failures.append((rel, target))
            if not target.startswith("app.features.") or rel == "main.py":
                continue
            feature = target.split(".")[2]
            if rel.startswith("features/"):
                origin = rel.split("/")[1]
                if origin != feature and feature not in allowed.get(origin, set()):
                    failures.append((rel, target))
            elif not (rel in exceptions and target.startswith(exceptions[rel])):
                failures.append((rel, target))
    assert not failures, (
        f"New cross-module imports. Keep logic in its owner or review ADR: {failures}"
    )


def test_top_level_imports_are_acyclic():
    modules = {
        ".".join(p.relative_to(APP.parent).with_suffix("").parts): p
        for p in APP.rglob("*.py")
    }
    graph = TopologicalSorter()
    for name, path in modules.items():
        graph.add(name)
        for target in dependencies(path, top_level=True):
            module = target if target in modules else target.rpartition(".")[0]
            if module in modules:
                graph.add(name, module)
    graph.prepare()


def test_git_guard():
    for f in (
        "private/a.txt",
        ".env.local",
        "x/.env.production",
        "a.key",
        "tmp/x.pem",
        "db.env",
    ):
        assert forbidden(f)
        assert (
            subprocess.run(
                ["git", "check-ignore", "--no-index", "-q", f], cwd=ROOT
            ).returncode
            == 0
        )
    assert not forbidden(".env.example")
    assert KEY.search(b"AKIA" + b"X" * 16)
    assert KEY.search(b"-----BEGIN " + b"PRIVATE KEY-----")
    assert KEY.search(b"postgresql://user:" + b"example-test@database/test")
    assert not KEY.search(b"postgresql://user:${PASSWORD}@database/test")


def test_ci_selection():
    assert classify("push", ["README.md"]) == "docs"
    assert (
        classify("pull_request", ["apps/portal/frontend/src/App.tsx", "README.md"])
        == "frontend"
    )
    for event, files in [
        ("workflow_dispatch", ["README.md"]),
        ("push", ["apps/portal/frontend/src/App.tsx"]),
        ("pull_request", []),
        ("pull_request", ["apps/portal/backend/app/main.py"]),
        ("pull_request", [".github/workflows/check.yml"]),
    ]:
        assert classify(event, files) == "full"


def test_skills_are_portable(tmp_path):
    import pytest

    install(tmp_path)
    install(tmp_path)
    assert len(list(tmp_path.glob("*/SKILL.md"))) == 5
    file = tmp_path / "cloudbox-aws/SKILL.md"
    file.write_text("mine")
    with pytest.raises(ValueError):
        install(tmp_path)
    assert file.read_text() == "mine"


def test_lock_alignment():
    qa = set((ROOT / "scripts/development/qa.lock").read_text().splitlines())
    runtime = set((APP.parent / "runtime.lock").read_text().splitlines())
    assert runtime and runtime <= qa, sorted(runtime - qa)
