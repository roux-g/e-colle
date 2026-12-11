"""Lot 1c : agenda du colleur (colleur/agenda.py) — dates (bug SQLite), élèves de chaque colle,
saisie rapide des notes, modification d'une note depuis l'agenda, droits."""
from datetime import date, timedelta

from django.urls import reverse

from accueil.models import Classe, Colle, Colleur, Creneau, Eleve, Groupe, Matiere, Note, Programme, Semaine
from colleur.declaration import ABS, NN

from .outils import COLLEUR, TestAvecDonnees

AGENDA = reverse("agenda_colleur")
NOTER = reverse("agendanoter_colleur")


def semaine_du(lundi, numeros_libres):
    """Semaine de colle commençant ce lundi (créée avec un numéro libre si besoin)."""
    semaine = Semaine.objects.filter(lundi=lundi).first()
    return semaine or Semaine.objects.create(lundi=lundi, numero=numeros_libres.pop(0))


class AgendaTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.durand = Colleur.objects.get(user__username="c.durand")
        cls.groupe = Groupe.objects.get(classe=cls.mpsi, nom=1)
        cls.eleves = list(Eleve.objects.filter(groupe=cls.groupe).order_by("user__last_name"))
        lundi = date.today() - timedelta(days=date.today().weekday())
        libres = [n for n in range(31, 37) if not Semaine.objects.filter(numero=n).exists()]
        cls.passee = semaine_du(lundi - timedelta(weeks=1), libres)
        cls.future = semaine_du(lundi + timedelta(weeks=1), libres)
        creneau = Creneau.objects.create(classe=cls.mpsi, jour=0, heure=600, salle="Z01")
        cls.colle = Colle.objects.create(creneau=creneau, colleur=cls.martin, matiere=cls.maths, groupe=cls.groupe,
                                         classe=cls.mpsi, semaine=cls.passee)
        cls.colle_future = Colle.objects.create(creneau=creneau, colleur=cls.martin, matiere=cls.maths,
                                                groupe=cls.groupe, classe=cls.mpsi, semaine=cls.future)
        creneau2 = Creneau.objects.create(classe=cls.mpsi, jour=1, heure=600, salle="Z02")
        cls.colle_durand = Colle.objects.create(creneau=creneau2, colleur=cls.durand, matiere=cls.maths,
                                                groupe=cls.groupe, classe=cls.mpsi, semaine=cls.passee)

    def setUp(self):
        # les élèves du groupe n'ont pas encore de note de maths de p.martin ces semaines-là
        Note.objects.filter(colleur=self.martin, matiere=self.maths, eleve__in=self.eleves,
                            semaine__in=(self.passee, self.future)).delete()
        self.connecter(COLLEUR)

    def donnees(self, colle=None, notes=("12", "a", "")):
        donnees = {"creneau": "c{}".format((colle or self.colle).pk)}
        for eleve, valeur in zip(self.eleves, notes):
            donnees["note-{}".format(eleve.pk)] = valeur
        return donnees

    # ---------- affichage ----------

    def test_date_calculee_par_sqlite(self):
        # date_plus_jour (accueil/models/autre.py) : la date n'est plus NULL sous SQLite
        lignes = [l for l in Colle.objects.agenda(self.martin) if not l["is_planche"]
                  and str(self.colle.pk) in str(l["id_colles"]).split(",")]
        self.assertEqual(str(lignes[0]["jour"])[:10], self.passee.lundi.isoformat())

    def test_affichage(self):
        reponse = self.client.get(AGENDA)
        self.assertPageEntiere(reponse, "Mon agenda", "agenda.js", "Z01")
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertIn(self.passee.lundi.strftime("%d/%m"), contenu)  # date affichée (téléphone)
        # colle passée sans note : un champ par élève ; colle à venir : noms seuls
        self.assertIn('value="c{}"'.format(self.colle.pk), contenu)
        self.assertNotIn('value="c{}"'.format(self.colle_future.pk), contenu)
        for eleve in self.eleves:
            self.assertIn('name="note-{}"'.format(eleve.pk), contenu)
        # lien vers la page complète, pré-remplie
        self.assertIn(reverse("collenote_colleur", args=(str(self.colle.pk),)), contenu)
        # colle d'un autre colleur absente
        self.assertNotIn("Z02", contenu)
        # tableau ajusté à son contenu et centré
        self.assertIn("ec-cadre-ajuste", contenu)

    def test_colonne_programme(self):
        # démonstration : aucun programme -> colonne masquée
        self.assertNotIn(">Programme</th>", self.client.get(AGENDA).content.decode())
        programme = Programme.objects.create(classe=self.mpsi, matiere=self.maths, titre="Séries entières",
                                             detail="Rayon de convergence")
        programme.semaine.add(self.future)
        contenu = self.client.get(AGENDA).content.decode()
        for texte in (">Programme</th>", "Séries entières", "Rayon de convergence"):
            self.assertIn(texte, contenu)

    # ---------- saisie rapide ----------

    def test_saisie_rapide(self):
        reponse = self.post_htmx(NOTER, self.donnees())
        self.assertFragment(reponse, 'id="agenda-c{}"'.format(self.colle.pk), 'name="contexte" value="agenda"')
        self.assertNotification(reponse, "3 notes enregistrées")
        notes = {n.eleve_id: n for n in Note.objects.filter(semaine=self.passee, colleur=self.martin, matiere=self.maths,
                                                            eleve__in=self.eleves)}
        self.assertEqual([notes[e.pk].note for e in self.eleves], [12, ABS, NN])
        for note in notes.values():
            self.assertEqual((note.jour, note.heure, note.classe, note.matiere), (0, 600, self.mpsi, self.maths))
            self.assertEqual(note.date_colle, self.passee.lundi)
        # la ligne est désormais notée : nouvelle saisie refusée
        reponse = self.post_htmx(NOTER, self.donnees())
        self.assertNotification(reponse, "Cette colle a déjà des notes")
        self.assertEqual(Note.objects.filter(semaine=self.passee, colleur=self.martin, matiere=self.maths, eleve__in=self.eleves).count(), 3)
        # page : notes modifiables sur place
        contenu = self.client.get(AGENDA).content.decode()
        self.assertIn(reverse("notevaleur_colleur", args=(notes[self.eleves[0].pk].pk,)), contenu)
        self.assertIn(reverse("collemodifier_colleur", args=(notes[self.eleves[0].pk].pk,)), contenu)

    def test_saisie_sans_javascript(self):
        reponse = self.client.post(NOTER, self.donnees())
        self.assertRedirects(reponse, AGENDA, fetch_redirect_response=False)
        self.assertEqual(Note.objects.filter(semaine=self.passee, colleur=self.martin, matiere=self.maths, eleve__in=self.eleves).count(), 3)
        # la confirmation, en tête de la page suivante, propose aussi « Annuler »
        self.assertContains(self.client.get(AGENDA), 'action="{}"'.format(reverse("saisieannuler_colleur")))

    def test_saisie_a_chaque_note(self):
        """Chaque champ envoie la ligne à sa modification ; sans aucune note, rien n'est fait ; les
        notes créées gardent la place du champ (data-ec-ancienne) ; la saisie peut être annulée."""
        contenu = self.client.get(AGENDA).content.decode()
        cle = "c{}".format(self.colle.pk)
        self.assertIn('data-ec-place="{0}-{1}" data-ec-conversion="{0}"'.format(cle, self.eleves[0].pk), contenu)
        self.assertEqual(self.post_htmx(NOTER, self.donnees(notes=("", "", ""))).status_code, 204)
        notes = Note.objects.filter(semaine=self.passee, colleur=self.martin, matiere=self.maths, eleve__in=self.eleves)
        self.assertFalse(notes.exists())
        reponse = self.post_htmx(NOTER, self.donnees(notes=("", "13", "")))
        self.assertEqual(sorted(notes.values_list("note", flat=True)), [13, NN, NN])
        note = notes.get(eleve=self.eleves[1])
        self.assertFragment(reponse, 'data-ec-place="n{}" data-ec-ancienne="{}-{}"'.format(note.pk, cle, self.eleves[1].pk))
        reponse = self.post_htmx(reverse("saisieannuler_colleur"))
        self.assertEqual(reponse["HX-Refresh"], "true")
        self.assertFalse(notes.exists())
        self.assertContains(self.client.get(AGENDA), "Saisie annulée : 3 notes supprimées.")

    def test_saisie_refusee(self):
        # note invalide : rien n'est enregistré, les valeurs saisies sont gardées
        reponse = self.post_htmx(NOTER, self.donnees(notes=("25", "a", "")))
        self.assertFragment(reponse, 'value="25"')
        self.assertNotification(reponse, "Note entière de 0 à 20")
        # colle à venir
        reponse = self.post_htmx(NOTER, self.donnees(colle=self.colle_future))
        self.assertNotification(reponse, "pas encore eu lieu")
        self.assertFalse(Note.objects.filter(semaine__in=(self.passee, self.future), colleur=self.martin, matiere=self.maths,
                                             eleve__in=self.eleves).exists())

    def test_droits(self):
        # les données de démonstration peuvent déjà contenir des notes de c.durand cette semaine-là
        # (selon la date du jour) : on vérifie qu'aucune n'est ajoutée
        notes_durand = Note.objects.filter(semaine=self.passee, colleur=self.durand, eleve__in=self.eleves)
        avant = notes_durand.count()
        self.assertEqual(self.post_htmx(NOTER, self.donnees(colle=self.colle_durand)).status_code, 404)
        self.assertEqual(self.post_htmx(NOTER, {"creneau": "x1"}).status_code, 404)
        self.assertEqual(self.client.get(NOTER).status_code, 405)
        self.assertEqual(notes_durand.count(), avant)

    # ---------- note déjà saisie ----------

    def test_modifier_une_note_depuis_l_agenda(self):
        self.post_htmx(NOTER, self.donnees())
        note = Note.objects.get(semaine=self.passee, colleur=self.martin, eleve=self.eleves[0])
        reponse = self.post_htmx(reverse("notevaleur_colleur", args=(note.pk,)), {"note": "17", "contexte": "agenda"})
        self.assertFragment(reponse, 'class="ec-agenda-eleve"', 'value="17"', "ec-coche")
        self.assertEqual(Note.objects.get(pk=note.pk).note, 17)
