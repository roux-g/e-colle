"""Page des notes de l'élève (fusion des anciennes pages « Bilan » et « Notes ») : filtres par période
et par matière, colonnes masquées, réponses htmx ; rubriques du menu de l'élève masquées quand
elles sont vides ; formats inchangés pour l'application mobile."""
from datetime import date

from django.test import Client
from django.utils.formats import date_format
from django.urls import reverse
from unidecode import unidecode

from accueil.models import Colle, Matiere, Note, Planche, Prof, Programme, Semaine, User

from .outils import COLLEUR, ELEVE, TestAvecDonnees

NOTES = reverse("note_eleve")
BILAN = reverse("bilan_eleve")


class NotesEleveTests(TestAvecDonnees):

    def setUp(self):
        self.eleve = User.objects.get(username=ELEVE).eleve
        self.maths = Matiere.objects.get(nom="mathématiques")
        self.physique = Matiere.objects.get(nom="physique")
        self.connecter(ELEVE)

    def notes(self, **filtres):
        return Note.objects.filter(eleve=self.eleve, **filtres)

    # ---------- accès ----------

    def test_acces_reserve_aux_eleves(self):
        self.assertEqual(Client().get(NOTES).status_code, 302)
        colleur = Client()
        self.connecter(COLLEUR, client=colleur)
        self.assertEqual(colleur.get(NOTES).status_code, 302)

    def test_ancienne_page_bilan(self):
        self.assertRedirects(self.client.get(BILAN), NOTES)

    # ---------- page entière ----------

    def test_page(self):
        self.assertTrue(self.notes().exists(), "les données de démonstration doivent contenir des notes")
        reponse = self.client.get(NOTES)
        self.assertPageEntiere(reponse, "Mes notes", "Bilan", "Détail des notes", "Moyenne de classe",
                               'id="semaines-donnees"', 'class="ec-semaine"', 'name="du"', 'name="au"',
                               'name="matiere"', "Toutes", "Toute l'année", "Mathématiques",
                               ">Anglais (LV1)</option>")
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn("&sigma;", contenu)
        self.assertNotIn("σ", contenu)
        # démonstration : ni programme ni commentaire -> colonnes masquées
        self.assertNotIn(">Programme</th>", contenu)
        self.assertNotIn(">Commentaire</th>", contenu)
        self.assertIn(">Matière</th>", contenu)
        # période par défaut : toute l'année (bouton enfoncé), plus de bandeau ni de sous-titre
        self.assertIn('aria-pressed="true" data-ec-toute-annee', contenu)
        self.assertNotIn("ec-notes-filtre", contenu)
        self.assertNotIn("ec-sous-titre", contenu)
        self.assertEqual(contenu.count("ec-cellule-note"), self.notes().count())

    def test_ordre_alphabetique_des_matieres(self):
        """Sans tenir compte des majuscules ni des accents (le SQL mettait « Économie » après
        « mathématiques » et « Physique » avant « anglais ») : bilan et liste des matières."""
        Matiere.objects.filter(pk=self.physique.pk).update(nom="Économie")
        Matiere.objects.filter(pk=self.maths.pk).update(nom="Mathématiques")
        reponse = self.client.get(NOTES)
        cle = lambda nom: unidecode(nom).casefold()
        bilan = [ligne['matiere__nom'] for ligne in reponse.context['moyennes']]
        self.assertEqual(bilan, sorted(bilan, key=cle))
        self.assertLess(bilan.index("Économie"), bilan.index("Mathématiques"))
        choix = [str(libelle) for valeur, libelle in reponse.context['form'].fields['matiere'].choices if valeur]
        self.assertEqual(choix, sorted(choix, key=cle))

    def test_lien_matiere_du_bilan(self):
        reponse = self.client.get(NOTES)
        self.assertContains(reponse, 'href="{}?du=1&amp;au=30&amp;matiere={}"'.format(NOTES, self.maths.pk))

    # ---------- filtres ----------

    def test_filtre_matiere(self):
        reponse = self.client.get(NOTES, {"matiere": self.maths.pk})
        contenu = reponse.content.decode()
        bilan = contenu.split('id="titre-detail"')[0].split('id="titre-bilan"')[1]
        self.assertIn("Mathématiques", bilan)
        self.assertNotIn("Physique", bilan)
        self.assertNotIn(">Matière</th>", contenu.split('id="titre-detail"')[1])  # une seule matière
        self.assertEqual(contenu.count("ec-cellule-note"), self.notes(matiere=self.maths).count())
        self.assertIn('<option value="{}" selected>'.format(self.maths.pk), contenu)

    def test_filtre_periode(self):
        semaine = Semaine.objects.get(numero=3)
        attendues = self.notes(semaine=semaine)
        self.assertTrue(attendues.exists())
        reponse = self.client.get(NOTES, {"du": 3, "au": 3})
        contenu = reponse.content.decode()
        self.assertEqual(contenu.count("ec-cellule-note"), attendues.count())
        self.assertIn('aria-pressed="false" data-ec-toute-annee', contenu)  # bouton « Toute l'année » relâché
        # le bilan aussi est limité à la période
        moyennes = reponse.context["moyennes"]
        self.assertEqual(sum(ligne["note__count"] for ligne in moyennes), attendues.exclude(note__gt=20).count())

    def test_toute_annee_sans_javascript(self):
        # bouton d'envoi « Toute l'année » (annee=1) : la période saisie est remplacée par toute l'année
        reponse = self.client.get(NOTES, {"du": 3, "au": 5, "annee": 1, "matiere": self.maths.pk})
        self.assertTrue(reponse.context["toute_annee"])
        self.assertEqual(len(reponse.context["notes"]), self.notes(matiere=self.maths).count())

    def test_periode_a_l_envers(self):
        reponse = self.client.get(NOTES, {"du": 5, "au": 2})
        self.assertEqual(reponse.context["semin"].numero, 2)
        self.assertEqual(reponse.context["semax"].numero, 5)
        self.assertEqual(len(reponse.context["notes"]), self.notes(semaine__numero__range=(2, 5)).count())

    def test_filtres_invalides(self):
        reponse = self.client.get(NOTES, {"du": 99, "matiere": 999999})
        self.assertContains(reponse, "La semaine 99 n&#x27;existe pas.")
        self.assertContains(reponse, "Matière inconnue.")
        # filtres ignorés : toutes les notes jusqu'à la dernière semaine
        self.assertEqual(len(reponse.context["notes"]), self.notes().count())
        reponse = self.client.get(NOTES, {"du": "abc"})
        self.assertContains(reponse, "Numéro de semaine invalide.")

    def test_seulement_ses_notes(self):
        autre = Note.objects.exclude(eleve=self.eleve).filter(eleve__isnull=False).first()
        autre.commentaire = "Commentaire d'un autre élève"
        autre.save()
        reponse = self.client.get(NOTES)
        self.assertNotContains(reponse, "Commentaire d&#x27;un autre élève")
        self.assertNotIn(">Commentaire</th>", reponse.content.decode())

    def test_programme_commentaire_rattrapage(self):
        note = self.notes(matiere=self.maths).first()
        note.commentaire = "Bonne maîtrise des suites"
        note.rattrapee = True
        note.save()
        programme = Programme.objects.create(classe=self.eleve.classe, matiere=self.maths, titre="Suites numériques",
                                             detail="Récurrence, limites")
        programme.semaine.add(note.semaine)
        contenu = self.client.get(NOTES).content.decode()
        for texte in (">Programme</th>", ">Commentaire</th>", "Bonne maîtrise des suites", "Suites numériques",
                      "Récurrence, limites", "rattrapée"):
            self.assertIn(texte, contenu)
        # filtre sur une autre matière : plus de programme ni de commentaire affichés
        contenu = self.client.get(NOTES, {"matiere": self.physique.pk}).content.decode()
        self.assertNotIn(">Programme</th>", contenu)
        self.assertNotIn(">Commentaire</th>", contenu)

    def test_rang_cache(self):
        Prof.objects.filter(classe=self.eleve.classe, matiere=self.maths).update(cacherang=True)
        reponse = self.client.get(NOTES, {"matiere": self.maths.pk})
        self.assertEqual(reponse.context["moyennes"][0]["rang"], 0)
        self.assertContains(reponse, "Rang non communiqué")

    # ---------- htmx ----------

    def test_htmx_formulaire(self):
        reponse = self.get_htmx(NOTES, {"du": 2, "au": 6, "matiere": self.maths.pk}, HTTP_HX_TARGET="notes-resultats")
        self.assertFragment(reponse, "Détail des notes")
        self.assertEqual(len(reponse.context["notes"]), self.notes(matiere=self.maths, semaine__numero__range=(2, 6)).count())
        self.assertNotIn('name="du"', reponse.content.decode())  # la marge n'est pas renvoyée

    def test_htmx_lien(self):
        reponse = self.get_htmx(NOTES, {"matiere": self.maths.pk}, HTTP_HX_TARGET="notes-page")
        self.assertFragment(reponse, 'name="du"', 'id="notes-resultats"', "Détail des notes")

    # ---------- application mobile : formats inchangés ----------

    def test_formats_application_mobile(self):
        bilan = Note.objects.bilanEleve(self.eleve, False, False)
        self.assertNotIn("matiere__pk", bilan[0])
        self.assertIn("matiere__pk", Note.objects.bilanEleve(self.eleve, False, False, avec_pk=True)[0])
        reponse = self.client.get(reverse("note_eleve"))
        self.assertEqual(reponse.status_code, 200)
        notes = Note.objects.noteEleve(self.eleve)
        self.assertEqual(len(notes), self.notes().count())
        for cle in ("nom_matiere", "couleur", "date_colle", "prenom", "nom", "titre", "programme", "note", "commentaire"):
            self.assertIn(cle, notes[0])


