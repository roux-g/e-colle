"""Exports CSV (accueil/exports.py) : format lisible par Excel en français (BOM UTF-8, « ; »,
virgule décimale, formules neutralisées) pour tous les exports du site — groupes, colloscope,
notes du secrétariat (compta), ramassages — et import du colloscope, qui accepte ses propres
exports, les anciens exports (« , ») et les fichiers enregistrés par Excel (Windows-1252)."""
import csv
from datetime import date
from io import BytesIO, StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accueil.exports import contenu_csv, lire_csv
from accueil.models import Classe, Colle, Ramassage, Semaine
from colleur.forms import ColloscopeImportForm

from .outils import COLLEUR, SECRETARIAT, TestAvecDonnees

BOM = b"\xef\xbb\xbf"


def lignes(reponse):
    """Lignes d'un CSV au format d'e-colle (après vérification du BOM)."""
    assert reponse.content.startswith(BOM), "BOM UTF-8 attendu"
    return list(csv.reader(StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))


class OutilsCsvTests(TestAvecDonnees):

    def test_contenu(self):
        texte = contenu_csv(["Nom", "Heures"], [["=SOMME(A1)", 12.5], ["Ligne\r\ncassée", 3], [None, 1 / 3]]).decode("utf-8-sig")
        self.assertEqual(texte, "Nom;Heures\r\n'=SOMME(A1);12,50\r\nLigne cassée;3\r\n;0,33\r\n")

    def test_lecture_des_separateurs_et_encodages(self):
        attendu = [["Matière", "Nom"], ["maths", "1;2"]]
        fichiers = [
            BOM + 'Matière;Nom\r\nmaths;"1;2"\r\n'.encode(),  # exports actuels
            'Matière,Nom\nmaths,1;2\n'.encode(),  # anciens exports
            'Matière;Nom\r\nmaths;"1;2"\r\n'.encode("cp1252"),  # « CSV » d'Excel en français
        ]
        for octets in fichiers:
            self.assertEqual(lire_csv(BytesIO(octets)), attendu)


class ExportsCsvTests(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.semaines = list(Semaine.objects.order_by("lundi"))

    def test_groupes(self):
        self.connecter(COLLEUR)  # professeur principal de MPSI
        url = reverse("groupecsv_colleur", args=[self.mpsi.pk])
        reponse = self.client.get(url)
        self.assertIn("groupes_MPSI.csv", reponse["Content-Disposition"])
        contenu = lignes(reponse)
        self.assertEqual(contenu[0][:2], ["groupe", "eleve 1"])
        self.assertGreater(len(contenu), 1)
        # classe « à semestres » : groupes des deux semestres côte à côte
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        contenu = lignes(self.client.get(url))
        self.assertEqual(contenu[0][:2], ["semestre 1", "groupe"])
        self.assertEqual(len(contenu), len(lignes(reponse)))

    def test_compta(self):
        self.connecter(SECRETARIAT)
        contenu = lignes(self.client.get(reverse("compta")))
        self.assertEqual(contenu[0][:3], ["Nom", "prénom", "Matière"])
        self.assertTrue(all(len(ligne) == 10 for ligne in contenu))

    def test_ramassages(self):
        self.connecter(SECRETARIAT)
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))
        ramassage = Ramassage.objects.get()
        premieres = {"effectif": "Matière", "classe": "Classe", "totaux": "Classe", "colleur": "Nom"}
        for type_, mois in [(t, m) for t in premieres for m in (0, 1)]:
            url = reverse("ramassage_fichier", args=[ramassage.pk, type_, "csv"]) + "?mois={}".format(mois)
            contenu = lignes(self.client.get(url))
            self.assertEqual(contenu[0][0], premieres[type_])
            self.assertEqual("Mois" in contenu[0], bool(mois), url)
            heures = [ligne[-1] for ligne in contenu[1:] if ligne and ligne[-1]]
            self.assertTrue(heures, url)
            for valeur in heures:  # nombres à virgule décimale, reconnus par le tableur
                self.assertRegex(valeur, r"^\d+,\d\d$")

    def test_colloscope_aller_retour(self):
        """Le colloscope exporté se réimporte tel quel, au nouveau format (« ; ») comme à l'ancien
        (« , ») et après un passage par Excel (Windows-1252)."""
        self.connecter(COLLEUR)
        semin, semax = self.semaines[0], self.semaines[-1]
        reponse = self.client.get(reverse("colloscopecsv_colleur", args=[self.mpsi.pk, semin.pk, semax.pk]))
        self.assertIn("colloscope_MPSI_S", reponse["Content-Disposition"])
        contenu = lignes(reponse)
        self.assertEqual(contenu[0][:5], ["Matière", "Nom", "Prénom", "Créneau", "Salle"])
        avant = Colle.objects.filter(creneau__classe=self.mpsi).count()
        self.assertGreater(avant, 0)
        ancien = StringIO()
        csv.writer(ancien).writerows(contenu)
        for octets in (reponse.content, ancien.getvalue().encode(), reponse.content.decode("utf-8-sig").encode("cp1252")):
            form = ColloscopeImportForm(self.mpsi, {}, {"fichier": SimpleUploadedFile("colloscope.csv", octets)})
            self.assertTrue(form.is_valid(), form.errors)
            form.save()
            self.assertEqual(Colle.objects.filter(creneau__classe=self.mpsi).count(), avant)
