"""Notes ECTS : tableau des notes par élève (NoteECTS.objects.note) et pages qui l'affichent."""
from django.test import Client
from django.urls import reverse

from accueil.models import Classe, Config, Eleve, MatiereECTS, NoteECTS, NoteGlobaleECTS

from .outils import COLLEUR, SECRETARIAT, TestAvecDonnees


class NotesECTSTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        config = Config.objects.get_config()
        config.ects = True
        config.ects_modif = 3
        config.save()
        cls.mpsi = Classe.objects.get(nom="MPSI")  # 1ère année
        cls.mpstar = Classe.objects.get(nom="MP*")  # 2ème année
        cls.eleves_mpsi = list(Eleve.objects.filter(classe=cls.mpsi))  # triés par nom, prénom
        cls.eleves_mpstar = list(Eleve.objects.filter(classe=cls.mpstar))

    def test_sans_matiere_premiere_annee(self):
        """Sans matière ECTS : une ligne par élève, dans l'ordre alphabétique, avec sa note globale."""
        eleve = self.eleves_mpsi[1]
        NoteGlobaleECTS.objects.create(eleve=eleve, annee=1, note=1)
        lignes = NoteECTS.objects.note(self.mpsi, MatiereECTS.objects.none())
        self.assertEqual(len(lignes), len(self.eleves_mpsi))
        for ligne, e in zip(lignes, self.eleves_mpsi):
            notesmatieres, globale = ligne
            self.assertEqual(notesmatieres, ())
            self.assertEqual(globale["id_eleve"], e.pk)
            self.assertEqual(globale["note"], 1 if e == eleve else None)

    def test_sans_matiere_deuxieme_annee(self):
        eleve = self.eleves_mpstar[0]
        NoteGlobaleECTS.objects.create(eleve=eleve, annee=2, note=2)
        NoteGlobaleECTS.objects.create(eleve=eleve, annee=1, note=3)
        lignes = NoteECTS.objects.note(self.mpstar, MatiereECTS.objects.none())
        self.assertEqual(len(lignes), len(self.eleves_mpstar))
        notesmatieres, annee, annee1, troisans = lignes[0]
        self.assertEqual(notesmatieres, ())
        self.assertEqual((annee["note"], annee1["note"], troisans["note"]), (2, 3, None))

    def test_avec_matiere(self):
        colleur = self.eleves_mpsi[0].classe.profprincipal
        matiere = MatiereECTS.objects.create(classe=self.mpsi, nom="Mathématiques", semestre1=10, semestre2=10)
        matiere.profs.add(colleur)
        eleve = self.eleves_mpsi[2]
        NoteECTS.objects.create(eleve=eleve, matiere=matiere, semestre=2, note=4)
        lignes = NoteECTS.objects.note(self.mpsi, MatiereECTS.objects.filter(classe=self.mpsi))
        self.assertEqual(len(lignes), len(self.eleves_mpsi))
        (note_matiere,), globale = lignes[2]
        self.assertEqual(globale["id_eleve"], eleve.pk)
        self.assertEqual((note_matiere["note1"], note_matiere["note2"]), (None, 4))

    def test_page_professeur_principal_sans_matiere(self):
        """Régression : la page plantait (erreur 500) pour une classe de 1ère année sans matière ECTS."""
        NoteGlobaleECTS.objects.create(eleve=self.eleves_mpsi[0], annee=1, note=0)
        self.connecter(COLLEUR)
        reponse = self.client.get(reverse("ects_notes", args=[self.mpsi.pk]))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "<td>A</td>", count=1, html=True)

    def test_pages_secretariat(self):
        NoteGlobaleECTS.objects.create(eleve=self.eleves_mpsi[3], annee=1, note=5)
        client = Client()
        self.connecter(SECRETARIAT, client=client)
        for classe in (self.mpsi, self.mpstar):
            with self.subTest(classe=classe.nom):
                reponse = client.get(reverse("secret_ects_notes", args=[classe.pk]))
                self.assertEqual(reponse.status_code, 200)
        # la note globale est sur la ligne de son élève
        reponse = client.get(reverse("secret_ects_notes", args=[self.mpsi.pk]))
        lignes = [l for l in reponse.content.decode().split("<tr>") if "<td>F</td>" in l]
        self.assertEqual(len(lignes), 1)
        self.assertIn(str(self.eleves_mpsi[3]), lignes[0])
