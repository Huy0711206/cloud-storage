"""Short-lived Origin portal for a verified Academy boot. Default route stays ALB."""

import argparse
import base64
import contextlib
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

ROOT = Path("/opt/cloudbox")
CONFIG = ROOT / "alb-nginx.conf"
ORIGINAL = "5ea6e37598c0f5d40f92f627897fd3a0c39c4e178f9b0662b0bc924340a79e97"
LT17 = "e2165874317f8356f7c8409201fed020d91c5814eefc8b7e223bf2d5ed76ad5c"
LT18 = "46dea2b030daca940600c77ce1b9b0e8e12de7ed8edb143d189798043459ac77"
LT19 = "8edb5c8ec99b7ddbc04311756ead6df0b57e5c4b9c1034e6d060f7bf70d88a70"
RELEASE18 = "40f57ceea9c8cae53fa90d330b924f452d7d4e40a975bc58bc646142cdf8b9f5"
RELEASE = "dd70ad45da2db990376bae41249ad47475e8b3b1dcb7a52f14f408d110b13956"
PARAM_VERSION = 2
IMAGE = "cloudbox-origin:4d561f8-pay"
IMAGE_ID = "sha256:f501e883dadcf6564e22a05885f8333ae606dc41018a42c528dab3576e3f9682"
TAG = "cloud-storage-portal:native"
PORTAL = "cloudbox-boot-portal"
BRIDGE = "cloudbox-alb-bridge"
INCLUDE = "/dev/shm/cloudbox-boot-19.conf"
PUBLIC = "cloudbox.rachiba.top"
LOCAL = "127.0.0.1:18081"
PROXY = "127.0.0.1:8000"
SAVE = Path(__file__).with_name("alb-nginx.lt16")
PARAM = "/cloudbox/scaling/portal"
WORKERS = Path("/run/cloudbox-boot-workers")
UNIT = "cloudbox-origin-boot.service"


def require(ok):
    if not ok:
        raise ValueError("Origin precondition failed")


def run(*args, data=None, timeout=15):
    return (
        subprocess.run(
            args, input=data, capture_output=True, timeout=timeout, check=True
        )
        .stdout.decode()
        .strip()
    )


def allowed(g, maintenance, available, uptime):
    return (
        not maintenance
        and not g["SuspendedProcesses"]
        and g["LaunchTemplate"]["Version"] == "19"
        and len(g["TargetGroupARNs"]) == 1
        and (g["MinSize"], g["DesiredCapacity"], g["MaxSize"]) == (1, 1, 2)
        and available >= 900
        and 0 < uptime <= 180
    )


def matches(instances, lt, targets):
    return len(instances) == len(targets) == 1 and all(
        i["LaunchTemplate"] == lt
        and i["LifecycleState"] == "InService"
        and i["HealthStatus"] == "Healthy"
        and i["InstanceId"] == targets[0]["Target"]["Id"]
        and targets[0]["TargetHealth"]["State"] == "healthy"
        for i in instances
    )


def render(text):
    before = "      proxy_pass http://$backend;"
    header = "X-CloudBox-Route alb always;"
    require(
        all(
            text.count(x) == 1
            for x in (before, header, "listen 127.0.0.1:8000;", "set $backend ")
        )
    )
    return text.replace(
        before,
        """      set $route alb;
      include /dev/shm/cloudbox-boot-*.conf;
"""
        + before,
    ).replace(header, "X-CloudBox-Route $route always;")


def tagged_archive(src, dest):
    """Only rename the outer references. Preserve all content-addressed blobs."""
    with tarfile.open(src) as old, tarfile.open(dest, "w") as new:
        for item in old:
            stream = old.extractfile(item) if item.isfile() else None
            if item.name in ("index.json", "manifest.json"):
                doc = json.load(stream)
                if item.name == "index.json":
                    (desc,) = doc["manifests"]
                    require(desc["digest"] == IMAGE_ID)
                    desc["annotations"] = {
                        "io.containerd.image.name": "docker.io/library/" + IMAGE,
                        "org.opencontainers.image.ref.name": IMAGE.split(":")[1],
                    }
                else:
                    (manifest,) = doc
                    require(manifest["RepoTags"] == [TAG])
                    manifest["RepoTags"] = [IMAGE]
                payload = json.dumps(doc).encode()
                item.size = len(payload)
                stream = io.BytesIO(payload)
            new.addfile(item, stream)


def image_ok():
    return run("docker", "image", "inspect", "--format", "{{.Id}}", IMAGE) == IMAGE_ID


