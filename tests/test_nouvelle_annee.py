"""Nouvelle année : accueil/nouvelle_annee.py, page de l'administrateur
(administrateur/nouvelle_annee.py) et commande `nouvelle_annee`.

Chaque test travaille dans des dossiers temporaires (BACKUP_ROOT, MEDIA_ROOT) : ni backup/ ni media/
ne sont touchés."""
import os
import shutil
import tempfile
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.apps import apps
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse

from accueil import nouvelle_annee, sauvegardes
from accueil.models import (Classe, Colle, CollePrevue, Colleur, Eleve, Groupe, JourFerie, Matiere, MatiereECTS,
                            Message, Note, NoteECTS, Prof, Semaine, User)

from .outils import ADMIN, COLLEUR, ELEVE, TestAvecDonnees


class ClassementTests(SimpleTestCase):
    """Garde-fou pour les futurs modèles : effacé, conservé, ou au choix (groupes)."""

    def test_tous_les_modeles_sont_classes(self):
        classes = nouvelle_annee.EFFACES + nouvelle_annee.CONSERVES + [Groupe]
        self.assertEqual(len(classes), len(set(classes)), "modèle classé deux fois")
        self.assertEqual(
            set(apps.get_app_config("accueil").get_models()), set(classes),
            "Ranger le nouveau modèle dans RUBRIQUES ou CONSERVES (accueil/nouvelle_annee.py).")

    def test_aucun_modele_conserve_ne_depend_d_un_modele_efface(self):
        # sinon PostgreSQL refuserait de vider la table, et des lignes perdraient leur référence
        tables = set(nouvelle_annee.tables_a_vider())
        for modele in apps.get_models(include_auto_created=True):
            if modele._meta.db_table in tables:
                continue
            for champ in modele._meta.concrete_fields:
                if champ.is_relation:
                    self.assertNotIn(champ.related_model._meta.db_table, tables, "{}".format(champ))


class NouvelleAnneeTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        JourFerie.objects.create(nom="Armistice", date=date(2026, 11, 11))
        cls.mpsi = Classe.objects.get(nom="MPSI")
        matiere = MatiereECTS.objects.create(classe=cls.mpsi, nom="Maths", semestre1=10, semestre2=10)
        NoteECTS.objects.create(eleve=cls.mpsi.classeeleve.first(), matiere=matiere, semestre=1, note=0)
        prevue = CollePrevue.objects.create(
            colleur=Colleur.objects.get(user__username=COLLEUR), classe=cls.mpsi,
            matiere=Matiere.objects.filter(nom="mathématiques").first(), semaine=Semaine.objects.first(),
            jour=1, heure=900)
        prevue.eleves.add(cls.mpsi.classeeleve.first())

    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="ecolle-tests-")
        self.media = os.path.join(self.dossier, "media")
        for chemin in ("photos/p.jpg", "photos/.gitignore", "pj/piece.pdf", "pj/.gitignore", "devoir/sous/copie.pdf"):
            complet = os.path.join(self.media, *chemin.split("/"))
            os.makedirs(os.path.dirname(complet), exist_ok=True)
            with open(complet, "wb") as f:
                f.write(b"contenu")
        self.reglages = override_settings(BACKUP_ROOT=os.path.join(self.dossier, "backup"), MEDIA_ROOT=self.media,
                                          GESTION_ADMIN_BDD=True)
        self.reglages.enable()
        self.adresse = reverse("gestion_nouvelle_annee")
        self.connecter(ADMIN)

    def tearDown(self):
        self.reglages.disable()
        shutil.rmtree(self.dossier, ignore_errors=True)

    def fichiers(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.media).replace(os.sep, "/")
                      for d, _, noms in os.walk(self.media) for f in noms)

    def lancer(self, **champs):
        return self.client.post(self.adresse, {"confirmation": "EFFACER", "groupes": "on", "fichiers": "on", **champs})

    def conserves(self):
        return {m.__name__: m.objects.count() for m in nouvelle_annee.CONSERVES}

    def assertRienEfface(self):
        self.assertTrue(Note.objects.exists())
        self.assertTrue(Semaine.objects.exists())
        self.assertIn("pj/piece.pdf", self.fichiers())

    # ---------- remise à zéro ----------

    def test_remise_a_zero(self):
        avant, notes = self.conserves(), Note.objects.count()
        autre = Client()
        self.connecter(COLLEUR, client=autre)
        reponse = self.lancer()
        self.assertRedirects(reponse, self.adresse, fetch_redirect_response=False)
        for modele in nouvelle_annee.EFFACES:
            self.assertFalse(modele.objects.exists(), modele.__name__)
        self.assertFalse(CollePrevue.eleves.through.objects.exists())
        self.assertEqual(self.conserves(), avant)
        connection.check_constraints()
        self.assertFalse(Groupe.objects.exists())
        self.assertFalse(Eleve.objects.exclude(groupe=None, groupe2=None).exists())
        self.assertEqual(self.fichiers(), ["photos/.gitignore", "photos/p.jpg", "pj/.gitignore"])
        # sauvegarde complète de l'année écoulée
        [s] = sauvegardes.liste_sauvegardes()
        self.assertEqual((s.info["origine"], s.info["resume"]["notes"], s.a_fichiers), ("nouvelle_annee", notes, True))
        # l'administrateur reste connecté, pas les autres
        self.assertEqual(Session.objects.count(), 1)
        self.assertContains(self.client.get(self.adresse), "Remise à zéro terminée")
        self.assertEqual(autre.get(reverse("action_colleur")).status_code, 302)
        page = self.client.get(self.adresse)
        self.assertContains(page, "Il n'y a plus rien à effacer", html=False)
        self.assertNotContains(page, 'name="confirmation"')
        self.assertContains(page, reverse("telecharger_sauvegarde", args=[s.ident, "fichiers"]))
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "Avant nouvelle année")

    def test_la_sauvegarde_permet_de_revenir_en_arriere(self):
        notes, groupes = Note.objects.count(), Groupe.objects.count()
        self.lancer()
        [s] = sauvegardes.liste_sauvegardes()
        sauvegardes.restaurer(s, fichiers=sauvegardes.FICHIERS_REMPLACER)
        self.assertEqual((Note.objects.count(), Groupe.objects.count()), (notes, groupes))
        self.assertIn("devoir/sous/copie.pdf", self.fichiers())

    def test_garder_les_groupes_et_sauvegarde_sans_fichiers(self):
        groupes = Groupe.objects.count()
        avec_groupe = Eleve.objects.exclude(groupe=None).count()
        self.client.post(self.adresse, {"confirmation": " effacer "})
        self.assertFalse(Note.objects.exists())
        self.assertEqual((Groupe.objects.count(), Eleve.objects.exclude(groupe=None).count()), (groupes, avec_groupe))
        self.assertFalse(sauvegardes.liste_sauvegardes()[0].a_fichiers)
        self.assertNotIn("pj/piece.pdf", self.fichiers())
        # les groupes restent effaçables ensuite
        self.assertContains(self.client.get(self.adresse), 'name="confirmation"')

    def test_un_eleve_parti_peut_etre_supprime_ensuite(self):
        eleve = User.objects.get(username=ELEVE).eleve
        self.client.post(reverse("suppr_eleve", args=[eleve.pk]))
        self.assertTrue(Eleve.objects.filter(pk=eleve.pk).exists())
        self.lancer()
        self.client.post(reverse("suppr_eleve", args=[eleve.pk]))
        self.assertFalse(Eleve.objects.filter(pk=eleve.pk).exists())

    # ---------- rien n'est effacé ----------

    def test_mauvais_mot(self):
        for mot in ("", "oui"):
            reponse = self.lancer(confirmation=mot)
            self.assertContains(reponse, "ecopiez", status_code=400)
        self.assertRienEfface()
        self.assertEqual(sauvegardes.liste_sauvegardes(), [])

    def test_lien_simple_sans_effet(self):
        self.assertRedirects(self.client.get(reverse("gestion_nouvelle_annee_confirm")), self.adresse)
        self.assertRienEfface()

    def test_echec_de_la_sauvegarde(self):
        with mock.patch("accueil.sauvegardes._sauver_base", side_effect=OSError("disque plein")), \
                self.assertLogs("accueil.nouvelle_annee", "ERROR"):
            self.lancer()
        self.assertContains(self.client.get(self.adresse), "rien n&#x27;a été effacé")
        self.assertRienEfface()

    def test_echec_en_cours_de_route_tout_est_annule(self):
        colles = Colle.objects.count()
        with mock.patch("accueil.nouvelle_annee.Groupe.objects.all", side_effect=RuntimeError("panne")), \
                self.assertLogs("accueil.nouvelle_annee", "ERROR"), self.assertRaises(nouvelle_annee.ErreurNouvelleAnnee):
            nouvelle_annee.reinitialiser(groupes=True)
        self.assertEqual(Colle.objects.count(), colles)
        self.assertTrue(Eleve.objects.exclude(groupe=None).exists())
        self.assertRienEfface()

    def test_droits(self):
        with override_settings(GESTION_ADMIN_BDD=False):
            self.assertEqual(self.client.get(self.adresse).status_code, 403)
            self.assertEqual(self.lancer().status_code, 403)
        client = Client()
        for _ in range(2):  # anonyme, puis colleur
            reponse = client.post(self.adresse, {"confirmation": "EFFACER"})
            self.assertRedirects(reponse, "{}?next={}".format(reverse("login_admin"), self.adresse),
                                 fetch_redirect_response=False)
            self.connecter(COLLEUR, client=client)
        self.assertRienEfface()

    def test_fichier_impossible_a_supprimer(self):
        vrai = os.remove

        def refus(chemin):
            if chemin.endswith("piece.pdf"):
                raise OSError("fichier ouvert")
            vrai(chemin)
        with mock.patch("accueil.nouvelle_annee.os.remove", refus), self.assertLogs("accueil.nouvelle_annee", "WARNING"):
            self.lancer()
        self.assertContains(self.client.get(self.adresse), "pj/piece.pdf")
        self.assertFalse(Note.objects.exists())

    # ---------- page ----------

    def test_page(self):
        page = self.client.get(self.adresse)
        self.assertContains(page, "{} notes".format(Note.objects.count()))
        self.assertContains(page, "1 jour férié<")
        self.assertContains(page, "2 fichiers (")
        self.assertContains(page, "{}?classe={}".format(reverse("gestion_eleve"), self.mpsi.pk))
        self.assertContains(page, "{} semaines de colle, du".format(Semaine.objects.count()))

    def test_avertissement_annee_en_cours(self):
        texte = "Le calendrier des colles va jusqu"
        derniere = Semaine.objects.order_by("-lundi").first()
        derniere.lundi = date.today() + timedelta(days=400)
        derniere.save()
        self.assertContains(self.client.get(self.adresse), texte)
        Note.objects.all().delete()
        Colle.objects.all().delete()
        Semaine.objects.filter(lundi__gte=date.today()).delete()
        self.assertNotContains(self.client.get(self.adresse), texte)

    # ---------- commande ----------

    def test_commande(self):
        sortie = StringIO()
        with mock.patch("builtins.input", return_value="n"):
            call_command("nouvelle_annee", stdout=sortie)
        self.assertIn("Abandon", sortie.getvalue())
        self.assertRienEfface()
        with mock.patch("builtins.input", return_value="o"), mock.patch(
                "accueil.sauvegardes._sauver_base", side_effect=OSError("disque plein")), \
                self.assertLogs("accueil.nouvelle_annee", "ERROR"), self.assertRaises(CommandError):
            call_command("nouvelle_annee", stdout=sortie)
        self.assertRienEfface()
        with mock.patch("builtins.input", return_value="o"):
            call_command("nouvelle_annee", stdout=sortie)
        self.assertIn("Remise à zéro terminée", sortie.getvalue())
        self.assertFalse(Note.objects.exists() or Message.objects.exists())
        self.assertTrue(Groupe.objects.exists())  # sans --groupes
        self.assertTrue(Prof.objects.exists())
