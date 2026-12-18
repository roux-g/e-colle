"""Page « Élèves » du professeur principal (colleur.views.eleves, calcul
accueil.resultats.resultats_eleve) : résultats d'un élève dans toutes ses matières, choix de l'élève
et de la période (bande d'options en GET, htmx), mémoire du dernier élève, droits d'accès (dont
celui que le professeur principal accorde à ses collègues), exports de l'élève et de la classe."""
import csv
from io import BytesIO, StringIO

from django.db.models import Avg
from django.test import Client
from django.urls import reverse

from openpyxl import load_workbook
from unidecode import unidecode

from accueil.models import Classe, Colleur, Eleve, Matiere, Note, Prof, Semaine
from accueil.resultats import libelles_matieres, resultats_classe, resultats_eleve, synthese_classe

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

    # ---------- droit accordé aux collègues (page « Mon compte », Prof.voir_eleves) ----------

    def test_collegue_autorise(self):
        bernard = Client()
        self.connecter("s.bernard", client=bernard)  # professeur de MPSI, pas professeur principal
        export = reverse("elevesexport_colleur", args=[self.mpsi.pk, "classe", "csv"])
        self.assertEqual(bernard.get(self.page).status_code, 403)
        self.assertEqual(bernard.get(export).status_code, 403)
        self.assertNotIn(self.page, bernard.get(reverse("action_colleur")).content.decode())
        self.client.post(reverse("profil_droits", args=[self.mpsi.pk]),
                         {"eleves": [Colleur.objects.get(user__username="s.bernard").pk]})
        self.assertEqual(bernard.get(self.page).status_code, 200)
        self.assertEqual(bernard.get(export).status_code, 200)
        accueil = bernard.get(reverse("action_colleur")).content.decode()
        self.assertEqual(accueil.count('href="{}"'.format(self.page)), 2)  # menu et carte de la classe
        # le droit ne vaut que pour la classe du professeur principal qui l'accorde
        self.assertEqual(bernard.get(reverse("eleves_colleur", args=[self.mpstar.pk])).status_code, 403)

    # ---------- menu du colleur ----------

    def test_menu_eleves_une_ou_plusieurs_classes(self):
        """Une seule classe : lien direct ; plusieurs : menu des classes."""
        lien = '<li class="nav-item"><a class="nav-link" href="{}"><i class="bi bi-person-lines-fill"></i>Élèves</a></li>'
        self.assertContains(self.client.get(reverse("action_colleur")), lien.format(self.page), html=False)
        Prof.objects.filter(colleur__user__username=COLLEUR, classe=self.mpstar).update(voir_eleves=True)
        if not Prof.objects.filter(colleur__user__username=COLLEUR, classe=self.mpstar).exists():
            Prof.objects.create(colleur=Colleur.objects.get(user__username=COLLEUR), classe=self.mpstar,
                                matiere=Matiere.objects.get(nom="mathématiques"), modifgroupe=False,
                                modifcolloscope=False, voir_eleves=True)
        contenu = self.client.get(reverse("action_colleur")).content.decode()
        self.assertNotIn(lien.format(self.page), contenu)
        self.assertIn('<i class="bi bi-person-lines-fill"></i>Élèves</a>\n\t\t<ul class="dropdown-menu">', contenu)
        self.assertIn('href="{}">MP*</a>'.format(reverse("eleves_colleur", args=[self.mpstar.pk])), contenu)

    def test_ordre_alphabetique_des_matieres(self):
        """Page et exports : sans tenir compte des majuscules ni des accents."""
        maths = Matiere.objects.get(nom="mathématiques")
        Matiere.objects.filter(pk=maths.pk).update(nom="Mathématiques")
        cle = lambda nom: unidecode(nom).casefold()
        lignes = self.client.get(self.page).context["resultats"].lignes
        libelles = [ligne.libelle for ligne in lignes]
        self.assertEqual(libelles, sorted(libelles, key=cle))
        matieres, _ = synthese_classe(self.mpsi)
        noms = [m.nom for m in matieres]
        self.assertEqual(noms, sorted(noms, key=cle))

    def test_menu(self):
        """Décompte et Élèves dans la barre ; Agenda, Colloscope, Documents dans « Plus »."""
        contenu = self.client.get(reverse("action_colleur")).content.decode()
        barre = contenu[contenu.index('<ul class="navbar-nav me-auto">'):contenu.index("bi-three-dots")]
        plus = contenu[contenu.index("bi-three-dots"):]
        plus = plus[:plus.index("</ul>")]
        self.assertIn('href="{}"><i class="bi bi-clock-history"></i>Décompte</a>'.format(reverse("decompte_colleur")), barre)
        self.assertIn('href="{}"'.format(self.page), barre)
        self.assertLess(barre.index("Résultats"), barre.index("Décompte"))
        self.assertLess(barre.index("Décompte"), barre.index("bi-person-lines-fill"))
        self.assertLess(barre.index("bi-person-lines-fill"), barre.index("Programmes"))
        for url in (reverse("agenda_colleur"), reverse("colloscope_colleur", args=[0, self.mpsi.pk]),
                    reverse("colleur_devoirs", args=[self.mpsi.pk])):
            self.assertIn('href="{}"'.format(url), plus)
            self.assertIn('href="{}"'.format(url), barre)  # répétées dans le menu replié (d-xl-none)
        self.assertIn('<li class="nav-item d-xl-none"><a class="nav-link" href="{}"'.format(reverse("agenda_colleur")), barre)
        self.assertNotIn(reverse("decompte_colleur"), plus)
        self.assertNotIn(self.page, plus)

    # ---------- exports ----------

    def export(self, quoi, format_, client=None, **parametres):
        return (client or self.client).get(reverse("elevesexport_colleur", args=[self.mpsi.pk, quoi, format_]), parametres)

    def test_liens_des_exports(self):
        eleve = self.eleves_mpsi()[4]
        s2, s4 = self.semaines[1], self.semaines[3]
        reponse = self.client.get(self.page, {"eleve": eleve.pk})
        self.assertContains(reponse, 'id="eleves-exports"')
        self.assertContains(reponse, "export/eleve/xlsx?")
        self.assertContains(reponse, "export/classe/csv?")
        # htmx : les liens reviennent « hors bande », avec l'élève et la période choisis
        reponse = self.get_htmx(self.page, {"eleve": eleve.pk, "du": s2.numero, "au": s4.numero})
        self.assertFragment(reponse, 'id="eleves-exports" class="d-flex flex-wrap gap-3 ms-auto" hx-swap-oob="true"',
                            "Exporter (élève)", "Exporter (classe)",
                            "export/eleve/csv?du={}&amp;au={}&amp;eleve={}".format(s2.numero, s4.numero, eleve.pk),
                            "export/classe/xlsx?du={}&amp;au={}".format(s2.numero, s4.numero))

    def test_export_eleve(self):
        eleve = self.eleves_mpsi()[3]
        resultats = resultats_eleve(eleve)
        reponse = self.export("eleve", "csv", eleve=eleve.pk)
        self.assertEqual(reponse["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(".csv", reponse["Content-Disposition"])
        lignes = list(csv.reader(StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(lignes[0][:3], ["Matière", "Rang", "Moyenne"])
        self.assertEqual(len(lignes[0]), 3 + len(resultats.semaines))
        self.assertEqual([l[0] for l in lignes[1:]], libelles_matieres([l.matiere for l in resultats.lignes]))
        feuille = load_workbook(BytesIO(self.export("eleve", "xlsx", eleve=eleve.pk).content)).active
        for numero, ligne in enumerate(resultats.lignes, start=2):
            self.assertEqual(feuille.cell(numero, 2).value, ligne.rang)
            if ligne.moyenne is not None:
                self.assertAlmostEqual(feuille.cell(numero, 3).value, ligne.moyenne)

    def test_export_eleve_d_une_autre_classe(self):
        intrus = Eleve.objects.filter(classe=self.mpstar).first()
        self.assertEqual(self.export("eleve", "csv", eleve=intrus.pk).status_code, 404)
        self.assertEqual(self.export("eleve", "xlsx").status_code, 404)  # sans élève

    def test_export_classe(self):
        s2, s5 = self.semaines[1], self.semaines[4]
        matieres, lignes = synthese_classe(self.mpsi, s2, s5)
        self.assertEqual(len(lignes), Eleve.objects.filter(classe=self.mpsi).count())
        maths = Matiere.objects.filter(nom__iexact="mathématiques").first()
        if maths in matieres:  # même moyenne et même rang que la page des résultats
            i = matieres.index(maths)
            attendus = {l.eleve.pk: (l.moyenne, l.rang) for l in resultats_classe(maths, self.mpsi, s2, s5).lignes}
            for ligne, valeurs in lignes:
                self.assertEqual(valeurs[i], attendus[ligne.eleve.pk])
        reponse = self.export("classe", "csv", du=s2.numero, au=s5.numero)
        self.assertIn("synthese_MPSI_S{}-S{}.csv".format(s2.numero, s5.numero), reponse["Content-Disposition"])
        donnees = list(csv.reader(StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(donnees[0][:2], ["Nom", "Prénom"])
        self.assertEqual(len(donnees[0]), 2 + 2 * len(matieres))
        self.assertEqual(len(donnees), 1 + len(lignes))
        feuille = load_workbook(BytesIO(self.export("classe", "xlsx").content)).active
        self.assertEqual(feuille.cell(1, 1).value, "Nom")
        self.assertTrue(feuille.cell(1, 3).value.endswith(" : moyenne"))

    def test_export_refuse(self):
        durand = Client()
        self.connecter("c.durand", client=durand)  # professeur principal de MP*, pas de MPSI
        self.assertEqual(self.export("classe", "csv", client=durand).status_code, 403)
        self.assertEqual(self.export("eleve", "xlsx", client=durand, eleve=self.eleves_mpsi()[0].pk).status_code, 403)