def cache():
    import lab_capacity as lab

    if (
        IMAGE
        not in run(
            "docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"
        ).splitlines()
    ):
        require(shutil.disk_usage(ROOT).free > 4 * 1024**3)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            src, dest = Path(tmp, "portal.gz"), Path(tmp, "loader.tar")
            lab.client("s3").download_file(
                lab.BUCKET, "cloudbox-release/" + RELEASE + ".gz", str(src)
            )
            with src.open("rb") as f:
                require(
                    hashlib.file_digest(f, "sha256").hexdigest() == RELEASE
                )
            tagged_archive(src, dest)
            run("docker", "load", "-i", str(dest), timeout=100)
    require(image_ok())
    print("Release digest verified", flush=True)


def payment_template(candidate, previous):
    """Accept only the exact LT17 with the verified payments package substituted."""
    data = base64.b64decode(candidate["UserData"], validate=True)
    require(hashlib.sha256(data).hexdigest() == LT17)
    require(data.count(previous.encode()) == 1 and len(previous) == len(RELEASE18))
    updated = data.replace(previous.encode(), RELEASE18.encode())
    require(hashlib.sha256(updated).hexdigest() == LT18)
    return dict(candidate, UserData=base64.b64encode(updated).decode())


def merchant_template(candidate):
    """Pin the new image and the matching SecureString version without embedding its value."""
    data = base64.b64decode(candidate["UserData"], validate=True)
    require(hashlib.sha256(data).hexdigest() == LT18)
    source = f"Name='{PARAM}'".encode()
    pinned = f"Name='{PARAM}:{PARAM_VERSION}'".encode()
    require(data.count(source) == 1 and data.count(RELEASE18.encode()) == 1)
    updated = data.replace(source, pinned).replace(RELEASE18.encode(), RELEASE.encode())
    require(len(updated) <= 16384 and hashlib.sha256(updated).hexdigest() == LT19)
    return dict(candidate, UserData=base64.b64encode(updated).decode())


def release(g):
    import fast_boot as ft
    import lab_capacity as lab

    ec = lab.client("ec2")
    original, candidate = ft.candidate(ec, g)
    versions = {
        v["VersionNumber"]: v["LaunchTemplateData"]
        for v in ec.describe_launch_template_versions(
            LaunchTemplateName=ft.NAME, Versions=["17", "18", "19"]
        )["LaunchTemplateVersions"]
    }
    require(candidate == versions[17])
    require(payment_template(candidate, ft.RELEASE) == versions[18])
    require(merchant_template(versions[18]) == versions[19])
    return original


def environment(original, directory):
    """Reuse just the verified LT14 SSM/TLS setup. Keep secrets in root-only tmpfs."""
    import fast_boot as ft
    import lab_capacity as lab

    require(ft.sha(original.encode()) == ft.PINS[0])
    init = original.split("<<'INIT'\n")[1].split("\nINIT")[0]
    prefix = init[: init.index("sha='")]
    payload = init[init.index("env=boto3.client") :]
    require(payload.count("Name='" + PARAM + "'") == 1)
    payload = payload.replace(f"Name='{PARAM}'", f"Name='{PARAM}:{PARAM_VERSION}'")
    private = directory / "private"
    private.mkdir(mode=0o700)
    subprocess.run(
        ["/usr/bin/python3", "-B", "-"],
        cwd=directory,
        input=(prefix + payload).encode(),
        capture_output=True,
        check=True,
        timeout=22,
    )
    env = private / "portal.env"
    cert = private / "primary.crt"
    require(cert.read_bytes() == (ROOT / "private/db-pair.crt").read_bytes())
    cert.chmod(0o644)
    values = dict(
        line.split("=", 1)
        for line in env.read_text().splitlines()
        if line and not line.startswith("#")
    )
    url = values["DATABASE_URL"]
    require(
        url.startswith("postgresql+psycopg2://")
        and url.count("&host=") == 2
        and "sslmode=verify-full&sslrootcert=/run/cloudbox-db.crt" in url
        and "target_session_attrs=read-write" in url
        and len(values["SECRET_KEY"]) >= 32
        and values["BASE_URL"].rstrip("/") == "https://" + PUBLIC
        and values["S3_BUCKET"] == lab.BUCKET
        and values.get("CLOUDBOX_QUOTA_POLICY", "off") == "off"
        and lab.client("ssm").get_parameter(Name=f"{PARAM}:{PARAM_VERSION}")["Parameter"]["Version"] == PARAM_VERSION
        and values.get("VNPAY_PAY_URL") == "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"
        and values.get("VNPAY_PREVIOUS_LAST_ORDER_ID", "").isdecimal()
        and int(values["VNPAY_PREVIOUS_LAST_ORDER_ID"]) > 0
        and all(values.get(k) for k in (
            "VNPAY_TMN_CODE", "VNPAY_HASH_SECRET", "VNPAY_PREVIOUS_TMN_CODE", "VNPAY_PREVIOUS_HASH_SECRET"
        ))
    )
    return env, cert


