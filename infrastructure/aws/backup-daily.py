import base64
import datetime
import hashlib
import ipaddress
import os
import subprocess as sp
from pathlib import Path

import boto3


def dump(primary):
    ip = ipaddress.IPv4Address(primary)
    if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ValueError("Expected a private database address")
    # The password stays in a root-only pgpass file on the backup host.
    cmd = ["docker", "run", "--rm", "-i", "--pull=never",
           "--mount", "type=bind,src=/opt/cloudbox/private/backup.pgpass,dst=/root/.pgpass,readonly",
           "-e", "PGHOST=" + str(ip), "-e", "PGUSER=cloudbox_backup",
           "-e", "PGDATABASE=portal", "-e", "PGCONNECT_TIMEOUT=10",
           "-e", "PGTARGETSESSIONATTRS=read-write", "-e", "PGSSLMODE=verify-full", "-e", "PGSSLROOTCERT=/ca.crt",
           "--mount", "type=bind,src=/opt/cloudbox/private/primary.crt,dst=/ca.crt,readonly",
           "postgres:16-alpine"]
    raw = sp.check_output(cmd + ["pg_dump", "-w", "-Fc"])
    sp.run(cmd + ["pg_restore", "-l"], input=raw, check=True, stdout=sp.DEVNULL)
    return raw


def backup(s3, bucket, primary):
    rules = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    if not all(rules.get(name) for name in (
        "BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"
    )):
        raise RuntimeError("Bucket public access block incomplete")
    raw = dump(primary)
    sha = hashlib.sha256(raw).hexdigest()
    now = datetime.datetime.now(datetime.timezone.utc)
    key = f"cloudbox-backups/postgresql/daily/{now.isoweekday()}.dump"
    s3.put_object(Bucket=bucket, Key=key, Body=raw, ServerSideEncryption="AES256",
                  ContentMD5=base64.b64encode(hashlib.md5(raw).digest()).decode(),
                  Metadata={"sha256": sha, "created": now.isoformat()})
    copy = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    if hashlib.sha256(copy).hexdigest() != sha:
        raise RuntimeError("Backup mismatch")
    print("verified", key, len(raw))


if __name__ == "__main__":
    env = Path("/opt/cloudbox/private/portal.env").read_text().splitlines()
    bucket = next(x.split("=", 1)[1].strip() for x in env if x.startswith("S3_BUCKET="))
    backup(boto3.client("s3", region_name="us-east-1"), bucket, os.environ["CLOUDBOX_PRIMARY"])
