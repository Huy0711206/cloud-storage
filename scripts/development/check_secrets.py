"""Inspect tracked paths and Git blobs. Never display a matched value."""

import argparse
from pathlib import PurePosixPath
import re
import subprocess


BAD = re.compile(
    r"(?i)(?:^|/)(?:private/|\.env(?:\..*)?$|[^/]*\.(?:env|pem|key|pfx|p12)$|id_(?:rsa|ed25519)$)"
)
KEY = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|(?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{40,}|(?:postgres(?:ql)?(?:\+\w+)?):\/\/[^:\s/]+:(?!\$(?:\{[^}]+\}|\w+)@)[^@\s]{8,}@(?!127\.0\.0\.1|localhost)"
)


def forbidden(path):
    return "private" in PurePosixPath(path.lower()).parts or (BAD.search(path) and path != ".env.example")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--staged", action="store_true")
    staged = parser.parse_args().staged
    cmd = (
        ["diff", "--cached", "--name-only", "--diff-filter=ACMRT"]
        if staged
        else ["ls-files"]
    )
    paths = subprocess.check_output(["git", *cmd, "-z"]).split(b"\0")
    failures = []
    index = dict()
    for entry in subprocess.check_output(["git", "ls-files", "-s", "-z"]).split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            index[path] = meta.split()[1]
    names = list(filter(None, paths))
    # Use immutable object IDs so unusual filenames cannot inject batch commands.
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for raw in names:
            name = raw.decode()
            if forbidden(name):
                failures.append(name)
                continue
            proc.stdin.write(index[raw] + b"\n")
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            data = proc.stdout.read(int(size))
            if proc.stdout.read(1) != b"\n" or kind != b"blob":
                raise RuntimeError("Unexpected Git object")
            if b"\0" not in data and KEY.search(data):
                failures.append(name)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Cannot inspect index")
    if failures:
        raise SystemExit(
            "Review sensitive paths or credentials (values withheld): "
            + ", ".join(failures)
        )
    print(f"Git credential checks passed ({len(names)} paths)")


if __name__ == "__main__":
    main()
