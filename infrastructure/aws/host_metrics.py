"""Run once per minute on the primary or origin via systemd."""
import datetime
import shutil
import subprocess
import sys, os
from pathlib import Path
from cloudbox_ops import client, BUCKET

role = sys.argv[1]
metrics = {}
mem = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
metrics[role + "Memory"] = 100 * (1 - mem["MemAvailable"] / mem["MemTotal"])
disk = shutil.disk_usage("/")
metrics[role + "Disk"] = 100 * disk.used / disk.total
if role == "Origin":
    cmd = ["docker", "run", "--rm", "--pull=never",
           "-v", "/opt/cloudbox/private/primary.crt:/ca.crt:ro",
           "-v", "/opt/cloudbox/private/backup.pgpass:/root/.pgpass:ro",
           "-e", "PGSSLMODE=verify-full", "-e", "PGSSLROOTCERT=/ca.crt",
           "-e", "PGCONNECT_TIMEOUT=5", "postgres:16-alpine", "psql", "-w",
           "-h", os.environ["CLOUDBOX_PRIMARY"], "-U", "cloudbox_backup", "-d", "portal",
           "-Atc", "select public.cloudbox_replication_seconds()"]
    try:
        lag = float(subprocess.check_output(cmd, text=True, timeout=15))
    except (subprocess.SubprocessError, ValueError):
        lag = -1
    metrics["ReplicationLag"] = lag if lag >= 0 else 99999
    metrics["NFSDown"] = int(subprocess.call(["systemctl", "is-active", "--quiet", "nfs-server"]) != 0)
    latest = max(o["LastModified"] for o in client("s3").list_objects_v2(
        Bucket=BUCKET, Prefix="cloudbox-backups/postgresql/daily/")["Contents"])
    metrics["BackupHours"] = (datetime.datetime.now(datetime.timezone.utc) - latest).total_seconds()/3600
    code = subprocess.run(["curl", "-s", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}",
                           "https://cloudbox.rachiba.top/readyz"], capture_output=True, text=True)
    metrics["PublicDown"] = int(code.stdout != "200")
else:
    raise ValueError(role)
print(metrics)
client("cloudwatch").put_metric_data(Namespace="CloudBox", MetricData=[
    dict(MetricName=k, Value=v) for k, v in metrics.items()])
