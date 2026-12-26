"""Reproducible LT17 rollout on Origin. No instance or capacity operations."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys

NAME = "cloudbox-launch-template"
GROUP = "cloudbox-asg"
PINS = (
    "815d937942a28fa973eaa9570d6dfd26515abc29f734131a88024b88f01223a4",
    "433c54faa0511b1cce14537c5cfb3681dd151368e25579a103fa1d5c3451d653",
)
RELEASE = "1d42e60ecaaaa007d1749f21712e8fc0c04f74829460a9f0652f313759ca8b4b"
MONITOR = "/opt/cloudbox/monitor"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("Unexpected CloudBox release or inventory")


def sources(first, second):
    a, b = dict(first), dict(second)
    raw = [base64.b64decode(v.pop("UserData"), validate=True) for v in (a, b)]
    require(a == b and tuple(map(sha, raw)) == PINS)
    return tuple(x.decode() for x in raw)


def candidate(ec, group):
    from lab_start_template import inject

    versions = {
        v["VersionNumber"]: v["LaunchTemplateData"]
        for v in ec.describe_launch_template_versions(
            LaunchTemplateName=NAME, Versions=["14", "16"]
        )["LaunchTemplateVersions"]
    }
    source, old = sources(versions[14], versions[16])
    cfg = json.loads(old.split("<<'LABJSON'\n")[1].split("\nLABJSON")[0])
    require(RELEASE in source and cfg["group"] == group["AutoScalingGroupARN"])
    (standby,) = [i for i in group["Instances"] if i["LifecycleState"] == "Standby"]
    require(
        standby["InstanceId"] == cfg["standby"]
        and standby["HealthStatus"] == "Healthy"
        and standby["LaunchTemplate"] == dict(group["LaunchTemplate"], Version="12")
    )
    new = inject(source, cfg)
    subprocess.run(
        ["bash", "-n"], input=new, text=True, check=True, capture_output=True
    )
    for name in ("INIT", "TOKEN", "PYLAB"):
        compile(new.split("<<'" + name + "'\n")[1].split("\n" + name)[0], name, "exec")
    data = dict(versions[16], UserData=base64.b64encode(new.encode()).decode())
    return source, data


def pin(api, ec, old, new):
    def update(version):
        api.update_auto_scaling_group(
            AutoScalingGroupName=GROUP,
            LaunchTemplate={"LaunchTemplateName": NAME, "Version": version},
        )

    update(new)
    try:
        ec.modify_launch_template(LaunchTemplateName=NAME, DefaultVersion=new)
    except Exception:
        update(old)
        raise


def main(action):
    sys.path.append(MONITOR)
    import lab_capacity as lab

    ec, api = lab.client("ec2"), lab.client("autoscaling")
    group = lab.group()
    (info,) = ec.describe_launch_templates(LaunchTemplateNames=[NAME])[
        "LaunchTemplates"
    ]
    old, new = ("17", "16") if action == "rollback" else ("16", "17")
    require(
        group["LaunchTemplate"]["Version"] == old
        and str(info["DefaultVersionNumber"]) == old
    )
    require(
        lab.sizes(group) == lab.NORMAL
        and not group["SuspendedProcesses"]
        and not lab.STATE.exists()
    )
    source, data = candidate(ec, group)
    raw = base64.b64decode(data["UserData"])
    print(
        "Candidate bytes",
        len(raw),
        "sha256",
        sha(raw),
        "latest",
        info["LatestVersionNumber"],
        flush=True,
    )
    if action == "check":
        return
    if action != "rollback":
        lab.verify_live(group)
    if action == "create":
        require(info["LatestVersionNumber"] == 16)
        result = ec.create_launch_template_version(
            LaunchTemplateName=NAME,
            SourceVersion="16",
            VersionDescription="CloudBox early Academy checks and parallel release staging",
            ClientToken=sha(raw),
            LaunchTemplateData={"UserData": data["UserData"]},
        )
        require(result["LaunchTemplateVersion"]["VersionNumber"] == 17)
    else:
        require(info["LatestVersionNumber"] == 17)
    (saved,) = ec.describe_launch_template_versions(
        LaunchTemplateName=NAME, Versions=["17"]
    )["LaunchTemplateVersions"]
    require(saved["LaunchTemplateData"] == data)
    print("LT17 verified")
    if action in ("activate", "rollback"):
        fresh = lab.group()
        require(
            fresh["Instances"] == group["Instances"]
            and fresh["LaunchTemplate"] == group["LaunchTemplate"]
            and not fresh["SuspendedProcesses"]
            and lab.sizes(fresh) == lab.NORMAL
            and not lab.STATE.exists()
        )
        if action == "activate":
            require(
                Path(MONITOR, "boot_retry.py").read_bytes()
                == Path(__file__).with_name("boot_retry.py").read_bytes()
            )
        pin(api, ec, old, new)
        current = lab.group()
        require(
            current["LaunchTemplate"]["Version"] == new
            and lab.sizes(current) == lab.NORMAL
        )
        require(
            str(
                ec.describe_launch_templates(LaunchTemplateNames=[NAME])[
                    "LaunchTemplates"
                ][0]["DefaultVersionNumber"]
            )
            == new
        )
        print("Pinned ASG and default", new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        nargs="?",
        default="check",
        choices=("check", "create", "activate", "rollback"),
    )
    main(parser.parse_args().action)
