"""Page « Élèves » du professeur principal (colleur.views.eleves, calcul
accueil.resultats.resultats_eleve) : résultats d'un élève dans toutes ses matières, choix de l'élève
et de la période (bande d'options en GET, htmx), mémoire du dernier élève, droits d'accès."""
from django.db.models import Avg
from django.test import Client
from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Note, Semaine
from accueil.resultats import resultats_classe, resultats_eleve

from .outils import COLLEUR, ELEVE, TestAvecDonnees


class ElevesColleurTests(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.mpstar = Classe.objects.get(nom="MP*")
        self.page = reverse("eleves_colleur", args=[self.mpsi.pk])
        self.semaines = list(Semaine.objects.order_by("lundi"))
        self.connecter(COLLEUR)  # p.martin : professeur principal de MPSI

    def eleves_mpsi(self):
        return list(Eleve.objects.filter(classe=self.mpsi).select_related("user")
                    .order_by("user__last_name", "user__first_name"))

    # ---------- calcul ----------

    def test_calcul(self):
        eleve = self.eleves_mpsi()[3]
        resultats = resultats_eleve(eleve)
        notes = Note.objects.filter(eleve=eleve)
        self.assertEqual(resultats.nb_notes, notes.count())
        self.assertEqual({l.matiere.pk for l in resultats.lignes}, set(notes.values_list("matiere", flat=True)))
        self.assertEqual([s.lundi for s in resultats.semaines], sorted(set(notes.values_list("semaine__lundi", flat=True))))
        for ligne in resultats.lignes:
            attendue = notes.filter(matiere=ligne.matiere, note__lte=20).aggregate(m=Avg("note"))["m"]
            if attendue is None:
                self.assertIsNone(ligne.moyenne)
                continue
            self.assertAlmostEqual(ligne.moyenne, attendue)
            # même rang que sur la page des résultats de la classe
            classe = {l.eleve.pk: l for l in resultats_classe(ligne.matiere, self.mpsi).lignes}
            self.assertEqual(ligne.rang, classe[eleve.pk].rang)

    def test_calcul_sur_une_periode(self):
        eleve = self.eleves_mpsi()[0]
        s2, s5 = self.semaines[1], self.semaines[4]
        resultats = resultats_eleve(eleve, s2, s5)
        self.assertTrue(all(s2.lundi <= s.lundi <= s5.lundi for s in resultats.semaines))
        self.assertEqual(resultats.nb_notes, Note.objects.filter(eleve=eleve, semaine__lundi__range=(s2.lundi, s5.lundi)).count())

    # ---------- page ----------

    def test_page(self):
        reponse = self.client.get(self.page)
        premier = self.eleves_mpsi()[0]
        self.assertPageEntiere(reponse, "Élèves de MPSI", 'class="card ec-bande-filtres"', "data-ec-liste-vide",
                               "data-ec-liste-navigation", 'data-ec-liste-pas="1"', 'name="du"', 'name="au"',
                               "Toute l'année", "ec-tableau-resultats", "data-ec-infobulle",
                               premier.user.last_name.upper())
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn('<table class="accueil"', contenu)
        self.assertEqual(reponse.context["eleve"], premier)  # sans choix : le premier par ordre alphabétique

    def test_choix_de_l_eleve_et_memoire(self):
        eleve = self.eleves_mpsi()[5]
        reponse = self.client.get(self.page, {"eleve": eleve.pk})
        self.assertContains(reponse, "<strong>{} {}</strong>".format(eleve.user.last_name.upper(), eleve.user.first_name.title()))
        # sans élève dans l'adresse : le dernier consulté
        self.assertEqual(self.client.get(self.page).context["eleve"], eleve)

    def test_htmx(self):
        eleve = self.eleves_mpsi()[2]
        s2, s4 = self.semaines[1], self.semaines[3]
        reponse = self.get_htmx(self.page, {"eleve": eleve.pk, "du": s2.numero, "au": s4.numero})
        self.assertFragment(reponse, "ec-tableau-resultats", "semaines {} à {}".format(s2.numero, s4.numero))
        contenu = reponse.content.decode()
        self.assertNotIn("ec-bande-filtres", contenu)  # la bande d'options n'est pas renvoyée
        for semaine in self.semaines:
            if not (s2.lundi <= semaine.lundi <= s4.lundi):
                self.assertNotIn(">S{}</th>".format(semaine.numero), contenu)

    def test_periode_sans_note(self):
        reponse = self.client.get(self.page, {"du": self.semaines[-2].numero, "au": self.semaines[-1].numero})
        self.assertContains(reponse, "Aucune note sur cette période.")

    def test_eleve_d_une_autre_classe(self):
        intrus = Eleve.objects.filter(classe=self.mpstar).select_related("user").first()
        reponse = self.client.get(self.page, {"eleve": intrus.pk})
        self.assertContains(reponse, "Élève inconnu dans cette classe.")
        self.assertEqual(reponse.context["eleve"].classe, self.mpsi)
        self.assertNotContains(reponse, intrus.user.last_name.upper())
        # le dernier élève retenu en session doit aussi être de la classe
        session = self.client.session
        session["eleve"] = intrus.pk
        session.save()
        self.assertEqual(self.client.get(self.page).context["eleve"].classe, self.mpsi)

    def test_classe_sans_eleve(self):
        vide = Classe.objects.create(nom="PCSI", annee=1, profprincipal=Colleur.objects.get(user__username=COLLEUR))
        reponse = self.client.get(reverse("eleves_colleur", args=[vide.pk]))
        self.assertContains(reponse, "Aucun élève dans cette classe.")

    def test_acces(self):
        self.assertEqual(Client().get(self.page).status_code, 302)
        eleve = Client()
        self.connecter(ELEVE, client=eleve)
        self.assertEqual(eleve.get(self.page).status_code, 302)
        durand = Client()
        self.connecter("c.durand", client=durand)  # professeur principal de MP*, pas de MPSI
        self.assertEqual(durand.get(self.page).status_code, 403)
        self.assertEqual(durand.get(reverse("eleves_colleur", args=[self.mpstar.pk])).status_code, 200)
