"""Préférences du colleur pour le tableau des notes (menu « Paramètres ») : colonnes Commentaire et
Ramassée, confirmation des suppressions, note par défaut de la page « Nouvelle colle » ; calcul
« colle ramassée » (colleur/notes.py, ramassages_des_notes)."""
import json
import re
from datetime import date, datetime, timedelta

from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Groupe, Matiere, Note, Ramassage, Semaine
from colleur.notes import ramassages_des_notes

from .outils import COLLEUR, TestAvecDonnees

SEMAINE = 30  # dernière semaine de la démonstration : vidée de ses notes avant chaque test


def fin_du_mois(jour):
    return date(jour.year + jour.month // 12, jour.month % 12 + 1, 1) - timedelta(days=1)


class PreferencesNotesTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.semaine = Semaine.objects.get(numero=SEMAINE)
        cls.eleves = list(Eleve.objects.filter(groupe=Groupe.objects.get(classe=cls.mpsi, nom=1))
                          .order_by("user__last_name"))
        cls.adresse = reverse("note_colleur", args=(cls.mpsi.pk,))
        cls.preferences = reverse("notepreferences_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        Note.objects.filter(semaine=self.semaine).delete()
        Ramassage.objects.all().delete()
        self.notes = [self.creer(eleve, 12 + i) for i, eleve in enumerate(self.eleves)]
        self.notes[0].commentaire = "Très bonne colle"
        self.notes[0].save()
        self.connecter(COLLEUR)

    def creer(self, eleve, valeur, jour=4, heure=630):
        return Note.objects.create(colleur=self.martin, matiere=self.maths, classe=self.mpsi, semaine=self.semaine,
                                   jour=jour, heure=heure, eleve=eleve, note=valeur, rattrapee=False, commentaire="",
                                   date_colle=self.semaine.lundi + timedelta(days=jour))

    def colleur(self):
        return Colleur.objects.get(pk=self.martin.pk)

    def regler(self, **valeurs):
        donnees = {"note_par_defaut": 10, "afficher_commentaires": "on", "confirmer_suppression": "on"}
        donnees.update(valeurs)
        return self.post_htmx(self.preferences, {k: v for k, v in donnees.items() if v is not None})

    # ---------- menu et réglages ----------

    def test_valeurs_par_defaut(self):
        reponse = self.client.get(self.adresse)
        contenu = reponse.content.decode()
        self.assertPageEntiere(reponse, ">Commentaire</th>", "Très bonne colle", 'data-ec-confirmer="Supprimer la note de',
                               self.preferences, "Affichage et saisie", "Dupliquer une semaine")
        self.assertNotIn(">Ramassée</th>", contenu)
        self.assertRegex(contenu, r'name="note_par_defaut" value="10"')
        colleur = self.colleur()
        self.assertTrue(colleur.afficher_commentaires and colleur.confirmer_suppression)
        self.assertFalse(colleur.afficher_ramassage)

    def test_enregistrer(self):
        reponse = self.regler(afficher_commentaires=None, afficher_ramassage="on", confirmer_suppression=None,
                              note_par_defaut=8)
        self.assertFragment(reponse, 'id="notes-tableau"', ">Ramassée</th>")
        self.assertNotification(reponse, "Paramètres enregistrés")
        contenu = reponse.content.decode()
        self.assertNotIn(">Commentaire</th>", contenu)
        self.assertNotIn("Très bonne colle", contenu)
        self.assertNotIn("data-ec-confirmer", contenu)
        self.assertIn('action="{}"'.format(reverse("notesuppr_colleur", args=(self.notes[0].pk,))), contenu)
        colleur = self.colleur()
        self.assertEqual((colleur.afficher_commentaires, colleur.afficher_ramassage, colleur.confirmer_suppression,
                          colleur.note_par_defaut), (False, True, False, 8))
        # communes à toutes les classes : la page d'une autre classe les applique
        autre = self.martin.classes.exclude(pk=self.mpsi.pk).filter(matieres=self.maths).first()
        contenu = self.client.get(reverse("note_colleur", args=(autre.pk,))).content.decode()
        self.assertRegex(contenu, r'name="note_par_defaut" value="8"')
        self.assertNotIn(">Commentaire</th>", contenu)
        # sans JavaScript : redirection vers le tableau
        reponse = self.client.post(self.preferences, {"note_par_defaut": 11, "afficher_commentaires": "on"})
        self.assertRedirects(reponse, self.adresse, fetch_redirect_response=False)
        self.assertEqual(self.colleur().note_par_defaut, 11)

    def test_refus(self):
        for valeur in (25, -1, "", "dix"):
            reponse = self.regler(note_par_defaut=valeur)
            self.assertEqual(reponse["HX-Reswap"], "none", valeur)
            self.assertNotification(reponse, "Paramètres non enregistrés")
            self.assertEqual(self.colleur().note_par_defaut, 10)
        # GET : rien n'est modifié
        self.assertEqual(self.client.get(self.preferences, {"note_par_defaut": 3}).status_code, 405)
        # classe qui n'est pas celle du colleur
        mpstar = Classe.objects.get(nom="MP*")
        self.martin.classes.remove(mpstar)
        self.assertEqual(self.post_htmx(reverse("notepreferences_colleur", args=(mpstar.pk,)),
                                        {"note_par_defaut": 3}).status_code, 404)
        self.assertEqual(self.colleur().note_par_defaut, 10)

    def test_note_par_defaut_page_nouvelle_colle(self):
        Colleur.objects.filter(pk=self.martin.pk).update(note_par_defaut=13)
        contenu = self.client.get(reverse("colledeclarer_colleur", args=(self.mpsi.pk,))).content.decode()
        donnees = json.loads(re.search(r'<script id="declaration-donnees" type="application/json">(.*?)</script>',
                                       contenu, re.S).group(1))
        self.assertEqual(donnees["note_par_defaut"], 13)

    # ---------- colonne « Ramassée » ----------

    def test_ramassees(self):
        jour = self.notes[0].date_colle
        ramassage = Ramassage(moisFin=fin_du_mois(jour))
        ramassage.save()
        hier, aujourdhui = date.today() - timedelta(days=1), date.today()
        Ramassage.objects.filter(pk=ramassage.pk).update(date=datetime.combine(aujourdhui, datetime.min.time()))
        Note.objects.filter(pk=self.notes[0].pk).update(date_enreg=hier)            # saisie avant : ramassée
        Note.objects.filter(pk=self.notes[1].pk).update(date_enreg=aujourdhui + timedelta(days=1))  # après : non
        tardive = self.creer(self.eleves[0], 9, jour=4 + 7 * 10)  # colle après le mois de fin : non
        if tardive.date_colle <= ramassage.moisFin:
            self.skipTest("calendrier de démonstration trop court")
        notes = list(Note.objects.filter(pk__in=[n.pk for n in self.notes] + [tardive.pk]))
        resultat = ramassages_des_notes(notes, self.martin, self.mpsi, self.maths)
        self.assertEqual(resultat[self.notes[0].pk], ramassage)
        self.assertIsNone(resultat[self.notes[1].pk])
        self.assertIsNone(resultat[tardive.pk])

    def test_ramassage_le_jour_meme(self):
        """Note saisie le jour du ramassage : tranché par le décompte du ramassage."""
        Note.objects.filter(colleur=self.martin, classe=self.mpsi, matiere=self.maths).exclude(
            pk__in=[n.pk for n in self.notes]).delete()
        Ramassage.objects.createOrUpdate(fin_du_mois(self.notes[0].date_colle))  # compte les 3 notes
        ramassage = Ramassage.objects.get()
        apres = self.creer(self.eleves[0], 5, heure=720)  # même mois, saisie juste après le ramassage
        notes = list(Note.objects.filter(colleur=self.martin, classe=self.mpsi, matiere=self.maths))
        resultat = ramassages_des_notes(notes, self.martin, self.mpsi, self.maths)
        for note in self.notes:
            self.assertEqual(resultat[note.pk], ramassage)
        self.assertIsNone(resultat[apres.pk])
        # affichage : trois cases cochées, une vide
        self.regler(afficher_ramassage="on")
        contenu = self.client.get(self.adresse).content.decode()
        self.assertEqual(contenu.count('aria-label="Ramassée"'), 3)
        self.assertEqual(contenu.count('aria-label="Non ramassée"'), 1)
        self.assertIn("Ramassée par le secrétariat", contenu)
