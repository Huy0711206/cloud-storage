"""Create a candidate from reviewed CloudBox v5. No default or ASG mutation."""
import argparse
import base64
import re
import subprocess

from cloudbox_ops import client, BUCKET

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("bridge", "direct"))
parser.add_argument("digest")
parser.add_argument("tag")
args = parser.parse_args()
if not re.fullmatch("[0-9a-f]{64}", args.digest) or not re.fullmatch("[a-z0-9-]+", args.tag):
    parser.error("Invalid release")
client("s3").head_object(Bucket=BUCKET, Key="cloudbox-release/"+args.digest+".gz")
ec = client("ec2")
name = "cloudbox-launch-template"
source = ec.describe_launch_template_versions(LaunchTemplateName=name, Versions=["5"])["LaunchTemplateVersions"][0]
script = base64.b64decode(source["LaunchTemplateData"]["UserData"]).decode()
script, count = re.subn("(?m)^sha='[a-f0-9]{64}'$", "sha='"+args.digest+"'", script)
if count != 1 or "sslmode=verify-full" not in script or "image: cloud-storage-portal:native" not in script:
    raise RuntimeError("Unexpected base template")
script = script.replace("image: cloud-storage-portal:native", "image: cloudbox-portal:"+args.tag)
if args.mode == "direct":
    def drop(text, start, end):
        a = text.index(start)
        return text[:a]+text[text.index(end,a):]
    script = drop(script, "      - type: bind", "    command:")
    script = drop(script, "mountpoint -q", "grep -Eq")
    script = drop(script, "cat > /etc/systemd/system/mnt-cloudbox.mount", "cat > /etc/systemd/system/cloudbox-app.service")
    script = "\n".join(line for line in script.splitlines()
                        if not any(x in line for x in ("mnt-cloudbox.mount","RequiresMountsFor=","NFS_HOST=")))
    script = script.replace(" nfs-common", "").replace("STORAGE_ROOT: /data/cloudbox", """STORAGE_ROOT: /tmp
      CLOUDBOX_MULTIPART: '1'
      CLOUDBOX_DIRECT: '1'""")
    if "/mnt/cloudbox" in script or "CLOUDBOX_DIRECT" not in script or "primary.crt:/run" not in script:
        raise RuntimeError("Invalid mount configuration")
subprocess.run(["bash","-n"],input=script,text=True,check=True)
for marker in ("INIT","TOKEN"):
    compile(script.split("<<'"+marker+"'\n")[1].split("\n"+marker)[0], marker, "exec")
print(ec.create_launch_template_version(LaunchTemplateName=name, SourceVersion="5",
    VersionDescription="CloudBox "+args.mode+" "+args.tag,
    LaunchTemplateData={"UserData":base64.b64encode(script.encode()).decode()})["LaunchTemplateVersion"]["VersionNumber"])
