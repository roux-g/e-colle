"""Pages « Résultats » du colleur et du secrétariat (accueil/resultats.py, gabarits
partials/resultats/) : calcul (moyennes, rangs, tri), filtres et réponses htmx, droits d'accès,
anciennes adresses, exports CSV et Excel (noms inhabituels, nombres, formules), ordre choisi par
les en-têtes du tableau, choix de la classe par le colleur (bande d'options)."""
import csv
from io import BytesIO, StringIO

from django.db.models import Avg
from django.test import Client
from django.urls import reverse
from openpyxl import load_workbook

from accueil.exports import nom_de_fichier
from accueil.models import Classe, Colleur, Eleve, Matiere, Note, Semaine, User
from accueil.resultats import (TRI_ALPHABETIQUE_INVERSE, TRI_MOYENNE, TRI_MOYENNE_INVERSE, entetes_tri,
                               resultats_classe)

from .outils import COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees

# noms inhabituels : accents, ligatures, autres alphabets, apostrophes, guillemets, virgule,
# point-virgule, espaces parasites, débuts de formules
NOMS_PIEGES = [
    ("zoë", "n'diaye"), ("jean-ægir", "œuvray"), ("đorđe", "šćepanović"), ("ana, maria", 'o"brien'),
    ("li", "李"), ("=1+1", "@SOMME(A1)"), ("émile", "d'artagnan; dupont"), ("ahmed ali", "ben’salah"),
    ("tom\n", "ligne\r\ncassée"), ("😀", "smiley"),
]


