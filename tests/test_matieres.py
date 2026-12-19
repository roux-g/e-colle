"""Colleur de plusieurs matières (p.martin : maths en MPSI et MP*, informatique en MPSI, colles
individuelles d'une heure) : matière courante mémorisée, boutons de choix de la matière (barre du
haut, notes, résultats), décompte, page « Nouvelle colle » et tableau des notes d'une matière qui
ne se colle pas par groupes."""
from django.urls import reverse

from accueil.models import Classe, Colle, Colleur, Eleve, Matiere, Note, Semaine

from .outils import COLLEUR, TestAvecDonnees

SEMAINE = 30  # dernière semaine de la démonstration : vidée de ses notes avant chaque test
CHANGER = reverse("matiere_colleur")


class MatieresTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.mpstar = Classe.objects.get(nom="MP*")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.info = Matiere.objects.get(nom="informatique")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.semaine = Semaine.objects.get(numero=SEMAINE)
        cls.eleves = list(Eleve.objects.filter(classe=cls.mpsi).order_by("user__last_name")[:3])
        cls.notes_mpsi = reverse("note_colleur", args=(cls.mpsi.pk,))
        cls.declarer_mpsi = reverse("colledeclarer_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        Note.objects.filter(semaine=self.semaine).delete()

    def session_matiere(self):
        return self.client.session.get("matiere")

    def donnees(self, eleves, heures=10, minutes="00"):
        """Données POST d'une colle (vendredi de la semaine SEMAINE), sans groupe."""
        donnees = {"semaine": SEMAINE, "jour": 4, "heures": heures, "minutes": minutes, "groupe": "",
                   "eleves-TOTAL_FORMS": 3, "eleves-INITIAL_FORMS": 0,
                   "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": 3}
        for i in range(3):
            donnees["eleves-{}-eleve".format(i)] = eleves[i].pk if i < len(eleves) else ""
            donnees["eleves-{}-note".format(i)] = "15" if i < len(eleves) else ""
            donnees["eleves-{}-commentaire".format(i)] = ""
            donnees["eleves-{}-id".format(i)] = ""
        return donnees

    # ---------- matière courante ----------

    def test_connexion_reprend_la_derniere_matiere(self):
        # jamais choisie : la première par ordre alphabétique
        self.connecter(COLLEUR, matiere=None)
        self.assertEqual(self.session_matiere(), self.info.pk)
        # choisie, puis reprise à la connexion suivante
        reponse = self.client.post(CHANGER, {"matiere": self.maths.pk, "suivant": self.notes_mpsi})
        self.assertRedirects(reponse, self.notes_mpsi, fetch_redirect_response=False)
        self.martin.refresh_from_db()
        self.assertEqual(self.martin.derniere_matiere, self.maths)
        self.client.logout()
        self.connecter(COLLEUR, matiere=None)
        self.assertEqual(self.session_matiere(), self.maths.pk)
        # matière retirée au colleur depuis : la première de celles qui lui restent
        self.martin.matieres.remove(self.maths)
        try:
            self.client.logout()
            self.connecter(COLLEUR, matiere=None)
            self.assertEqual(self.session_matiere(), self.info.pk)
        finally:
            self.martin.matieres.add(self.maths)

    def test_retour_a_la_page(self):
        self.connecter(COLLEUR)
        resultats = reverse("resultat_colleur", args=(self.mpsi.pk,)) + "?du=2&au=4&tri=moyenne"
        reponse = self.client.post(CHANGER, {"matiere": self.info.pk, "suivant": resultats})
        self.assertRedirects(reponse, resultats, fetch_redirect_response=False)
        self.assertEqual(self.session_matiere(), self.info.pk)
        # page d'une colle : retour au tableau des notes de la classe
        reponse = self.client.post(CHANGER, {"matiere": self.maths.pk, "suivant": self.declarer_mpsi + "?semaine=3"})
        self.assertRedirects(reponse, self.notes_mpsi, fetch_redirect_response=False)
        # page commune ou sans classe : on y reste
        for page in (reverse("agenda_colleur"), reverse("messages")):
            reponse = self.client.post(CHANGER, {"matiere": self.info.pk, "suivant": page})
            self.assertRedirects(reponse, page, fetch_redirect_response=False)

    def test_retour_a_l_accueil(self):
        self.connecter(COLLEUR)
        accueil = reverse("action_colleur")
        # classe sans cette matière : accueil, avec un message
        reponse = self.client.post(CHANGER, {"matiere": self.info.pk,
                                             "suivant": reverse("note_colleur", args=(self.mpstar.pk,))})
        self.assertRedirects(reponse, accueil, fetch_redirect_response=False)
        self.assertContains(self.client.get(accueil), "Vous ne collez pas en Informatique en MP*")
        # page d'un objet précis, adresse inconnue ou d'un autre site
        note = Note.objects.filter(colleur=self.martin, matiere=self.maths).first()
        for suivant in (reverse("collemodifier_colleur", args=(note.pk,)), "/nulle/part", "https://exemple.org/", ""):
            reponse = self.client.post(CHANGER, {"matiere": self.maths.pk, "suivant": suivant})
            self.assertRedirects(reponse, accueil, fetch_redirect_response=False)

    def test_refus(self):
        self.connecter(COLLEUR)
        physique = Matiere.objects.get(nom="physique")
        self.assertEqual(self.client.post(CHANGER, {"matiere": physique.pk}).status_code, 404)
        self.assertEqual(self.client.post(CHANGER, {"matiere": "x"}).status_code, 404)
        # GET (ancienne adresse comprise) : rien ne change
        self.assertEqual(self.client.get(CHANGER).status_code, 405)
        self.client.get(reverse("changemat_colleur", args=(self.info.pk,)))
        self.assertEqual(self.session_matiere(), self.maths.pk)

    def test_agenda_memorise_la_matiere(self):
        # noter depuis l'agenda une colle d'une autre matière en fait la matière courante
        self.connecter(COLLEUR)
        colle = Colle.objects.filter(colleur=self.martin, matiere=self.info).first()
        self.client.get(reverse("collenoteeleve_colleur", args=(colle.pk,)))
        self.martin.refresh_from_db()
        self.assertEqual((self.session_matiere(), self.martin.derniere_matiere_id), (self.info.pk, self.info.pk))

    # ---------- boutons de choix ----------

    def test_boutons(self):
        self.connecter(COLLEUR)
        contenu = self.client.get(reverse("action_colleur")).content.decode()
        self.assertIn('id="ec-matiere-barre"', contenu)
        self.assertIn('form="ec-matiere-barre" name="matiere" value="{}"'.format(self.info.pk), contenu)
        self.assertNotIn("changemat", contenu)
        # tableau des notes : les deux matières de MPSI, sans l'ancienne pastille sous le titre
        contenu = self.client.get(self.notes_mpsi).content.decode()
        self.assertIn('form="ec-matiere-page" name="matiere" value="{}"'.format(self.info.pk), contenu)
        self.assertIn('id="ec-matiere-page"', contenu)
        # MP* : une seule matière, simple étiquette
        contenu = self.client.get(reverse("note_colleur", args=(self.mpstar.pk,))).content.decode()
        self.assertNotIn('form="ec-matiere-page"', contenu)
        self.assertIn("ec-choix-matiere-seule", contenu)
        # résultats : matière dans le titre et dans la marge ; résumé au-dessus du tableau seulement sur
        # téléphone (options repliées)
        contenu = self.client.get(reverse("resultat_colleur", args=(self.mpsi.pk,))).content.decode()
        self.assertIn("Résultats de MPSI <span class=\"text-nowrap\">(Mathématiques – 20 min)</span>", contenu)
        self.assertIn('form="ec-matiere-page" name="matiere" value="{}"'.format(self.info.pk), contenu)
        self.assertEqual(contenu.count("ec-resultats-resume"), 1)
        self.assertIn('class="ec-resultats-resume small text-body-secondary d-md-none"', contenu)

    def test_choix_de_la_classe_des_notes(self):
        self.connecter(COLLEUR)
        notes_mpstar = reverse("note_colleur", args=(self.mpstar.pk,))
        # bouton de la classe, à gauche de celui de la matière : liens vers les notes des deux classes
        contenu = self.client.get(self.notes_mpsi).content.decode()
        self.assertIn('title="Classe : MPSI (changer)"', contenu)
        self.assertIn('href="{}"'.format(notes_mpstar), contenu)
        self.assertLess(contenu.index('title="Classe : MPSI'), contenu.index('form="ec-matiere-page"'))
        self.assertNotIn("ec-clignote", contenu)
        # informatique en MPSI, puis MP* (pas d'informatique) : passage aux maths, bouton qui clignote
        self.client.post(CHANGER, {"matiere": self.info.pk})
        reponse = self.client.get(notes_mpstar)
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.context["matiere"], self.maths)
        self.assertContains(reponse, "ec-clignote", count=1)
        self.assertNotContains(reponse, "Vous ne collez pas")
        self.martin.refresh_from_db()
        self.assertEqual((self.session_matiere(), self.martin.derniere_matiere_id), (self.maths.pk, self.maths.pk))
        self.assertNotContains(self.client.get(notes_mpstar), "ec-clignote")
        # une seule classe : simple étiquette
        self.martin.classes.remove(self.mpstar)
        contenu = self.client.get(self.notes_mpsi).content.decode()
        self.assertIn('ec-choix-matiere-seule" title="Classe : MPSI"', contenu)
        self.assertNotIn('href="{}"'.format(notes_mpstar), contenu)

    # ---------- décompte ----------

    def test_decompte(self):
        self.connecter(COLLEUR)
        contenu = self.client.get(reverse("decompte_colleur")).content.decode()
        debut = contenu.index("<h2>Informatique</h2>")
        informatique = contenu[debut:contenu.index("<h2>Mathématiques</h2>")]
        self.assertIn("MPSI", informatique)
        self.assertNotIn("MP*", informatique)  # pas d'informatique en MP*
        self.assertIn("MP*", contenu[contenu.index("<h2>Mathématiques</h2>"):])

    # ---------- colles individuelles (informatique, 60 min) ----------

    def test_declaration_individuelle(self):
        self.connecter(COLLEUR, matiere="informatique")
        contenu = self.client.get(self.declarer_mpsi).content.decode()
        self.assertNotIn('name="groupe"', contenu)
        self.assertIn('name="eleves-0-eleve"', contenu)
        self.assertNotIn('name="eleves-1-eleve"', contenu)
        self.assertIn("Informatique – 60 min · MPSI · colle individuelle", contenu)
        # un élève : enregistré ; deux : refusé
        reponse = self.client.post(self.declarer_mpsi, self.donnees(self.eleves[:1]))
        self.assertRedirects(reponse, self.notes_mpsi, fetch_redirect_response=False)
        self.assertEqual(Note.objects.filter(semaine=self.semaine, matiere=self.info).count(), 1)
        reponse = self.client.post(self.declarer_mpsi, self.donnees(self.eleves[1:3], heures=11))
        self.assertContains(reponse, "Un seul élève par colle en Informatique")
        # le même élève peut avoir deux colles d'informatique la même semaine
        reponse = self.client.post(self.declarer_mpsi, self.donnees(self.eleves[:1], heures=11))
        self.assertEqual(reponse.status_code, 302)
        # colle suivante : une heure plus tard
        contenu = self.client.get(self.declarer_mpsi).content.decode()
        self.assertIn('name="heures" value="12"', contenu)

    def test_suggestion_de_l_eleve_du_colloscope(self):
        self.connecter(COLLEUR, matiere="informatique")
        colle = Colle.objects.filter(colleur=self.martin, matiere=self.info, semaine__numero=5).select_related("creneau").first()
        reponse = self.client.get(self.declarer_mpsi, {"semaine": 5, "jour": colle.creneau.jour, "heure": colle.creneau.heure})
        contenu = reponse.content.decode()
        self.assertIn('data-suggestion="1"', contenu)
        self.assertIn('<option value="{}" selected>'.format(colle.eleve_id), contenu)

    def test_modification_garde_toutes_les_notes(self):
        # colle individuelle ancienne avec deux élèves au même créneau : les deux restent modifiables
        self.connecter(COLLEUR, matiere="informatique")
        for eleve in self.eleves[:2]:
            note = Note(colleur=self.martin, matiere=self.info, classe=self.mpsi, semaine=self.semaine, jour=4,
                        heure=600, eleve=eleve, note=12, rattrapee=False)
            note.update()
            note.save()
        contenu = self.client.get(reverse("collemodifier_colleur", args=(note.pk,))).content.decode()
        self.assertIn('name="eleves-1-eleve"', contenu)
        self.assertNotIn('name="eleves-2-eleve"', contenu)

    def test_decalage_des_colles_courtes(self):
        self.connecter(COLLEUR, matiere="informatique")
        for duree, attendu in ((30, ("10", "30")), (45, ("10", "45")), (15, ("10", "15")), (40, ("11", "00"))):
            Matiere.objects.filter(pk=self.info.pk).update(temps=duree)
            self.client.post(self.declarer_mpsi, self.donnees(self.eleves[:1]))
            contenu = self.client.get(self.declarer_mpsi).content.decode()
            self.assertIn('name="heures" value="{}"'.format(attendu[0]), contenu, duree)
            self.assertIn('name="minutes" value="{}"'.format(attendu[1]), contenu, duree)
            Note.objects.filter(semaine=self.semaine).delete()

    def test_tableau_sans_colonne_groupe(self):
        self.connecter(COLLEUR, matiere="informatique")
        contenu = self.client.get(self.notes_mpsi).content.decode()
        self.assertNotIn('<th scope="col" class="text-center">Groupe</th>', contenu)
        self.assertNotIn("et groupes se modifient", contenu)
        self.connecter(COLLEUR)
        contenu = self.client.get(self.notes_mpsi).content.decode()
        self.assertIn('<th scope="col" class="text-center">Groupe</th>', contenu)
