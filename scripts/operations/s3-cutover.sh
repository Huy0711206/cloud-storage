#!/usr/bin/env bash
# Run on the single CloudBox EC2 host during an approved maintenance window.
set -euo pipefail
case "${1:-}" in
  to-s3) from=local; to=s3 ;;
  to-local) from=s3; to=local ;;
  *) echo "Usage: bash s3-cutover.sh to-s3|to-local" >&2; exit 2 ;;
esac

exec 9>/home/ubuntu/.cloudbox-portal-release.lock
flock -n 9 || { echo "Another release or transfer is active." >&2; exit 1; }
cd /opt/cloudbox
compose=(sudo -n docker compose -f compose.aws.yml -f compose.tunnel.yml)
docker=(sudo -n docker)
portal=$("${compose[@]}" ps -q portal)
db=$("${compose[@]}" ps -q db)
tunnel=$("${compose[@]}" ps -q tunnel)
[[ -n $portal && -n $db && -n $tunnel ]]
portal=$("${docker[@]}" inspect -f '{{.Id}}' "$portal")
[[ $("${docker[@]}" ps -q --no-trunc --filter volume=cloud-storage_cloudbox_data) == "$portal" ]]
[[ $("${docker[@]}" inspect -f '{{.Image}}' "$portal") == $("${docker[@]}" image inspect -f '{{.Id}}' cloud-storage-portal:native) ]]

backend_check='import os,sys; from app.features.storage.blobs import get_store; assert os.getenv("STORAGE_BACKEND","local")==sys.argv[1] and get_store().probe()'
"${compose[@]}" exec -T portal python -c "$backend_check" "$from"
# The currently running image must already have the adapter. One-off containers do
# not expose ports and only the command explicitly requesting transfer writes data.
candidate=( "${compose[@]}" run --rm --no-deps -T portal )
"${candidate[@]}" python -c "$backend_check" "$from"
"${candidate[@]}" python -c 'import os; from app.features.storage.blobs import S3BlobStore; assert S3BlobStore(os.environ["S3_BUCKET"],os.environ["AWS_REGION"]).probe()'
if [[ $from == s3 ]]; then
    address='import os; print(os.environ["AWS_REGION"]+"/"+os.environ["S3_BUCKET"])'
    [[ $("${compose[@]}" exec -T portal python -c "$address") == $("${candidate[@]}" python -c "$address") ]]
fi

stage=drain
on_exit() {
    result=$?
    if [[ $result -ne 0 ]]; then
        if [[ $stage == drain || $stage == compare ]]; then
            # Source image and configuration are still authoritative. Reopen only
            # after the original Portal answers the database/storage readiness check.
            "${docker[@]}" start "$portal" >/dev/null &&
                curl -fsS --max-time 5 --retry 12 --retry-connrefused --retry-delay 2 http://127.0.0.1:8000/readyz >/dev/null &&
                "${docker[@]}" start "$tunnel" >/dev/null ||
                echo "Original Portal requires manual recovery." >&2
        else
            echo "Inspect backend/readiness before opening the tunnel. See S3-MIGRATION.md." >&2
        fi
    fi
}
trap on_exit EXIT
"${compose[@]}" stop --timeout 60 tunnel
"${compose[@]}" stop --timeout 90 portal
[[ -z $("${docker[@]}" ps -q --filter volume=cloud-storage_cloudbox_data) ]]
stage=compare
manifest="/data/cloudbox/migration-${1}-$(date -u +%Y%m%dT%H%M%SZ)-$$.json"
"${candidate[@]}" python -m app.features.storage.transfer_s3 final --direction "$1" --manifest "$manifest"
stage=config
# Atomically change a single plain env-file setting. The mode, owner and every
# unrelated byte are preserved. No credentials travel in command arguments.
sudo -n python3 - "$from" "$to" <<'PY'
import os, re, stat, sys, tempfile
from pathlib import Path
path = Path("/opt/cloudbox/private/portal.env")
info = path.lstat()
if not stat.S_ISREG(info.st_mode):
    raise SystemExit("Expected a regular portal.env file")
old = path.read_bytes()
pattern = re.compile(rb"(?m)^STORAGE_BACKEND=([^\r\n]*)")
values = pattern.findall(old)
expected = sys.argv[1].encode()
if values != [expected] and not (expected == b"local" and not values):
    raise SystemExit("Active backend and portal.env differ")
line = b"STORAGE_BACKEND=" + sys.argv[2].encode()
new = pattern.sub(line, old) if values else old + (b"" if old.endswith(b"\n") else b"\n") + line + b"\n"
fd, name = tempfile.mkstemp(dir=path.parent, prefix=".portal-env-")
try:
    with os.fdopen(fd, "wb") as out:
        os.fchown(out.fileno(), info.st_uid, info.st_gid)
        os.fchmod(out.fileno(), stat.S_IMODE(info.st_mode))
        out.write(new)
        out.flush()
        os.fsync(out.fileno())
    os.replace(name, path)
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
finally:
    Path(name).unlink(missing_ok=True)
PY
stage=start
"${compose[@]}" up -d --no-deps --force-recreate --wait --wait-timeout 90 portal
"${compose[@]}" exec -T portal python -c "$backend_check" "$to"
[[ $("${compose[@]}" ps -q db) == "$db" ]]
curl -fsS --max-time 8 http://127.0.0.1:8000/readyz >/dev/null
"${docker[@]}" start "$tunnel" >/dev/null
curl -fsS --max-time 5 --retry 12 --retry-connrefused --retry-delay 2 --retry-all-errors http://127.0.0.1:20241/ready >/dev/null
echo "Active backend: $to. Reconciled inventory: $manifest."
