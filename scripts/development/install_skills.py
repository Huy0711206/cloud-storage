"""Validate the five CloudBox skills and install missing copies without overwriting edits."""

from pathlib import Path
import argparse
import os
import shutil
import yaml

SOURCE = Path(__file__).resolve().with_name("skills")
NAMES = ("aws", "database", "security", "storage", "testing")


def validated_files():
    for area in NAMES:
        name = "cloudbox-" + area
        src = SOURCE / name
        front = (src / "SKILL.md").read_text(encoding="utf8").split("---", 2)
        if len(front) != 3 or front[0] or not front[2].strip():
            raise ValueError(name)
        meta = yaml.safe_load(front[1])
        ui = yaml.safe_load((src / "agents/openai.yaml").read_text(encoding="utf8"))[
            "interface"
        ]
        if (
            meta["name"] != name
            or not meta["description"]
            or "$" + name not in ui["default_prompt"]
        ):
            raise ValueError(name)
        for part in ("SKILL.md", "agents/openai.yaml"):
            yield Path(name) / part


def install(root):
    plan = list(validated_files())
    missing = []
    for rel in plan:
        dst = root / rel
        if dst.resolve() != dst.absolute():
            raise ValueError(f"Linked destination: {dst}")
        if not dst.exists():
            missing.append(rel)
        elif dst.read_text(encoding="utf8") != (SOURCE / rel).read_text(
            encoding="utf8"
        ):
            raise ValueError(f"Review local changes before updating {dst}")
    for rel in missing:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        with (SOURCE / rel).open("rb") as src, dst.open("xb") as out:
            shutil.copyfileobj(src, out)
    print(f"5 skills checked, {len(missing)} missing files installed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.install:
        install(Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills")
    else:
        print(f"{len(list(validated_files()))} skill files validated")
