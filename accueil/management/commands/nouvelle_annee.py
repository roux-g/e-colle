"""manage.py nouvelle_annee : remise à zéro entre deux années scolaires (interactive).
Même fonctionnement que la page « Nouvelle année » de l'administrateur (accueil/nouvelle_annee.py) :
sauvegarde de sécurité, base vidée en une seule transaction, puis fichiers déposés."""
from django.core.management.base import BaseCommand, CommandError

from accueil import nouvelle_annee


class Command(BaseCommand):
    help = ("Prépare la base pour une nouvelle année scolaire : efface notes, colles, semaines, programmes, devoirs, "
            "messages, ramassages et fichiers déposés ; garde les comptes, les classes, les matières, les crédits ECTS "
            "et les photos. Une sauvegarde de sécurité est faite avant.")

    def add_arguments(self, parser):
        parser.add_argument('--groupes', action='store_true', help="vider aussi les groupes de colle")
        parser.add_argument('--sans-fichiers', action='store_true',
                            help="ne pas inclure les fichiers déposés dans la sauvegarde de sécurité "
                                 "(plus rapide, mais ils seront perdus)")

    def handle(self, *args, **options):
        self.stdout.write("Seront effacés :")
        etat = nouvelle_annee.resume()
        for rubrique in etat["rubriques"]:
            self.stdout.write("- {} : {}".format(rubrique["libelle"], rubrique["detail"] or "rien"))
        self.stdout.write("- Fichiers déposés : {}".format(etat["fichiers"]))
        if options["groupes"]:
            self.stdout.write("- Groupes de colle")
        if input("Effacer ces données ? Une sauvegarde est faite avant. (o/n) : ").strip().lower() != "o":
            self.stdout.write("Abandon.")
            return
        self.stdout.write("Sauvegarde puis remise à zéro en cours…")
        try:
            resultat = nouvelle_annee.reinitialiser(groupes=options["groupes"], fichiers=not options["sans_fichiers"])
        except nouvelle_annee.ErreurNouvelleAnnee as e:
            raise CommandError(str(e))
        self.stdout.write("Remise à zéro terminée. Sauvegarde de l'année écoulée : {}".format(
            resultat["securite"].nom_base))
        for chemin in resultat["restants"]:
            self.stderr.write("Fichier à supprimer à la main : media/{}".format(chemin))
        for ancienne in resultat["supprimees"]:
            self.stdout.write("Ancienne sauvegarde supprimée (conservation) : {}".format(ancienne.nom_base))
