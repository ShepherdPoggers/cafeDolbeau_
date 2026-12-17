#!/usr/bin/env python3
"""Garde-fou PreToolUse Codex; ne lit jamais le contenu des fichiers ciblés."""
import json
from pathlib import Path
import re
import subprocess
import sys

from verifier_fichiers_proteges import fichiers_versionnes, historique_protege


ENV_REFERENCE = re.compile(r'(?<![\w.-])\.env(?!\.example(?:[^\w.-]|$))(?![\w-])')
PATH_FIELDS = {'path', 'file_path', 'filename', 'source', 'destination', 'target',
               'old_path', 'new_path'}


def paths_in(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in PATH_FIELDS and isinstance(item, str):
                yield item
            else:
                yield from paths_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from paths_in(item)


def reason(event):
    cwd = Path(event.get('cwd', '.')).resolve()
    root = Path(subprocess.check_output(
        ['git', '-C', str(cwd), 'rev-parse', '--show-toplevel'], text=True).strip())
    tool = event.get('tool_name', '')
    data = event.get('tool_input', {})
    command = data if isinstance(data, str) else data.get('command', data.get('cmd', ''))
    bash = tool in {'Bash', 'exec_command', 'shell', 'shell_command'}
    patch = tool in {'apply_patch', 'Edit', 'Write'}
    paths = list(paths_in(data))
    if patch and command:
        paths += re.findall(r'^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$',
                            command, re.MULTILINE)
    # Le contenu ajouté à un document peut citer .env : seules ses cibles sont inspectées.
    inspected = [command] if bash else paths
    if any(ENV_REFERENCE.search(item) for item in inspected):
        return 'Accès à un environnement privé interdit; consulter uniquement .env.example.'
    normalized = []
    for item in paths:
        path = Path(item)
        resolved = (path if path.is_absolute() else cwd / path).resolve()
        if ENV_REFERENCE.search(str(resolved)):
            return 'Accès indirect à un environnement privé interdit.'
        try:
            normalized.append(resolved.relative_to(root).as_posix())
        except ValueError:
            pass
    tracked = fichiers_versionnes('HEAD', root)
    immutable = {p for p in tracked if historique_protege(p)}
    read_tool = bool(re.search(r'(?:read|search|list|stat|find)', tool, re.IGNORECASE))
    if not bash and not read_tool and immutable.intersection(normalized):
        return 'Migration ou ADR déjà versionné : ajouter un nouveau fichier.'
    # Détection conservatrice des écritures shell courantes. Ce filtre n’est pas un sandbox.
    mutation = re.search(r'(?:\b(?:rm|mv|cp|tee|touch|truncate|apply_patch)\b|'
                         r'\bsed\s+[^\n]*-[^\s]*i|>|write_text|write_bytes|unlink|'
                         r'\bopen\s*\(|\bperl\b)', command)
    if bash and mutation and any(
            marker in command for marker in ('migrations/', 'docs/adr/',
                                             *(Path(p).name for p in immutable))):
        return 'Écriture shell visant les migrations ou ADR refusée; utiliser un nouveau fichier avec apply_patch.'
    return None


def main():
    try:
        message = reason(json.load(sys.stdin))
    except Exception:
        # Un crash de hook peut laisser passer l’outil : renvoyer un refus explicite.
        message = 'Vérification du hook impossible; corriger le hook avant de poursuivre.'
    if message:
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
            'permissionDecisionReason': message}}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
