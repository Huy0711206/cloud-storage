"""One bounded recovery on an ASG boot after a rejected Academy Start Lab."""

import datetime as dt
import json
import time

NAMES = {"cloudbox-app-01", "cloudbox-db-primary", "cloudbox-db-standby"}
REGION = "us-east-1"
WINDOW = 900


def events(trail, now):
    for name in ("StartInstances", "StopInstances"):
        page = trail.lookup_events(
            LookupAttributes=[{"AttributeKey": "EventName", "AttributeValue": name}],
            StartTime=now - dt.timedelta(seconds=WINDOW + 120),
            MaxResults=50,
        )
        if page.get("NextToken"):
            raise RuntimeError("Incomplete history")
        for row in page["Events"]:
            yield json.loads(row["CloudTrailEvent"])


def rejected_start(history, account, ids, now, standby=None):
    """Require the exact stop -> failed start. Ignore unrelated EC2 traffic."""
    relevant = []
    for e in history:
        if (e["eventSource"], e["awsRegion"], e["recipientAccountId"]) != (
            "ec2.amazonaws.com",
            REGION,
            account,
        ):
            continue
        issuer = e["userIdentity"].get("sessionContext", {}).get("sessionIssuer", {})
        lab = issuer.get("arn") == f"arn:aws:iam::{account}:role/vocareum"
        items = (
            (e.get("requestParameters") or {}).get("instancesSet", {}).get("items", [])
        )
        batch = {item["instanceId"] for item in items}
        # Academy can stop the reserved LT12 node separately after Start Lab.
        # Preserve every stop touching a fixed host and every session-wide stop.
        cleanup = (
            standby
            and batch == {standby}
            and e["userIdentity"].get("arn")
            == f"arn:aws:sts::{account}:assumed-role/vocareum/resource"
        )
        if ids & batch or (lab and e["eventName"] == "StopInstances" and not cleanup):
            when = dt.datetime.fromisoformat(e["eventTime"].replace("Z", "+00:00"))
            relevant.append((when, e, lab and ids <= batch))
    relevant.sort(key=lambda entry: entry[0], reverse=True)
    if len(relevant) < 2:
        return
    (start, request, full_start), (stop, end, full_stop) = relevant[:2]
    if (
        full_start
        and full_stop
        and request["eventName"] == "StartInstances"
        and request.get("errorCode") == "Client.IncorrectInstanceState"
        and end["eventName"] == "StopInstances"
        and not end.get("errorCode")
        and 0 < (start - stop).total_seconds() <= 120
        and 0 <= (now - start).total_seconds() <= WINDOW
        and (len(relevant) == 2 or relevant[2][0] < stop)
    ):
        return stop, start


def stopped_at(ec, cfg):
    targets = cfg["targets"]
    if len(targets) != 3 or set(targets.values()) != NAMES:
        return
    rows = ec.describe_instances(InstanceIds=sorted(targets))["Reservations"]
    instances = [i for r in rows for i in r["Instances"]]
    if {i["InstanceId"] for i in instances} != targets.keys():
        return
    times = []
    for item in sorted(instances, key=lambda i: i["InstanceId"]):
        tags = {t["Key"]: t["Value"] for t in item["Tags"]}
        if (
            item["VpcId"] != cfg["vpc"]
            or tags.get("Name") != targets[item["InstanceId"]]
            or "aws:autoscaling:groupName" in tags
            or item["State"]["Name"] not in ("stopping", "stopped")
        ):
            return
        if item["State"]["Name"] == "stopping":
            continue
        if item.get("StateReason", {}).get("Code") != "Client.UserInitiatedShutdown":
            return
        when = dt.datetime.strptime(
            item["StateTransitionReason"], "User initiated (%Y-%m-%d %H:%M:%S GMT)"
        )
        times.append(when.replace(tzinfo=dt.timezone.utc))
    return times if len(times) == 3 else []


def serving(asg, cfg, caller):
    (group,) = asg.describe_auto_scaling_groups(AutoScalingGroupNames=["cloudbox-asg"])[
        "AutoScalingGroups"
    ]
    template = group["LaunchTemplate"]
    active = [i for i in group["Instances"] if i["LifecycleState"] != "Standby"]
    return (
        group["AutoScalingGroupARN"] == cfg["group"]
        and not group["SuspendedProcesses"]
        and (group["MinSize"], group["DesiredCapacity"], group["MaxSize"]) == (1, 1, 2)
        and len(active) == 1
        and active[0]["InstanceId"] == caller
        and active[0]["LifecycleState"] == "InService"
        and active[0]["LaunchTemplate"] == template
        and template["Version"].isdecimal()
    )


def recover(
    ec, asg, trail, cfg, caller, clock=lambda: dt.datetime.now(dt.timezone.utc)
):
    ids = set(cfg["targets"])
    previous = None
    delay = waited = checks = 0
    while waited + delay <= 390 and checks < 14:
        if delay:
            time.sleep(delay)
            waited += delay
        times = stopped_at(ec, cfg)
        if times is None:
            print("Fixed hosts do not require recovery")
            return
        if not times or not serving(asg, cfg, caller):
            if previous:
                return
            delay = 5 if waited < 30 else 30
            continue
        checks += 1
        delay = 30
        now = clock()
        pair = rejected_start(
            events(trail, now), cfg["account"], ids, now, cfg.get("standby")
        )
        if previous and previous != (pair, times):
            return
        if not pair:
            continue
        stop, start = pair
        if any(
            abs((stamp - stop).total_seconds()) > 3 or stamp >= start for stamp in times
        ):
            return
        if previous:
            if stopped_at(ec, cfg) != times:
                return
            ec.start_instances(InstanceIds=sorted(ids))
            print("Retried rejected Academy start for three fixed CloudBox hosts")
            return
        previous = pair, times
        print("Confirming rejected start in 30 seconds", flush=True)
    print("No confirmed Academy start to retry")


if __name__ == "__main__":
    import boto3

    session = boto3.Session(region_name=REGION)
    identity = session.client("sts").get_caller_identity()
    with open("/etc/cloudbox-lab-start.json") as config:
        settings = json.load(config)
    if identity["Account"] != settings["account"]:
        raise RuntimeError("Unexpected account")
    recover(
        session.client("ec2"),
        session.client("autoscaling"),
        session.client("cloudtrail"),
        settings,
        identity["Arn"].split("/")[-1],
    )
