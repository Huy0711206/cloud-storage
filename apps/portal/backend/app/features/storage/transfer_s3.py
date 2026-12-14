"""Read live PostgreSQL references and copy immutable bytes without changing metadata."""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import select, text

from app.core.database import SessionLocal
from app.core.models import utcnow
from .capacity import MIN_FREE_BYTES
from .collaboration_models import Team
from .migration_models import FileVersion
from .native_models import FileNode, UploadSession
from .native_service import blob_path, storage_root, upload_path


@dataclass(frozen=True)
class Reference:
    kind: str
    id: str
    owner: int
    team: str | None
    trash: bool
    key: str
    size: int
    sha256: str


def inventory(db):
    nodes = {n.id: n for n in db.scalars(select(FileNode))}
    teams = dict(db.execute(select(Team.root_id, Team.id)).all())
    team_for = {}

    def team_id(node_id):
        trail = set()
        while node_id in nodes and node_id not in teams and node_id not in team_for:
            if node_id in trail:
                raise ValueError("Folder cycle in inventory")
            trail.add(node_id)
            node_id = nodes[node_id].parent_id
        team = teams.get(node_id, team_for.get(node_id))
        for visited in trail:
            team_for[visited] = team
        return team

    refs = []
    counts = Counter()
    for n in nodes.values():
        if n.is_folder:
            counts["folders"] += 1
            continue
        refs.append(Reference("file", n.id, n.owner_id, team_id(n.id), bool(n.deleted_at),
                              n.blob_key, n.size, n.sha256))
    for v in db.scalars(select(FileVersion)):
        if not v.blob_key:
            counts["metadata_only_versions"] += 1
            continue
        n = nodes.get(v.node_id)
        trash = bool(n and n.deleted_at) or v.source_key.startswith("trash-version:")
        refs.append(Reference("version", v.id, v.owner_id, team_id(v.node_id), trash,
                              v.blob_key, v.size, v.sha256))
    unique = {}
    for ref in sorted(refs, key=lambda item: (item.key or "", item.kind, item.id)):
        valid_key = re.fullmatch(r"[a-f0-9]{32}", ref.key or "")
        valid_hash = re.fullmatch(r"[a-f0-9]{64}", ref.sha256 or "")
        if not valid_key or not valid_hash or ref.size < 0:
            raise ValueError(f"Incomplete blob metadata for {ref.kind} {ref.id}")
        old = unique.setdefault(ref.key, ref)
        if (old.size, old.sha256) != (ref.size, ref.sha256):
            raise ValueError(f"Inconsistent references for {ref.key}")
        counts[ref.kind + "_references"] += 1
        if ref.team:
            counts["team_references"] += 1
        else:
            counts["personal_or_detached_references"] += 1
        if ref.trash:
            counts["trashed_references"] += 1
    counts["unique_objects"] = len(unique)
    counts["unique_bytes"] = sum(f.size for f in unique.values())
    return sorted(refs, key=lambda r: (r.kind, r.id)), unique, counts


def stream_digest(source, output=None):
    digest = hashlib.sha256()
    size = 0
    for block in iter(lambda: source.read(1024 * 1024), b""):
        size += len(block)
        digest.update(block)
        if output is not None:
            output.write(block)
    return size, digest.hexdigest()


def verify(stream, ref, target=None):
    if stream_digest(stream, target) != (ref.size, ref.sha256):
        raise ValueError(f"Size or SHA-256 mismatch for {ref.key}")


def transfer(db, local, remote, direction, phase, *, postgres_fence=True):
    started = time.monotonic()
    if phase == "final" and postgres_fence:
        if db.get_bind().dialect.name != "postgresql":
            raise ValueError("Final transfer requires PostgreSQL")
        # A stopped Portal stays stopped after this transaction releases its locks.
        # SHARE NOWAIT also rejects any in-flight writer to these relations.
        db.execute(text("LOCK TABLE storage_nodes, storage_versions, storage_teams, "
                        "storage_uploads, storage_garbage IN SHARE MODE NOWAIT"))
    refs, unique, counts = inventory(db)
    pending = list(db.scalars(select(UploadSession).where(UploadSession.state == "pending")))
    active = [u for u in pending if u.expires_at > utcnow()]
    counts["active_uploads"] = len(active)
    counts["expired_pending_uploads"] = len(pending) - len(active)
    counts["reserved_bytes"] = sum(u.size for u in active)
    if phase == "final":
        for upload in active:
            partial = upload_path(upload.id)
            if not partial.is_file() or not (0 <= upload.received <= partial.stat().st_size <= upload.size):
                raise ValueError(f"Upload {upload.id} must finish or be cancelled on the original backend")
    copied = checked = 0
    if phase != "inventory":
        forward = direction == "to-s3"
        source, dest = (local, remote) if forward else (remote, local)
        if not forward:
            missing = [f.size for f in unique.values() if local.size(f.key) is None]
            required = sum(missing) + max(missing, default=0) + MIN_FREE_BYTES
            required += sum(u.size - u.received for u in active)
            if shutil.disk_usage(storage_root()).free < required:
                raise ValueError(f"Insufficient local space for rollback (need {required} free bytes)")
        for ref in unique.values():
            dest_size = dest.size(ref.key)
            if dest_size is not None and dest_size != ref.size:
                raise ValueError(f"Existing destination differs for {ref.key}; refusing overwrite")
            if not forward and dest_size is None:
                # Stage exactly one missing object on the retained volume before publication.
                with tempfile.TemporaryDirectory(prefix=".cloudbox-restore-", dir=storage_root()) as tmp:
                    path = Path(tmp) / "content"
                    with source.open(ref.key) as src, path.open("xb") as out:
                        verify(src, ref, out)
                    dest.put_file(ref.key, path, ref.sha256)
            else:
                if source.size(ref.key) != ref.size:
                    raise ValueError(f"Missing source or size mismatch for {ref.key}")
                with source.open(ref.key) as src:
                    verify(src, ref)
                if dest_size is None:
                    dest.put_file(ref.key, blob_path(ref.key), ref.sha256)
            with dest.open(ref.key) as dst:
                verify(dst, ref)
            checked += 1
            copied += int(dest_size is None)
    return {"phase": phase, "direction": direction, "counts": dict(counts), "copied": copied,
            "verified_on_both_stores": checked, "seconds": round(time.monotonic() - started, 3),
            "references": [asdict(ref) for ref in refs]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["inventory", "precopy", "final"])
    parser.add_argument("--direction", choices=["to-s3", "to-local"], default="to-s3")
    parser.add_argument("--manifest", type=Path, help="New private JSON file for the full inventory")
    args = parser.parse_args()
    local = remote = None
    if args.phase != "inventory":
        from .blobs import LocalBlobStore, S3BlobStore
        local = LocalBlobStore()
        remote = S3BlobStore(os.environ["S3_BUCKET"], os.environ["AWS_REGION"])
    if args.manifest and args.manifest.exists():
        parser.error("Choose a new manifest filename")
    with SessionLocal() as db:
        report = transfer(db, local, remote, args.direction, args.phase)
    if args.manifest:
        with open(args.manifest, "x", encoding="utf-8",
                  opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
            json.dump(report, out, sort_keys=True)
    del report["references"]
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Driver/SDK errors may contain sensitive connection/request parameters.
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        print(f"Transfer blocked: {reason}", file=sys.stderr)
        sys.exit(1)
