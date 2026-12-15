"""Verify the newest daily dump in a disposable, networkless PostgreSQL."""
import hashlib
import subprocess as sp
import time
from concurrent.futures import ThreadPoolExecutor
from cloudbox_ops import BUCKET, client

s3 = client("s3")
latest = max(s3.list_objects_v2(Bucket=BUCKET, Prefix="cloudbox-backups/postgresql/daily/")["Contents"],
             key=lambda row: row["LastModified"])
obj = s3.get_object(Bucket=BUCKET, Key=latest["Key"])
data = obj["Body"].read()
if hashlib.sha256(data).hexdigest() != obj["Metadata"]["sha256"]:
    raise ValueError("Bad backup checksum")
print("verified", latest["Key"], len(data), flush=True)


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
    sp.run(cmd + ["pg_restore", "-U", "postgres", "-d", "cloudbox_qa", "-O", "-x", "-1"],
           input=data, check=True, stderr=sp.PIPE)

    def query(sql):
        return sp.check_output(cmd + ["psql", "-U", "postgres", "-d", "cloudbox_qa", "-Atc", sql],
                               text=True).strip()

    print("tables", query("select count(*) from pg_tables where schemaname='public'"))
    for table in ("users", "orders", "plans", "storage_nodes", "storage_versions"):
        print(table, query("select count(*) from " + table))
    rows = query(" union ".join("select blob_key,size,sha256 from " + table +
                                " where blob_key is not null" for table in ("storage_nodes", "storage_versions")))
    with ThreadPoolExecutor(4) as pool:
        checks = list(pool.map(verify, rows.splitlines()))
    print("objects", len(checks), "with digest", sum(x[1] for x in checks))
    if not all(x[0] for x in checks):
        raise ValueError("Blob mismatch")
finally:
    sp.run(["docker", "rm", "-f", cid], check=True, stdout=sp.DEVNULL)
