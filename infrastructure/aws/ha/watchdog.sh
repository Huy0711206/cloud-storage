#!/bin/bash
set -euo pipefail
test "$(cat /sys/class/watchdog/watchdog0/identity)" = 'Software Watchdog'
test "$(cat /sys/class/watchdog/watchdog0/state)" = inactive
test "$(cat /sys/class/watchdog/watchdog0/nowayout)" = 0
cat >/etc/systemd/system/cloudbox-watchdog.service <<'EOF'
[Unit]
Description=Prepare dedicated watchdog device for CloudBox Patroni
After=systemd-modules-load.service
Before=docker.service
[Service]
Type=oneshot
ExecStart=/sbin/modprobe softdog
ExecStart=/bin/sh -ec 'test "$(cat /sys/class/watchdog/watchdog0/identity)" = "Software Watchdog"; test "$(cat /sys/class/watchdog/watchdog0/nowayout)" = 0; chown 70:70 /dev/watchdog; chmod 600 /dev/watchdog'
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now cloudbox-watchdog.service
docker run --rm --pull=never --device=/dev/watchdog:/dev/watchdog:rw --entrypoint sh cloudbox-patroni:qa -c 'test -w /dev/watchdog && echo device-writable'
docker run --rm --pull=never --network host -v /opt/cloudbox/ha/member:/ha:ro -v cb_pg:/var/lib/postgresql/data:ro --entrypoint patroni cloudbox-patroni:qa --validate-config --ignore-listen-port /ha/patroni.yml
echo config-ok
