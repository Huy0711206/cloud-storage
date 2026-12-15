#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mountpoint -q /mnt/cloudbox
[[ $(findmnt -n -o FSTYPE /mnt/cloudbox) == nfs4 ]]
[[ $(findmnt -n -o SOURCE /mnt/cloudbox) == "${NFS_HOST:?Missing NFS_HOST}:/" ]]
mkdir -p /mnt/cloudbox/uploads
probe=$(mktemp /mnt/cloudbox/uploads/.cloudbox-check.XXXXXXXX)
rm -- "$probe"
grep -Eq '^DATABASE_URL=postgresql\+psycopg2://.+@[^/]+/.+' private/portal.env || {
  echo 'Set DATABASE_URL with postgresql+psycopg2 and the external primary host' >&2
  exit 1
}
grep -Eq '^SECRET_KEY=.{32,}' private/portal.env
grep -Eq '^S3_BUCKET=.+' private/portal.env
grep -Eq '^AWS_REGION=.+' private/portal.env
exec docker compose -f compose.alb.yml up --exit-code-from portal
