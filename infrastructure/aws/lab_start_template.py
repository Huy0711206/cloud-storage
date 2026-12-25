"""Extend the current, verified ASG bootstrap without rebuilding the portal."""

import json
import re
from pathlib import Path


def inject(original, config):
    """Return decoded EC2 user data. Never log the original or resulting script."""
    marker = "systemctl enable --now docker\n"
    if (
        original.count(marker) != 1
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
systemctl enable --now --no-block cloudbox-lab-start.service
"""
    result = original.replace(marker, block + marker)
    if len(result.encode()) > 16384:
        raise ValueError("User data too large")
    return result
