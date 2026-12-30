#!/bin/sh
set -eu
here=/home/jake/inference/tuning/governor
install -o root -g root -m 644 "$here/gpu-governor.py" /usr/local/lib/gpu-governor.py
install -o root -g root -m 644 "$here/gpu-governor.service" /etc/systemd/system/gpu-governor.service
systemctl daemon-reload
systemctl enable gpu-governor.service
systemctl restart gpu-governor.service
sleep 5
systemctl is-active gpu-governor.service
cat /run/gpu-governor.json
echo
journalctl -u gpu-governor.service -n 15 --no-pager
dmesg | grep -i -E 'nct6|ACPI.*conflict' | tail -5 || true