class MenuEleveTests(TestAvecDonnees):

    def setUp(self):
        self.eleve = User.objects.get(username=ELEVE).eleve
        self.connecter(ELEVE)

    def menu(self):
        contenu = self.client.get(reverse("action_eleve")).content.decode()
        return {nom: reverse(nom) in contenu for nom in ("programme_eleve", "colloscope_eleve", "agenda_eleve", "note_eleve")}

    def test_bilan_fusionne(self):
        contenu = self.client.get(reverse("action_eleve")).content.decode()
        self.assertNotIn(BILAN + '"', contenu)

    def test_programmes(self):
        self.assertFalse(self.menu()["programme_eleve"])  # démonstration : aucun programme
        programme = Programme.objects.create(classe=self.eleve.classe, matiere=Matiere.objects.first(), titre="Intégrales")
        programme.semaine.add(Semaine.objects.first())
        self.assertTrue(self.menu()["programme_eleve"])

    def test_colloscope_et_agenda(self):
        self.assertEqual(self.menu(), {"programme_eleve": False, "colloscope_eleve": True, "agenda_eleve": True,
                                       "note_eleve": True})
        Colle.objects.filter(creneau__classe=self.eleve.classe).delete()
        menu = self.menu()
        self.assertFalse(menu["colloscope_eleve"])
        self.assertFalse(menu["agenda_eleve"])
        # une planche réservée par l'élève suffit à afficher l'agenda
        colleur = User.objects.get(username=COLLEUR).colleur
        planche = Planche.objects.create(colleur=colleur, matiere=Matiere.objects.first(), semaine=Semaine.objects.last(),
                                         eleve=self.eleve, jour=1, heure=600)
        planche.classes.add(self.eleve.classe)
        menu = self.menu()
        self.assertFalse(menu["colloscope_eleve"])
        self.assertTrue(menu["agenda_eleve"])
        # agenda d'une classe à semestres : la planche y figure aussi
        classe = self.eleve.classe
        classe.semestres = True
        classe.save()
        self.assertEqual(len(Colle.objects.agendaEleve(self.eleve)), 1)
        self.assertEqual(self.client.get(reverse("agenda_eleve")).status_code, 200)

    def test_agenda_dates(self):
        """Agenda : la date de chaque colle est une vraie date (SQLite la renvoie en texte), affichée
        et triée ; colonne Programme masquée sans programme."""
        colles = Colle.objects.agendaEleve(self.eleve)
        self.assertTrue(colles)
        self.assertTrue(all(isinstance(c["jour"], date) for c in colles))
        self.assertEqual([c["jour"] for c in colles], sorted(c["jour"] for c in colles))
        reponse = self.client.get(reverse("agenda_eleve"))
        self.assertContains(reponse, date_format(colles[0]["jour"], "l j F"))
        self.assertContains(reponse, "ec-cadre-ajuste")
        self.assertEqual(reponse.context["avec_programmes"], any(c["titre"] or c["fichier"] or c["detail"] for c in colles))

    def test_pages_masquees_restent_accessibles(self):
        Colle.objects.filter(creneau__classe=self.eleve.classe).delete()
        for nom in ("programme_eleve", "colloscope_eleve", "agenda_eleve"):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 200, nom)
