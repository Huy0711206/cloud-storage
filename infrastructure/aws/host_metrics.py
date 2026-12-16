"""Run once per minute on the primary or origin via systemd."""
import datetime
import json
import shutil
import subprocess
import sys, os
from pathlib import Path
from cloudbox_ops import client, BUCKET


def ha_healthy(hosts):
    """Require three responsive voters and a unique primary plus sync standby."""
    base = "/opt/cloudbox/ha/tls/"
    try:
        result = subprocess.run([
            "docker", "exec", "cb-etcd", "/usr/local/bin/etcdctl",
            "--cacert=/tls/ca.crt", "--cert=/tls/node.crt", "--key=/tls/node.key",
            "--endpoints=https://"+os.environ["CB_ORIGIN_IP"]+":2379", "endpoint", "health", "--cluster", "-w", "json"
        ], timeout=9, check=True, capture_output=True, text=True)
        votes = json.loads(result.stdout)
        if len(votes) != 3 or not all(v["health"] for v in votes):
            return False
        roles = []
        for host in hosts:
            for role in ("primary", "synchronous"):
                answer = subprocess.run([
                    "curl", "-s", "--noproxy", "*", "--max-time", "3", "--cacert", base+"ca.crt",
                    "--cert", base+"node.crt", "--key", base+"node.key",
                    "-o", "/dev/null", "-w", "%{http_code}", f"https://{host}:8008/{role}"
                ], capture_output=True, text=True, timeout=5)
                if answer.returncode == 0 and answer.stdout == "200":
                    roles.append(role)
                    break
        return sorted(roles) == ["primary", "synchronous"]
    except (subprocess.SubprocessError, ValueError, KeyError, TypeError, OSError):
        return False


role = sys.argv[1]
metrics = {}
mem = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
metrics[role + "Memory"] = 100 * (1 - mem["MemAvailable"] / mem["MemTotal"])
disk = shutil.disk_usage("/")
metrics[role + "Disk"] = 100 * disk.used / disk.total
if role == "Origin":
    pair = ',' in os.environ["CLOUDBOX_PRIMARY"]
    cert = "db-pair.crt" if pair else "primary.crt"
    auth = "db-pair.pgpass" if pair else "backup.pgpass"
    cmd = ["docker", "run", "--rm", "--pull=never",
           "-v", "/opt/cloudbox/private/" + cert + ":/ca.crt:ro",
           "-v", "/opt/cloudbox/private/" + auth + ":/root/.pgpass:ro",
           "-e", "PGSSLMODE=verify-full", "-e", "PGSSLROOTCERT=/ca.crt",
           "-e", "PGTARGETSESSIONATTRS=read-write", "-e", "PGCONNECT_TIMEOUT=5", "postgres:16-alpine", "psql", "-w",
           "-h", os.environ["CLOUDBOX_PRIMARY"], "-U", "cloudbox_backup", "-d", "portal",
           "-Atc", "select public.cloudbox_replication_seconds()"]
    try:
        lag = float(subprocess.check_output(cmd, text=True, timeout=15))
    except (subprocess.SubprocessError, ValueError):
        lag = -1
    metrics["ReplicationLag"] = lag if lag >= 0 else 99999
    if pair:
        metrics["HADegraded"] = int(not ha_healthy(os.environ["CLOUDBOX_PRIMARY"].split(",")))
    latest = max(o["LastModified"] for o in client("s3").list_objects_v2(
        Bucket=BUCKET, Prefix="cloudbox-backups/postgresql/daily/")["Contents"])
    metrics["BackupHours"] = (datetime.datetime.now(datetime.timezone.utc) - latest).total_seconds()/3600
    code = subprocess.run(["curl", "-s", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}",
                           "https://cloudbox.rachiba.top/readyz"], capture_output=True, text=True)
    metrics["PublicDown"] = int(code.stdout != "200")
    try:
        recent = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=15)
        activities = client("autoscaling").describe_scaling_activities(
            AutoScalingGroupName="cloudbox-asg", MaxRecords=50)["Activities"]
        metrics["ASGLaunchAttempts"] = sum(
            a["StartTime"] >= recent and a["Description"].startswith("Launching a new EC2 instance")
            for a in activities)
    except Exception as error:
        print("ASG activity unavailable", type(error).__name__)
else:
    raise ValueError(role)
print(metrics)
client("cloudwatch").put_metric_data(Namespace="CloudBox", MetricData=[
    dict(MetricName=k, Value=v) for k, v in metrics.items()])
