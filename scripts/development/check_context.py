"""Check repository-relative inline Markdown links without network access."""
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\]\((?:<([^>]+)>|([^\s)]+))(?:\s+\"[^\"]*\")?\)")

def main():
    files = set(subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT).decode().split("\0")) - {""}
    errors, archived, checked, count = [], [], 0, 0
    for name in sorted(files):
        if not name.endswith(".md") or "private" in Path(name).parts:
            continue
        doc = ROOT / name
        if not doc.is_file() or doc.resolve()!=doc:
            errors.append(name)
            continue
        count += 1
        history = name.startswith("docs/history/") or name=="docs/architecture/FILE-INVENTORY.md"
        fence = False
        for row,line in enumerate(doc.read_text(encoding="utf-8-sig").splitlines(),1):
            if line.lstrip().startswith(("\x60\x60\x60", "~~~")):
                fence = not fence
                continue
            if fence:
                continue
            for match in LINK.finditer(line):
                url = urlsplit(match[1] or match[2])
                if url.scheme or url.netloc or not url.path:
                    continue
                checked += 1
                dest = (doc.parent / unquote(url.path)).resolve()
                if dest.is_relative_to(ROOT):
                    rel = dest.relative_to(ROOT).as_posix()
                    if dest.exists() and (rel in files or
                            (dest.is_dir() and any(f.startswith(rel+"/") for f in files))):
                        continue
                (archived if history else errors).append(f"{name}:{row}")
    print(f"{count} Markdown files, {checked} local links, {len(archived)} historical misses, {len(errors)} errors")
    if errors:
        raise SystemExit("\n".join(errors))

if __name__=="__main__":
    main()
