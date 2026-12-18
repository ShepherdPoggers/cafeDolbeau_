from io import StringIO
import os
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse


class DeploymentMigrationTests(TestCase):
    def setUp(self):
        if connection.vendor != 'postgresql':
            self.skipTest('Le verrou distribué exige PostgreSQL.')

    def test_release_is_migrated_once_and_retry_is_idempotent(self):
        with patch('CafeDolbeau.management.commands.migrate_deployment.call_command') as migrate:
            for _ in range(2):
                call_command('migrate_deployment', release='a' * 40, stdout=StringIO())
        migrate.assert_called_once()
        self.assertIn(('d5_deployment', 'a' * 40), MigrationRecorder(connection).applied_migrations())

    def test_failed_migration_is_not_recorded_and_lock_is_released(self):
        with patch('CafeDolbeau.management.commands.migrate_deployment.call_command', side_effect=RuntimeError('échec')):
            with self.assertRaises(RuntimeError):
                call_command('migrate_deployment', release='b' * 40, stdout=StringIO())
        self.assertNotIn(('d5_deployment', 'b' * 40), MigrationRecorder(connection).applied_migrations())
        peer = connection.copy(alias='d5_lock_peer')
        try:
            with peer.cursor() as cursor:
                cursor.execute('SELECT pg_try_advisory_lock(%s)', [548504])
                self.assertTrue(cursor.fetchone()[0])
        finally:
            peer.close()

    def test_concurrent_connection_is_refused_before_migration(self):
        peer = connection.copy(alias='d5_lock_peer')
        try:
            with peer.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_lock(%s)', [548504])
            with patch('CafeDolbeau.management.commands.migrate_deployment.call_command') as migrate:
                with self.assertRaises(CommandError):
                    call_command('migrate_deployment', release='c' * 40, stdout=StringIO())
                migrate.assert_not_called()
        finally:
            peer.close()


@override_settings(SESSION_ENGINE='django.contrib.sessions.backends.db', SECRET_KEY='cle-commune-fictive-pour-les-deux-instances')
class SharedSessionTests(TestCase):
    def test_new_application_worker_accepts_existing_database_session(self):
        user = get_user_model().objects.create_superuser(username='session-d5', password='fictif')
        first = Client()
        first.force_login(user)
        second = Client()
        second.cookies = first.cookies.copy()
        response = second.get(reverse('accueil'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.wsgi_request.user.pk, user.pk)
        self.assertTrue(response.wsgi_request.user.is_authenticated)


class RDSConfigurationTests(SimpleTestCase):
    def test_tls_certificate_verification_and_no_private_dotenv_read(self):
        path = Path(__file__).resolve().parents[2] / 'config/settings.py'
        with patch.dict(os.environ, dict(DJANGO_LOAD_DOTENV='false', SECRET_KEY='cle-fictive',
                        CAFE_DB_ENGINE='postgresql', POSTGRES_DB='cafe_dolbeau',
                        POSTGRES_USER='cafe_dolbeau', POSTGRES_PASSWORD='mot-de-passe-fictif',
                        POSTGRES_HOST='test.rds.amazonaws.com', POSTGRES_SSLROOTCERT='/certs/test.pem')), \
                patch('dotenv.load_dotenv') as load:
            settings = run_path(str(path))
        load.assert_not_called()
        self.assertEqual(settings['DATABASES']['default']['OPTIONS']['sslmode'], 'verify-full')
        self.assertEqual(settings['DATABASES']['default']['OPTIONS']['sslrootcert'], '/certs/test.pem')
        self.assertEqual(settings['SESSION_ENGINE'], 'django.contrib.sessions.backends.db')
