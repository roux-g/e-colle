"""Lot 1a : page de déclaration d'une colle par un colleur (colleur/declaration.py) — affichage,
pré-remplissage, enregistrement, contrôles, modification d'une colle, droits et anciennes adresses."""
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from django.urls import reverse

from accueil.models import Classe, Colle, Colleur, Eleve, Groupe, Matiere, Note, Semaine
from colleur.declaration import ABS, NN, lire_note, texte_note

from .outils import COLLEUR, TestAvecDonnees

SEMAINE = 30  # dernière semaine de la démonstration : vidée de ses notes avant chaque test


class LireNoteTests(SimpleTestCase):

    def test_valeurs(self):
        for texte, valeur in (("", NN), (" ", NN), ("n", NN), ("N.N", NN), ("a", ABS), ("Abs", ABS),
                              ("0", 0), ("20", 20), (" 12 ", 12)):
            self.assertEqual(lire_note(texte), valeur, texte)
        for texte in ("21", "-1", "12,5", "abc"):
            with self.assertRaises(ValidationError):
                lire_note(texte)

    def test_texte(self):
        self.assertEqual([texte_note(v) for v in (None, NN, ABS, 0, 17)], ["", "n.n", "Abs", "0", "17"])


class DeclarationTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.mpstar = Classe.objects.get(nom="MP*")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.durand = Colleur.objects.get(user__username="c.durand")
        cls.semaine = Semaine.objects.get(numero=SEMAINE)
        cls.groupe1 = Groupe.objects.get(classe=cls.mpsi, nom=1)
        cls.eleves = list(Eleve.objects.filter(groupe=cls.groupe1).order_by("user__last_name"))
        cls.autre = Eleve.objects.filter(classe=cls.mpsi).exclude(groupe=cls.groupe1).first()
        cls.eleve_mpstar = Eleve.objects.filter(classe=cls.mpstar).first()
        cls.adresse = reverse("colledeclarer_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        Note.objects.filter(semaine=self.semaine).delete()
        self.connecter(COLLEUR)

    def donnees(self, eleves=None, notes=None, commentaires=None, **horaire):
        """Données POST d'une colle : vendredi 10h30 de la semaine SEMAINE, groupe 1 par défaut."""
        eleves = self.eleves if eleves is None else eleves
        if notes is None:  # une note par élève indiqué
            notes = ("14", "a", "")[:len(eleves)]
        if commentaires is None:  # un commentaire pour le 3e élève, s'il y en a un
            commentaires = ("", "", "Bien") if len(eleves) >= 3 else ()
        donnees = {"semaine": SEMAINE, "jour": 4, "heures": 10, "minutes": "30", "groupe": "",
                   "eleves-TOTAL_FORMS": 3, "eleves-INITIAL_FORMS": 0,
                   "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": 3}
        for i in range(3):
            eleve = eleves[i] if i < len(eleves) else ""
            donnees["eleves-{}-eleve".format(i)] = getattr(eleve, "pk", eleve)
            donnees["eleves-{}-note".format(i)] = notes[i] if i < len(notes) else ""
            donnees["eleves-{}-commentaire".format(i)] = commentaires[i] if i < len(commentaires) else ""
            donnees["eleves-{}-id".format(i)] = ""
        donnees.update(horaire)
        return donnees

    def notes_semaine(self):
        return Note.objects.filter(semaine=self.semaine, colleur=self.martin)

    # ---------- affichage et pré-remplissage ----------

    def test_affichage(self):
        reponse = self.client.get(self.adresse)
        self.assertPageEntiere(reponse, "Nouvelle colle", 'id="declaration"', 'id="declaration-donnees"',
                               "data-ec-liste", "Enregistrer et saisir la suivante", "Semaine en cours",
                               "Élève fictif", "declaration.js")
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn('class="accueil"', contenu)
        # calendrier ouvert par les dates de la semaine (un seul, celui qui règle aussi le jour)
        self.assertEqual(contenu.count("data-ec-calendrier"), 1)
        self.assertIn('ec-dates-bouton" data-ec-calendrier', contenu)
        # libellé d'un groupe : numéro puis élèves concernés, nom d'abord
        self.assertIn("1 : {} {}".format(self.eleves[0].user.last_name.upper(), self.eleves[0].user.first_name.title()),
                      contenu)

    def test_prerempli_depuis_derniere_colle(self):
        Note.objects.create(colleur=self.martin, matiere=self.maths, classe=self.mpsi, semaine=self.semaine,
                            jour=2, heure=15 * 60 + 30, eleve=self.autre, note=12, rattrapee=False,
                            date_colle=self.semaine.lundi + timedelta(days=2))
        form = self.client.get(self.adresse).context["form"]
        self.assertEqual(form.initial["semaine"], SEMAINE)
        self.assertEqual(form.initial["jour"], 2)
        self.assertEqual((form.initial["heures"], form.initial["minutes"]), (16, "30"))  # une heure plus tard

    def test_prerempli_sans_colle_precedente(self):
        Note.objects.filter(colleur=self.martin, classe=self.mpsi).delete()
        form = self.client.get(self.adresse).context["form"]
        courante = Semaine.objects.filter(lundi__lte=date.today()).order_by("-lundi").first() or Semaine.objects.first()
        self.assertEqual(form.initial["semaine"], courante.numero)
        self.assertNotIn("heures", form.initial)

    def test_suggestion_du_colloscope(self):
        colle = Colle.objects.get(colleur=self.martin, matiere=self.maths, creneau__classe=self.mpsi, semaine=self.semaine)
        reponse = self.client.get(self.adresse, {"semaine": SEMAINE, "jour": colle.creneau.jour,
                                                 "heure": colle.creneau.heure})
        self.assertEqual(reponse.context["form"].initial["groupe"], colle.groupe_id)
        self.assertTrue(reponse.context["declaration"].suggere)
        self.assertContains(reponse, "Groupe prévu au colloscope")
        attendus = set(Eleve.objects.filter(groupe=colle.groupe).values_list("pk", flat=True))
        initiaux = {int(f.initial["eleve"]) for f in reponse.context["formset"] if f.initial.get("eleve")}
        self.assertEqual(initiaux, attendus)

    # ---------- enregistrement ----------

    def test_enregistrement(self):
        reponse = self.client.post(self.adresse, self.donnees())
        self.assertRedirects(reponse, reverse("note_colleur", args=(self.mpsi.pk,)), fetch_redirect_response=False)
        notes = {n.eleve_id: n for n in self.notes_semaine()}
        self.assertEqual(len(notes), 3)
        e1, e2, e3 = self.eleves
        self.assertEqual((notes[e1.pk].note, notes[e2.pk].note, notes[e3.pk].note), (14, ABS, NN))
        self.assertEqual(notes[e3.pk].commentaire, "Bien")
        for note in notes.values():
            self.assertEqual((note.jour, note.heure, note.classe, note.matiere), (4, 630, self.mpsi, self.maths))
            self.assertEqual(note.date_colle, self.semaine.lundi + timedelta(days=4))
            self.assertFalse(note.rattrapee)
        page = self.client.get(reverse("note_colleur", args=(self.mpsi.pk,))).content.decode()
        self.assertIn("3 notes enregistrées", page)

    def test_enregistrer_et_saisir_la_suivante(self):
        donnees = self.donnees()
        donnees["suivante"] = "1"
        reponse = self.client.post(self.adresse, donnees)
        self.assertRedirects(reponse, self.adresse, fetch_redirect_response=False)
        form = self.client.get(self.adresse).context["form"]
        self.assertEqual((form.initial["semaine"], form.initial["jour"], form.initial["heures"]), (SEMAINE, 4, 11))

    def test_enregistrement_htmx(self):
        reponse = self.post_htmx(self.adresse, self.donnees())
        self.assertHxRedirect(reponse, reverse("note_colleur", args=(self.mpsi.pk,)))
        self.assertEqual(self.notes_semaine().count(), 3)

    def test_eleve_fictif_et_colle_rattrapee(self):
        donnees = self.donnees(eleves=[self.eleves[0], "0"], rattrapee="on", date_colle="2027-05-03")
        self.client.post(self.adresse, donnees)
        notes = self.notes_semaine()
        self.assertEqual(notes.count(), 2)
        self.assertTrue(notes.filter(eleve=None).exists())
        for note in notes:
            self.assertTrue(note.rattrapee)
            self.assertEqual(note.date_colle, date(2027, 5, 3))

    def test_quart_d_heure(self):
        self.client.post(self.adresse, self.donnees(minutes="45"))
        self.assertEqual(set(self.notes_semaine().values_list("heure", flat=True)), {10 * 60 + 45})

    def test_minutes_arrondies_au_quart_d_heure(self):
        for minutes, attendu in (("7", 10 * 60), ("8", 10 * 60 + 15), ("50", 10 * 60 + 45), ("53", 11 * 60)):
            Note.objects.filter(semaine=self.semaine).delete()
            self.client.post(self.adresse, self.donnees(minutes=minutes))
            self.assertEqual(set(self.notes_semaine().values_list("heure", flat=True)), {attendu}, minutes)
        Note.objects.filter(semaine=self.semaine).delete()
        self.client.post(self.adresse, self.donnees(heures=23, minutes="55"))  # pas de passage au lendemain
        self.assertEqual(set(self.notes_semaine().values_list("heure", flat=True)), {23 * 60 + 45})

    # ---------- refus ----------

    def assertRefus(self, donnees, *textes):
        reponse = self.post_htmx(self.adresse, donnees)
        self.assertFragment(reponse, 'id="declaration"', *textes)
        self.assertFalse(self.notes_semaine().exists())

    def test_refus(self):
        self.assertRefus(self.donnees(eleves=[]), "Indiquez au moins un élève.")
        self.assertRefus(self.donnees(notes=("25",)), "Note entière de 0 à 20")
        self.assertRefus(self.donnees(eleves=[self.eleves[0], self.eleves[0]]), "Un même élève figure deux fois.")
        self.assertRefus(self.donnees(semaine=99), "La semaine 99 n&#x27;existe pas")
        self.assertRefus(self.donnees(heures=""), "Indiquez l&#x27;heure.")
        self.assertRefus(self.donnees(rattrapee="on"), "Indiquez la date à laquelle la colle a été rattrapée.")
        self.assertRefus(self.donnees(eleves=["", self.eleves[1]], notes=("12", "")), "Choisissez l&#x27;élève")
        # élève d'une autre classe
        self.assertRefus(self.donnees(eleves=[self.eleve_mpstar]), "Sélectionnez un choix valide")

    def test_refus_creneau_complet(self):
        Note.objects.create(colleur=self.martin, matiere=self.maths, classe=self.mpsi, semaine=self.semaine, jour=4,
                            heure=630, eleve=self.autre, note=10, rattrapee=False,
                            date_colle=self.semaine.lundi + timedelta(days=4))
        reponse = self.post_htmx(self.adresse, self.donnees())
        self.assertFragment(reponse, "Vous avez déjà 1 note(s) sur ce créneau")
        self.assertEqual(self.notes_semaine().count(), 1)

    def test_refus_eleve_deja_note_cette_semaine(self):
        Note.objects.create(colleur=self.martin, matiere=self.maths, classe=self.mpsi, semaine=self.semaine, jour=0,
                            heure=900, eleve=self.eleves[1], note=10, rattrapee=False, date_colle=self.semaine.lundi)
        reponse = self.post_htmx(self.adresse, self.donnees())
        self.assertFragment(reponse, "Déjà noté(e)s cette semaine dans cette matière",
                            self.eleves[1].user.last_name.upper())
        self.assertEqual(self.notes_semaine().count(), 1)

    def test_charger_le_groupe_sans_javascript(self):
        donnees = self.donnees(eleves=[], notes=())
        donnees.update({"groupe": self.groupe1.pk, "charger": "1"})
        reponse = self.client.post(self.adresse, donnees)
        self.assertEqual(reponse.status_code, 200)
        initiaux = {f.initial.get("eleve") for f in reponse.context["formset"]}
        self.assertEqual(initiaux, {str(e.pk) for e in self.eleves})
        self.assertFalse(self.notes_semaine().exists())

    # ---------- modification d'une colle ----------

    def test_modification(self):
        self.client.post(self.adresse, self.donnees())
        notes = list(self.notes_semaine().order_by("eleve__user__last_name"))
        adresse = reverse("collemodifier_colleur", args=(notes[1].pk,))
        reponse = self.client.get(adresse)
        self.assertPageEntiere(reponse, "Modifier la colle", "Vider le nom d'un élève supprime sa note.")
        self.assertNotContains(reponse, "Enregistrer et saisir la suivante")
        self.assertEqual(reponse.context["form"].initial["groupe"], self.groupe1.pk)
        initiaux = [f.initial for f in reponse.context["formset"]]
        self.assertEqual([i["id"] for i in initiaux], [n.pk for n in notes])
        self.assertEqual([i["note"] for i in initiaux], ["14", "Abs", "n.n"])
        # on change l'heure et la première note, on retire le troisième élève
        donnees = self.donnees(eleves=self.eleves[:2], notes=("16", "a"), heures=11)
        donnees.update({"eleves-INITIAL_FORMS": 3, "eleves-0-id": notes[0].pk, "eleves-1-id": notes[1].pk,
                        "eleves-2-id": notes[2].pk})
        reponse = self.client.post(adresse, donnees)
        self.assertRedirects(reponse, reverse("note_colleur", args=(self.mpsi.pk,)), fetch_redirect_response=False)
        restantes = {n.pk: n for n in self.notes_semaine()}
        self.assertEqual(set(restantes), {notes[0].pk, notes[1].pk})
        self.assertEqual(restantes[notes[0].pk].note, 16)
        self.assertEqual({n.heure for n in restantes.values()}, {11 * 60 + 30})

    def test_modification_note_inconnue_refusee(self):
        self.client.post(self.adresse, self.donnees(eleves=self.eleves[:1]))
        note = self.notes_semaine().get()
        autre = Note.objects.exclude(semaine=self.semaine).filter(colleur=self.martin).first()
        donnees = self.donnees(eleves=self.eleves[:1])
        donnees["eleves-0-id"] = autre.pk  # note d'un autre créneau : ignorée, pas modifiée
        reponse = self.post_htmx(reverse("collemodifier_colleur", args=(note.pk,)), donnees)
        self.assertFragment(reponse, "Note inconnue")
        self.assertTrue(Note.objects.filter(pk=autre.pk, semaine=autre.semaine).exists())

    # ---------- droits ----------

    def test_droits(self):
        note_durand = Note.objects.filter(colleur=self.durand).first()
        self.assertEqual(self.client.get(reverse("collemodifier_colleur", args=(note_durand.pk,))).status_code, 404)
        self.assertEqual(self.client.post(reverse("collemodifier_colleur", args=(note_durand.pk,)),
                                          self.donnees()).status_code, 404)
        # classe hors de celles du colleur
        self.martin.classes.remove(self.mpstar)
        self.assertEqual(self.client.get(reverse("colledeclarer_colleur", args=(self.mpstar.pk,))).status_code, 404)
        # élève : pas d'accès
        self.client.logout()
        self.connecter("lea.garnier")
        reponse = self.client.get(self.adresse)
        self.assertEqual(reponse.status_code, 302)

    # ---------- anciennes adresses ----------

    def test_anciennes_adresses(self):
        self.assertRedirects(self.client.get(reverse("notation_colleur", args=(self.mpsi.pk, 1))), self.adresse,
                             fetch_redirect_response=False)
        reponse = self.client.get(reverse("noteeleves_colleur", args=(self.mpsi.pk, "{}-0".format(self.eleves[0].pk))))
        self.assertRedirects(reponse, self.adresse + "?eleves={}%2C0".format(self.eleves[0].pk),
                             fetch_redirect_response=False)
        note = Note.objects.filter(colleur=self.martin).first()
        self.assertRedirects(self.client.get(reverse("notemodif_colleur", args=(note.pk,))),
                             reverse("collemodifier_colleur", args=(note.pk,)), fetch_redirect_response=False)
        # « Noter » depuis l'agenda : horaire et groupe de la colle du colloscope
        colle = Colle.objects.get(colleur=self.martin, matiere=self.maths, creneau__classe=self.mpsi, semaine=self.semaine)
        reponse = self.client.get(reverse("collenote_colleur", args=(str(colle.pk),)), follow=True)
        form = reponse.context["form"]
        self.assertEqual((form.initial["semaine"], form.initial["jour"]), (SEMAINE, colle.creneau.jour))
        self.assertEqual(form.initial["heures"] * 60 + int(form.initial["minutes"]), colle.creneau.heure)
        self.assertEqual(form.initial["groupe"], colle.groupe_id)
