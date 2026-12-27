"""Bounded retry after unplanned Lab shutdown. Run before boot verification."""

from pathlib import Path
import time
import lab_capacity as lab

MARK = Path("/run/cloudbox-asg-retry")


def eligible(g):
    return (
        lab.sizes(g) == lab.NORMAL
        and not lab.serving_instances(g)
        and not g["SuspendedProcesses"]
        and not lab.STATE.exists()
        and g["LaunchTemplate"]["Version"] in {"12", "13", "14", "15", "16", "17", "18", "19"}
        and len(g["TargetGroupARNs"]) == 1
    )


def retry():
    g = lab.group()
    if not eligible(g):
        return
    uptime = float(Path("/proc/uptime").read_text().split()[0])
    if not 20 <= uptime <= 1800:
        return
    api = lab.client("autoscaling")
    last = api.describe_scaling_activities(
        AutoScalingGroupName=lab.GROUP, MaxRecords=1
    )["Activities"][0]
    if last["StatusCode"] not in ("Cancelled", "Failed"):
        return
    if "Client.InternalError" not in last.get("StatusMessage", ""):
        return
    if time.time() - last["StartTime"].timestamp() < 60:
        return
    marks = [MARK.with_suffix(f".{i}") for i in range(2)]
    mark = marks[int(marks[0].exists())]
    if marks[-1].exists() or (
        marks[0].exists() and time.time() - marks[0].stat().st_mtime < 180
    ):
        return
    targets = lab.client("elbv2").describe_target_health(
        TargetGroupArn=g["TargetGroupARNs"][0]
    )
    if targets["TargetHealthDescriptions"]:
        return
    lab.prerequisites(refresh_stale=True)
    fresh = lab.group()
    if not eligible(fresh) or any(
        fresh[k] != g[k]
        for k in (
            "AutoScalingGroupARN",
            "LaunchTemplate",
            "TargetGroupARNs",
            "Instances",
        )
    ):
        return
    if lab.client("elbv2").describe_target_health(
        TargetGroupArn=fresh["TargetGroupARNs"][0]
    )["TargetHealthDescriptions"]:
        return
    current = api.describe_scaling_activities(
        AutoScalingGroupName=lab.GROUP, MaxRecords=1
    )
    if current["Activities"][0]["ActivityId"] != last["ActivityId"]:
        return
    mark.touch(exist_ok=False)
    api.set_desired_capacity(
        AutoScalingGroupName=lab.GROUP, DesiredCapacity=1, HonorCooldown=False
    )
    print("Requested missing CloudBox instance at unchanged capacity")


if __name__ == "__main__":
    retry()
