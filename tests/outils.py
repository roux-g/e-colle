"""Outils communs aux tests : données de démonstration et connexion des différents rôles."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accueil.management.commands.demo import MOT_DE_PASSE_DEMO
from accueil.models import Matiere, User

# mots de passe fixés par les tests pour les comptes créés par les migrations (indépendants de
# ecolle/config.py)
MOT_DE_PASSE_ADMIN = "admin-tests-2026"
MOT_DE_PASSE_SECRETARIAT = "secret-tests-2026"

# un compte de chaque rôle dans les données de démonstration
ELEVE = "lea.garnier"
COLLEUR = "p.martin"  # professeur principal de MPSI (maths ; aussi informatique en MPSI)
MATIERE_COLLEUR = "mathématiques"  # matière courante choisie par TestAvecDonnees.connecter
SECRETARIAT = "Secrétariat"
ADMIN = "admin"

MOTS_DE_PASSE = {
    ELEVE: MOT_DE_PASSE_DEMO,
    COLLEUR: MOT_DE_PASSE_DEMO,
    SECRETARIAT: MOT_DE_PASSE_SECRETARIAT,
    ADMIN: MOT_DE_PASSE_ADMIN,
}


# en-tête envoyé par htmx avec chaque requête (voir accueil.htmx.est_htmx)
HTMX = {"HTTP_HX_REQUEST": "true"}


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

    def connecter(self, username, client=None, matiere=MATIERE_COLLEUR, **extra):
        """Connexion par la page d'accueil, comme un vrai utilisateur (pour un colleur, cela
        renseigne aussi la matière courante en session). Renvoie la réponse (redirection).
        Colleur de plusieurs matières (p.martin : maths et informatique) : la connexion reprend la
        dernière matière utilisée (sinon la première par ordre alphabétique) ; on passe ensuite à
        `matiere` par le bouton de la barre du haut, comme le ferait l'utilisateur (matiere=None :
        garder le choix de la connexion)."""
        client = client or self.client
        mot_de_passe = MOTS_DE_PASSE.get(username, MOT_DE_PASSE_DEMO)
        reponse = client.post("/", {"username": username, "password": mot_de_passe}, **extra)
        if matiere and reponse.status_code == 302:
            choisie = Matiere.objects.filter(nom=matiere, colleur__user__username=username).first()
            if choisie is not None and choisie.colleur_set.get(user__username=username).matieres.count() > 1:
                client.post(reverse("matiere_colleur"), {"matiere": choisie.pk}, **extra)
        return reponse

    # ---------- requêtes htmx (accueil/htmx.py) ----------

    def get_htmx(self, url, data=None, client=None, **extra):
        """GET envoyé comme le ferait htmx (en-tête HX-Request)."""
        return (client or self.client).get(url, data, **HTMX, **extra)

    def post_htmx(self, url, data=None, client=None, **extra):
        """POST envoyé comme le ferait htmx (en-tête HX-Request)."""
        return (client or self.client).post(url, data or {}, **HTMX, **extra)

    def assertFragment(self, reponse, *textes):
        """La réponse est un fragment HTML (pas une page entière) qui contient chacun des textes."""
        self.assertEqual(reponse.status_code, 200)
        contenu = reponse.content.decode()
        self.assertNotIn("<html", contenu, "page entière renvoyée au lieu d'un fragment")
        self.assertNotIn('id="ec-toasts" class', contenu)
        for texte in textes:
            self.assertIn(texte, contenu)

    def assertPageEntiere(self, reponse, *textes):
        """La réponse est une page entière (avec base.html) qui contient chacun des textes."""
        self.assertEqual(reponse.status_code, 200)
        contenu = reponse.content.decode()
        self.assertIn("<html", contenu)
        for texte in textes:
            self.assertIn(texte, contenu)

    def assertHxRedirect(self, reponse, url):
        """Réponse htmx qui fait changer de page (en-tête HX-Redirect) vers `url`."""
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.headers.get("HX-Redirect"), url)

    def assertNotification(self, reponse, texte):
        """Réponse htmx contenant une notification flottante (message Django) avec `texte`."""
        contenu = reponse.content.decode()
        self.assertIn('hx-swap-oob="beforeend:#ec-toasts"', contenu)
        self.assertIn(texte, contenu)