class ResultatsTests(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.mpstar = Classe.objects.get(nom="MP*")
        self.maths = Matiere.objects.get(nom="mathématiques")
        self.semaines = list(Semaine.objects.order_by("lundi"))
        self.page = reverse("resultat_colleur", args=[self.mpsi.pk])
        self.connecter(COLLEUR)  # p.martin : professeur de maths en MPSI

    def notes_mpsi(self):
        return Note.objects.filter(matiere=self.maths, eleve__classe=self.mpsi)

    def export(self, format_, client=None, **parametres):
        url = reverse("resultatexport_colleur", args=[self.mpsi.pk, format_])
        return (client or self.client).get(url, parametres)

    def pieger_noms(self):
        eleves = list(Eleve.objects.filter(classe=self.mpsi).select_related("user").order_by("pk"))
        for eleve, (prenom, nom) in zip(eleves, NOMS_PIEGES):
            eleve.user.first_name, eleve.user.last_name = prenom, nom
            eleve.user.save()
        return eleves

    # ---------- calcul ----------

    def test_moyennes_et_rangs(self):
        resultats = resultats_classe(self.maths, self.mpsi, self.semaines[0], self.semaines[-1])
        self.assertEqual(len(resultats.lignes), Eleve.objects.filter(classe=self.mpsi).count())
        self.assertEqual(resultats.nb_notes, self.notes_mpsi().count())
        attendues = dict(self.notes_mpsi().exclude(note__gt=20).values_list("eleve").annotate(Avg("note")))
        for ligne in resultats.lignes:
            if ligne.eleve.pk in attendues:
                self.assertAlmostEqual(ligne.moyenne, attendues[ligne.eleve.pk])
                # rang : 1 + nombre d'élèves strictement meilleurs
                meilleurs = sum(1 for m in attendues.values() if m > attendues[ligne.eleve.pk] + 1e-6)
                self.assertEqual(ligne.rang, meilleurs + 1)
            else:
                self.assertIsNone(ligne.moyenne)
                self.assertIsNone(ligne.rang)
        # colonnes : les semaines qui ont des notes, dans l'ordre
        avec_notes = sorted(set(self.notes_mpsi().values_list("semaine__lundi", flat=True)))
        self.assertEqual([s.lundi for s in resultats.semaines], avec_notes)

    def test_ex_aequo(self):
        eleves = list(Eleve.objects.filter(classe=self.mpsi).order_by("pk")[:2])
        Note.objects.filter(matiere=self.maths, eleve__in=eleves).exclude(note__gt=20).update(note=20)
        Note.objects.filter(matiere=self.maths, eleve__in=eleves, note__gt=20).delete()
        lignes = {l.eleve.pk: l for l in resultats_classe(self.maths, self.mpsi).lignes}
        if all(lignes[e.pk].moyenne == 20 for e in eleves):
            self.assertEqual(lignes[eleves[0].pk].rang, 1)
            self.assertEqual(lignes[eleves[1].pk].rang, 1)

    def test_tri_alphabetique_sans_casse_ni_accents(self):
        eleves = list(Eleve.objects.filter(classe=self.mpsi).select_related("user").order_by("pk")[:3])
        for eleve, nom in zip(eleves, ("Zola", "émond", "dupont")):
            eleve.user.last_name = nom
            eleve.user.save()
        noms = [l.nom for l in resultats_classe(self.maths, self.mpsi).lignes]
        self.assertLess(noms.index("DUPONT"), noms.index("ÉMOND"))
        self.assertLess(noms.index("ÉMOND"), noms.index("ZOLA"))
        self.assertEqual(noms, sorted(noms, key=lambda n: n.replace("É", "E")))

    def test_tri_par_moyenne(self):
        lignes = resultats_classe(self.maths, self.mpsi, tri=TRI_MOYENNE).lignes
        moyennes = [l.moyenne for l in lignes if l.moyenne is not None]
        self.assertEqual(moyennes, sorted(moyennes, reverse=True))
        # les élèves sans moyenne à la fin
        sans = [i for i, l in enumerate(lignes) if l.moyenne is None]
        self.assertTrue(all(i >= len(moyennes) for i in sans))

    def test_tris_inverses(self):
        lignes = resultats_classe(self.maths, self.mpsi, tri=TRI_ALPHABETIQUE_INVERSE).lignes
        noms = [l.cle_alphabetique for l in lignes]
        self.assertEqual(noms, sorted(noms, reverse=True))
        lignes = resultats_classe(self.maths, self.mpsi, tri=TRI_MOYENNE_INVERSE).lignes
        moyennes = [l.moyenne for l in lignes if l.moyenne is not None]
        self.assertEqual(moyennes, sorted(moyennes))
        # les élèves sans moyenne restent à la fin
        self.assertTrue(all(l.moyenne is None for l in lignes[len(moyennes):]))

    def test_entetes_tri(self):
        liens = entetes_tri("alpha", {"du": 1})
        self.assertEqual(liens["eleve"]["requete"], "du=1&tri=-alpha")
        self.assertEqual(liens["eleve"]["aria"], "ascending")
        self.assertEqual(liens["moyenne"]["requete"], "du=1&tri=moyenne")  # premier clic : meilleure d'abord
        self.assertIsNone(liens["moyenne"]["aria"])
        liens = entetes_tri("moyenne", {})
        self.assertEqual((liens["moyenne"]["requete"], liens["moyenne"]["aria"]), ("tri=-moyenne", "descending"))
        self.assertEqual(entetes_tri("-moyenne", {})["moyenne"]["requete"], "tri=moyenne")
        self.assertEqual(entetes_tri("-moyenne", {})["moyenne"]["aria"], "ascending")
        self.assertEqual(entetes_tri("-alpha", {})["eleve"]["requete"], "tri=alpha")

    def test_nombre_de_requetes(self):
        with self.assertNumQueries(3):
            resultats_classe(self.maths, self.mpsi, self.semaines[0], self.semaines[-1])

    # ---------- page du colleur ----------

    def test_page_colleur(self):
        reponse = self.client.get(self.page)
        self.assertPageEntiere(reponse, "Résultats de MPSI", 'id="semaines-donnees"', 'name="du"', 'name="au"',
                               'name="tri" value="alpha"', "Toute l'année", 'aria-sort="ascending"',
                               "ec-tableau-resultats", "Statistiques des colleurs", "Ensemble",
                               'id="resultats-exports"', "export/xlsx?", "export/csv?", "data-ec-infobulle")
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertIn('aria-pressed="true" data-ec-toute-annee', contenu)
        self.assertNotIn("Alphabétique", contenu)  # l'ordre se choisit par les en-têtes du tableau
        self.assertIn('class="card ec-bande-filtres"', contenu)
        nb_semaines = self.notes_mpsi().values("semaine").distinct().count()
        self.assertEqual(contenu.count('<th scope="col" class="text-center ec-col-semaine" title="Semaine du'), nb_semaines)

    def test_periode_et_htmx(self):
        s2, s4 = self.semaines[1], self.semaines[3]
        reponse = self.get_htmx(self.page, {"du": s2.numero, "au": s4.numero, "tri": "moyenne"})
        self.assertFragment(reponse, "ec-tableau-resultats",
                            'id="resultats-exports" class="ec-bande-champ ms-auto" hx-swap-oob="true"',
                            'id="resultats-tri" hidden hx-swap-oob="true"><input type="hidden" name="tri" value="moyenne">',
                            "du={}&amp;au={}&amp;tri=moyenne".format(s2.numero, s4.numero))
        contenu = reponse.content.decode()
        self.assertNotIn("ec-bande-filtres", contenu)  # la bande d'options n'est pas renvoyée
        for semaine in self.semaines:
            if not (s2.lundi <= semaine.lundi <= s4.lundi):
                self.assertNotIn(">S{}</th>".format(semaine.numero), contenu)

    def test_entetes_cliquables(self):
        reponse = self.get_htmx(self.page, {"tri": "-moyenne"})
        self.assertFragment(reponse, 'aria-sort="ascending"', "tri=moyenne", "tri=alpha",
                            '<input type="hidden" name="tri" value="-moyenne">')
        moyennes = [l.moyenne for l in reponse.context["resultats"].lignes if l.moyenne is not None]
        self.assertEqual(moyennes, sorted(moyennes))
        # sans JavaScript, l'en-tête est un lien vers la page entière
        reponse = self.client.get(self.page, {"tri": "-alpha"})
        self.assertPageEntiere(reponse, 'aria-sort="descending"', 'href="{}?du='.format(self.page))

    def test_choix_de_la_classe(self):
        # bouton à menu comme celui de la matière : liens vers chaque classe, avec période et ordre
        reponse = self.client.get(self.page, {"du": 2, "au": 5, "tri": "moyenne"})
        contenu = reponse.content.decode()
        page_mpstar = reverse("resultat_colleur", args=[self.mpstar.pk])
        self.assertIn('class="dropdown-item active" href="{}?du=2&amp;au=5&amp;tri=moyenne" aria-current="page">MPSI</a>'.format(self.page), contenu)
        self.assertIn('class="dropdown-item" href="{}?du=2&amp;au=5&amp;tri=moyenne">MP*</a>'.format(page_mpstar), contenu)
        # les liens suivent les filtres : le bloc revient « hors bande »
        reponse = self.get_htmx(self.page, {"du": 3, "au": 4})
        self.assertFragment(reponse, 'id="resultats-classe" hx-swap-oob="true"', "{}?du=3&amp;au=4&amp;tri=alpha".format(page_mpstar))
        # ancien paramètre classe (adresses gardées) : redirection vers sa page, mêmes période et ordre
        reponse = self.client.get(self.page, {"classe": self.mpstar.pk, "du": 2, "au": 5, "tri": "moyenne"})
        self.assertRedirects(reponse, reverse("resultat_colleur", args=[self.mpstar.pk]) + "?du=2&au=5&tri=moyenne",
                             fetch_redirect_response=False)
        reponse = self.get_htmx(self.page, {"classe": self.mpstar.pk})
        self.assertHxRedirect(reponse, reverse("resultat_colleur", args=[self.mpstar.pk]))
        # même classe (champ envoyé avec chaque changement) : adresse de l'historique sans lui
        reponse = self.get_htmx(self.page, {"classe": self.mpsi.pk, "du": 2, "au": 5})
        self.assertEqual(reponse["HX-Push-Url"], self.page + "?du=2&au=5&tri=alpha")
        # classe d'un autre colleur : ignorée
        autre = Classe.objects.create(nom="PCSI", annee=1)
        self.assertEqual(self.client.get(self.page, {"classe": autre.pk}).status_code, 200)

    def test_bande_d_options(self):
        contenu = self.client.get(self.page).content.decode()
        # touche Entrée dans un champ : le bouton d'envoi par défaut (premier du formulaire) n'a pas
        # de nom, pour ne pas envoyer annee=1 du bouton « Toute l'année » sans JavaScript
        formulaire = contenu[contenu.index('id="resultats-options"'):]
        self.assertLess(formulaire.index('<button type="submit" class="d-none"'), formulaire.index('type="submit" name="annee"'))
        # « Toute l'année » : petit bouton dans la légende (téléphone), bouton à droite des semaines (ordinateur)
        self.assertEqual(formulaire.count("data-ec-toute-annee data-ec-js"), 2)
        # dates des semaines : boutons qui ouvrent le calendrier
        self.assertEqual(formulaire.count("ec-dates-bouton\" data-ec-semaine-calendrier"), 2)

    def test_classe_sans_la_matiere_courante(self):
        info = Matiere.objects.get(nom="informatique")
        self.client.post(reverse("matiere_colleur"), {"matiere": info.pk})
        # p.martin ne colle pas en informatique en MP* : la page passe aux maths, retenues
        reponse = self.client.get(reverse("resultat_colleur", args=[self.mpstar.pk]))
        self.assertEqual(reponse.context["matiere"], self.maths)
        # pas de message : le bouton de la matière clignote
        self.assertNotContains(reponse, "Vous ne collez pas")
        self.assertContains(reponse, "ec-clignote", count=1)
        self.assertEqual(self.client.session["matiere"], self.maths.pk)
        self.assertEqual(Colleur.objects.get(user__username=COLLEUR).derniere_matiere_id, self.maths.pk)
        # la page suivante ne clignote plus
        self.assertNotContains(self.client.get(reverse("resultat_colleur", args=[self.mpstar.pk])), "ec-clignote")

    def test_classe_sans_aucune_matiere(self):
        martin = Colleur.objects.get(user__username=COLLEUR)
        vide = Classe.objects.create(nom="PCSI", annee=1)
        martin.classes.add(vide)
        reponse = self.client.get(reverse("resultat_colleur", args=[vide.pk]))
        self.assertContains(reponse, "Vous ne collez dans aucune matière de cette classe.")
        # absente du choix des classes (simple étiquette : MPSI et MP* seulement, dans le menu)
        self.assertNotContains(reponse, 'href="{}?'.format(reverse("resultat_colleur", args=[vide.pk])))
        self.assertContains(reponse, 'href="{}?'.format(reverse("resultat_colleur", args=[self.mpstar.pk])))

    def test_periode_a_l_envers_et_invalide(self):
        reponse = self.client.get(self.page, {"du": self.semaines[3].numero, "au": self.semaines[1].numero})
        self.assertContains(reponse, "du={}&amp;au={}".format(self.semaines[1].numero, self.semaines[3].numero))
        reponse = self.client.get(self.page, {"du": "999", "tri": "n'importe"})
        self.assertContains(reponse, "La semaine 999 n&#x27;existe pas.")
        self.assertContains(reponse, "Ordre de tri inconnu.")

    def test_toute_l_annee_sans_javascript(self):
        reponse = self.client.get(self.page, {"du": self.semaines[2].numero, "au": self.semaines[3].numero, "annee": "1"})
        self.assertContains(reponse, "du={}&amp;au={}".format(self.semaines[0].numero, self.semaines[-1].numero))

    def test_colleur_non_professeur(self):
        durand = Client()
        self.connecter("c.durand", client=durand)  # colleur de maths en MPSI, professeur en MP*
        reponse = durand.get(self.page)
        self.assertContains(reponse, "ec-tableau-resultats")
        self.assertNotContains(reponse, "Statistiques des colleurs")
        self.assertNotContains(reponse, "export/xlsx")
        self.assertEqual(self.export("csv", client=durand).status_code, 404)
        self.assertEqual(self.export("xlsx", client=durand).status_code, 404)
        reponse = durand.get(reverse("resultat_colleur", args=[self.mpstar.pk]))
        self.assertContains(reponse, "Statistiques des colleurs")

    def test_acces(self):
        self.assertEqual(Client().get(self.page).status_code, 302)
        eleve = Client()
        self.connecter(ELEVE, client=eleve)
        self.assertEqual(eleve.get(self.page).status_code, 302)
        # classe d'un autre colleur
        autre = Classe.objects.create(nom="PCSI", annee=1)
        self.assertEqual(self.client.get(reverse("resultat_colleur", args=[autre.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("resultatexport_colleur", args=[autre.pk, "csv"])).status_code, 404)

    def test_anciennes_adresses(self):
        s1, s3 = self.semaines[0], self.semaines[2]
        reponse = self.client.get(reverse("resultat2_colleur", args=[self.mpsi.pk, s1.pk, s3.pk]))
        self.assertRedirects(reponse, "{}?du={}&au={}".format(self.page, s1.numero, s3.numero))
        reponse = self.client.get(reverse("resultatcsv_colleur", args=[self.mpsi.pk, s1.pk, s3.pk]))
        self.assertRedirects(reponse, "{}?du={}&au={}".format(
            reverse("resultatexport_colleur", args=[self.mpsi.pk, "csv"]), s1.numero, s3.numero),
            fetch_redirect_response=False)

    # ---------- exports ----------

    def test_csv(self):
        self.pieger_noms()
        reponse = self.export("csv", tri="moyenne")
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment", reponse["Content-Disposition"])
        self.assertIn("resultats_MPSI_mathematiques", reponse["Content-Disposition"])
        octets = reponse.content
        self.assertTrue(octets.startswith(b"\xef\xbb\xbf"), "BOM UTF-8 attendu (Excel)")
        lignes = octets.decode("utf-8-sig").split("\r\n")
        self.assertEqual(lignes[0].split(";")[:4], ["Nom", "Prénom", "Rang", "Moyenne"])
        nb_eleves = Eleve.objects.filter(classe=self.mpsi).count()
        self.assertEqual(len([l for l in lignes[1:] if l]), nb_eleves, "une ligne par élève, sans coupure")
        texte = "\n".join(lignes)
        for attendu in ("N'DIAYE;Zoë", "ŒUVRAY;Jean-Ægir", "ŠĆEPANOVIĆ;Đorđe", '"O""BRIEN";Ana, Maria', "李;Li",
                        "'@SOMME(A1);'=1+1", '"D\'ARTAGNAN; DUPONT";Émile', "BEN’SALAH;Ahmed Ali", "LIGNE CASSÉE;Tom",
                        "SMILEY;😀"):
            self.assertIn(attendu, texte)
        enregistrements = list(csv.reader(StringIO(octets.decode("utf-8-sig")), delimiter=";"))[1:]
        self.assertEqual(len(enregistrements), nb_eleves)
        # moyennes : virgule décimale, deux décimales, jamais de point
        for enregistrement in enregistrements:
            self.assertRegex(enregistrement[3], r"^(\d+,\d\d)?$")
        # ordre par moyenne : rangs croissants, élèves sans moyenne à la fin
        rangs = [int(e[2]) for e in enregistrements if e[2]]
        self.assertEqual(rangs, sorted(rangs))
        self.assertEqual([e[2] for e in enregistrements[len(rangs):]], [""] * (nb_eleves - len(rangs)))

    def test_xlsx(self):
        self.pieger_noms()
        reponse = self.export("xlsx", du=self.semaines[0].numero, au=self.semaines[-1].numero)
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn(".xlsx", reponse["Content-Disposition"])
        feuille = load_workbook(BytesIO(reponse.content)).active
        self.assertEqual(feuille.title, "MPSI Mathématiques")
        self.assertEqual([c.value for c in feuille[1]][:4], ["Nom", "Prénom", "Rang", "Moyenne"])
        lignes = list(feuille.iter_rows(min_row=2))
        self.assertEqual(len(lignes), Eleve.objects.filter(classe=self.mpsi).count())
        noms = {ligne[0].value: ligne for ligne in lignes}
        # formules jamais interprétées : texte tel quel
        piege = noms["@SOMME(A1)"]
        self.assertEqual(piege[1].value, "=1+1")
        self.assertEqual(piege[1].data_type, "s")
        self.assertIn("ŠĆEPANOVIĆ", noms)
        self.assertIn("LIGNE CASSÉE", noms)
        for ligne in lignes:
            moyenne = ligne[3]
            if moyenne.value is not None:
                self.assertIsInstance(moyenne.value, (int, float))
                self.assertEqual(moyenne.number_format, "0.00")
                self.assertIsInstance(ligne[2].value, int)
            for case in ligne[4:]:  # une note seule est un nombre ; sinon du texte (« 12 | 15 », « Abs »)
                if case.value is not None and not isinstance(case.value, int):
                    self.assertRegex(case.value, r"^(\d+|n\.n\.|Abs)( \| (\d+|n\.n\.|Abs))*$")
        self.assertEqual(feuille.freeze_panes, "E2")

    def test_nom_de_fichier(self):
        self.assertEqual(nom_de_fichier("resultats", 'MP*/2 "bis"', "mathématiques", "S1-S30", extension="csv"),
                         "resultats_MP-2-bis_mathematiques_S1-S30.csv")
        self.assertEqual(nom_de_fichier("", "///", extension="xlsx"), "export.xlsx")


class ResultatsSecretariatTests(TestAvecDonnees):

    def setUp(self):
        self.page = reverse("resultats_secret")
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.mpstar = Classe.objects.get(nom="MP*")
        self.maths = Matiere.objects.get(nom="mathématiques")
        self.physique = Matiere.objects.get(nom="physique")
        self.semaines = list(Semaine.objects.order_by("lundi"))
        self.connecter(SECRETARIAT)

    def test_page_par_defaut(self):
        reponse = self.client.get(self.page)
        premiere = Classe.objects.order_by("nom").first()
        self.assertPageEntiere(reponse, 'name="classe"', 'name="matiere"', 'name="du"', 'name="tri"',
                               "ec-tableau-resultats", "export/xlsx?", "{} ·".format(premiere.nom))
        contenu = reponse.content.decode()
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn("Statistiques des colleurs", contenu)  # comme avant : pas de statistiques

    def test_choix_et_memoire(self):
        reponse = self.client.get(self.page, {"classe": self.mpsi.pk, "matiere": self.physique.pk,
                                              "du": self.semaines[1].numero, "au": self.semaines[2].numero})
        self.assertContains(reponse, "MPSI · Physique")
        # sans paramètres : derniers choix gardés en session
        reponse = self.client.get(self.page)
        self.assertContains(reponse, "MPSI · Physique")
        self.assertContains(reponse, "semaines {} à {}".format(self.semaines[1].numero, self.semaines[2].numero))

    def test_matiere_hors_de_la_classe(self):
        absente = Matiere.objects.create(nom="chimie", temps=20)
        reponse = self.client.get(self.page, {"classe": self.mpsi.pk, "matiere": absente.pk})
        self.assertEqual(reponse.status_code, 200)
        self.assertNotContains(reponse, "Chimie")
        self.assertNotContains(reponse, "alert-warning")

    def test_htmx(self):
        reponse = self.get_htmx(self.page, {"classe": self.mpstar.pk, "matiere": self.maths.pk, "tri": "moyenne"})
        self.assertFragment(reponse, "MP* · Mathématiques", 'id="resultats-matiere" class="ec-bande-champ" hx-swap-oob="true"',
                            'id="resultats-exports" class="ec-bande-champ ms-auto" hx-swap-oob="true"', "Physique (20 min)")

    def test_exports(self):
        parametres = {"classe": self.mpsi.pk, "matiere": self.maths.pk}
        reponse = self.client.get(reverse("resultatexport_secret", args=["csv"]), parametres)
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.content.startswith(b"\xef\xbb\xbf"))
        reponse = self.client.get(reverse("resultatexport_secret", args=["xlsx"]), parametres)
        feuille = load_workbook(BytesIO(reponse.content)).active
        self.assertEqual(feuille.max_row - 1, Eleve.objects.filter(classe=self.mpsi).count())

    def test_ancienne_adresse_csv(self):
        s1, s3 = self.semaines[0], self.semaines[2]
        reponse = self.client.get(reverse("resultatcsv_secret", args=[self.mpsi.pk, self.maths.pk, s1.pk, s3.pk]))
        self.assertEqual(reponse.status_code, 302)
        self.assertIn(reverse("resultatexport_secret", args=["csv"]), reponse["Location"])

    def test_acces_reserve_au_secretariat(self):
        colleur = Client()
        self.connecter(COLLEUR, client=colleur)
        self.assertEqual(colleur.get(self.page).status_code, 302)
        self.assertEqual(colleur.get(reverse("resultatexport_secret", args=["csv"])).status_code, 302)
