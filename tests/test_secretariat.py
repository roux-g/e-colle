"""Espace du secrétariat (rénovation de décembre 2026) : récapitulatif des heures
(secretariat/heures.py), ramassages et leurs fichiers (secretariat/ramassages.py), notes par
colleur et exports des notes."""
import csv
from collections import defaultdict
from datetime import date
from io import BytesIO, StringIO

from django.db.models import Count
from django.urls import reverse
from openpyxl import load_workbook

from accueil.models import Classe, Colleur, Etablissement, Matiere, Note, Ramassage, Semaine
from secretariat import heures
from secretariat.ramassages import FORMATS, TYPES

from .outils import COLLEUR, SECRETARIAT, TestAvecDonnees


def lignes_csv(reponse):
    return list(csv.reader(StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))


def classeur(reponse):
    return load_workbook(BytesIO(reponse.content)).active


def minutes_par_categorie(**filtres):
    """Minutes de colle des notes (filtres de Note), par catégorie de classe : calcul de contrôle,
    indépendant de secretariat/heures.py."""
    effectifs = dict(Classe.objects.annotate(n=Count('classeeleve')).values_list('pk', 'n'))
    annees = dict(Classe.objects.values_list('pk', 'annee'))
    total = defaultdict(int)
    for note in Note.objects.filter(**filtres).select_related('matiere'):
        n = effectifs[note.classe_id]
        total[(annees[note.classe_id], 0 if n < 20 else 1 if n <= 35 else 2)] += note.matiere.temps
    return total


class RecapitulatifTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(SECRETARIAT)
        self.url = reverse("recapitulatif")
        self.mois = heures.mois_disponibles()

    def test_mois_proposes(self):
        """Les mois proposés vont du mois de la première semaine de colle à celui de la dernière
        (inclus), sans mois supplémentaire après (le mois de fin est compté dans le décompte)."""
        premiere = Semaine.objects.order_by('lundi').first().lundi
        derniere = Semaine.objects.order_by('lundi').last().lundi
        self.assertEqual(self.mois[0][0], premiere.strftime("%Y-%m"))
        self.assertEqual(self.mois[-1][0], derniere.strftime("%Y-%m"))
        self.assertGreater(self.mois[-1][3].day, 27)  # dernier jour du mois

    def test_calcul_des_totaux(self):
        """Totaux par groupe et total général : sommes des notes de la période, catégorie par
        catégorie (jamais d'une catégorie à l'autre), quel que soit le regroupement."""
        debut, fin = self.mois[0][2], self.mois[-1][3]
        attendu = minutes_par_categorie(date_colle__range=(debut, fin))
        self.assertTrue(attendu)
        for regroupement in (heures.PAR_MATIERE, heures.PAR_CLASSE, heures.PAR_COLLEUR):
            for detail, _ in heures.DETAILS:
                if detail == regroupement:
                    continue
                recap = heures.recapitulatif(debut, fin, regroupement, detail)
                self.assertEqual(recap.detail, detail)
                obtenu = {(c.annee, c.tranche): m for c, m in zip(recap.categories, recap.total) if m}
                self.assertEqual(obtenu, dict(attendu), (regroupement, detail))
                for groupe in recap.groupes:
                    if recap.detaille:  # le total d'un groupe est la somme de ses lignes
                        self.assertEqual(groupe.total, [sum(l.minutes[i] for l in groupe.lignes) for i in range(len(recap.categories))])
                    else:
                        self.assertEqual(groupe.lignes, [])
                self.assertEqual(recap.total, [sum(g.total[i] for g in recap.groupes) for i in range(len(recap.categories))])

    def test_total_d_une_matiere(self):
        debut, fin = self.mois[0][2], self.mois[-1][3]
        recap = heures.recapitulatif(debut, fin, heures.PAR_MATIERE, heures.PAR_COLLEUR)
        maths = next(g for g in recap.groupes if g.libelle == "Mathématiques")
        attendu = minutes_par_categorie(date_colle__range=(debut, fin), matiere__nom__iexact="mathématiques")
        self.assertEqual({(c.annee, c.tranche): m for c, m in zip(recap.categories, maths.total) if m}, dict(attendu))

    def test_page_par_defaut(self):
        """Toute l'année, par matière, détaillé par colleur : lignes « Total … » et « Total général ».
        Le détail par matière, qui n'aurait pas de sens, est grisé."""
        reponse = self.client.get(self.url)
        self.assertPageEntiere(reponse, "Récapitulatif des heures", "Total Mathématiques", "Total général",
                               "Détailler par", 'id="recap-detail-colleur" value="colleur" autocomplete="off" checked',
                               'id="recap-detail-matiere" value="matiere" autocomplete="off" disabled', "1re année")
        self.assertTrue(reponse.context["toute_annee"])
        self.assertNotIn("Établissement", reponse.content.decode())  # aucun établissement renseigné

    def test_sans_detail(self):
        reponse = self.client.get(self.url, {"regroupement": "matiere", "detail": "rien"})
        contenu = reponse.content.decode()
        self.assertNotIn("Total Mathématiques", contenu)
        self.assertIn("Mathématiques", contenu)
        self.assertIn("Total général", contenu)
        self.assertIn('id="recap-detail-rien" value="rien" autocomplete="off" checked', contenu)

    def test_anciennes_adresses(self):
        """Ancienne case « Détail » (champ caché « false » suivi de la case) : cochée, détail par
        défaut du regroupement ; décochée, aucun détail."""
        reponse = self.client.get(self.url, {"regroupement": "classe", "detail": ["false", "true"]})
        self.assertEqual(reponse.context["recap"].detail, heures.PAR_COLLEUR)
        self.assertContains(reponse, "Total MPSI")
        reponse = self.client.get(self.url, {"regroupement": "colleur", "detail": "true"})
        self.assertEqual(reponse.context["recap"].detail, heures.PAR_MATIERE)
        reponse = self.client.get(self.url, {"regroupement": "classe", "detail": "false"})
        self.assertEqual(reponse.context["recap"].detail, heures.SANS_DETAIL)

    def test_regroupement_par_colleur(self):
        """Détail par colleur demandé avec le regroupement par colleur (on vient de changer de
        regroupement) : il passe au détail par matière, et le choix revient hors bande."""
        reponse = self.get_htmx(self.url, {"regroupement": "colleur", "detail": "colleur"})
        self.assertEqual(reponse.context["recap"].detail, heures.PAR_MATIERE)
        self.assertFragment(reponse, "Total MARTIN Pierre", 'id="recap-exports"', "hx-swap-oob",
                            'id="recap-detail-matiere" value="matiere" autocomplete="off" checked',
                            'id="recap-detail-colleur" value="colleur" autocomplete="off" disabled')
        # et inversement, en revenant au regroupement par matière
        reponse = self.get_htmx(self.url, {"regroupement": "matiere", "detail": "matiere"})
        self.assertEqual(reponse.context["recap"].detail, heures.PAR_COLLEUR)
        self.assertIn("regroupement=matiere&detail=colleur", reponse["HX-Push-Url"])  # historique corrigé

    def test_classe_detaillee_par_matiere(self):
        """Regroupement par classe, détail par matière : une ligne par matière (tous colleurs
        confondus), sans colonnes sur le colleur."""
        debut, fin = self.mois[0][2], self.mois[-1][3]
        recap = heures.recapitulatif(debut, fin, heures.PAR_CLASSE, heures.PAR_MATIERE)
        self.assertEqual(recap.colonnes_ligne, ["Matière"])
        mpsi = Classe.objects.get(nom="MPSI")
        groupe = next(g for g in recap.groupes if g.libelle == "MPSI")
        matieres = [ligne.cellules[0].texte for ligne in groupe.lignes]
        self.assertEqual(len(matieres), len(set(matieres)))  # une seule ligne par matière
        noms = {n.lower() for n in Note.objects.filter(classe=mpsi).values_list("matiere__nom", flat=True)}
        self.assertEqual(len(matieres), len(noms))
        for ligne in groupe.lignes:
            attendu = minutes_par_categorie(date_colle__range=(debut, fin), classe=mpsi,
                                            matiere__nom__iexact=ligne.cellules[0].texte)
            self.assertEqual({(c.annee, c.tranche): m for c, m in zip(recap.categories, ligne.minutes) if m}, dict(attendu))
        reponse = self.client.get(self.url, {"regroupement": "classe", "detail": "matiere"})
        self.assertContains(reponse, "Total MPSI")
        self.assertNotContains(reponse, '<th scope="col">Colleur</th>')
        lignes = lignes_csv(self.client.get(reverse("recapitulatif_export", args=["csv"]),
                                            {"regroupement": "classe", "detail": "matiere"}))
        self.assertEqual(lignes[0][:2], ["Classe", "Matière"])
        self.assertFalse(lignes[0][2].startswith("Grade"))

    def test_colonne_etablissement(self):
        """Montrée seulement si les colleurs comptés ont au moins deux établissements différents."""
        lycee = Etablissement.objects.create(nom="Lycée Pasteur")
        Colleur.objects.filter(note__isnull=False).update(etablissement=lycee)
        self.assertNotContains(self.client.get(self.url, {"regroupement": "matiere"}), "Établissement")
        autre = Etablissement.objects.create(nom="Lycée Hoche")
        Colleur.objects.filter(pk=Note.objects.first().colleur_id).update(etablissement=autre)
        reponse = self.client.get(self.url, {"regroupement": "matiere"})
        self.assertContains(reponse, "Établissement")
        self.assertContains(reponse, "Lycée Hoche")

    def test_periode(self):
        """Période d'un mois : seules les notes de ce mois comptent ; période à l'envers remise
        dans l'ordre."""
        cle, _, debut, fin = self.mois[1]
        reponse = self.client.get(self.url, {"du": cle, "au": self.mois[0][0]})
        self.assertEqual(reponse.context["debut"], self.mois[0][2])
        reponse = self.client.get(self.url, {"du": cle, "au": cle})
        self.assertFalse(reponse.context["toute_annee"])
        recap = reponse.context["recap"]
        self.assertEqual(sum(recap.total), sum(minutes_par_categorie(date_colle__range=(debut, fin)).values()))

    def test_options_memorisees_et_invalides(self):
        self.client.get(self.url, {"regroupement": "classe", "detail": "matiere"})
        reponse = self.client.get(self.url)
        self.assertEqual(reponse.context["recap"].regroupement, "classe")
        self.assertEqual(reponse.context["recap"].detail, "matiere")
        # options gardées en session par l'ancienne version (case « Détail »)
        session = self.client.session
        session["recapitulatif"] = {"regroupement": "classe", "detail": "false"}
        session.save()
        self.assertFalse(self.client.get(self.url).context["recap"].detaille)
        reponse = self.client.get(self.url, {"regroupement": "colleur", "detail": "nimporte"})
        self.assertEqual(reponse.context["recap"].detail, "matiere")
        reponse = self.client.get(self.url, {"du": "2099-01", "regroupement": "nimporte"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.context["recap"].regroupement, "matiere")

    def test_export_csv_avec_detail(self):
        """Colonnes « Total <catégorie> » : sur la première ligne du groupe seulement ; heures en
        nombres décimaux ; dernière ligne « Total général »."""
        reponse = self.client.get(reverse("recapitulatif_export", args=["csv"]), {"regroupement": "matiere", "detail": "colleur"})
        self.assertIn("recapitulatif_matiere_par_colleur_", reponse["Content-Disposition"])
        contenu = lignes_csv(reponse)
        entetes = contenu[0]
        self.assertEqual(entetes[:3], ["Matière", "Grade", "Colleur"])
        totaux = [i for i, e in enumerate(entetes) if e.startswith("Total ")]
        self.assertTrue(totaux)
        maths = [ligne for ligne in contenu[1:] if ligne[0] == "Mathématiques"]
        self.assertGreater(len(maths), 1)
        self.assertTrue(any(maths[0][i] for i in totaux))
        self.assertTrue(all(not ligne[i] for ligne in maths[1:] for i in totaux))
        self.assertEqual(contenu[-1][0], "Total général")
        for ligne in contenu[1:]:
            for valeur in ligne[3:]:
                if valeur:
                    self.assertRegex(valeur, r"^\d+,\d\d$")

    def test_export_excel(self):
        page = classeur(self.client.get(reverse("recapitulatif_export", args=["xlsx"]), {"regroupement": "matiere", "detail": "colleur"}))
        fusions = [str(f) for f in page.merged_cells.ranges]
        self.assertTrue(any(f.startswith("A") for f in fusions))  # matière fusionnée sur ses lignes
        self.assertTrue(any(not f.startswith("A") for f in fusions))  # colonnes « Total … » aussi
        derniere = page.max_row
        self.assertEqual(page.cell(derniere, 1).value, "Total général")
        self.assertTrue(page.cell(derniere, 1).font.bold)
        self.assertIsInstance(page.cell(derniere, 4).value, (int, float))  # nombre, pas texte
        # sans le détail : une ligne par matière, pas de colonnes « Total … » ni de fusion
        page = classeur(self.client.get(reverse("recapitulatif_export", args=["xlsx"]), {"regroupement": "matiere", "detail": "rien"}))
        self.assertFalse(page.merged_cells.ranges)
        self.assertFalse(any(str(c.value).startswith("Total") for c in page[1]))
        nb_matieres = len({n.lower() for n in Note.objects.values_list("matiere__nom", flat=True)})
        self.assertEqual(page.max_row, 1 + nb_matieres + 1)

    def test_acces_reserve(self):
        self.client.logout()
        self.connecter(COLLEUR)
        for url in (self.url, reverse("recapitulatif_export", args=["csv"]), reverse("ramassage"), reverse("notes_secret")):
            self.assertEqual(self.client.get(url).status_code, 302, url)


class RamassageTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(SECRETARIAT)
        self.url = reverse("ramassage")
        self.derniere = Note.objects.order_by("-date_colle").first().date_colle

    def ramasser(self, jour):
        return self.client.post(self.url, {"moisFin": jour.isoformat()}, follow=True)

    def test_creation_et_refus(self):
        reponse = self.ramasser(date(2026, 10, 31))
        self.assertContains(reponse, "Ramassage effectué")
        self.assertEqual(Ramassage.objects.count(), 1)
        for jour in (date(2026, 10, 31), date(2026, 10, 1)):
            reponse = self.client.post(self.url, {"moisFin": jour.isoformat()})
            self.assertEqual(reponse.status_code, 200)
            self.assertContains(reponse, "Il existe déjà un ramassage")
        self.assertEqual(Ramassage.objects.count(), 1)

    def test_liste_et_fichiers(self):
        self.ramasser(date(2026, 10, 31))
        self.ramasser(self.derniere)
        reponse = self.client.get(self.url)
        ramassage = Ramassage.objects.get(moisFin=self.derniere)
        for type_, _ in TYPES:
            for format_, _ in FORMATS:
                self.assertContains(reponse, reverse("ramassage_fichier", args=[ramassage.pk, type_, format_]))
        self.assertContains(reponse, "du 01/11/2026 au")  # période : lendemain du ramassage précédent
        types_mime = {"pdf": "application/pdf", "csv": "text/csv", "xlsx": "spreadsheetml"}
        for type_, _ in TYPES:
            for format_, _ in FORMATS:
                for options in ({}, {"mois": "1", "debut": "1"}):
                    fichier = self.client.get(reverse("ramassage_fichier", args=[ramassage.pk, type_, format_]), options)
                    self.assertEqual(fichier.status_code, 200, (type_, format_, options))
                    self.assertIn(types_mime[format_], fichier["Content-Type"])

    def test_totaux_et_par_colleur(self):
        self.ramasser(self.derniere)
        ramassage = Ramassage.objects.get()
        page = classeur(self.client.get(reverse("ramassage_fichier", args=[ramassage.pk, "totaux", "xlsx"])))
        totaux = [ligne for ligne in page.iter_rows(min_row=2) if str(ligne[0].value or "").startswith("total ")
                  or str(ligne[1].value or "").startswith("total ")]
        self.assertTrue(totaux)
        self.assertTrue(all(ligne[0].font.bold for ligne in totaux))
        # total d'une classe = somme de ses lignes de colleurs (en heures)
        contenu = lignes_csv(self.client.get(reverse("ramassage_fichier", args=[ramassage.pk, "totaux", "csv"])))
        mpsi = sum(float(l[-1].replace(",", ".")) for l in contenu[1:] if l and l[0] == "MPSI" and not l[1].startswith("total"))
        total = next(float(l[-1].replace(",", ".")) for l in contenu if l and l[0] == "total MPSI")
        self.assertAlmostEqual(mpsi, total)
        contenu = lignes_csv(self.client.get(reverse("ramassage_fichier", args=[ramassage.pk, "colleur", "csv"])))
        self.assertEqual(contenu[0], ["Nom", "Prénom", "Établissement", "Grade", "Matière", "Classe", "Heures"])
        self.assertAlmostEqual(sum(float(l[-1].replace(",", ".")) for l in contenu[1:]),
                               sum(minutes_par_categorie(date_colle__lte=self.derniere).values()) / 60)

    def test_options_des_fichiers(self):
        self.ramasser(self.derniere)
        reponse = self.get_htmx(self.url, {"options": "1", "mois": "1"})
        self.assertFragment(reponse, "?mois=1&amp;debut=0")
        self.assertContains(self.client.get(self.url), "?mois=1&amp;debut=0")  # mémorisées

    def test_anciennes_adresses(self):
        self.ramasser(self.derniere)
        pk = Ramassage.objects.get().pk
        cas = [("ramassagecsv", [pk, 1, 0], "effectif/csv?mois=1&debut=0"),
               ("ramassagepdf", [pk, 2, 1], "effectif/pdf?mois=1&debut=1"),
               ("ramassagecsvparclasse", [pk, 1, 0], "totaux/csv?mois=0&debut=0"),
               ("ramassagepdfparclasse", [pk, 2, 0], "classe/pdf?mois=1&debut=0"),
               ("ramassagepdfcolleur", [pk, 0, 0], "colleur/pdf?mois=0&debut=0")]
        for nom, args, fin in cas:
            reponse = self.client.get(reverse(nom, args=args))
            self.assertEqual(reponse.status_code, 302)
            self.assertTrue(reponse["Location"].endswith(fin), (nom, reponse["Location"]))

    def test_suppression(self):
        self.ramasser(date(2026, 10, 31))
        self.ramasser(self.derniere)
        premier, dernier = Ramassage.objects.order_by("moisFin")
        self.client.get(reverse("ramassagesuppr", args=[dernier.pk]))  # GET : rien
        self.assertEqual(Ramassage.objects.count(), 2)
        reponse = self.client.post(reverse("ramassagesuppr", args=[premier.pk]), follow=True)
        self.assertContains(reponse, "Seul le dernier ramassage")
        self.assertEqual(Ramassage.objects.count(), 2)
        reponse = self.client.post(reverse("ramassagesuppr", args=[dernier.pk]), follow=True)
        self.assertContains(reponse, "supprimé")
        self.assertEqual(list(Ramassage.objects.all()), [premier])


class NotesSecretariatTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(SECRETARIAT)
        self.url = reverse("notes_secret")
        self.colleur = Colleur.objects.get(user__username=COLLEUR)

    def test_sans_colleur(self):
        self.assertPageEntiere(self.client.get(self.url), "Choisissez un colleur", "Toutes les notes")

    def test_notes_du_colleur(self):
        reponse = self.client.get(self.url, {"colleur": self.colleur.pk})
        self.assertEqual(len(reponse.context["notes"]), Note.objects.filter(colleur=self.colleur).count())
        self.assertContains(reponse, "MARTIN Pierre")
        maths = self.colleur.matieres.get(nom__iexact="mathématiques")
        reponse = self.client.get(self.url, {"colleur": self.colleur.pk, "matiere": maths.pk})
        self.assertEqual({n.matiere_id for n in reponse.context["notes"]}, {maths.pk})

    def test_matiere_d_un_autre_colleur_ignoree(self):
        autre = Matiere.objects.exclude(pk__in=self.colleur.matieres.all()).first()
        reponse = self.client.get(self.url, {"colleur": self.colleur.pk, "matiere": autre.pk})
        self.assertIsNone(reponse.context["matiere"])
        self.assertEqual(len(reponse.context["notes"]), Note.objects.filter(colleur=self.colleur).count())

    def test_periode_et_htmx(self):
        semaines = list(Semaine.objects.order_by("lundi"))
        reponse = self.get_htmx(self.url, {"colleur": self.colleur.pk, "du": semaines[1].numero, "au": semaines[2].numero})
        self.assertFragment(reponse, 'id="notes-choix"', 'id="notes-exports"', "hx-swap-oob")
        attendu = Note.objects.filter(colleur=self.colleur, semaine__in=semaines[1:3]).count()
        self.assertEqual(len(reponse.context["notes"]), attendu)
        reponse = self.client.get(self.url)  # filtres mémorisés
        self.assertEqual(reponse.context["colleur"], self.colleur)
        self.assertEqual(len(reponse.context["notes"]), attendu)

    def test_exports(self):
        parametres = {"colleur": self.colleur.pk}
        contenu = lignes_csv(self.client.get(reverse("notesexport_secret", args=["csv"]), parametres))
        self.assertEqual(contenu[0][:3], ["Nom", "prénom", "Matière"])
        self.assertEqual(len(contenu) - 1, Note.objects.filter(colleur=self.colleur).count())
        page = classeur(self.client.get(reverse("notesexport_secret", args=["xlsx"]), parametres))
        self.assertEqual(page.max_row - 1, Note.objects.filter(colleur=self.colleur).count())
        page = classeur(self.client.get(reverse("compta_format", args=["xlsx"])))
        self.assertEqual(page.max_row - 1, Note.objects.count())
        self.assertEqual(self.client.get(reverse("notesexport_secret", args=["csv"]), {"colleur": ""}).status_code, 404)
