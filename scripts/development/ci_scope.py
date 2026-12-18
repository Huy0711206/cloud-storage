"""Select CI work from Git paths, defaulting to full checks for unknown changes."""

import os
import re
import subprocess


def classify(event, files):
    if event == "workflow_dispatch" or not files:
        return "full"
    code = [f for f in files if not f.lower().endswith(".md")]
    if not code:
        return "docs"
    if event == "pull_request" and all(
        f.startswith(("apps/portal/frontend/", "packages/design-system/")) for f in code
    ):
        return "frontend"
    return "full"


if __name__ == "__main__":
    event = os.environ["GITHUB_EVENT_NAME"]
    base = os.environ.get("BASE_SHA", "")
    files = []
    if re.fullmatch("[0-9a-f]{40}", base) and base != "0" * 40:
        result = subprocess.run(
            ["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD"],
            capture_output=True,
        )
        if not result.returncode:
            files = list(filter(None, result.stdout.decode().split("\0")))
    scope = classify(event, files)
    print("Selected scope", scope)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as output:
        print("scope=" + scope, file=output)
