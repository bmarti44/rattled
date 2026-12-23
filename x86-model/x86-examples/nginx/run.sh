#!/bin/sh
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: the guest no longer says which process to stop.
# ./run.sh serve keeps the server running until Ctrl-C.
cd "$(dirname "$0")" || exit
. ../common.sh
need pkill
prepare
environment=OPENSSL_CONF=/dev/null
url=https://localhost:8443/

echo "Making a key and a certificate."
run "$root/usr/bin/openssl" req -x509 -newkey ec -pkeyopt group:P-256 -noenc \
  -subj /CN=localhost -addext subjectAltName=DNS:localhost \
  -keyout work/out/key.pem -out work/out/cert.pem

# Waits for the server, fetches the page and, unless serving, stops the server. That is this script's
# child, whatever the guest writes in work/out/pid.
client() {
  until [ -s work/out/pid ]; do kill -0 $$ 2> /dev/null; sleep 1; done
  [ "$1" = serve ] || trap 'pkill -P $$ -x "x86-run|ld-linux-x86-64"' EXIT
  curl -q -sS --connect-timeout 3600 --noproxy '*' --compressed --cacert work/out/cert.pem $url | expect
  [ "$1" != serve ] || echo "Serving $url until Ctrl-C."
}

echo "Starting nginx."
client "${1:-}" &
# Started by root, nginx would look for the user nobody.
[ "$(id -u)" = 0 ] && user='user root;' || user=
options=--net
run "$root/usr/sbin/nginx" -p "$here" -c nginx.conf -g "$user"
wait $!
