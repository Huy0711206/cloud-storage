"""Build a local Graphify AST index from a restricted worktree snapshot."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import argparse

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "graphify-out"
SOURCES = ("apps/portal/backend/app", "apps/portal/backend/tests",
           "apps/portal/frontend/src", "apps/portal/frontend/tests", "infrastructure/aws")
DENY = re.compile(r"(?i)(?:^|/)(?:[.]|private|secrets?|env/|node_modules|venv|__pycache__|credentials)")
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_[a-zA-Z0-9]{32,}")

def inputs():
    files = subprocess.check_output(["git","ls-files","-z","--",*SOURCES],cwd=ROOT)
    for name in sorted(set(files.decode().split("\0"))):
        path = ROOT / name
        if path.suffix not in {".py",".ts",".tsx",".mjs"} or DENY.search(name):
            continue
        if not path.resolve().is_relative_to(ROOT) or path.resolve()!=path or not path.is_file():
            raise ValueError(name)
        data = path.read_bytes()
        if SECRET.search(data):
            raise ValueError(f"Potential credential in {name}")
        yield name,data

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="cb-ast-") as folder:
        work = Path(folder)
        names = set()
        for name,data in inputs():
            names.add(name)
            if not args.check:
                dest = work / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            digest.update(name.encode()+b"\0"+hashlib.sha256(data).digest())
        if not names:
            raise RuntimeError("No source files")
        if args.check:
            meta = json.loads((TARGET/"graph.json").read_bytes())["cloudbox_digest"]
            if meta != digest.hexdigest():
                raise SystemExit("Stale CloudBox index")
            print("Index matches source snapshot")
            return
        env = {k:v for k,v in os.environ.items() if k.upper() in {
            "SYSTEMROOT","PATH","PATHEXT","TEMP","TMP","USERPROFILE","LOCALAPPDATA",
            "APPDATA","HOME","COMSPEC","WINDIR","SYSTEMDRIVE"}}
        env["PYTHONUTF8"]="1"
        subprocess.run(["graphify","extract",".","--code-only","--max-workers","4"],
                       cwd=work,env=env,check=True)
        raw = (work/"graphify-out/graph.json").read_bytes()
        graph=json.loads(raw)
        nodes=graph["nodes"]
        edges=graph.get("links",graph.get("edges",[]))
        paths={n["source_file"].replace("\\","/") for n in nodes if n.get("source_file")}
        # TypeScript alias emitted as a virtual module, never a filesystem input.
        paths.discard("@/features")
        graph["cloudbox_digest"] = digest.hexdigest()
        raw = json.dumps(graph,ensure_ascii=False).encode()
        if not nodes or not edges or paths != names or SECRET.search(raw):
            raise ValueError(f"Unexpected graph paths: {sorted(paths ^ names)[:3]}")
        if TARGET.resolve()!=TARGET:
            raise ValueError("Unsafe output folder")
        TARGET.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=TARGET,delete=False) as out:
            out.write(raw)
        os.replace(out.name,TARGET/"graph.json")
        print(f"{len(names)} inputs, {len(paths)} represented, {len(nodes)} nodes, {len(edges)} edges")
        print("Source digest",digest.hexdigest())


if __name__=="__main__":
    main()
