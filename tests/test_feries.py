"""Page témoin des fondations de l'interface (lot 0), passée au modèle « liste + marge » du lot 5
(administrateur/gestion.py) : jours fériés (liste, ajout, modification et suppression avec htmx,
droits d'accès). Les autres pages de ce modèle sont testées dans test_admin_gestion."""
from datetime import date

from django.urls import reverse

from accueil.models import JourFerie

from .outils import ADMIN, COLLEUR, TestAvecDonnees
from .test_connexion import filtre_ip

LISTE = reverse("gestion_ferie")


class FeriesTests(TestAvecDonnees):

    def setUp(self):
        self.noel = JourFerie.objects.create(date=date(2030, 12, 25), nom="Noël")
        self.paques = JourFerie.objects.create(date=date(2030, 4, 22), nom="Lundi de Pâques")
        self.connecter(ADMIN)

    # ---------- affichage ----------

    def test_affichage(self):
        reponse = self.client.get(LISTE)
        self.assertPageEntiere(reponse, "Jours fériés", "Noël", "Lundi de Pâques", 'id="ferie-liste"',
                               'id="ferie-formulaire"', 'class="form-control"', 'type="date"')
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn('class="accueil"', contenu)
        self.assertNotIn("suppression.js", contenu)
        # la suppression passe par un formulaire POST avec confirmation, plus par un lien
        self.assertIn('data-ec-confirmer="Supprimer le jour férié « Noël » du 25 décembre 2030 ?"', contenu)
        self.assertNotIn('href="{}"'.format(reverse("suppr_ferie", args=(self.noel.pk,))), contenu)
        # ordre chronologique
        self.assertLess(contenu.index("Lundi de Pâques"), contenu.index("Noël"))

    def test_liste_vide(self):
        JourFerie.objects.all().delete()
        self.assertPageEntiere(self.client.get(LISTE), "Aucun jour férié pour l'instant")

    # ---------- ajout ----------

    def test_ajout_sans_htmx(self):
        reponse = self.client.post(LISTE, {"date": "2030-05-08", "nom": "Victoire 1945"})
        self.assertRedirects(reponse, LISTE, fetch_redirect_response=False)
        self.assertTrue(JourFerie.objects.filter(date=date(2030, 5, 8), nom="Victoire 1945").exists())
        self.assertIn("Jour férié ajouté : Victoire 1945", self.client.get(LISTE).content.decode())

    def test_ajout_htmx(self):
        reponse = self.post_htmx(LISTE, {"date": "2030-05-08", "nom": "Victoire 1945"})
        self.assertFragment(reponse, 'id="ferie-formulaire"', "Ajouter un jour férié", "autofocus")
        contenu = reponse.content.decode()
        # formulaire vidé, liste mise à jour hors bande avec la nouvelle ligne mise en évidence
        self.assertNotIn('value="Victoire 1945"', contenu)
        self.assertIn('id="ferie-liste" aria-label="Liste des jours fériés" hx-swap-oob="true"', contenu)
        self.assertIn('<tr class="ec-mis-a-jour">', contenu)
        self.assertNotification(reponse, "Jour férié ajouté : Victoire 1945 (mercredi 8 mai 2030)")
        self.assertEqual(JourFerie.objects.count(), 3)

    def test_ajout_refuse(self):
        # date déjà présente : formulaire renvoyé avec l'erreur sous le champ, rien d'enregistré
        reponse = self.post_htmx(LISTE, {"date": "2030-12-25", "nom": "Encore Noël"})
        self.assertFragment(reponse, "Ce jour est déjà dans la liste des jours fériés.", "is-invalid",
                            'value="Encore Noël"')
        self.assertNotIn("hx-swap-oob", reponse.content.decode())
        # champs manquants, sans htmx : page entière avec les erreurs
        reponse = self.client.post(LISTE, {"date": "", "nom": ""})
        self.assertPageEntiere(reponse, "Ce champ est obligatoire.", "invalid-feedback")
        self.assertEqual(JourFerie.objects.count(), 2)

    # ---------- modification ----------

    def test_modification(self):
        url = reverse("modif_ferie", args=(self.noel.pk,))
        # sans JavaScript : la page de la liste, avec le formulaire de modification dans la marge
        self.assertPageEntiere(self.client.get(url), "Modifier le jour férié « Noël (mercredi 25 décembre 2030) »",
                               'value="2030-12-25"', 'value="Noël"', 'id="ferie-liste"', "ec-en-modification")
        # avec htmx (crayon) : la carte de la marge seule, curseur dans le premier champ, bouton Annuler
        self.assertFragment(self.get_htmx(url), "Modifier le jour férié", "autofocus", "Annuler", 'hx-post="{}"'.format(url))
        self.assertFragment(self.get_htmx(LISTE), "Ajouter un jour férié")
        reponse = self.client.post(url, {"date": "2030-12-26", "nom": "Saint-Étienne"})
        self.assertRedirects(reponse, LISTE)
        self.noel.refresh_from_db()
        self.assertEqual((self.noel.date, self.noel.nom), (date(2030, 12, 26), "Saint-Étienne"))

    def test_modification_refusee(self):
        url = reverse("modif_ferie", args=(self.noel.pk,))
        reponse = self.client.post(url, {"date": "2030-04-22", "nom": "Doublon"})
        # le titre garde l'ancien nom, l'erreur est affichée sous le champ
        self.assertPageEntiere(reponse, "Noël (mercredi 25 décembre 2030)", "Ce jour est déjà dans la liste")
        self.noel.refresh_from_db()
        self.assertEqual(self.noel.nom, "Noël")
        self.assertEqual(self.client.get(reverse("modif_ferie", args=(9999,))).status_code, 404)

    # ---------- suppression ----------

    def test_suppression_par_lien_impossible(self):
        reponse = self.client.get(reverse("suppr_ferie", args=(self.noel.pk,)))
        self.assertRedirects(reponse, LISTE)
        self.assertTrue(JourFerie.objects.filter(pk=self.noel.pk).exists())

    def test_suppression_sans_htmx(self):
        reponse = self.client.post(reverse("suppr_ferie", args=(self.noel.pk,)))
        self.assertRedirects(reponse, LISTE, fetch_redirect_response=False)
        self.assertFalse(JourFerie.objects.filter(pk=self.noel.pk).exists())
        self.assertIn("Jour férié supprimé : Noël", self.client.get(LISTE).content.decode())

    def test_suppression_htmx(self):
        reponse = self.post_htmx(reverse("suppr_ferie", args=(self.noel.pk,)))
        self.assertFragment(reponse, 'id="ferie-liste"', "Lundi de Pâques")
        self.assertNotIn("Noël »", reponse.content.decode())
        self.assertNotification(reponse, "Jour férié supprimé : Noël (mercredi 25 décembre 2030)")
        self.assertFalse(JourFerie.objects.filter(pk=self.noel.pk).exists())

    def test_suppression_deja_faite(self):
        pk = self.noel.pk
        self.noel.delete()
        reponse = self.post_htmx(reverse("suppr_ferie", args=(pk,)))
        self.assertFragment(reponse, "Lundi de Pâques")
        self.assertNotification(reponse, "Le jour férié n&#x27;existe plus")
        self.assertIn("ec-toast-alerte", reponse.content.decode())

    # ---------- droits ----------

    def test_reserve_a_l_administrateur(self):
        self.client.logout()
        self.connecter(COLLEUR)
        connexion_admin = reverse("login_admin")
        for url in (LISTE, reverse("modif_ferie", args=(self.noel.pk,))):
            self.assertTrue(self.client.get(url)["Location"].startswith(connexion_admin))
        self.assertTrue(self.client.post(reverse("suppr_ferie", args=(self.noel.pk,)))["Location"].startswith(connexion_admin))
        # avec htmx : changement de page vers la connexion, rien n'est supprimé
        reponse = self.post_htmx(reverse("suppr_ferie", args=(self.noel.pk,)))
        self.assertTrue(reponse["HX-Redirect"].startswith(connexion_admin))
        self.assertEqual(JourFerie.objects.count(), 2)

    def test_filtre_ip(self):
        with filtre_ip(adresses=(r"^10\.0\.0\.1$",)):
            self.assertEqual(self.client.get(LISTE).status_code, 403)
            self.assertEqual(self.post_htmx(reverse("suppr_ferie", args=(self.noel.pk,))).status_code, 403)
        self.assertEqual(JourFerie.objects.count(), 2)
