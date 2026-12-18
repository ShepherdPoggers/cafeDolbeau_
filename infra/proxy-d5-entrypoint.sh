#!/bin/sh
set -eu
: "${PUBLIC_DOMAIN:?PUBLIC_DOMAIN requis}"
: "${RELEASE_SHA:?RELEASE_SHA requis}"
case "${D5_MAINTENANCE:-0}" in 0|1) ;; *) exit 1 ;; esac
export D5_MAINTENANCE=${D5_MAINTENANCE:-0}
envsubst '${PUBLIC_DOMAIN} ${RELEASE_SHA} ${D5_MAINTENANCE}' \
  < /etc/nginx/nginx.conf.template > /tmp/nginx.conf
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
