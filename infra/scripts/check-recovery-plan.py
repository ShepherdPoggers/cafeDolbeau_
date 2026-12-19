#!/usr/bin/env python3
"""Limiter la récupération aux créations des deux EC2 déjà absentes."""
import json
import sys


def check(plan):
    for resource in plan.get('resource_changes', []):
        if resource.get('mode') == 'data':
            continue
        actions = resource['change']['actions']
        if actions == ['no-op']:
            continue
        if (resource['address'] in ('aws_instance.main', 'aws_instance.second')
                and resource['type'] == 'aws_instance' and actions == ['create']
                and resource['change'].get('before') is None):
            continue
        raise ValueError(f"Récupération refusée : changement hors création EC2 manquante ({resource['address']}).")


if __name__ == '__main__':
    try:
        check(json.load(sys.stdin))
    except (ValueError, KeyError) as error:
        sys.exit(str(error))
