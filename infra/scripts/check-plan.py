#!/usr/bin/env python3
"""Refuser tout retrait ou remplacement EC2/EBS dans un plan Terraform JSON."""
import json
import sys


def check(plan, phase=None):
    for resource in plan.get("resource_changes", []):
        if (phase == "fresh_prepare" and resource["address"] == "aws_instance.main"
                and resource["change"]["actions"] not in (["create"], ["no-op"])):
            raise ValueError("Préparation neuve refusée : une EC2 existante serait modifiée.")
        if (phase == "prepare" and resource["address"] == "aws_instance.main"
                and resource["change"]["actions"] != ["no-op"]):
            raise ValueError("Préparation refusée : l'EC2 source D4 serait modifiée.")
        if resource["type"] == "aws_db_instance":
            change = resource["change"]
            if "delete" in change["actions"]:
                raise ValueError(f"Suppression/remplacement RDS refusé : {resource['address']}")
            after = change.get("after")
            if after and (after.get("publicly_accessible") is not False
                          or after.get("deletion_protection") is not True
                          or after.get("storage_encrypted") is not True
                          or (after.get("backup_retention_period") or 0) < 7
                          or after.get("skip_final_snapshot") is not False):
                raise ValueError(f"Protections RDS insuffisantes : {resource['address']}")
        if resource["type"] in {"aws_instance", "aws_ebs_volume", "aws_volume_attachment"}:
            if "delete" in resource["change"]["actions"]:
                raise ValueError(f"Suppression/remplacement refusé : {resource['address']}")
        if resource["type"] == "aws_instance":
            change = resource["change"]
            before, after = change.get("before"), change.get("after")
            if before and after and before.get("root_block_device") != after.get("root_block_device"):
                raise ValueError(f"Modification du disque racine refusée : {resource['address']}")


if __name__ == "__main__":
    try:
        check(json.load(sys.stdin), sys.argv[1] if len(sys.argv) > 1 else None)
    except ValueError as exc:
        sys.exit(str(exc))
