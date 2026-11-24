from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Désactivée dans la version modernisée : voir doc/mise-a-jour.md"

    def add_arguments(self, parser):
        parser.add_argument('version', nargs='?', type=str)

    def handle(self, *args, **options):
        # La commande d'origine téléchargeait le code du dépôt stephanekirsch/e-colle et remplaçait
        # l'installation : elle écraserait toutes les modifications de la version modernisée.
        raise CommandError(
            "La mise à jour automatique d'origine est désactivée : elle installerait la version "
            "officielle d'e-colle à la place de la version modernisée.\n"
            "Suivre la procédure décrite dans doc/mise-a-jour.md (sauvegarde, git pull, "
            "pip install -r requirements.txt, migrate, rechargement d'Apache).")
