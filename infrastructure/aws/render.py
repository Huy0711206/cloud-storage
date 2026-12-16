"""Render trusted operator settings locally. Never supply credentials as inputs."""
import argparse
import ipaddress
from pathlib import Path
import re


base = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
for key in ("primary", "standby", "nfs", "bucket", "alb", "subnets", "sha256"):
    parser.add_argument("--" + key, required=True)
parser.add_argument("--ha-origin", help="Enable HA output using the private Origin address")
args = vars(parser.parse_args())
origin = args.pop("ha_origin")
if origin:
    addresses = [ipaddress.IPv4Address(ip) for ip in [origin,args["primary"],args["standby"]]]
    if len(set(addresses)) != 3 or any(not ip.is_private or ip.is_loopback or ip.is_link_local
                                        or ip.is_unspecified or ip.is_reserved for ip in addresses):
        parser.error("expected three distinct private HA addresses")
args["db_hosts"] = args["primary"] + (","+args["standby"] if origin else "")
for key in ("primary", "standby", "nfs"):
    if not ipaddress.IPv4Address(args[key]).is_private:
        parser.error("expected private DB/NFS IP")
for subnet in args["subnets"].split(","):
    if not ipaddress.IPv4Network(subnet).is_private:
        parser.error("expected private ALB subnet")
for key, pattern in {"bucket": r"[a-z0-9.-]{3,63}", "alb": r"internal-[a-z0-9.-]+\.elb\.amazonaws\.com",
                     "sha256": r"[0-9a-f]{64}"}.items():
    if not re.fullmatch(pattern, args[key]):
        parser.error(key)

out = base / "private" / "rendered"
out.mkdir(mode=0o700, parents=True, exist_ok=True)
for src in (base / "templates").glob("*.in"):
    contents = src.read_text(encoding="utf8")
    for key, val in args.items():
        contents = contents.replace("@@" + key.upper() + "@@", val)
    if "@@" in contents:
        raise ValueError(src.name)
    (out / src.stem).write_bytes(contents.encode())
(out / "metrics.env").write_text("CLOUDBOX_PRIMARY=" + args["db_hosts"] + "\n" +
                                  ("CB_ORIGIN_IP=" + origin + "\n" if origin else ""))
