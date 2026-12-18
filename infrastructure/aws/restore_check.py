"""Verify the newest daily dump in a disposable, networkless PostgreSQL."""
from datetime import datetime, timezone
import hashlib
import subprocess as sp
import time
from concurrent.futures import ThreadPoolExecutor
from cloudbox_ops import BUCKET, client
from pathlib import Path
import sys

stamp = Path("/opt/cloudbox/private/restore-verified")
scheduled = sys.argv[1:] == ["--weekly"]
if scheduled and stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < 604800:
    print("Restore already verified within seven days")
    sys.exit(0)

started = time.monotonic()
s3 = client("s3")
pages = s3.get_paginator("list_objects_v2").paginate(
    Bucket=BUCKET, Prefix="cloudbox-backups/postgresql/daily/")
latest = max((row for page in pages for row in page.get("Contents", []) if row["Size"]),
             key=lambda row: row["LastModified"])
if scheduled and latest["Size"] > 64 * 1024**2:
    raise RuntimeError("Review dump size before restoring on Origin")
obj = s3.get_object(Bucket=BUCKET, Key=latest["Key"])
data = obj["Body"].read()
if hashlib.sha256(data).hexdigest() != obj["Metadata"]["sha256"]:
    raise ValueError("Bad backup checksum")
age = (datetime.now(timezone.utc) - latest["LastModified"]).total_seconds()
if scheduled and not 0 <= age <= 26 * 3600:
    raise RuntimeError("Check backup freshness")
print("verified", latest["Key"], len(data), "backup_upload_age_s", round(age), flush=True)


def verify(row):
    key, size, digest = row.split("|")
    result = s3.get_object(Bucket=BUCKET, Key=f"blobs/{key[:2]}/{key}")
    h = hashlib.sha256()
    for chunk in result["Body"].iter_chunks(1024 * 1024):
        h.update(chunk)
    return result["ContentLength"] == int(size) and (not digest or digest == h.hexdigest()), bool(digest)


cid = sp.check_output(["docker", "run", "-d", "--rm", "--pull=never", "--network=none",
                       "--memory=384m", "--cpus=0.6", "--tmpfs=/var/lib/postgresql/data:size=192m",
                       "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_DB=cloudbox_qa",
                       "postgres:16-alpine"], text=True).strip()
try:
    cmd = ["docker", "exec", "-i", cid]
    for _ in range(60):
        if sp.run(cmd + ["pg_isready", "-h", "127.0.0.1"], stdout=sp.DEVNULL).returncode == 0:
            break
        time.sleep(1)
    else:
        raise TimeoutError("Disposable PostgreSQL did not start")
    sp.run(cmd + ["pg_restore", "-U", "postgres", "-d", "cloudbox_qa", "-O", "-x", "-1"],
           input=data, check=True, stderr=sp.PIPE)

    def query(sql):
        return sp.check_output(cmd + ["psql", "-U", "postgres", "-d", "cloudbox_qa", "-Atc", sql],
                               text=True).strip()

    print("restore_elapsed_s", round(time.monotonic() - started, 2))
    if query("select count(*) from pg_constraint where contype='f' and not convalidated") != "0":
        raise ValueError("Unvalidated foreign keys")
    print("validated_foreign_keys", query("select count(*) from pg_constraint where contype='f'"))
    print("tables", query("select count(*) from pg_tables where schemaname='public'"))
    for table in ("users", "orders", "plans", "storage_nodes", "storage_versions"):
        print(table, query("select count(*) from " + table))
    rows = query(" union ".join("select blob_key,size,sha256 from " + table +
                                " where blob_key is not null" for table in ("storage_nodes", "storage_versions")))
    if query("select count(*) from storage_nodes n join storage_nodes p on n.parent_id=p.id "
             "where n.owner_id<>p.owner_id") != "0":
        raise ValueError("Parent owner mismatch")
    if scheduled and (len(rows.splitlines()) > 2000 or
                      sum(int(r.split("|")[1]) for r in rows.splitlines()) > 1024**3):
        raise RuntimeError("Review S3 verification budget")
    with ThreadPoolExecutor(4) as pool:
        checks = list(pool.map(verify, rows.splitlines()))
    print("objects", len(checks), "with digest", sum(x[1] for x in checks))
    if not all(x[0] for x in checks):
        raise ValueError("Blob mismatch")
    print("verification_elapsed_s", round(time.monotonic() - started, 2))
finally:
    sp.run(["docker", "rm", "-f", cid], check=True, stdout=sp.DEVNULL)
if scheduled:
    stamp.touch(mode=0o600)
