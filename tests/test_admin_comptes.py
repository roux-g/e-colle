"""Listes des élèves et des colleurs de l'administrateur (lot 5b, administrateur/comptes.py) :
filtres, pagination, actions sur la sélection, suppressions en POST, pages RGPD."""
from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Groupe, Matiere, Note, User

from .outils import ADMIN, COLLEUR, TestAvecDonnees

ELEVES, COLLEURS = reverse("gestion_eleve"), reverse("gestion_colleur")


def creer_eleve(nom, classe, **champs):
    eleve = Eleve.objects.create(classe=classe, **champs)
    User.objects.create(username="t." + nom, first_name="test", last_name=nom, email=nom + "@exemple.fr", eleve=eleve)
    return eleve


class ElevesTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ADMIN)
        self.mpsi, self.mpetoile = Classe.objects.get(nom="MPSI"), Classe.objects.get(nom="MP*")

    def test_affichage(self):
        contenu = self.client.get(ELEVES).content.decode()
        for ancien in ("tableausimple", 'class="accueil"', "suppression.js", "selection.js", "mail.js"):
            self.assertNotIn(ancien, contenu)
        for texte in ('id="eleves-filtres"', 'id="eleves-zone"', "data-ec-barre-selection", "bi-shield-lock",
                      "bi-pencil", "bi-trash", "Ajouter des élèves", "Importer un fichier",
                      "{} élèves".format(Eleve.objects.count())):
            self.assertIn(texte, contenu)
        # les actions ne sont plus dans le tableau
        self.assertNotIn("<td colspan", contenu)
        # pas de colonnes ECTS par défaut
        self.assertNotIn(">INE<", contenu)

    def test_filtres(self):
        nb_mpsi = Eleve.objects.filter(classe=self.mpsi).count()
        reponse = self.get_htmx(ELEVES, {"classe": self.mpsi.pk, "ects": "1"})
        self.assertFragment(reponse, "{} élèves</strong> en MPSI".format(nb_mpsi), ">INE<", 'name="classe" value="{}"'.format(self.mpsi.pk))
        self.assertNotIn("<html", reponse.content.decode())
        # la classe est retenue pour la visite suivante (et la page d'ajout)
        self.assertIn("{} élèves</strong> en MPSI".format(nb_mpsi), self.client.get(ELEVES).content.decode())
        self.assertEqual(self.client.session["classe"], self.mpsi.pk)
        self.assertIn("{} élèves</strong>".format(Eleve.objects.count()), self.client.get(ELEVES, {"classe": ""}).content.decode())
        # recherche (nom, prénom ou identifiant)
        eleve = Eleve.objects.select_related("user").first()
        contenu = self.get_htmx(ELEVES, {"q": eleve.user.username}).content.decode()
        self.assertIn("1 élève</strong>", contenu)
        self.assertIn(eleve.user.username, contenu)

    def test_pagination(self):
        for i in range(105 - Eleve.objects.count()):
            creer_eleve("pagination{:03d}".format(i), self.mpsi)
        contenu = self.client.get(ELEVES, {"classe": ""}).content.decode()
        self.assertIn("page 1 sur 2", contenu)
        self.assertIn('page=2"', contenu)
        self.assertIn("page 2 sur 2", self.get_htmx(ELEVES, {"classe": "", "page": 2}).content.decode())

    def test_changer_de_classe(self):
        groupe = Groupe.objects.create(nom=99, classe=self.mpsi)
        a = creer_eleve("transfert", self.mpsi, groupe=groupe)
        b = creer_eleve("deja", self.mpetoile)
        reponse = self.post_htmx(reverse("actions_eleve"), {"eleve": [a.pk, b.pk], "action": "classe",
                                                              "classe_cible": self.mpetoile.pk, "classe": self.mpsi.pk})
        self.assertFragment(reponse, 'id="eleves-selection"', "en MPSI")  # la liste revient avec ses filtres
        self.assertNotification(reponse, "1 élève passé en MP* (1 déjà dans cette classe).")
        a.refresh_from_db()
        self.assertEqual((a.classe, a.groupe), (self.mpetoile, None))
        self.assertFalse(Groupe.objects.filter(pk=groupe.pk).exists())  # groupe devenu vide

    def test_langues_et_options(self):
        anglais = Matiere.objects.get(nom="anglais")
        espagnol = Matiere.objects.create(nom="espagnol", lv=1, temps=20, nomcomplet="Espagnol")
        self.mpsi.matieres.add(espagnol)
        a, b = creer_eleve("lva", self.mpsi, lv1=anglais), creer_eleve("lvb", self.mpetoile, lv1=anglais)
        reponse = self.post_htmx(reverse("actions_eleve"), {"eleve": [a.pk, b.pk], "action": "lv1", "lv1_cible": espagnol.pk})
        self.assertNotification(reponse, "LV1 : Espagnol pour 1 élève. 1 élève ignoré (langue absente de leur classe).")
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.lv1, b.lv1), (espagnol, anglais))
        self.post_htmx(reverse("actions_eleve"), {"eleve": [a.pk, b.pk], "action": "lv1", "lv1_cible": ""})
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.lv1, b.lv1), (None, None))
        # redoublant : seulement en 2e année
        reponse = self.post_htmx(reverse("actions_eleve"), {"eleve": [a.pk, b.pk], "action": "redoublant", "redoublant_cible": "1"})
        self.assertNotification(reponse, "1 élève marqué : redoublant.")
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.cube, b.cube), (False, True))

    def test_modifier_la_selection(self):
        a, b = creer_eleve("moda", self.mpsi), creer_eleve("modb", self.mpsi)
        reponse = self.post_htmx(reverse("actions_eleve"), {"eleve": [a.pk, b.pk], "action": "modifier"})
        self.assertHxRedirect(reponse, reverse("modif_eleve", args=("{}-{}".format(a.pk, b.pk),)))
        reponse = self.client.post(reverse("actions_eleve"), {"eleve": [a.pk], "action": "modifier"})
        self.assertRedirects(reponse, reverse("modif_eleve", args=(str(a.pk),)), fetch_redirect_response=False)

    def test_selection_vide(self):
        reponse = self.post_htmx(reverse("actions_eleve"), {"action": "supprimer"})
        self.assertNotification(reponse, "Sélectionnez au moins un élève.")
        self.assertEqual(self.client.get(reverse("actions_eleve")).status_code, 302)

    def test_suppressions(self):
        libre = creer_eleve("libre", self.mpsi)
        note = Note.objects.select_related("eleve").first().eleve
        reponse = self.post_htmx(reverse("actions_eleve"), {"eleve": [libre.pk, note.pk], "action": "supprimer"})
        self.assertNotification(reponse, "1 élève supprimé : Test LIBRE.")
        self.assertNotification(reponse, "Impossible de supprimer 1 élève qui a des notes ou des colles : {}".format(note))
        self.assertFalse(Eleve.objects.filter(pk=libre.pk).exists())
        self.assertFalse(User.objects.filter(username="t.libre").exists())
        # poubelle d'une ligne : POST seulement, raison du refus
        self.assertRedirects(self.client.get(reverse("suppr_eleve", args=(note.pk,))), ELEVES)
        reponse = self.post_htmx(reverse("suppr_eleve", args=(note.pk,)), {"classe": self.mpsi.pk})
        self.assertFragment(reponse, 'id="eleves-selection"')
        self.assertNotification(reponse, "Impossible de supprimer {} : ".format(note))
        self.assertIn("notes", reponse.content.decode())
        self.assertIn("y font référence", reponse.content.decode())
        self.assertTrue(Eleve.objects.filter(pk=note.pk).exists())

    def test_rgpd(self):
        eleve = Note.objects.select_related("eleve__user").first().eleve
        url = reverse("rgpd_eleve", args=(eleve.pk,))
        contenu = self.client.get(url).content.decode()
        self.assertIn("Données personnelles de {}".format(eleve), contenu)
        self.assertIn("notes de colle", contenu)
        self.assertIn('data-ec-confirmer="Effacer définitivement', contenu)
        self.assertNotIn("forcesuppression.js", contenu)
        # effacement : plus par lien
        effacer = reverse("eleve_force_efface", args=(eleve.pk,))
        self.assertRedirects(self.client.get(effacer), url)
        self.assertTrue(Eleve.objects.filter(pk=eleve.pk).exists())
        nb_notes = Note.objects.count()
        reponse = self.client.post(effacer, follow=True)
        self.assertContains(reponse, "a été définitivement effacé")
        self.assertFalse(Eleve.objects.filter(pk=eleve.pk).exists())
        self.assertEqual(Note.objects.count(), nb_notes)  # notes gardées, sans élève

    def test_reserve_a_l_administrateur(self):
        self.client.logout()
        self.connecter(COLLEUR)
        libre = creer_eleve("protege", self.mpsi)
        for url in (ELEVES, COLLEURS, reverse("rgpd_eleve", args=(libre.pk,))):
            self.assertTrue(self.client.get(url)["Location"].startswith(reverse("login_admin")))
        self.client.post(reverse("actions_eleve"), {"eleve": [libre.pk], "action": "supprimer"})
        self.client.post(reverse("suppr_eleve", args=(libre.pk,)))
        self.assertTrue(Eleve.objects.filter(pk=libre.pk).exists())


class ColleursTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ADMIN)

    def test_affichage_et_filtres(self):
        contenu = self.client.get(COLLEURS).content.decode()
        for ancien in ("tableausimple", 'class="accueil"', "suppression.js", "mail.js"):
            self.assertNotIn(ancien, contenu)
        self.assertIn("{} colleurs</strong>".format(Colleur.objects.count()), contenu)
        physique = Matiere.objects.get(nom="physique")
        nb = Colleur.objects.filter(matieres=physique).count()
        reponse = self.get_htmx(COLLEURS, {"matiere": physique.pk})
        self.assertFragment(reponse, "{} colleur{}</strong> en Physique".format(nb, "s" if nb > 1 else ""))
        reponse = self.get_htmx(COLLEURS, {"matiere": "", "q": "martin"})
        self.assertFragment(reponse, "1 colleur</strong>", "p.martin")

    def test_activer_desactiver(self):
        martin = Colleur.objects.get(user__username=COLLEUR)
        reponse = self.post_htmx(reverse("actions_colleur"), {"colleur": [martin.pk], "action": "desactiver"})
        self.assertNotification(reponse, "1 compte désactivé.")
        self.assertFalse(User.objects.get(username=COLLEUR).is_active)
        self.assertIn("inactif", self.get_htmx(COLLEURS, {"etat": "inactifs"}).content.decode())
        self.assertIn("1 colleur</strong>", self.get_htmx(COLLEURS, {"etat": "inactifs"}).content.decode())
        self.post_htmx(reverse("actions_colleur"), {"colleur": [martin.pk], "action": "activer"})
        self.assertTrue(User.objects.get(username=COLLEUR).is_active)

    def test_suppression(self):
        libre = Colleur.objects.create()
        User.objects.create(username="t.colleur", first_name="test", last_name="colleur", colleur=libre)
        martin = Colleur.objects.get(user__username=COLLEUR)
        reponse = self.post_htmx(reverse("actions_colleur"), {"colleur": [libre.pk, martin.pk], "action": "supprimer"})
        self.assertNotification(reponse, "1 colleur supprimé : Test COLLEUR.")
        self.assertNotification(reponse, "Impossible de supprimer 1 colleur")
        self.assertFalse(Colleur.objects.filter(pk=libre.pk).exists())
        reponse = self.post_htmx(reverse("suppr_colleur", args=(martin.pk,)))
        self.assertNotification(reponse, "Impossible de supprimer Pierre MARTIN")
        self.assertEqual(self.client.get(reverse("suppr_colleur", args=(martin.pk,))).status_code, 302)
        self.assertTrue(Colleur.objects.filter(pk=martin.pk).exists())

    def test_rgpd(self):
        martin = Colleur.objects.get(user__username=COLLEUR)
        contenu = self.client.get(reverse("rgpd_colleur", args=(martin.pk,))).content.decode()
        self.assertIn("Données personnelles de Pierre MARTIN", contenu)
        self.assertEqual(self.client.get(reverse("colleur_force_efface", args=(martin.pk,))).status_code, 302)
        self.assertTrue(Colleur.objects.filter(pk=martin.pk).exists())