# Validate the schema and migration guard without DDL, seed or a second scheduler.
SERVE = """
import sys,time,uvicorn
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from app.main import app,Base,SessionLocal,engine
from app.core.models import User
from app.features.storage.migration_models import MigrationRecord
for attempt in range(12):
    try:
        with SessionLocal() as db:
            if set(Base.metadata.tables)-set(inspect(db.connection()).get_table_names()):
                raise RuntimeError("Schema mismatch")
            if db.query(User.id).filter(User.nc_username.is_not(None)).first() and not db.get(MigrationRecord,"manifest"):
                raise RuntimeError("Storage migration required")
        break
    except OperationalError:
        if attempt==11: raise
        time.sleep(2)
uvicorn.run(app,host="0.0.0.0",port=8000,lifespan="off",access_log=False,proxy_headers=True,forwarded_allow_ips=sys.argv[1])
"""


def start(original):
    require(image_ok())
    gateway = run(
        "docker",
        "network",
        "inspect",
        "bridge",
        "--format",
        "{{(index .IPAM.Config 0).Gateway}}",
    )
    require(ipaddress.IPv4Address(gateway).is_private)
    with tempfile.TemporaryDirectory(dir="/run") as tmp:
        env, cert = environment(original, Path(tmp))
        run(
            "docker",
            "run",
            "--rm",
            "--detach",
            "--name",
            PORTAL,
            "--pull=never",
            "--label",
            "cloudbox.boot=19",
            "--network",
            "bridge",
            "--publish",
            LOCAL + ":8000",
            "--cpus=0.65",
            "--memory=480m",
            "--memory-swap=480m",
            "--pids-limit=96",
            "--user",
            "1000:1000",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--log-driver=none",
            "--env-file",
            str(env),
            "-v",
            str(cert) + ":/run/cloudbox-db.crt:ro",
            "-e",
            "STORAGE_ROOT=/tmp",
            "-e",
            "CLOUDBOX_MULTIPART=1",
            "-e",
            "CLOUDBOX_DIRECT=1",
            "-e",
            "STORAGE_BACKEND=s3",
            "-e",
            "CLOUDBOX_QUOTA_POLICY=off",
            IMAGE,
            "python",
            "-B",
            "-c",
            SERVE,
            gateway,
            timeout=35,
        )


def probe(address, route=None, path="/readyz"):
    request = urllib.request.Request(
        "http://" + address + path, headers={"Host": PUBLIC}
    )
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            request, timeout=4
        ) as response:
            return (
                response.status == 200
                and response.url == request.full_url
                and (not route or response.headers.get("X-CloudBox-Route") == route)
            )
    except OSError:
        return False


def bridge(*args, data=None):
    return run("docker", "exec", "-i", BRIDGE, *args, data=data)


def children():
    return set(bridge("cat", "/proc/1/task/1/children").split())


def switch(enable):
    old = children()
    require(old)
    if enable:
        bridge(
            "sh",
            "-ec",
            f"cat > {INCLUDE}.tmp && mv {INCLUDE}.tmp {INCLUDE}",
            data=f"set $backend {LOCAL};\nset $route origin-boot;\n".encode(),
        )
    else:
        WORKERS.write_text(" ".join(old))
        bridge("rm", "-f", INCLUDE)
    bridge("nginx", "-t")
    bridge("nginx", "-s", "reload")
    for _ in range(20):
        time.sleep(0.2)
        if children() - old:
            return
    raise RuntimeError("Reload not confirmed")


def present():
    return (
        PORTAL
        in run(
            "docker",
            "ps",
            "--filter",
            "label=cloudbox.boot=19",
            "--format",
            "{{.Names}}",
        ).splitlines()
    )


def drain():
    if WORKERS.exists():
        old = set(WORKERS.read_text().split())
        while old & children():
            time.sleep(2)
        WORKERS.unlink()
    if present():
        run("docker", "stop", "--time", "90", PORTAL, timeout=105)
    print("Temporary portal drained", flush=True)


@contextlib.contextmanager
def temporary_route():
    try:
        switch(True)
        yield
    finally:
        switch(False)
        drain()


def target(lab, alb):
    g = lab.group()
    (tg,) = g["TargetGroupARNs"]
    targets = lab.client("elbv2").describe_target_health(TargetGroupArn=tg)[
        "TargetHealthDescriptions"
    ]
    return matches(lab.serving_instances(g), g["LaunchTemplate"], targets) and probe(
        alb
    )


def config():
    original = SAVE.read_bytes() if SAVE.exists() else CONFIG.read_bytes()
    require(hashlib.sha256(original).hexdigest() == ORIGINAL)
    text = original.decode()
    (host,) = re.findall(r"set \$backend ([a-zA-Z0-9.-]+);", text)
    require(host.startswith("internal-") and host.endswith(".elb.amazonaws.com"))
    return host, render(text).encode()


