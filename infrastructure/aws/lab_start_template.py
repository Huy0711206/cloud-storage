"""Extend the current, verified ASG bootstrap without rebuilding the portal."""

import json
import re
from pathlib import Path


def parallel_init(original):
    """Stage the pinned release while apt runs, joining before docker load."""
    start = "install -d -m 700 /opt/cloudbox/private\ncd /opt/cloudbox\numask 077\n"
    end = "\nINIT\ndocker load -i portal.tar.gz\n"
    if original.count(start) != 1 or original.count(end) != 1:
        raise ValueError("Unexpected release staging")
    before, rest = original.split(start)
    init, after = rest.split(end)
    if not init.startswith("python3 - <<'INIT'\n") or "\napt-get " not in before:
        raise ValueError("Unexpected release bootstrap")
    stage = f"""stage() {{
{start}{init}
INIT
}}
job=
if [ "$early" = 1 ]; then
  stage &
  job=$!
fi
"""
    join = """if [ -n "$job" ]; then wait "$job"; else stage; fi
cd /opt/cloudbox
docker load -i portal.tar.gz
"""
    return before.replace("\napt-get ", "\n" + stage + "apt-get ", 1) + join + after


def inject(original, config):
    """Return decoded EC2 user data. Never log the original or resulting script."""
    marker = "systemctl enable --now docker\n"
    if (
        original.count(marker) != 1
        or "\napt-get " not in original.split(marker)[0]
        or "python3-boto3" not in original.split(marker)[0]
        or "cloudbox-lab-start" in original
    ):
        raise ValueError("Unexpected bootstrap")
    source = Path(__file__).with_name("lab_start.py").read_text(encoding="utf-8")
    settings = json.dumps(config, sort_keys=True)
    if not re.fullmatch(r'[A-Za-z0-9{}: "_/.,-]+', settings):
        raise ValueError("Unexpected Lab inventory")
    block = f"""install -d /usr/local/lib/cloudbox
cat > /usr/local/lib/cloudbox/lab_start.py <<'PYLAB'
{source.rstrip()}
PYLAB
cat > /etc/cloudbox-lab-start.json <<'LABJSON'
{settings}
LABJSON
cat > /etc/systemd/system/cloudbox-lab-start.service <<'LABUNIT'
[Unit]
Description=Verify failed AWS Academy startup before retrying
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -B /usr/local/lib/cloudbox/lab_start.py
TimeoutStartSec=450
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
[Install]
WantedBy=multi-user.target
LABUNIT
chmod 0644 /usr/local/lib/cloudbox/lab_start.py /etc/cloudbox-lab-start.json /etc/systemd/system/cloudbox-lab-start.service
systemctl daemon-reload
early=0
if /usr/bin/python3 -c 'import boto3' 2>/dev/null; then
  systemctl enable --now --no-block cloudbox-lab-start.service
  early=1
fi
"""
    late = """if [ "$early" = 0 ]; then
  systemctl enable --now --no-block cloudbox-lab-start.service
fi
"""
    before, after = original.split(marker)
    result = before.replace("\napt-get ", "\n" + block + "apt-get ", 1)
    result += late + marker + after
    if "<<'INIT'" in result:
        result = parallel_init(result)
    if len(result.encode()) > 16384:
        raise ValueError("User data too large")
    return result
