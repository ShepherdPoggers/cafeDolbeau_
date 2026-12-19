#!/usr/bin/env python3
"""Vérifier TLS, le SHA et l'absence de cache via l'ALB et le domaine public."""
import http.client
import json
import os
from pathlib import Path
import socket


def check(domain, release, maintenance, origin=None):
    connection = http.client.HTTPSConnection(domain, timeout=10)
    if origin:
        # Le socket joint l'ALB, le SNI et la vérification TLS gardent le domaine.
        connection._create_connection = lambda address, timeout, source_address=None: socket.create_connection(
            (origin, 443), timeout, source_address)
    try:
        connection.request('GET', '/healthz', headers={
            'Cache-Control': 'no-cache', 'Accept': 'application/json',
            'User-Agent': 'CafeDolbeau-Deployment/1.0',
        })
        response = connection.getresponse()
        if (response.status != 200 or response.getheader('X-Cafe-Release') != release
                or response.getheader('X-Cafe-Maintenance') != maintenance
                or 'no-store' not in response.getheader('Cache-Control', '')
                or response.getheader('CF-Cache-Status', '').upper() in ('HIT', 'STALE', 'UPDATING')
                or json.loads(response.read()) != {'status': 'ok'}):
            raise RuntimeError('Contrôle HTTPS D5 refusé : santé, version, maintenance ou cache incorrect.')
    finally:
        connection.close()


def main():
    outputs = json.loads(Path('.deploy/outputs.json').read_text())
    domain, release = os.environ['PUBLIC_DOMAIN'], os.environ['IMAGE_TAG']
    maintenance = '1' if os.environ['DEPLOY_MODE'] in ('cutover', 'fresh') else '0'
    check(domain, release, maintenance, outputs['alb_dns']['value'])
    if maintenance == '0':
        check(domain, release, maintenance)
    print('Contrôles HTTPS D5 réussis pour les chemins vérifiés.')


if __name__ == '__main__':
    main()
