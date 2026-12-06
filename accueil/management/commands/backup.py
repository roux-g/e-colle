"""manage.py backup [--media] : sauvegarde de la base (et des fichiers déposés) dans backup/.
Même fonctionnement que la page « Sauvegardes » de l'administrateur (accueil/sauvegardes.py), y
compris le réglage de conservation des dernières sauvegardes."""
from django.core.management.base import BaseCommand
from django.template.defaultfilters import filesizeformat

from accueil import sauvegardes


class Command(BaseCommand):
    help = "Sauvegarde la base de données (et, avec --media, les fichiers déposés) dans le dossier backup/."

    def add_arguments(self, parser):
        parser.add_argument(
            '-m', '--media', action='store_true', dest='backup_media',
            help="inclure les fichiers déposés (photos, documents…) : la sauvegarde peut être bien plus volumineuse")

    def handle(self, *args, **options):
        self.stdout.write("Sauvegarde en cours…")
        sauvegarde = sauvegardes.creer_sauvegarde(fichiers=options['backup_media'], origine="commande")
        self.stdout.write("Base sauvegardée : {} ({})".format(sauvegarde.nom_base, filesizeformat(sauvegarde.taille_base)))
        if sauvegarde.a_fichiers:
            self.stdout.write("Fichiers sauvegardés : {} ({})".format(sauvegarde.nom_fichiers,
                                                                     filesizeformat(sauvegarde.taille_fichiers)))
        for reste in sauvegarde.restes:
            self.stdout.write("Reste d'une ancienne sauvegarde interrompue supprimé : {}".format(reste))
        for ancienne in sauvegardes.appliquer_conservation(proteger={sauvegarde.ident}):
            self.stdout.write("Ancienne sauvegarde supprimée (conservation) : {}".format(ancienne.nom_base))
