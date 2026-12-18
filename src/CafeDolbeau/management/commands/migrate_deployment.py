"""Point d'entrée unique des migrations D5, sérialisé à travers le réseau."""
import re

from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder


class Command(BaseCommand):
    help = "Appliquer une release une fois sous verrou consultatif PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument('--release', required=True)

    def handle(self, *args, **options):
        release = options['release']
        if not re.fullmatch(r'[a-f0-9]{40}', release):
            raise CommandError('La release doit être un SHA Git complet.')
        if connection.vendor != 'postgresql':
            raise CommandError('Ce coordinateur exige PostgreSQL.')
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_try_advisory_lock(%s)', [548504])
            if not cursor.fetchone()[0]:
                raise CommandError('Une migration est déjà en cours.')
        try:
            recorder = MigrationRecorder(connection)
            recorder.ensure_schema()
            # Namespace indépendant des migrations applicatives; aucun ancien
            # fichier de migration n'est modifié et aucune table métier ajoutée.
            if ('d5_deployment', release) in recorder.applied_migrations():
                self.stdout.write('Release déjà migrée.')
                return
            call_command('migrate', interactive=False, stdout=self.stdout)
            recorder.record_applied('d5_deployment', release)
        finally:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(%s)', [548504])
