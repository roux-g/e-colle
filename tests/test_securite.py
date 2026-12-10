"""Sécurité : contrôles d'accès corrigés lors de la revue (doc/securite.md), noms des fichiers
déposés, durée des sessions, en-têtes HTTP et contrôles de déploiement."""
from datetime import date, time, timedelta

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from accueil.models import (Classe, Colleur, Config, Devoir, Eleve, Matiere, Message, Note, Planche,
                            Semaine, User)
from accueil.securite import AdresseTunnelMiddleware, verifier_deploiement
from ecolle import config_default

from .outils import COLLEUR, TestAvecDonnees


class ControlesAccesTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.mpstar = Classe.objects.exclude(pk=cls.mpsi.pk).get()
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = User.objects.get(username=COLLEUR).colleur  # prof de maths en MPSI
        cls.moreau = User.objects.get(username="a.moreau").colleur  # colleur, professeur nulle part
        cls.eleve = Eleve.objects.filter(classe=cls.mpsi).first()
        cls.eleve_mpstar = Eleve.objects.filter(classe=cls.mpstar).first()
        cls.devoir = Devoir.objects.create(classe=cls.mpsi, matiere=cls.maths, numero=1,
                                           a_rendre_jour=date.today() + timedelta(days=7), a_rendre_heure=time(18, 0))
        cls.devoir_mpstar = Devoir.objects.create(classe=cls.mpstar, matiere=cls.maths, numero=1,
                                                  a_rendre_jour=date.today() + timedelta(days=7), a_rendre_heure=time(18, 0))
        semaine = Semaine.objects.first()
        cls.planche = Planche.objects.create(colleur=cls.martin, matiere=cls.maths, semaine=semaine)
        cls.planche.classes.set([cls.mpsi])

    def client_de(self, username):
        client = Client()
        self.connecter(username, client=client)
        return client

    def test_trombinoscope_classe_etrangere(self):
        classe = Classe.objects.create(nom="PCSI", annee=1)  # aucun colleur n'y intervient
        client = self.client_de(COLLEUR)
        self.assertEqual(client.get(reverse("trombinoscope_colleur", args=[classe.pk])).status_code, 404)
        self.assertEqual(client.get(reverse("trombinoscope_colleur", args=[self.mpsi.pk])).status_code, 200)

    def test_ajaxcompat_classe_etrangere(self):
        classe = Classe.objects.create(nom="PCSI", annee=1)
        client = self.client_de(COLLEUR)
        self.assertEqual(client.get(reverse("ajaxcompat_colleur", args=[classe.pk])).status_code, 404)

    def test_depot_copie_corrigee_reserve_au_prof(self):
        client = self.client_de("a.moreau")
        url = reverse("colleur_depotcopie", args=[self.devoir.pk, self.eleve.pk])
        self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.get(reverse("depot_copies", args=[self.devoir.pk])).status_code, 404)
        prof = self.client_de(COLLEUR)
        self.assertEqual(prof.get(url).status_code, 200)
        # élève d'une autre classe que celle du devoir
        url_autre = reverse("colleur_depotcopie", args=[self.devoir.pk, self.eleve_mpstar.pk])
        self.assertEqual(prof.get(url_autre).status_code, 404)

    def test_planches_d_un_autre_colleur(self):
        client = self.client_de("a.moreau")
        for nom in ("colleur_planche_suppr", "colleur_planche_vide"):
            self.assertEqual(client.get(reverse(nom, args=[self.planche.pk])).status_code, 404)
        self.assertTrue(Planche.objects.filter(pk=self.planche.pk).exists())

    def test_modif_planche_sans_connexion(self):
        reponse = Client().get(reverse("colleur_planche_modif", args=[self.planche.pk]))
        self.assertEqual(reponse.status_code, 302)  # renvoi vers la connexion, plus d'erreur 500

    def test_eleve_depot_devoir_autre_classe(self):
        client = self.client_de(self.eleve.user.username)
        self.assertEqual(client.get(reverse("depot_copie", args=[self.devoir_mpstar.pk])).status_code, 404)
        self.assertEqual(client.get(reverse("depot_copie", args=[self.devoir.pk])).status_code, 200)


class AppMobileTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        config = Config.objects.get_config()
        config.app_mobile = True
        config.save()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.mpstar = Classe.objects.exclude(pk=cls.mpsi.pk).get()

    def test_modifier_la_note_d_un_autre_colleur(self):
        note = Note.objects.exclude(colleur__user__username=COLLEUR).filter(classe=self.mpsi).first()
        ancienne = note.note
        self.connecter(COLLEUR)
        reponse = self.client.post(reverse("add_single_grade_app_mobile"), {
            "pk": note.pk, "draft_id": 0, "week": note.semaine.numero, "day": note.jour, "hour": note.heure,
            "student": note.eleve.pk, "catchup": "false", "date": 0, "grade": 0, "comment": "",
            "subject": note.matiere.pk, "classe": self.mpsi.pk})
        self.assertEqual(reponse.status_code, 404)
        note.refresh_from_db()
        self.assertEqual(note.note, ancienne)

    def test_eleve_ecrit_hors_de_sa_classe(self):
        eleve = Eleve.objects.filter(classe=self.mpsi).first()
        autre = Eleve.objects.filter(classe=self.mpstar).first()
        camarade = Eleve.objects.filter(classe=self.mpsi).exclude(pk=eleve.pk).first()
        self.connecter(eleve.user.username)
        reponse = self.client.post(reverse("add_message_app_mobile"), {
            "title": "Test", "body": "Bonjour",
            "recipients": "1-{}-0_1-{}-0".format(autre.pk, camarade.pk)})
        self.assertEqual(reponse.status_code, 200)
        message = Message.objects.get(titre="Test", auteur=eleve.user)
        self.assertEqual(list(message.messagerecu.values_list("user", flat=True)), [camarade.user.pk])

    def test_session_mobile_longue(self):
        eleve = Eleve.objects.filter(classe=self.mpsi).first()
        reponse = self.client.post(reverse("connect_app_mobile"), {
            "username": eleve.user.username, "password": self.mot_de_passe(eleve.user.username)})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def mot_de_passe(self, username):
        from .outils import MOTS_DE_PASSE, MOT_DE_PASSE_DEMO
        return MOTS_DE_PASSE.get(username, MOT_DE_PASSE_DEMO)


