"""Connexion unique (accueil.views.home) : redirection selon le rôle, refus, filtre IP de l'admin."""
from unittest import mock

from django.urls import reverse

from .outils import ADMIN, COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees

# filtre IP déterministe, indépendant de ecolle/config.py (les vues importent ces réglages au
# chargement du module : on remplace donc les variables des modules eux-mêmes)
FILTRE_LOCAL = (r"^127\.0\.0\.1$",)


def filtre_ip(actif=True, adresses=FILTRE_LOCAL):
    patchs = [mock.patch("{}.{}".format(module, nom), valeur)
              for module in ("accueil.views", "administrateur.views")
              for nom, valeur in (("IP_FILTRE_ADMIN", actif), ("IP_FILTRE_ADRESSES", adresses))]

    class Contexte:
        def __enter__(self):
            for p in patchs:
                p.start()

        def __exit__(self, *exc):
            for p in reversed(patchs):
                p.stop()
    return Contexte()


class ConnexionTests(TestAvecDonnees):

    def test_page_de_connexion(self):
        reponse = self.client.get("/")
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'name="username"')

    def test_redirection_par_role(self):
        attendu = {
            ELEVE: "action_eleve",
            COLLEUR: "action_colleur",
            SECRETARIAT: "action_secret",
            ADMIN: "action_admin",
        }
        for username, vue in attendu.items():
            with self.subTest(username=username), filtre_ip():
                self.client.logout()
                reponse = self.connecter(username)
                self.assertRedirects(reponse, reverse(vue), fetch_redirect_response=False)
                # la page d'arrivée s'affiche
                self.assertEqual(self.client.get(reverse(vue)).status_code, 200)
                # déjà connecté : la page d'accueil redirige directement
                self.assertRedirects(self.client.get("/"), reverse(vue), fetch_redirect_response=False)

    def test_colleur_matiere_courante_en_session(self):
        self.connecter(COLLEUR)
        self.assertIn("matiere", self.client.session)

    def test_mauvais_mot_de_passe(self):
        for username in (ELEVE, COLLEUR, SECRETARIAT, ADMIN):
            with self.subTest(username=username):
                reponse = self.client.post("/", {"username": username, "password": "mauvais-mot-de-passe"})
                self.assertEqual(reponse.status_code, 200)
                self.assertTrue(reponse.context["error"])
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_utilisateur_inconnu(self):
        reponse = self.client.post("/", {"username": "personne", "password": "x"})
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.context["error"])

    def test_compte_desactive(self):
        from accueil.models import User
        User.objects.filter(username=ELEVE).update(is_active=False)
        reponse = self.connecter(ELEVE)
        self.assertEqual(reponse.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_deconnexion(self):
        self.connecter(ELEVE)
        self.assertRedirects(self.client.get(reverse("deconnexion")), reverse("accueil"),
                             fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_role_protege(self):
        """Un élève n'accède pas aux espaces des autres rôles."""
        self.connecter(ELEVE)
        for vue in ("action_colleur", "action_secret", "action_admin"):
            with self.subTest(vue=vue), filtre_ip():
                self.assertNotEqual(self.client.get(reverse(vue)).status_code, 200)


class FiltreIPAdminTests(TestAvecDonnees):

    def test_admin_depuis_ip_autorisee(self):
        with filtre_ip():
            reponse = self.connecter(ADMIN, REMOTE_ADDR="127.0.0.1")
            self.assertRedirects(reponse, reverse("action_admin"), fetch_redirect_response=False)

    def test_admin_refuse_depuis_ip_non_autorisee(self):
        with filtre_ip():
            reponse = self.connecter(ADMIN, REMOTE_ADDR="10.1.2.3")
            self.assertEqual(reponse.status_code, 200)
            self.assertTrue(reponse.context["error"])
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_sans_filtre(self):
        with filtre_ip(actif=False):
            reponse = self.connecter(ADMIN, REMOTE_ADDR="10.1.2.3")
            self.assertRedirects(reponse, reverse("action_admin"), fetch_redirect_response=False)

    def test_espace_admin_interdit_depuis_ip_non_autorisee(self):
        """Même connecté, l'administrateur ne voit pas son espace depuis une autre adresse."""
        with filtre_ip():
            self.connecter(ADMIN, REMOTE_ADDR="127.0.0.1")
            reponse = self.client.get(reverse("action_admin"), REMOTE_ADDR="10.1.2.3")
            self.assertEqual(reponse.status_code, 403)

    def test_filtre_ne_concerne_pas_les_autres_roles(self):
        with filtre_ip():
            for username, vue in ((ELEVE, "action_eleve"), (COLLEUR, "action_colleur"),
                                  (SECRETARIAT, "action_secret")):
                with self.subTest(username=username):
                    self.client.logout()
                    reponse = self.connecter(username, REMOTE_ADDR="10.1.2.3")
                    self.assertRedirects(reponse, reverse(vue), fetch_redirect_response=False)
