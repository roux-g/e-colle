"""Outils communs aux tests : données de démonstration et connexion des différents rôles."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accueil.management.commands.demo import MOT_DE_PASSE_DEMO
from accueil.models import User

# mots de passe fixés par les tests pour les comptes créés par les migrations (indépendants de
# ecolle/config.py)
MOT_DE_PASSE_ADMIN = "admin-tests-2026"
MOT_DE_PASSE_SECRETARIAT = "secret-tests-2026"

# un compte de chaque rôle dans les données de démonstration
ELEVE = "lea.garnier"
COLLEUR = "p.martin"  # professeur principal de MPSI (maths)
SECRETARIAT = "Secrétariat"
ADMIN = "admin"

MOTS_DE_PASSE = {
    ELEVE: MOT_DE_PASSE_DEMO,
    COLLEUR: MOT_DE_PASSE_DEMO,
    SECRETARIAT: MOT_DE_PASSE_SECRETARIAT,
    ADMIN: MOT_DE_PASSE_ADMIN,
}


def creer_donnees():
    """Remplit la base de test avec les données de démonstration (commande `demo`) et fixe les
    mots de passe des comptes administrateur et secrétariat."""
    call_command("demo", stdout=StringIO())
    for nom, mdp in ((ADMIN, MOT_DE_PASSE_ADMIN), (SECRETARIAT, MOT_DE_PASSE_SECRETARIAT)):
        user = User.objects.get(username=nom)
        user.set_password(mdp)
        user.save()


class TestAvecDonnees(TestCase):
    """Classe de base : base de démonstration créée une fois par classe de test."""

    @classmethod
    def setUpTestData(cls):
        creer_donnees()

    def connecter(self, username, client=None, **extra):
        """Connexion par la page d'accueil, comme un vrai utilisateur (pour un colleur, cela
        renseigne aussi la matière courante en session). Renvoie la réponse (redirection)."""
        client = client or self.client
        mot_de_passe = MOTS_DE_PASSE.get(username, MOT_DE_PASSE_DEMO)
        return client.post("/", {"username": username, "password": mot_de_passe}, **extra)
