"""Page « Mes heures de colle » du colleur (menu « Décompte », colleur/heures.py) : heures effectuées
et ramassées par matière, classe et mois ; écriture des durées (filtre `heurecolle`)."""
from datetime import date

from django.test import SimpleTestCase
from django.urls import reverse

from accueil.models import Classe, Colleur, Matiere, Note, Ramassage, Semaine
from colleur.heures import decompte
from customfilter.templatetags.customfilter import heure, heurecolle
from tests.outils import COLLEUR, TestAvecDonnees


class EcritureDureeTests(SimpleTestCase):
    def test_duree(self):
        for minutes, texte in ((180, "3h"), (195, "3h15"), (45, "0h45"), (605, "10h05"), (0, "0h"), (None, "0h")):
            self.assertEqual(heurecolle(minutes), texte)
        self.assertEqual(heure(840), "14h00")  # heure d'un rendez-vous : minutes toujours écrites


class MesHeuresTests(TestAvecDonnees):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.info = Matiere.objects.get(nom="informatique")
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.mpstar = Classe.objects.get(nom="MP*")
        Note.objects.filter(colleur=cls.martin).delete()

    def setUp(self):
        self.connecter(COLLEUR)
        self.url = reverse("decompte_colleur")

    def noter(self, jour, nombre=3, classe=None, matiere=None):
        """`nombre` notes le même jour (20 min chacune en maths, 1 h en informatique)."""
        Note.objects.bulk_create([
            Note(colleur=self.martin, classe=classe or self.mpsi, matiere=matiere or self.maths, date_colle=jour,
                 semaine=Semaine.objects.first(), jour=0, heure=600, note=12, rattrapee=False, date_enreg=jour)
            for _ in range(nombre)])

    def lignes(self):
        """{(matière, classe): ([(effectuées, ramassées) par mois], total)} et les mois."""
        mois, matieres = decompte(self.martin)
        couple = lambda h: (h.effectuees, h.ramassees)
        return mois, {(nom, ligne.classe.nom): ([couple(h) for h in ligne.mois], couple(ligne.total))
                      for nom, tableau in matieres for ligne in tableau}

    def test_calcul(self):
        self.noter(date(2026, 9, 14), 9)
        self.noter(date(2026, 9, 21), 2, matiere=self.info)
        Ramassage.objects.createOrUpdate(date(2026, 9, 30))
        self.noter(date(2026, 9, 28), 1)  # saisie en retard, après le ramassage
        self.noter(date(2026, 11, 2), 4, classe=self.mpstar)
        mois, lignes = self.lignes()
        self.assertEqual(mois, [date(2026, 9, 1), date(2026, 11, 1)])  # mois communs aux deux matières
        self.assertEqual(lignes, {
            ("Informatique", "MPSI"): ([(120, 120), (0, 0)], (120, 120)),
            ("Mathématiques", "MPSI"): ([(200, 180), (0, 0)], (200, 180)),
            ("Mathématiques", "MP*"): ([(0, 0), (80, 0)], (80, 0)),
        })
        self.assertEqual([nom for nom, _ in decompte(self.martin)[1]], ["Informatique", "Mathématiques"])

    def test_dernier_ramassage_cumule(self):
        """Un ramassage compte tout depuis le début de l'année : seul le dernier est lu."""
        self.noter(date(2026, 9, 14), 3)
        Ramassage.objects.createOrUpdate(date(2026, 9, 30))
        self.noter(date(2026, 10, 12), 3)
        Ramassage.objects.createOrUpdate(date(2026, 10, 31))
        self.assertEqual(self.lignes()[1]["Mathématiques", "MPSI"], ([(60, 60), (60, 60)], (120, 120)))

    def test_annee_civile(self):
        """Décembre et janvier : le mois du ramassage (Decompte.mois) correspond à celui des notes."""
        self.noter(date(2026, 12, 14), 3)
        self.noter(date(2027, 1, 11), 6)
        Ramassage.objects.createOrUpdate(date(2027, 1, 31))
        mois, lignes = self.lignes()
        self.assertEqual(mois, [date(2026, 12, 1), date(2027, 1, 1)])
        self.assertEqual(lignes["Mathématiques", "MPSI"][0], [(60, 60), (120, 120)])

    def test_matieres_de_meme_nom(self):
        """Même nom, durées différentes : un seul tableau, heures ajoutées."""
        longue = Matiere.objects.create(nom="Mathématiques", temps=30, couleur=self.maths.couleur)
        self.martin.matieres.add(longue)
        self.noter(date(2026, 9, 14), 3)
        self.noter(date(2026, 9, 15), 1, matiere=longue)
        self.assertEqual(self.lignes()[1]["Mathématiques", "MPSI"][1], (90, 0))
        self.assertEqual(len(decompte(self.martin)[1]), 2)

    def test_heures_gardees_apres_un_retrait(self):
        """Classe ou matière retirée au colleur : ses heures restent affichées."""
        self.noter(date(2026, 9, 14), 3, classe=self.mpstar)
        self.noter(date(2026, 9, 14), 1, matiere=self.info)
        self.martin.classes.remove(self.mpstar)
        self.martin.matieres.remove(self.info)
        lignes = self.lignes()[1]
        self.assertEqual(lignes["Mathématiques", "MP*"][1], (60, 0))
        self.assertEqual(lignes["Informatique", "MPSI"][1], (60, 0))

    def test_page(self):
        self.noter(date(2026, 9, 14), 9)
        Ramassage.objects.createOrUpdate(date(2026, 9, 30))
        self.noter(date(2026, 10, 12), 4)
        reponse = self.client.get(self.url)
        self.assertContains(reponse, "<h1>Mes heures de colle</h1>")
        self.assertContains(reponse, "indiquées entre parenthèses")
        self.assertContains(reponse, '<th scope="col" class="text-center">Septembre</th>', html=True)
        self.assertNotContains(reponse, "Septembre 2026")
        self.assertContains(reponse, '<td class="text-center" data-ec-etiquette="Septembre">3h '
                                     '<span class="ec-heures-ramassees">(3h)</span></td>', html=True)
        self.assertContains(reponse, '<td class="text-center" data-ec-etiquette="Octobre">1h20</td>', html=True)
        self.assertContains(reponse, '<td class="text-center ec-heures-total" data-ec-etiquette="Total">4h20 '
                                     '<span class="ec-heures-ramassees">(3h)</span></td>', html=True)
        self.assertNotContains(reponse, "(0h)")
        # case sans heures (MP* en septembre) : vraiment vide, pour être masquée sur téléphone
        self.assertContains(reponse, '<td class="text-center" data-ec-etiquette="Septembre"></td>')
        self.assertNotContains(reponse, "tableausimple")

    def test_ramassages(self):
        self.noter(date(2026, 9, 14), 3)
        self.assertNotContains(self.client.get(self.url), "<h2>Ramassages</h2>")
        Ramassage.objects.createOrUpdate(date(2026, 9, 30))
        adresse = reverse("ramassage_colleur", args=[Ramassage.objects.get().pk])
        reponse = self.client.get(self.url)
        self.assertContains(reponse, 'href="{}"'.format(adresse))
        self.assertContains(reponse, "Jusqu'au 30 septembre")
        pdf = self.client.get(adresse)
        self.assertEqual((pdf.status_code, pdf["Content-Type"]), (200, "application/pdf"))

    def test_sans_note(self):
        self.assertContains(self.client.get(self.url), "Aucune colle notée pour l'instant.")