class FichiersEtReglagesTests(TestAvecDonnees):

    def test_piece_jointe_html_renommee(self):
        """Un fichier .html annoncé comme texte ne doit pas être servi comme une page du site."""
        mpsi = Classe.objects.get(nom="MPSI")
        eleve = Eleve.objects.filter(classe=mpsi).first()
        self.connecter(COLLEUR)
        fichier = SimpleUploadedFile("piege.html", b"<script>alert(1)</script>", content_type="text/plain")
        with self.settings(MEDIA_ROOT=self.dossier_temporaire()):
            reponse = self.client.post(reverse("ecrire"), {
                "titre": "Avec PJ", "corps": "x", "pj": fichier,
                "destinataires": ["u:{}".format(eleve.user.pk)]})
            self.assertEqual(reponse.status_code, 302)
            nom = Message.objects.get(titre="Avec PJ").pj.name
        self.assertTrue(nom.startswith("pj/pj") and nom.endswith(".bin"), nom)

    def dossier_temporaire(self):
        import shutil
        import tempfile
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        return dossier

    def test_session_web_courte(self):
        self.connecter(COLLEUR)
        self.assertEqual(self.client.session.get_expiry_age(), settings.DUREE_SESSION_WEB)
        self.assertContains(self.client.get(reverse("deconnexion"), follow=True), 'name="rester_connecte"')

    def connecter_en_restant(self, username, adresse="/"):
        from .outils import MOTS_DE_PASSE, MOT_DE_PASSE_DEMO
        return self.client.post(adresse, {"username": username, "rester_connecte": "on",
                                          "password": MOTS_DE_PASSE.get(username, MOT_DE_PASSE_DEMO)})

    def test_rester_connecte(self):
        """Case « Rester connecté » : session de DUREE_SESSION_LONGUE, renouvelée une fois par jour."""
        from django.contrib.sessions.models import Session
        from accueil.securite import RESTER_CONNECTE
        self.assertEqual(self.connecter_en_restant(COLLEUR).status_code, 302)
        session = self.client.session
        self.assertEqual(session.get_expiry_age(), settings.DUREE_SESSION_LONGUE)
        self.assertEqual(session[RESTER_CONNECTE], date.today().isoformat())
        # le lendemain, la première visite repousse l'expiration
        session[RESTER_CONNECTE] = (date.today() - timedelta(days=1)).isoformat()
        session.save()
        avant = Session.objects.get(session_key=session.session_key).expire_date
        self.assertEqual(self.client.get(reverse("action_colleur")).status_code, 200)
        self.assertEqual(self.client.session[RESTER_CONNECTE], date.today().isoformat())
        self.assertGreater(Session.objects.get(session_key=session.session_key).expire_date, avant)
        # pages de connexion par rôle (anciennes adresses) : même case
        eleve = Eleve.objects.filter(classe__nom="MPSI").first()
        self.client.logout()
        self.assertEqual(self.connecter_en_restant(eleve.user.username, reverse("login_eleve")).status_code, 302)
        self.assertEqual(self.client.session.get_expiry_age(), settings.DUREE_SESSION_LONGUE)

    def test_rester_connecte_refuse_a_l_administrateur(self):
        self.assertEqual(self.connecter_en_restant("admin").status_code, 302)
        self.assertEqual(self.client.session.get_expiry_age(), settings.DUREE_SESSION_WEB)
        self.assertNotIn("rester_connecte", self.client.session)

    def test_rester_connecte_desactive(self):
        with override_settings(DUREE_SESSION_LONGUE=0):
            self.assertNotContains(self.client.get("/"), 'name="rester_connecte"')
            self.connecter_en_restant(COLLEUR)
            self.assertEqual(self.client.session.get_expiry_age(), settings.DUREE_SESSION_WEB)

    def test_entetes_securite(self):
        reponse = self.client.get("/")
        self.assertEqual(reponse["X-Content-Type-Options"], "nosniff")
        self.assertEqual(reponse["X-Frame-Options"], "DENY")
        self.assertEqual(reponse["Referrer-Policy"], "same-origin")

    def test_controles_deploiement(self):
        with override_settings(SECRET_KEY=config_default.SECRET_KEY, HTTPS=False):
            ids = {erreur.id for erreur in verifier_deploiement(None)}
        self.assertIn("ecolle.W001", ids)
        self.assertIn("ecolle.W002", ids)
        # les mots de passe admin / secrétariat sont changés par tests/outils.py
        self.assertNotIn("ecolle.W003", ids)
        admin = User.objects.get(username="admin")
        admin.set_password(config_default.DEFAULT_ADMIN_PASSWD)
        admin.save()
        self.assertIn("ecolle.W003", {erreur.id for erreur in verifier_deploiement(None)})


class ModePartageTests(SimpleTestCase):
    """Mode « partage » du lanceur (outils/lanceur.py --partage) : les visites du tunnel Cloudflare
    arrivent de 127.0.0.1 ; le middleware leur rend leur vraie adresse pour le filtre IP."""

    def test_adresse_du_visiteur(self):
        vues = []
        middleware = AdresseTunnelMiddleware(lambda requete: vues.append(requete.META["REMOTE_ADDR"]))
        fabrique = RequestFactory()
        middleware(fabrique.get("/", REMOTE_ADDR="127.0.0.1", HTTP_CF_CONNECTING_IP="203.0.113.7"))
        middleware(fabrique.get("/", REMOTE_ADDR="127.0.0.1"))  # poste local : inchangé
        self.assertEqual(vues, ["203.0.113.7", "127.0.0.1"])

    def test_inactif_hors_partage(self):
        self.assertFalse(settings.PARTAGE)
        self.assertNotIn("accueil.securite.AdresseTunnelMiddleware", settings.MIDDLEWARE)
