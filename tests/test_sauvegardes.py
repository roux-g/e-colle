"""Sauvegardes et restauration (lot 5f) : accueil/sauvegardes.py, page de l'administrateur
(administrateur/sauvegardes.py), commandes `backup` et `restore`.

Chaque test travaille dans des dossiers temporaires (BACKUP_ROOT, MEDIA_ROOT) : ni backup/ ni
media/ ne sont touchés."""
import bz2
import io
import json
import os
import shutil
import tarfile
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from accueil import sauvegardes
from accueil.models import Note, User

from .outils import ADMIN, COLLEUR, TestAvecDonnees


def open_ascii(chemin, mode="r", *args, **kwargs):
    """open() d'un serveur Apache en LANG=C : sans encodage précisé, c'est l'ASCII."""
    if "b" not in mode and len(args) < 2:
        kwargs.setdefault("encoding", "ascii")
    return open(chemin, mode, *args, **kwargs)


class SauvegardesTests(TestAvecDonnees):

    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="ecolle-tests-")
        self.backup = os.path.join(self.dossier, "backup")
        self.media = os.path.join(self.dossier, "media")
        os.makedirs(os.path.join(self.media, "photos"))
        with open(os.path.join(self.media, "photos", ".gitignore"), "w") as f:
            f.write("*\n")
        self.ecrire_media("photos/ancienne.jpg", b"ancienne")
        self.reglages = override_settings(BACKUP_ROOT=self.backup, MEDIA_ROOT=self.media, GESTION_ADMIN_BDD=True)
        self.reglages.enable()
        self.connecter(ADMIN)

    def tearDown(self):
        self.reglages.disable()
        shutil.rmtree(self.dossier, ignore_errors=True)

    # ---------- outils ----------

    def ecrire_media(self, chemin, contenu):
        complet = os.path.join(self.media, *chemin.split("/"))
        os.makedirs(os.path.dirname(complet), exist_ok=True)
        with open(complet, "wb") as f:
            f.write(contenu)

    def fichiers_media(self):
        trouves = set()
        for dossier, _, fichiers in os.walk(self.media):
            for nom in fichiers:
                if nom != ".gitignore":
                    trouves.add(os.path.relpath(os.path.join(dossier, nom), self.media).replace(os.sep, "/"))
        return trouves

    def contenu_dossier(self):
        if not os.path.isdir(self.backup):
            return []
        return sorted(f for f in os.listdir(self.backup) if f != sauvegardes.FICHIER_REGLAGES)

    def ecrire_base(self, nom, texte, double=False):
        donnees = texte.encode("utf-8")
        if double:  # format de la version d'origine
            donnees = bz2.compress(donnees)
        with bz2.open(os.path.join(self.backup, nom), "wb") as f:
            f.write(donnees)

    # ---------- création ----------

    def test_creation_base_et_fichiers(self):
        reponse = self.client.post(reverse("creer_sauvegarde"), {"fichiers": "on"})
        self.assertRedirects(reponse, reverse("gestion_sauvebdd"), fetch_redirect_response=False)
        [s] = sauvegardes.liste_sauvegardes()
        self.assertTrue(s.heure_connue)
        self.assertTrue(s.a_fichiers)
        self.assertEqual(self.contenu_dossier(), sorted([s.nom_base, s.nom_fichiers, "ecolle_{}.info.json".format(s.ident)]))
        # une seule compression, JSON en UTF-8 (accents des données de démonstration)
        with bz2.open(s.chemin_base) as f:
            objets = json.loads(f.read().decode("utf-8"))
        self.assertTrue(any(o["model"] == "accueil.note" for o in objets))
        self.assertFalse(any(o["model"].startswith(("auth.", "sessions.", "contenttypes.")) for o in objets))
        with tarfile.open(s.chemin_fichiers) as archive:
            self.assertEqual(archive.getnames(), ["photos/ancienne.jpg"])
        self.assertEqual(s.info["origine"], "manuelle")
        self.assertEqual(s.info["resume"]["notes"], Note.objects.count())
        self.assertIn("accueil.0001_initial", s.info["migrations"])
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "Sauvegarde effectuée")

    def test_creation_serveur_en_ascii(self):
        # le bug d'origine : dumpdata écrivait son fichier dans l'encodage par défaut du serveur
        with mock.patch("django.core.management.commands.dumpdata.open", open_ascii, create=True):
            sauvegarde = sauvegardes.creer_sauvegarde()
        self.assertIn("é", sauvegardes.lire_base(sauvegarde.chemin_base))

    def test_creation_sans_fichiers_et_get(self):
        self.client.get(reverse("creer_sauvegarde"))
        self.assertEqual(self.contenu_dossier(), [])
        self.client.post(reverse("creer_sauvegarde"))
        [s] = sauvegardes.liste_sauvegardes()
        self.assertFalse(s.a_fichiers)

    def test_echec_ne_laisse_rien(self):
        with mock.patch("accueil.sauvegardes.call_command", side_effect=RuntimeError("disque plein")):
            self.client.post(reverse("creer_sauvegarde"))
        self.assertEqual(self.contenu_dossier(), [])
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "disque plein")

    def test_restes_supprimes(self):
        os.makedirs(self.backup)
        vieux = os.path.join(self.backup, ".restauration-ancienne")
        os.makedirs(vieux)
        for nom in ("ecolle.json", "e-colle.json", "ecolle_2025-01-01.json.bz2.partiel", "recent.partiel"):
            with open(os.path.join(self.backup, nom), "w") as f:
                f.write("[]")
        il_y_a_2_h = os.path.getmtime(vieux) - 7200
        for chemin in (vieux, os.path.join(self.backup, "ecolle_2025-01-01.json.bz2.partiel")):
            os.utime(chemin, (il_y_a_2_h, il_y_a_2_h))
        self.client.post(reverse("creer_sauvegarde"))
        restes = [f for f in self.contenu_dossier() if not f.startswith("ecolle_20") or f.endswith(".partiel")]
        self.assertEqual(restes, ["recent.partiel"])  # peut-être une opération en cours : gardé
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "e-colle.json, ecolle.json")

    def test_commande_backup(self):
        call_command("backup", "--media", stdout=io.StringIO())
        [s] = sauvegardes.liste_sauvegardes()
        self.assertTrue(s.a_fichiers)
        self.assertEqual(s.info["origine"], "commande")

    # ---------- liste, téléchargement, suppression ----------

    def test_page_et_droits(self):
        sauvegardes.creer_sauvegarde(fichiers=True)
        self.ecrire_base("ecolle_2025-06-30.json.bz2", "[]", double=True)  # ancien nom, ancien format
        with open(os.path.join(self.backup, "notes-perso.bz2"), "wb") as f:  # fichier étranger : ignoré
            f.write(b"x")
        reponse = self.client.get(reverse("gestion_sauvebdd"))
        self.assertPageEntiere(reponse, "Nouvelle sauvegarde", "Importer une sauvegarde", "Garder seulement les",
                               "lundi 30 juin 2025", "inconnue", "sauvegardes.js")
        self.assertNotContains(reponse, "tableausimple")
        with override_settings(GESTION_ADMIN_BDD=False):
            self.assertEqual(self.client.get(reverse("gestion_sauvebdd")).status_code, 403)
        self.client.logout()
        self.connecter(COLLEUR)
        self.assertEqual(self.client.get(reverse("gestion_sauvebdd")).status_code, 302)

    def test_telechargement(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        for quoi, chemin in (("base", s.chemin_base), ("fichiers", s.chemin_fichiers)):
            reponse = self.client.get(reverse("telecharger_sauvegarde", args=[s.ident, quoi]))
            self.assertIn("attachment", reponse["Content-Disposition"])
            self.assertIn(os.path.basename(chemin), reponse["Content-Disposition"])
            with open(chemin, "rb") as f:
                self.assertEqual(b"".join(reponse.streaming_content), f.read())
        self.assertEqual(self.client.get(reverse("telecharger_sauvegarde", args=["2000-01-01", "base"])).status_code, 404)

    def test_suppression(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        url = reverse("supprimer_sauvegarde", args=[s.ident])
        self.client.get(url)
        self.assertEqual(len(self.contenu_dossier()), 3)
        reponse = self.client.post(url)
        self.assertRedirects(reponse, reverse("gestion_sauvebdd"), fetch_redirect_response=False)
        self.assertEqual(self.contenu_dossier(), [])  # base, fichiers et informations

    def test_anciennes_adresses(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        self.ecrire_base("ecolle_2025-06-30.json.bz2", "[]")
        avant = self.contenu_dossier()
        for url in ("/administrateur/action/sauvegarde_bdd/1", "/administrateur/action/suppr_sauvegarde/2025-06-30",
                    "/administrateur/action/restaure_sauvegarde_confirm/2025-06-30/2"):
            self.assertRedirects(self.client.get(url), reverse("gestion_sauvebdd"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/administrateur/action/restaure_sauvegarde/2025-06-30"),
                             reverse("restaurer_sauvegarde", args=["2025-06-30"]), fetch_redirect_response=False)
        self.assertEqual(self.contenu_dossier(), avant)
        self.assertEqual(self.fichiers_media(), {"photos/ancienne.jpg"})
        self.assertTrue(os.path.isfile(s.chemin_base))

    # ---------- restauration ----------

    def test_restauration_complete(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        nb_notes = Note.objects.count()
        Note.objects.filter(pk__in=list(Note.objects.values_list('pk', flat=True)[:5])).delete()
        User.objects.filter(username=ADMIN).update(first_name="Changé")
        self.ecrire_media("photos/nouvelle.jpg", b"nouvelle")
        os.remove(os.path.join(self.media, "photos", "ancienne.jpg"))
        session = self.client.session.session_key

        self.assertContains(self.client.get(reverse("restaurer_sauvegarde", args=[s.ident])), "Ce qui va se passer")
        reponse = self.client.post(reverse("restaurer_sauvegarde", args=[s.ident]), {"fichiers": "remplacer"})
        self.assertRedirects(reponse, reverse("gestion_sauvebdd"), fetch_redirect_response=False)

        self.assertEqual(Note.objects.count(), nb_notes)
        self.assertEqual(User.objects.get(username=ADMIN).first_name, "")
        self.assertEqual(self.fichiers_media(), {"photos/ancienne.jpg"})
        self.assertTrue(os.path.isfile(os.path.join(self.media, "photos", ".gitignore")))
        # sauvegarde de sécurité de l'état précédent, avec les fichiers d'alors
        securite = sauvegardes.liste_sauvegardes()[0]
        self.assertEqual(securite.info["origine"], "securite")
        with tarfile.open(securite.chemin_fichiers) as archive:
            self.assertEqual(archive.getnames(), ["photos/nouvelle.jpg"])
        # l'administrateur reste connecté et voit le résultat
        self.assertEqual(self.client.session.session_key, session)
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "restaurée")

    def test_restauration_fusion_et_sans_fichiers(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        self.ecrire_media("photos/nouvelle.jpg", b"nouvelle")
        self.ecrire_media("photos/ancienne.jpg", b"modifiee")
        sauvegardes.restaurer(s, fichiers=sauvegardes.FICHIERS_FUSIONNER)
        self.assertEqual(self.fichiers_media(), {"photos/ancienne.jpg", "photos/nouvelle.jpg"})
        with open(os.path.join(self.media, "photos", "ancienne.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"ancienne")
        self.ecrire_media("photos/ancienne.jpg", b"modifiee")
        sauvegardes.restaurer(s)  # fichiers non touchés
        with open(os.path.join(self.media, "photos", "ancienne.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"modifiee")

    def test_echec_au_chargement_base_intacte(self):
        s = sauvegardes.creer_sauvegarde()
        texte = sauvegardes.lire_base(s.chemin_base)
        objets = json.loads(texte)
        note = next(o for o in objets if o["model"] == "accueil.note")
        note["fields"]["eleve"] = 999999  # élève inexistant : refusé seulement au chargement
        self.ecrire_base("ecolle_2025-06-30.json.bz2", json.dumps(objets))
        nb_notes, nb_users = Note.objects.count(), User.objects.count()
        reponse = self.client.post(reverse("restaurer_sauvegarde", args=["2025-06-30"]))
        self.assertRedirects(reponse, reverse("restaurer_sauvegarde", args=["2025-06-30"]), fetch_redirect_response=False)
        self.assertEqual((Note.objects.count(), User.objects.count()), (nb_notes, nb_users))
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "La base n&#x27;a pas été modifiée")

    def test_sauvegarde_incompatible_refusee_avant_tout(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        objets = json.loads(sauvegardes.lire_base(s.chemin_base))
        futur = json.loads(json.dumps(objets))
        futur[0]["fields"]["champ_futur"] = 1
        self.ecrire_base("ecolle_2025-06-30.json.bz2", json.dumps(futur))
        shutil.copy(s.chemin_fichiers, os.path.join(self.backup, "ecolle-media_2025-06-30.tar.xz"))
        avant = self.contenu_dossier()
        self.client.post(reverse("restaurer_sauvegarde", args=["2025-06-30"]), {"fichiers": "remplacer"})
        self.assertEqual(self.contenu_dossier(), avant)  # pas même de sauvegarde de sécurité
        self.assertEqual(self.fichiers_media(), {"photos/ancienne.jpg"})
        # sans le compte administrateur : refusée aussi
        self.ecrire_base("ecolle_2025-07-01.json.bz2", json.dumps(
            [o for o in objets if not (o["model"] == "accueil.user" and o["fields"]["username"] == ADMIN)]))
        with self.assertRaisesMessage(sauvegardes.ErreurSauvegarde, "compte administrateur"):
            sauvegardes.restaurer(sauvegardes.trouver("2025-07-01"))

    def test_ancien_format(self):
        s = sauvegardes.creer_sauvegarde()
        self.ecrire_base("ecolle_2025-06-30.json.bz2", sauvegardes.lire_base(s.chemin_base), double=True)
        Note.objects.all().delete()
        sauvegardes.restaurer(sauvegardes.trouver("2025-06-30"))
        self.assertEqual(Note.objects.count(), s.info["resume"]["notes"])

    def test_archive_piegee_refusee(self):
        s = sauvegardes.creer_sauvegarde()
        with tarfile.open(s.chemin_fichiers, "w:xz") as archive:
            info = tarfile.TarInfo("../dehors.txt")
            info.size = 1
            archive.addfile(info, io.BytesIO(b"x"))
        s = sauvegardes.trouver(s.ident)
        with self.assertRaisesMessage(sauvegardes.ErreurSauvegarde, "refusé"):
            sauvegardes.restaurer(s, fichiers=sauvegardes.FICHIERS_REMPLACER)
        self.assertFalse(os.path.exists(os.path.join(self.dossier, "dehors.txt")))
        self.assertEqual(self.fichiers_media(), {"photos/ancienne.jpg"})

    def test_commande_restore(self):
        sauvegardes.creer_sauvegarde()
        Note.objects.filter(pk__in=list(Note.objects.values_list('pk', flat=True)[:3])).delete()
        with mock.patch("builtins.input", side_effect=["1"]):
            call_command("restore", stdout=io.StringIO())
        self.assertEqual(Note.objects.count(), sauvegardes.liste_sauvegardes()[1].info["resume"]["notes"])

    # ---------- import ----------

    def test_import(self):
        s = sauvegardes.creer_sauvegarde(fichiers=True)
        with open(s.chemin_base, "rb") as f:
            base = SimpleUploadedFile("ecolle_2026-01-01.json.bz2", f.read())
        with open(s.chemin_fichiers, "rb") as f:
            media = SimpleUploadedFile("ecolle-media_2026-01-01.tar.xz", f.read())
        sauvegardes.supprimer(s.ident)
        reponse = self.client.post(reverse("importer_sauvegarde"), {"base": base, "fichiers": media})
        self.assertRedirects(reponse, reverse("gestion_sauvebdd"), fetch_redirect_response=False)
        [importee] = sauvegardes.liste_sauvegardes()
        self.assertTrue(importee.a_fichiers)
        self.assertEqual((importee.info["origine"], importee.info["nom_origine"]), ("importee", "ecolle_2026-01-01.json.bz2"))
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "Importée")

    def test_import_json_non_compresse(self):
        s = sauvegardes.creer_sauvegarde()
        texte = sauvegardes.lire_base(s.chemin_base)
        sauvegardes.supprimer(s.ident)
        self.client.post(reverse("importer_sauvegarde"), {"base": SimpleUploadedFile("sauvegarde.json", texte.encode())})
        [importee] = sauvegardes.liste_sauvegardes()
        self.assertEqual(sauvegardes.lire_base(importee.chemin_base), texte)

    def test_import_refuse(self):
        for nom, contenu in (("ecolle.json.bz2", b"pas du bz2"), ("photo.jpg", b"x"),
                             ("ecolle.json.bz2", bz2.compress(b'{"pas": "une liste"}'))):
            reponse = self.client.post(reverse("importer_sauvegarde"), {"base": SimpleUploadedFile(nom, contenu)})
            self.assertEqual(reponse.status_code, 400)
            self.assertContains(reponse, "is-invalid", status_code=400)
        self.assertEqual(self.contenu_dossier(), [])

    # ---------- conservation ----------

    def test_conservation(self):
        self.assertEqual(sauvegardes.reglages(), {"limiter": True, "nombre": 10})
        self.client.post(reverse("conservation_sauvegardes"), {"limiter": "on", "nombre": "2"})
        self.assertEqual(sauvegardes.reglages(), {"limiter": True, "nombre": 2})
        self.ecrire_base("ecolle_2025-06-30.json.bz2", "[]")
        self.ecrire_base("ecolle_2025-07-01.json.bz2", "[]")
        self.assertContains(self.client.get(reverse("gestion_sauvebdd")), "supprimera la plus ancienne")
        self.client.post(reverse("creer_sauvegarde"))
        self.assertEqual([s.ident for s in sauvegardes.liste_sauvegardes()][1:], ["2025-07-01"])
        # désactivée : tout est gardé
        self.client.post(reverse("conservation_sauvegardes"), {"nombre": "2"})
        self.client.post(reverse("creer_sauvegarde"))
        self.assertEqual(len(sauvegardes.liste_sauvegardes()), 3)
        # valeur invalide : réglage inchangé
        self.client.post(reverse("conservation_sauvegardes"), {"limiter": "on", "nombre": "0"})
        self.assertEqual(sauvegardes.reglages(), {"limiter": False, "nombre": 2})

    def test_conservation_garde_la_sauvegarde_restauree(self):
        sauvegardes.enregistrer_reglages(True, 1)
        self.ecrire_base("ecolle_2025-06-30.json.bz2", sauvegardes.lire_base(sauvegardes.creer_sauvegarde().chemin_base))
        for s in sauvegardes.liste_sauvegardes():
            if s.ident != "2025-06-30":
                sauvegardes.supprimer(s.ident)
        resultat = sauvegardes.restaurer(sauvegardes.trouver("2025-06-30"))
        self.assertEqual({s.ident for s in sauvegardes.liste_sauvegardes()}, {"2025-06-30", resultat["securite"].ident})
