#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Usá sudo bash install.sh IP_DE_LA_PS5'; exit 1; }
python3 -c 'import ipaddress,sys; x=ipaddress.IPv4Address(sys.argv[1]); assert x.is_private and not x.is_loopback and not x.is_unspecified' "${1:-}"
python3 -B -m unittest -v
install -d -m 755 /opt/f1pit
install -m 644 pit.py index.html base.html /opt/f1pit/
umask 077
if [[ ! -e /etc/f1pit.env ]]; then
  printf 'PS5_IP=%s\nPIT_PASSWORD=%s\nPIT_RELAY=0\n' "$1" "$(python3 -c 'import secrets; print(secrets.token_hex(20))')" > /etc/f1pit.env
else
  echo 'Se conserva /etc/f1pit.env. Verificá PS5_IP.'
fi
install -m 644 f1pit.service /etc/systemd/system/f1pit.service
systemctl daemon-reload
systemctl enable f1pit.service
systemctl restart f1pit.service
sleep 2
systemctl is-active f1pit.service
python3 - <<'PY'
import http.client
c=http.client.HTTPConnection('127.0.0.1',3470,timeout=4)
c.request('GET','/api')
assert c.getresponse().status==401
print('F1 Pit activo. Usuario pit. Consultá PIT_PASSWORD en /etc/f1pit.env.')
PY
