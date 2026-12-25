"""Run as root on Origin. Default is read-only. Never ends an Academy session."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from cloudbox_ops import BUCKET, client

GROUP = "cloudbox-asg"
STATE = Path("/opt/cloudbox/private/asg-before-lab.json")
NORMAL = (1, 1, 2)
OFF = (0, 0, 0)


def group():
    (result,) = client("autoscaling").describe_auto_scaling_groups(
        AutoScalingGroupNames=[GROUP]
    )["AutoScalingGroups"]
    if result["LaunchTemplate"]["LaunchTemplateName"] != "cloudbox-launch-template":
        raise RuntimeError("Unexpected launch template")
    return result


def sizes(info):
    return tuple(info[key] for key in ("MinSize", "DesiredCapacity", "MaxSize"))


def update(values):
    minimum, desired, maximum = values
    client("autoscaling").update_auto_scaling_group(
        AutoScalingGroupName=GROUP,
        MinSize=minimum,
        DesiredCapacity=desired,
        MaxSize=maximum,
    )


def prerequisites(*, refresh_stale=False):
    client("s3").head_bucket(Bucket=BUCKET)
    running = subprocess.check_output(
        ["docker", "ps", "--format", "{{.Names}}"], text=True
    ).splitlines()
    if "cloud-storage-tunnel-1" not in running or "cb-etcd" not in running:
        raise RuntimeError("Origin tunnel or etcd unavailable")
    subprocess.run(
        ["systemctl", "start", "cloudbox-metrics.service"], check=True, timeout=65
    )
    lines = subprocess.check_output(
        [
            "journalctl",
            "-u",
            "cloudbox-metrics.service",
            "-o",
            "cat",
            "-n",
            "12",
            "--no-pager",
        ],
        text=True,
    )
    import ast

    metrics = ast.literal_eval(
        [line for line in lines.splitlines() if line.startswith("{")][-1]
    )
    if metrics["HADegraded"] or not 0 <= metrics["ReplicationLag"] <= 60:
        raise RuntimeError("Check Patroni and replication before restoring capacity")
    if refresh_stale and metrics["BackupHours"] > 26:
        # Only a boot recovery may request one extra daily backup per boot.
        Path("/run/cloudbox-recovery-backup").touch(exist_ok=False)
        subprocess.run(
            ["systemctl", "start", "cloudbox-backup.service"], check=True, timeout=90
        )
        return prerequisites()
    if not 0 <= metrics["BackupHours"] <= 26:
        raise RuntimeError("Check backup before restoring capacity")


def serving_instances(info):
    """Exclude only the known standby configuration, never a pending launch."""
    standby = [i for i in info["Instances"] if i["LifecycleState"] == "Standby"]
    if not standby:
        return info["Instances"]
    template = info["LaunchTemplate"]
    if (
        len(standby) != 1
        or standby[0]["HealthStatus"] != "Healthy"
        or template.get("LaunchTemplateName") != "cloudbox-launch-template"
        or not template.get("LaunchTemplateId")
        or standby[0]["LaunchTemplate"] != dict(template, Version="12")
    ):
        raise RuntimeError("Unexpected standby configuration")
    return [i for i in info["Instances"] if i["LifecycleState"] != "Standby"]


def verify_live(info):
    if STATE.exists() or info["SuspendedProcesses"]:
        raise RuntimeError("Maintenance or suspended processes")
    minimum, desired, maximum = sizes(info)
    items = serving_instances(info)
    version = info["LaunchTemplate"]["Version"]
    if (minimum, maximum) != (1, 2) or desired not in (1, 2) or len(items) != desired:
        raise RuntimeError("ASG capacity not ready")
    if not version.isdecimal() or any(
        item["LifecycleState"] != "InService"
        or item["HealthStatus"] != "Healthy"
        or item["LaunchTemplate"] != info["LaunchTemplate"]
        for item in items
    ):
        raise RuntimeError("Unexpected launch template or unhealthy instance")
    (tg,) = info["TargetGroupARNs"]
    targets = client("elbv2").describe_target_health(TargetGroupArn=tg)
    if any(
        row["TargetHealth"]["State"] != "healthy"
        for row in targets["TargetHealthDescriptions"]
    ):
        raise RuntimeError("Unexpected non-healthy ALB target")
    healthy = {
        row["Target"]["Id"]
        for row in targets["TargetHealthDescriptions"]
        if row["TargetHealth"]["State"] == "healthy"
    }
    if healthy != {item["InstanceId"] for item in items}:
        raise RuntimeError("ALB targets do not match ASG")
    prerequisites()
    for route in ("login", "readyz"):
        status = subprocess.check_output(
            [
                "curl",
                "-sS",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "--max-time",
                "10",
                "https://cloudbox.rachiba.top/" + route,
            ],
            text=True,
        )
        if status != "200":
            raise RuntimeError(f"{route} returned {status}")
    print("Verified LT", version, "healthy targets", len(healthy), "login readyz 200")


def wait_for_state(target):
    for _ in range(90):
        info = group()
        instances = info["Instances"]
        if sizes(info) == target:
            if target == OFF and not instances:
                time.sleep(60)
                check = group()
                if sizes(check) == OFF and not check["Instances"]:
                    return
            if target == NORMAL and len(instances) == 1:
                item = instances[0]
                (tg,) = info["TargetGroupARNs"]
                health = client("elbv2").describe_target_health(TargetGroupArn=tg)
                if any(
                    h["Target"]["Id"] == item["InstanceId"]
                    and h["TargetHealth"]["State"] == "healthy"
                    for h in health["TargetHealthDescriptions"]
                ):
                    if all(
                        subprocess.run(
                            [
                                "curl",
                                "-fsS",
                                "-o",
                                "/dev/null",
                                "--max-time",
                                "8",
                                "https://cloudbox.rachiba.top/" + route,
                            ]
                        ).returncode
                        == 0
                        for route in ("login", "readyz")
                    ):
                        return
        time.sleep(10)
    raise RuntimeError(
        "Timed out. Inspect ASG Activity, target health and Origin logs. State file retained."
    )


def transition(action, apply=False):
    info = group()
    current = sizes(info)
    print("ASG", current, "instances", len(info["Instances"]))
    if action == "status":
        return
    if action == "verify":
        return verify_live(info)
    if action == "end":
        if current != NORMAL or len(info["Instances"]) != 1 or STATE.exists():
            raise RuntimeError("Expected steady 1/1/2 with no unfinished maintenance")
        if info["Instances"][0]["ProtectedFromScaleIn"] or info["SuspendedProcesses"]:
            raise RuntimeError("Review protection and suspended processes")
        target = OFF
    else:
        if current not in (OFF, NORMAL) or not STATE.exists():
            raise RuntimeError("No saved Lab shutdown or unexpected capacity")
        saved = json.loads(STATE.read_text())
        if (
            saved["arn"] != info["AutoScalingGroupARN"]
            or saved.get("template") != info["LaunchTemplate"]
            or info["SuspendedProcesses"]
            or tuple(saved["sizes"]) != NORMAL
        ):
            raise RuntimeError("Unexpected saved ASG")
        target = NORMAL
    print("target", target, "apply", apply)
    if not apply:
        return
    prerequisites()
    fresh = group()
    if (
        any(
            fresh[k] != info[k]
            for k in (
                "AutoScalingGroupARN",
                "LaunchTemplate",
                "Instances",
                "SuspendedProcesses",
            )
        )
        or sizes(fresh) != current
    ):
        raise RuntimeError("ASG changed during checks")
    if action == "end":
        with STATE.open("x") as stream:
            json.dump(
                {
                    "arn": info["AutoScalingGroupARN"],
                    "sizes": current,
                    "template": info["LaunchTemplate"],
                },
                stream,
            )
            stream.flush()
            os.fsync(stream.fileno())
    if current != target:
        update(target)
    wait_for_state(target)
    if action == "start":
        STATE.unlink()
    print("Verified", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "end", "start", "verify"])
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    transition(args.action, args.apply)
