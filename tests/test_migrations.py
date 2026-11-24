"""Migrations : les modèles et les migrations doivent rester synchronisés."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase


class MigrationsTests(TestCase):

    def test_aucune_migration_manquante(self):
        sortie = StringIO()
        try:
            call_command("makemigrations", check=True, dry_run=True, stdout=sortie, stderr=sortie)
        except SystemExit:
            self.fail("Des modifications de modèles n'ont pas de migration :\n" + sortie.getvalue())
