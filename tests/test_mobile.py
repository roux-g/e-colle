"""Affichage sur téléphone des pages du colleur : balisage dont dépendent les fiches du tableau des
notes et de l'agenda (ecolle.css, 3.j et 3.k), les boutons « n.n » / « Abs » au toucher (ecolle.js,
section 12 : identifiant du champ, touche Entrée du clavier virtuel), la page des résultats réduite à
trois colonnes et ses options repliables, les libellés courts de la barre d'actions.
Le rendu lui-même (CSS, JavaScript) n'est pas testé : il se vérifie dans le navigateur."""
from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Matiere, Note

from .outils import COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees


class MobileColleurTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.notes = reverse("note_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        self.connecter(COLLEUR)

    # ---------- tableau des notes ----------

    def test_tableau_des_notes(self):
        contenu = self.client.get(self.notes).content.decode()
        # une cellule « crayon de la colle » (réservée au téléphone) par colle, sur sa première ligne
        nb_colles = contenu.count(" ec-ligne-colle")
        self.assertGreater(nb_colles, 0)
        self.assertEqual(contenu.count('class="ec-cellule-colle d-md-none"'), nb_colles)
        self.assertEqual(contenu.count("ec-crayon-colle"), nb_colles)  # bouton bleu, distinct des autres crayons
        self.assertIn("ec-action-modifier", contenu)  # crayon de chaque ligne, masqué sur téléphone
        self.assertIn('class="ec-semaine-libelle d-md-none"', contenu)
        self.assertIn('class="ec-cellule-date ', contenu)
        self.assertIn('class="ec-cellule-heure ', contenu)
        # champ de note : identifiant (focus rendu par htmx) et touche Entrée « suivant »
        note = Note.objects.filter(colleur=self.martin, matiere=self.maths, classe=self.mpsi).first()
        self.assertIn('id="note-{}"'.format(note.pk), contenu)
        self.assertIn('enterkeyhint="next"', contenu)

    def test_cellule_de_note_renvoyee_par_htmx(self):
        note = Note.objects.filter(colleur=self.martin, matiere=self.maths, classe=self.mpsi, note__lte=20).first()
        reponse = self.post_htmx(reverse("notevaleur_colleur", args=(note.pk,)), {"note": "Abs"})
        self.assertFragment(reponse, 'id="note-{}"'.format(note.pk), 'enterkeyhint="next"', 'value="Abs"')

    def test_colle_prevue(self):
        # une semaine dupliquée : colles prévues, sans crayon de colle réservé au téléphone (leurs
        # boutons ✓, crayon, poubelle passent sur la ligne de la colle)
        numero = Note.objects.filter(colleur=self.martin, matiere=self.maths, classe=self.mpsi) \
            .order_by("-semaine__lundi").first().semaine.numero
        reponse = self.post_htmx(reverse("notedupliquer_colleur", args=(self.mpsi.pk, numero)))
        contenu = reponse.content.decode()
        self.assertIn("ec-virtuelle", contenu)
        # colle passée : champs de note (touche « suivant » du clavier) ; à venir : pas de champ
        self.assertTrue('data-ec-conversion="p' in contenu or "ec-note-a-venir" in contenu)
        nb_prevues = contenu.count('class="ec-debut-semaine ec-ligne-colle ec-virtuelle"') \
            + contenu.count('class="ec-debut-colle ec-ligne-colle ec-virtuelle"')
        self.assertGreater(nb_prevues, 0)
        self.assertEqual(contenu.count('class="ec-cellule-colle d-md-none"'), contenu.count(" ec-ligne-colle") - nb_prevues)
        self.assertEqual(contenu.count("ec-crayon-colle"), contenu.count(" ec-ligne-colle"))  # prévues comprises

    # ---------- agenda ----------

    def test_agenda(self):
        contenu = self.client.get(reverse("agenda_colleur")).content.decode()
        self.assertIn('data-ec-etiquette="Groupe"', contenu)
        self.assertIn('data-ec-etiquette="Salle"', contenu)
        self.assertIn('enterkeyhint="done"', contenu)

    # ---------- nouvelle colle : barre d'actions ----------

    def test_barre_d_actions(self):
        contenu = self.client.get(reverse("colledeclarer_colleur", args=(self.mpsi.pk,))).content.decode()
        self.assertIn('<span class="d-sm-none">Suivante</span>', contenu)
        self.assertIn('<span class="d-none d-sm-inline">Enregistrer et saisir la suivante</span>', contenu)
        self.assertIn('bi-x-lg me-0 d-sm-none', contenu)
        # nom de l'établissement masqué sur téléphone (barre du haut sur une ligne)
        self.assertIn('class="ec-brand-etab d-none d-sm-block"', contenu)

    def test_horaire_compact(self):
        contenu = self.client.get(reverse("colledeclarer_colleur", args=(self.mpsi.pk,))).content.decode()
        # libellés masqués sur téléphone par leur classe (gardés pour les lecteurs d'écran)
        for libelle in ("Semaine :", "Jour :", "Heure :"):
            self.assertIn('class="ec-libelle-horaire">{}</label>'.format(libelle), contenu)
        self.assertIn('<span class="d-sm-none">En cours</span>', contenu)
        self.assertIn("ec-horaire-champ ec-horaire-rattrapage", contenu)

    # ---------- menu principal et accueil ----------

    def test_menu_sans_plus_sur_telephone(self):
        contenu = self.client.get(reverse("action_colleur")).content.decode()
        # « Plus » seulement dans la barre complète ; ses rubriques, dans le menu replié (☰)
        self.assertIn('<li class="nav-item dropdown d-none d-xl-block">', contenu)
        self.assertIn('<li class="nav-item d-xl-none"><a class="nav-link" href="{}">'.format(reverse("agenda_colleur")), contenu)
        for rubrique, icone in (("Colloscope", "calendar3"), ("Documents", "folder2-open"),
                                ("Trombinoscope", "person-badge"), ("Groupes de colle", "diagram-3")):
            self.assertIn('<li class="nav-item dropdown d-xl-none">\n\t\t<a class="nav-link dropdown-toggle" href="#" role="button" '
                          'data-bs-toggle="dropdown" aria-expanded="false"><i class="bi bi-{}"></i>{}</a>'.format(icone, rubrique), contenu)
        self.assertIn(reverse("trombinoscope_colleur", args=(self.mpsi.pk,)), contenu)
        # boutons « Mon agenda » et « Décompte » de l'accueil masqués sur téléphone
        self.assertIn('<div class="ec-actions d-none d-md-flex">', contenu)

    # ---------- notes : seul le crayon ouvre la liste ----------

    def test_nom_et_groupe_modifiables(self):
        contenu = self.client.get(self.notes).content.decode()
        self.assertEqual(contenu.count('<span class="ec-editable-texte">'), contenu.count('class="ec-editable"'))
        self.assertGreater(contenu.count('<span class="ec-editable-texte">'), 0)

    # ---------- résultats ----------

    def test_resultats(self):
        contenu = self.client.get(reverse("resultat_colleur", args=(self.mpsi.pk,))).content.decode()
        # options repliables (ouvertes sans JavaScript), colonnes des semaines repérées, nom tronquable
        self.assertIn('<details class="ec-options" open data-ec-options>', contenu)
        self.assertIn("Options d'affichage", contenu)
        self.assertIn("ec-col-semaine", contenu)
        self.assertEqual(contenu.count('class="ec-nom-eleve"'), Eleve.objects.filter(classe=self.mpsi).count())
        self.assertIn("Le détail des notes par semaine s'affiche sur un écran plus large.", contenu)
        # résumé de la période, sur téléphone seulement (options repliées)
        self.assertIn('class="ec-resultats-resume small text-body-secondary d-md-none">Semaines ', contenu)
        # renvoyé avec les résultats par htmx
        reponse = self.get_htmx(reverse("resultat_colleur", args=(self.mpsi.pk,)), {"tri": "moyenne"})
        self.assertFragment(reponse, "ec-resultats-resume small text-body-secondary d-md-none", "ec-col-semaine")


class MobileAutresRolesTests(TestAvecDonnees):
    """Pages partagées avec d'autres rôles : agenda de l'élève, résultats du secrétariat."""

    def test_agenda_de_l_eleve(self):
        self.connecter(ELEVE)
        contenu = self.client.get(reverse("agenda_eleve")).content.decode()
        self.assertIn('data-ec-etiquette="Salle"', contenu)

    def test_resultats_du_secretariat(self):
        self.connecter(SECRETARIAT)
        mpsi = Classe.objects.get(nom="MPSI")
        maths = Matiere.objects.get(nom="mathématiques")
        contenu = self.client.get(reverse("resultats_secret"), {"classe": mpsi.pk, "matiere": maths.pk}).content.decode()
        self.assertIn("data-ec-options", contenu)
        self.assertIn("ec-col-semaine", contenu)
        # le secrétariat garde son résumé habituel (classe et matière), sur tous les écrans
        self.assertIn('<p class="ec-resultats-resume">', contenu)
        self.assertNotIn("d-md-none\">Toute", contenu)
