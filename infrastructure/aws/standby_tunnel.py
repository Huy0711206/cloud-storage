"""Start the existing LT12 connector only after its own proxy is usable."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time

UNIT = "cloudbox-standby-tunnel.service"
PROXY = "cb-tunnel-proxy"
TUNNEL = "cb-redundant-tunnel"
OLD = "unless-stopped"
HERE = Path(__file__).resolve().parent
SAVE = HERE / "previous.json"


def call(*args):
    return subprocess.check_output(args, timeout=30, text=True).strip()


def audit():
    rows = call(
        "docker",
        "inspect",
        "--format",
        "{{.Id}} {{.HostConfig.RestartPolicy.Name}} {{.State.Running}}",
        TUNNEL,
        PROXY,
    ).splitlines()
    (connector, policy, running), (proxy, default, _) = map(str.split, rows)
    if default != OLD or not all(
        re.fullmatch("[a-f0-9]{64}", x) for x in [connector, proxy]
    ):
        raise ValueError("Unexpected proxy")
    return dict(connector=connector, proxy=proxy, policy=policy), running == "true"


def verify(policy="no"):
    saved = json.loads(SAVE.read_text())
    current, running = audit()
    if saved["policy"] != OLD or current != dict(saved, policy=policy):
        raise ValueError("Container identity or policy changed")
    return running


def ready():
    try:
        result = subprocess.run(
            [
                "docker",
                "exec",
                PROXY,
                "wget",
                "-S",
                "-T",
                "4",
                "-O",
                "/dev/null",
                "http://127.0.0.1:8000/readyz",
            ],
            timeout=7,
            capture_output=True,
        )
    except subprocess.TimeoutExpired:
        return False
    lines = [line.strip().lower() for line in result.stderr.splitlines()]
    statuses = [line.split()[1:2] for line in lines if line.startswith(b"http/")]
    return (
        result.returncode == 0
        and statuses == [[b"200"]]
        and b"x-cloudbox-route: alb-secondary" in lines
    )


def connect():
    if verify():
        return
    count = 0
    print("Waiting for the secondary ALB route", flush=True)
    while count < 2:
        count = count + 1 if ready() else 0
        if count < 2:
            time.sleep(5)
    if not verify():
        call("docker", "start", TUNNEL)
        print("Started standby connector after two successful probes", flush=True)


def restore():
    verify()
    call("systemctl", "disable", "--now", UNIT)
    call("docker", "update", "--restart=" + OLD, TUNNEL)
    if not verify(OLD):
        call("docker", "start", TUNNEL)
    if not verify(OLD):
        raise RuntimeError("Check standby connector")
    print("Previous restart policy restored")


def prepare():
    if (
        HERE != Path("/opt/cloudbox/standby-gate")
        or HERE.stat().st_uid != 0
        or HERE.stat().st_mode & 0o022
    ):
        raise ValueError("Unexpected installation path")
    current, running = audit()
    if current["policy"] != OLD or not running or not ready():
        raise ValueError("Expected healthy standby connector")
    if not SAVE.exists():
        with SAVE.open("x") as out:
            json.dump(current, out)
    verify(OLD)
    call("systemd-analyze", "verify", str(HERE / UNIT))
    print("Recovery configuration and secondary readiness verified")


def apply():
    prepare()
    call("install", "-m", "644", str(HERE / UNIT), "/etc/systemd/system/" + UNIT)
    call("systemctl", "daemon-reload")
    call("docker", "update", "--restart=no", TUNNEL)
    try:
        verify()
        call("systemctl", "enable", "--now", UNIT)
        time.sleep(2)
        if (
            not verify()
            or call("systemctl", "is-active", UNIT) != "active"
            or not ready()
        ):
            raise RuntimeError("Standby check failed")
        print("Service enabled. Existing connector still running.")
    except Exception:
        restore()
        raise


if __name__ == "__main__":
    actions = {"prepare": prepare, "apply": apply, "rollback": restore}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=[*actions, "watch"])
    action = parser.parse_args().action
    if action == "watch":
        connect()
        os.execlp("docker", "docker", "wait", TUNNEL)
    else:
        actions[action]()
