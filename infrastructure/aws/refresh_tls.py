"""Prepare a pinned TLS launch template; keep the previous target during refresh."""
import base64
import os
from pathlib import Path
from cloudbox_ops import client

ec = client("ec2")
asg = client("autoscaling")
group = "cloudbox-asg"
g = asg.describe_auto_scaling_groups(AutoScalingGroupNames=[group])["AutoScalingGroups"][0]
lt = g["LaunchTemplate"]
if lt["Version"] != "4" or g["MinSize"] != 1 or g["MaxSize"] != 2: raise RuntimeError("Unexpected ASG")
tid = lt["LaunchTemplateId"]
d = ec.describe_launch_template_versions(LaunchTemplateId=tid, Versions=["4"])["LaunchTemplateVersions"][0]
source = base64.b64decode(d["LaunchTemplateData"]["UserData"])
if source != Path(os.environ["CLOUDBOX_REVIEWED_USER_DATA"]).read_bytes(): raise RuntimeError("Review launch template first")
cert = Path("/opt/cloudbox/private/primary.crt").read_text()
assert cert.startswith("-----BEGIN CERTIFICATE-----") and "PRIVATE" not in cert
marker = "pathlib.Path('private/portal.env').write_text(env)"
patch = """import re
env,n=re.subn(r'(?m)^(DATABASE_URL=[^\\n]*[?&])sslmode=require(?=&|$)',r'\\g<1>sslmode=verify-full&sslrootcert=/run/cloudbox-db.crt',env)
if n != 1: raise RuntimeError('Unexpected primary TLS settings')
"""
patch += "pathlib.Path('private/primary.crt').write_text(" + repr(cert) + ")\n"
u = source.decode().replace(marker, patch + marker).replace(
    "    volumes:\n", "    volumes:\n      - ./private/primary.crt:/run/cloudbox-db.crt:ro\n")
assert u.count("/run/cloudbox-db.crt") == 2
compile(u.split("<<'INIT'\n")[1].split("\nINIT")[0], "init", "exec")
v = ec.create_launch_template_version(LaunchTemplateId=tid, SourceVersion="4",
    VersionDescription="CloudBox verified primary TLS", LaunchTemplateData={
    "UserData": base64.b64encode(u.encode()).decode()})["LaunchTemplateVersion"]["VersionNumber"]
print("Version", v, flush=True)
