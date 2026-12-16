"""Prepare a new launch version only. Never change ASG capacity here."""
import ast
import os
import base64
import ipaddress
from pathlib import Path
import ssl
import subprocess

from cloudbox_ops import client


def render(source, bundle, hosts):
    if len(set(hosts)) != 2 or len(hosts) != 2:
        raise ValueError("Expected two distinct DB addresses")
    for ip in hosts:
        if not ipaddress.IPv4Address(ip).is_private:
            raise ValueError("Expected private DB IP")
    if bundle.count("BEGIN CERTIFICATE") != 2 or "PRIVATE" in bundle:
        raise ValueError("Expected two public certificates")
    line, = [x for x in source.splitlines() if x.startswith("pathlib.Path('private/primary.crt').write_text(")]
    pinned = ast.literal_eval(ast.parse(line).body[0].value.args[0])
    if not bundle.startswith(pinned.strip()):
        raise ValueError("Primary certificate changed")
    marker = "sslmode=verify-full&sslrootcert=/run/cloudbox-db.crt"
    if source.count(marker) != 1 or "target_session_attrs" in source or "CLOUDBOX_DIRECT" not in source:
        raise ValueError("Unexpected launch template")
    query = "".join("&host="+ip+":5432" for ip in hosts)
    query += "&target_session_attrs=read-write&connect_timeout=4"
    script = source.replace(marker,marker+query).replace(line,
        "pathlib.Path('private/primary.crt').write_text("+repr(bundle)+")")
    compile(script.split("<<'INIT'\n")[1].split("\nINIT")[0], "INIT", "exec")
    subprocess.run(["bash","-n"],input=script,text=True,check=True)
    return script


if __name__ == "__main__":
    ec = client("ec2")
    name = "cloudbox-launch-template"
    version, = ec.describe_launch_template_versions(LaunchTemplateName=name, Versions=["7"])["LaunchTemplateVersions"]
    source = base64.b64decode(version["LaunchTemplateData"]["UserData"]).decode()
    path = Path("/opt/cloudbox/private/db-pair.crt")
    ssl.create_default_context(cafile=str(path))
    script = render(source,path.read_text(),[os.environ["CB_PRIMARY_IP"],os.environ["CB_STANDBY_IP"]])
    print(ec.create_launch_template_version(LaunchTemplateName=name, SourceVersion="7",
        VersionDescription="CloudBox S3 and two pinned PostgreSQL hosts",
        LaunchTemplateData={"UserData":base64.b64encode(script.encode()).decode()})["LaunchTemplateVersion"]["VersionNumber"])
