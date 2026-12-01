"""Lot 1b : tableau des notes du colleur (colleur/notes.py) — affichage, modification sur place de
la note, de l'élève, du groupe d'une colle et de la semaine d'un bloc, suppression, droits."""
from datetime import timedelta

from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Groupe, Matiere, Note, Programme, Semaine, User
from colleur.declaration import ABS, NN

from .outils import COLLEUR, TestAvecDonnees

SEMAINE = 30  # dernière semaine de la démonstration : vidée de ses notes avant chaque test
LIBRE = 29    # semaine vidée elle aussi, pour les déplacements


class TableauNotesTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.durand = Colleur.objects.get(user__username="c.durand")
        cls.semaine = Semaine.objects.get(numero=SEMAINE)
        cls.libre = Semaine.objects.get(numero=LIBRE)
        cls.groupe1 = Groupe.objects.get(classe=cls.mpsi, nom=1)
        cls.groupe2 = Groupe.objects.get(classe=cls.mpsi, nom=2)
        cls.eleves1 = list(Eleve.objects.filter(groupe=cls.groupe1).order_by("user__last_name"))
        cls.eleves2 = list(Eleve.objects.filter(groupe=cls.groupe2).order_by("user__last_name"))
        cls.adresse = reverse("note_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        Note.objects.filter(semaine__in=(self.semaine, self.libre)).delete()
        self.notes = [self.creer(eleve, valeur) for eleve, valeur in zip(self.eleves1, (14, ABS, NN))]
        self.connecter(COLLEUR)

    def creer(self, eleve, valeur, semaine=None, jour=4, heure=630, colleur=None):
        semaine = semaine or self.semaine
        return Note.objects.create(colleur=colleur or self.martin, matiere=self.maths, classe=self.mpsi, semaine=semaine,
                                   jour=jour, heure=heure, eleve=eleve, note=valeur, rattrapee=False, commentaire="",
                                   date_colle=semaine.lundi + timedelta(days=jour))

    def recharger(self, note):
        return Note.objects.filter(pk=note.pk).first()

    # ---------- affichage ----------

    def test_affichage(self):
        reponse = self.client.get(self.adresse)
        self.assertPageEntiere(reponse, "Notes de MPSI", 'id="notes-tableau"', "Nouvelle colle", ">Groupe</th>",
                               'name="semaine" value="{}"'.format(SEMAINE), "notes.js",
                               reverse("collemodifier_colleur", args=(self.notes[0].pk,)))
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertIn("ec-cadre-ajuste", contenu)  # tableau ajusté à son contenu et centré
        self.assertNotIn("Semaine n°", contenu)
        self.assertNotIn(">Programme</th>", contenu)  # aucun programme chargé
        self.assertNotIn("notation_colleur", contenu)
        # suppression : formulaire POST avec confirmation, plus de lien
        self.assertIn('data-ec-confirmer="Supprimer la note de', contenu)
        self.assertNotIn('href="{}"'.format(reverse("notesuppr_colleur", args=(self.notes[0].pk,))), contenu)
        # notes affichées dans leurs champs : 14, Abs, n.n
        for texte in ('value="14"', 'value="Abs"', 'value="n.n"'):
            self.assertIn(texte, contenu)
        # une seule cellule de groupe (fusionnée) pour les trois élèves de la colle
        self.assertEqual(contenu.count('id="groupe-'), Note.objects.filter(colleur=self.martin, classe=self.mpsi,
                                                                           matiere=self.maths).values(
            "semaine", "date_colle", "heure", "eleve__groupe").distinct().count())

    def test_colonne_programme(self):
        programme = Programme.objects.create(classe=self.mpsi, matiere=self.maths, titre="Suites numériques")
        programme.semaine.add(self.semaine)
        self.assertContains(self.client.get(self.adresse), ">Programme</th>")
        self.assertContains(self.client.get(self.adresse), "Suites numériques")

    def test_colonne_groupe_masquee_sans_groupe(self):
        classe = Classe.objects.create(nom="PCSI", annee=1)
        classe.matieres.add(self.maths)
        self.martin.classes.add(classe)
        eleve = Eleve.objects.create(classe=classe)
        User.objects.create(username="eleve.pcsi", first_name="ana", last_name="pcsi", eleve=eleve)
        Note.objects.create(colleur=self.martin, matiere=self.maths, classe=classe, semaine=self.semaine, jour=0,
                            heure=600, eleve=eleve, note=12, rattrapee=False, date_colle=self.semaine.lundi)
        reponse = self.client.get(reverse("note_colleur", args=(classe.pk,)))
        self.assertContains(reponse, "Ana PCSI")
        self.assertNotContains(reponse, ">Groupe</th>")

    def test_tableau_vide(self):
        classe = Classe.objects.create(nom="PCSI", annee=1)
        classe.matieres.add(self.maths)
        self.martin.classes.add(classe)
        self.assertContains(self.client.get(reverse("note_colleur", args=(classe.pk,))), "Aucune note pour l'instant")

    # ---------- note ----------

    def test_modifier_la_note(self):
        adresse = reverse("notevaleur_colleur", args=(self.notes[0].pk,))
        reponse = self.post_htmx(adresse, {"note": "a"})
        self.assertFragment(reponse, 'value="Abs"', "ec-coche")
        self.assertEqual(self.recharger(self.notes[0]).note, ABS)
        reponse = self.post_htmx(adresse, {"note": "25"})
        self.assertFragment(reponse, 'value="Abs"')
        self.assertNotIn("ec-coche", reponse.content.decode())
        self.assertNotification(reponse, "Note entière de 0 à 20")
        self.assertEqual(self.recharger(self.notes[0]).note, ABS)
        # sans JavaScript : retour au tableau
        reponse = self.client.post(adresse, {"note": "17"})
        self.assertRedirects(reponse, self.adresse, fetch_redirect_response=False)
        self.assertEqual(self.recharger(self.notes[0]).note, 17)
        # GET refusé
        self.assertEqual(self.client.get(adresse).status_code, 405)

    # ---------- élève ----------

    def test_changer_l_eleve(self):
        adresse = reverse("noteeleve_colleur", args=(self.notes[0].pk,))
        reponse = self.get_htmx(adresse)
        self.assertFragment(reponse, "ec-editeur", "data-ec-liste", "Élève fictif")
        nouveau = self.eleves2[0]
        reponse = self.post_htmx(adresse, {"eleve": nouveau.pk})
        self.assertFragment(reponse, 'id="notes-tableau"')
        self.assertNotification(reponse, "Note attribuée à")
        note = self.recharger(self.notes[0])
        self.assertEqual((note.eleve, note.note), (nouveau, 14))
        # élève fictif
        self.post_htmx(adresse, {"eleve": "0"})
        self.assertIsNone(self.recharger(self.notes[0]).eleve)

    def test_changer_l_eleve_refus(self):
        adresse = reverse("noteeleve_colleur", args=(self.notes[0].pk,))
        # déjà dans la colle
        reponse = self.post_htmx(adresse, {"eleve": self.eleves1[1].pk})
        self.assertNotification(reponse, "fait déjà partie de cette colle")
        # déjà noté cette semaine (colle de 20 min)
        self.creer(self.eleves2[0], 10, jour=0, heure=900)
        reponse = self.post_htmx(adresse, {"eleve": self.eleves2[0].pk})
        self.assertNotification(reponse, "Déjà noté(e)s cette semaine")
        # élève d'une autre classe
        autre = Eleve.objects.exclude(classe=self.mpsi).first()
        reponse = self.post_htmx(adresse, {"eleve": autre.pk})
        self.assertNotification(reponse, "Élève inconnu dans cette classe.")
        self.assertEqual(self.recharger(self.notes[0]).eleve, self.eleves1[0])

    # ---------- groupe ----------

    def test_changer_de_groupe_avec_confirmation(self):
        adresse = reverse("notegroupe_colleur", args=(self.notes[0].pk,))
        self.assertFragment(self.get_htmx(adresse), "ec-editeur", "1 : ")
        reponse = self.post_htmx(adresse, {"groupe": self.groupe2.pk})
        # des notes seraient effacées (14 et Abs) : confirmation dans la cellule, rien n'est fait
        self.assertFragment(reponse, "Notes effacées", "(14)", "(Abs)", 'name="confirme"')
        self.assertEqual(reponse["HX-Retarget"], "#groupe-{}".format(self.notes[0].pk))
        self.assertEqual(Note.objects.filter(semaine=self.semaine).count(), 3)
        reponse = self.post_htmx(adresse, {"groupe": self.groupe2.pk, "confirme": "1"})
        self.assertFragment(reponse, 'id="notes-tableau"')
        notes = Note.objects.filter(semaine=self.semaine)
        self.assertEqual(set(notes.values_list("eleve", flat=True)), {e.pk for e in self.eleves2})
        self.assertEqual(set(notes.values_list("note", flat=True)), {NN})
        self.assertEqual(set(notes.values_list("heure", "jour")), {(630, 4)})

    def test_changer_de_groupe_sans_note_perdue(self):
        Note.objects.filter(semaine=self.semaine).update(note=NN)
        reponse = self.post_htmx(reverse("notegroupe_colleur", args=(self.notes[0].pk,)), {"groupe": self.groupe2.pk})
        self.assertFragment(reponse, 'id="notes-tableau"')
        self.assertEqual(set(Note.objects.filter(semaine=self.semaine).values_list("eleve", flat=True)),
                         {e.pk for e in self.eleves2})

    def test_changer_de_groupe_refus(self):
        self.creer(self.eleves2[0], 10, jour=0, heure=900)  # déjà noté cette semaine
        reponse = self.post_htmx(reverse("notegroupe_colleur", args=(self.notes[0].pk,)),
                                 {"groupe": self.groupe2.pk, "confirme": "1"})
        self.assertNotification(reponse, "Déjà noté(e)s cette semaine")
        reponse = self.post_htmx(reverse("notegroupe_colleur", args=(self.notes[0].pk,)), {"groupe": "999999"})
        self.assertNotification(reponse, "Groupe inconnu")
        self.assertEqual(set(Note.objects.filter(semaine=self.semaine, heure=630).values_list("eleve", flat=True)),
                         {e.pk for e in self.eleves1})

    # ---------- semaine ----------

    def test_changer_de_semaine(self):
        adresse = reverse("notesemaine_colleur", args=(self.mpsi.pk, SEMAINE))
        reponse = self.post_htmx(adresse, {"semaine": str(LIBRE)})
        self.assertFragment(reponse, 'id="notes-tableau"')
        self.assertNotification(reponse, "déplacées en semaine {}".format(LIBRE))
        for note in self.notes:
            note = self.recharger(note)
            self.assertEqual(note.semaine, self.libre)
            self.assertEqual(note.date_colle, self.libre.lundi + timedelta(days=4))

    def test_changer_de_semaine_refus(self):
        adresse = reverse("notesemaine_colleur", args=(self.mpsi.pk, SEMAINE))
        self.creer(self.eleves2[0], 10, semaine=self.libre)
        for valeur, message in ((str(LIBRE), "a déjà des notes dans ce tableau"), ("abc", "un nombre entier"),
                                ("99", "n'existe pas dans le calendrier")):
            reponse = self.post_htmx(adresse, {"semaine": valeur})
            self.assertNotification(reponse, message.replace("'", "&#x27;"))
        self.assertEqual(Note.objects.filter(semaine=self.semaine).count(), 3)

    # ---------- suppression ----------

    def test_suppression(self):
        adresse = reverse("notesuppr_colleur", args=(self.notes[0].pk,))
        self.assertRedirects(self.client.get(adresse), self.adresse, fetch_redirect_response=False)
        self.assertIsNotNone(self.recharger(self.notes[0]))  # un GET ne supprime rien
        reponse = self.post_htmx(adresse)
        self.assertFragment(reponse, 'id="notes-tableau"')
        self.assertNotification(reponse, "Note supprimée")
        self.assertIsNone(self.recharger(self.notes[0]))
        reponse = self.client.post(reverse("notesuppr_colleur", args=(self.notes[1].pk,)))
        self.assertRedirects(reponse, self.adresse, fetch_redirect_response=False)
        self.assertIsNone(self.recharger(self.notes[1]))

    # ---------- droits ----------

    def test_droits(self):
        note_durand = self.creer(self.eleves2[0], 12, jour=1, colleur=self.durand)
        for nom in ("notevaleur_colleur", "noteeleve_colleur", "notegroupe_colleur", "notesuppr_colleur"):
            adresse = reverse(nom, args=(note_durand.pk,))
            self.assertEqual(self.post_htmx(adresse, {"note": "1", "eleve": "0", "groupe": self.groupe1.pk}).status_code,
                             404, nom)
        self.assertEqual(self.recharger(note_durand).note, 12)
        mpstar = Classe.objects.get(nom="MP*")
        self.martin.classes.remove(mpstar)
        self.assertEqual(self.client.get(reverse("note_colleur", args=(mpstar.pk,))).status_code, 404)
        self.assertEqual(self.client.post(reverse("notesemaine_colleur", args=(mpstar.pk, 1)),
                                          {"semaine": "2"}).status_code, 404)
