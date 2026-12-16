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


def prerequisites():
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
    if (
        metrics["HADegraded"]
        or metrics["ReplicationLag"] > 60
        or metrics["BackupHours"] > 26
    ):
        raise RuntimeError(
            "Check Patroni, replication and backup before restoring capacity"
        )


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
            or tuple(saved["sizes"]) != NORMAL
        ):
            raise RuntimeError("Unexpected saved ASG")
        target = NORMAL
    print("target", target, "apply", apply)
    if not apply:
        return
    prerequisites()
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
    if sizes(group()) != current:
        raise RuntimeError("ASG changed during checks")
    update(target)
    wait_for_state(target)
    if action == "start":
        STATE.unlink()
    print("Verified", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "end", "start"])
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    transition(args.action, args.apply)