def enough(g, lab):
    mem = Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0]
    return allowed(
        g,
        lab.STATE.exists(),
        int(mem) // 1024,
        float(Path("/proc/uptime").read_text().split()[0]),
    )


def wait_portal():
    for _ in range(36):
        if probe(LOCAL):
            print("Temporary portal ready", flush=True)
            return
        if not present():
            raise RuntimeError("Portal stopped early")
        time.sleep(1)
    raise RuntimeError("Portal unavailable")


def wait_prerequisites(lab, *, check_only):
    """Only boot-check may refresh a stale backup. Wait for it and the sync peer."""
    pending = {
        "Check Patroni and replication before restoring capacity",
        "Check backup before restoring capacity",
    }
    for attempt in range(4):
        try:
            lab.prerequisites()
            return
        except RuntimeError as error:
            if check_only or attempt == 3 or str(error) not in pending:
                raise
            print("Origin waiting:", str(error), flush=True)
            time.sleep(5)


def boot(check_only):
    import lab_capacity as lab

    alb, desired = config()
    g = lab.group()
    if not check_only:
        if not enough(g, lab) or target(lab, alb):
            print("No temporary route required")
            return
        require(
            CONFIG.read_bytes() == desired
            and bridge("cat", "/etc/nginx/nginx.conf") == desired.decode().strip()
        )
    original = release(g)
    require(not present())
    staged = True
    try:
        start(original)
        wait_portal()
        require(probe(LOCAL, path="/login"))
        wait_prerequisites(lab, check_only=check_only)
        if check_only:
            print("Loopback, TLS, migration, S3 and HA checks passed")
            return
        if not enough(lab.group(), lab) or target(lab, alb):
            return
        require(probe(LOCAL) and probe(LOCAL, path="/login"))
        staged = False
        with temporary_route():
            require(probe(PROXY, "origin-boot"))
            print("Origin serving", flush=True)
            deadline = time.monotonic() + 420
            healthy = 0
            while time.monotonic() < deadline:
                time.sleep(5)
                if not present() or lab.STATE.exists():
                    break
                try:
                    healthy = healthy + 1 if target(lab, alb) else 0
                except Exception as e:
                    print("ALB pending", type(e).__name__, flush=True)
                    healthy = 0
                if healthy >= 2:
                    print("ALB ready", flush=True)
                    break
            else:
                print("Temporary route expired", flush=True)
        require(probe(PROXY, "alb"))
    finally:
        if staged and present() and not WORKERS.exists():
            drain()


def install(undo):
    _, desired = config()
    if undo:
        run("systemctl", "disable", "--now", UNIT, timeout=300)
        require(not present() and CONFIG.read_bytes() == desired)
        data = SAVE.read_bytes()
    else:
        require(CONFIG.read_bytes() != desired and not SAVE.exists())
        require(image_ok() and not present() and probe(PROXY, "alb"))
        boot(check_only=True)
        data = desired
    tmp = "/dev/shm/cloudbox-check.conf"
    try:
        bridge("sh", "-ec", f"cat > {tmp} && nginx -t -c {tmp}", data=data)
    finally:
        bridge("rm", "-f", tmp)
    if not undo:
        shutil.copy2(CONFIG, SAVE)
        run(
            "install",
            "-m",
            "644",
            str(Path(__file__).with_name(UNIT)),
            "/etc/systemd/system/" + UNIT,
        )
        run("systemctl", "daemon-reload")
    # Atomic host replacement. The live single-file bind keeps its old inode until reboot.
    new = CONFIG.with_suffix(".next19")
    require(not new.exists())
    shutil.copy2(CONFIG, new)
    new.write_bytes(data)
    new.replace(CONFIG)
    if not undo:
        run("systemctl", "enable", UNIT)
    print("Restored default configuration" if undo else "Enabled for next boot")


def main(action):
    sys.path.append("/opt/cloudbox/monitor")
    if action == "cache":
        cache()
    elif action in ("install", "rollback"):
        install(action == "rollback")
    elif action == "cleanup":
        if (
            present()
            or WORKERS.exists()
            or bridge("sh", "-c", f"test ! -f {INCLUDE} || echo active")
        ):
            switch(False)
            drain()
    else:
        boot(action == "check")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=("cache", "check", "install", "boot", "cleanup", "rollback")
    )
    try:
        main(parser.parse_args().action)
    except Exception as err:
        # Avoid outputting command arguments, SSM values or connection errors.
        import traceback

        print(
            "Origin boot failed",
            type(err).__name__,
            [
                (Path(f.filename).name, f.lineno)
                for f in traceback.extract_tb(err.__traceback__)
            ][-6:],
        )
        sys.exit(1)
