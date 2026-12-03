"""Lot 1d : semaines modèles (colleur/prevues.py) — duplication d'une semaine en colles prévues,
rotation des groupes, réglage du décalage, saisie des notes d'une colle prévue (tableau, agenda,
page complète), droits, et prise en compte par la commande « nouvelle année »."""
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.urls import reverse

from accueil.management.commands.nouvelle_annee import Command as NouvelleAnnee
from accueil.models import (Classe, CollePrevue, Colleur, DecalageGroupes, Decompte, Eleve, Groupe, Matiere, Note,
                            Ramassage, Semaine,
                            User)
from colleur.declaration import ABS, NN

from .outils import COLLEUR, TestAvecDonnees


class PrevuesTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = Colleur.objects.get(user__username=COLLEUR)
        cls.durand = Colleur.objects.get(user__username="c.durand")
        cls.groupes = list(Groupe.objects.filter(classe=cls.mpsi).order_by("nom"))  # 6 groupes
        cls.semaines = {s.numero: s for s in Semaine.objects.all()}
        cls.adresse = reverse("note_colleur", args=(cls.mpsi.pk,))

    def setUp(self):
        # tableau maîtrisé : semaine 3 (groupe 1, lundi 10h) et semaine 5 (groupe 2, mardi 14h)
        Note.objects.filter(colleur=self.martin, classe=self.mpsi, matiere=self.maths).delete()
        self.noter_groupe(self.groupes[0], 3, jour=0, heure=600)
        self.noter_groupe(self.groupes[1], 5, jour=1, heure=840)
        self.connecter(COLLEUR)

    def noter_groupe(self, groupe, numero, jour, heure, valeur=12):
        semaine = self.semaines[numero]
        for eleve in Eleve.objects.filter(groupe=groupe):
            Note.objects.create(colleur=self.martin, matiere=self.maths, classe=self.mpsi, semaine=semaine, jour=jour,
                                heure=heure, eleve=eleve, note=valeur, rattrapee=False,
                                date_colle=semaine.lundi + timedelta(days=jour))

    def dupliquer(self, numero):
        return self.post_htmx(reverse("notedupliquer_colleur", args=(self.mpsi.pk, numero)))

    def prevues(self):
        return CollePrevue.objects.filter(colleur=self.martin).order_by("semaine__lundi", "pk")

    # ---------- duplication ----------

    def test_duplication(self):
        notes_avant = Note.objects.count()
        reponse = self.dupliquer(3)
        self.assertFragment(reponse, 'id="notes-tableau"', "ec-virtuelle", "Colle prévue")
        self.assertNotification(reponse, "Semaine 6 préparée sur le modèle de la semaine 3 : 1 colle prévue.")
        prevue = self.prevues().get()
        # semaine qui suit la dernière du tableau (5) ; même jour et même heure ; groupe 1 + 1 × (6 - 3)
        self.assertEqual((prevue.semaine.numero, prevue.jour, prevue.heure, prevue.groupe), (6, 0, 600, self.groupes[3]))
        self.assertEqual(Note.objects.count(), notes_avant)  # aucune note : rien pour le ramassage
        # les colles prévues comptent pour « la dernière semaine » : la suivante va en semaine 7
        self.dupliquer(5)
        self.assertEqual([(p.semaine.numero, p.groupe.nom) for p in self.prevues()], [(6, 4), (7, 4)])
        # dupliquer une semaine de colles prévues
        self.dupliquer(7)
        self.assertEqual(self.prevues().last().semaine.numero, 8)
        self.assertEqual(self.prevues().last().groupe.nom, 5)

    def test_rotation_et_decalage(self):
        reponse = self.post_htmx(reverse("notedecalage_colleur", args=(self.mpsi.pk,)), {"decalage": "-2"})
        self.assertNotification(reponse, "Décalage des groupes : -2")
        self.assertEqual(DecalageGroupes.objects.get(colleur=self.martin).decalage, -2)
        self.dupliquer(5)  # groupe 2, écart 1 : -2 places -> groupe 6 (après le premier, on repart du dernier)
        self.assertEqual(self.prevues().get().groupe.nom, 6)
        self.assertEqual(self.prevues().get().semaine.numero, 6)
        # décalage invalide : refus sans remplacer la page
        reponse = self.post_htmx(reverse("notedecalage_colleur", args=(self.mpsi.pk,)), {"decalage": "abc"})
        self.assertEqual(reponse["HX-Reswap"], "none")
        self.assertNotification(reponse, "un nombre entier")
        self.assertEqual(DecalageGroupes.objects.get(colleur=self.martin).decalage, -2)

    def noter_seul(self, eleve, numero, jour, heure, matiere=None, valeur=9):
        """Note isolée (élève None : élève fictif)."""
        semaine = self.semaines[numero]
        return Note.objects.create(colleur=self.martin, matiere=matiere or self.maths, classe=self.mpsi,
                                   semaine=semaine, jour=jour, heure=heure, eleve=eleve, note=valeur, rattrapee=False,
                                   date_colle=semaine.lundi + timedelta(days=jour))

    def test_eleves_sans_groupe(self):
        """Un élève qui n'appartient à aucun groupe devient un élève fictif (élève futur inconnu)."""
        eleve = Eleve.objects.create(classe=self.mpsi)
        User.objects.create(username="sans.groupe", first_name="ana", last_name="seule", eleve=eleve)
        self.noter_seul(eleve, 5, jour=4, heure=600)
        self.dupliquer(5)
        sans_groupe = self.prevues().get(groupe=None)
        self.assertEqual((sans_groupe.fictifs, sans_groupe.jour, sans_groupe.heure), (1, 4, 600))
        self.assertFalse(sans_groupe.eleves.exists())
        contenu = self.client.get(self.adresse).content.decode()
        self.assertIn('form="prevue-{}" name="note-f1"'.format(sans_groupe.pk), contenu)
        self.assertIn("Élève fictif", contenu)

    def test_eleves_fictifs_et_groupe_incomplet(self):
        """Groupe complet : groupe décalé ; groupe incomplet et élève fictif : un élève fictif par ligne."""
        groupe = self.groupes[2]
        membres = list(Eleve.objects.filter(groupe=groupe).order_by("user__last_name"))
        self.assertEqual(len(membres), 3)
        for eleve in membres[:2]:  # groupe 3 incomplet + un élève fictif, jeudi 16h
            self.noter_seul(eleve, 5, jour=3, heure=960)
        self.noter_seul(None, 5, jour=3, heure=960)
        self.noter_seul(None, 5, jour=4, heure=600)  # colle d'un seul élève fictif, vendredi 10h
        reponse = self.dupliquer(5)
        self.assertNotification(reponse, "3 colles prévues")
        self.assertEqual([(p.jour, p.heure, p.groupe.nom if p.groupe else None, p.fictifs) for p in
                          CollePrevue.objects.filter(colleur=self.martin).order_by("jour", "heure")],
                         [(1, 840, 3, 0), (3, 960, None, 3), (4, 600, None, 1)])
        # une semaine de colles prévues se duplique aussi (groupe décalé, élèves fictifs conservés)
        self.dupliquer(6)
        self.assertEqual([(p.jour, p.heure, p.groupe.nom if p.groupe else None, p.fictifs) for p in
                          CollePrevue.objects.filter(colleur=self.martin, semaine__numero=7).order_by("jour", "heure")],
                         [(1, 840, 4, 0), (3, 960, None, 3), (4, 600, None, 1)])

    def test_matiere_individuelle(self):
        """Colles individuelles (informatique, 1 h) : chaque élève devient un élève fictif."""
        info = Matiere.objects.get(nom="informatique")
        Note.objects.filter(colleur=self.martin, matiere=info).delete()
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        self.noter_seul(eleve, 3, jour=2, heure=600, matiere=info)
        self.client.post(reverse("matiere_colleur"), {"matiere": info.pk})
        reponse = self.post_htmx(reverse("notedupliquer_colleur", args=(self.mpsi.pk, 3)))
        self.assertNotification(reponse, "1 colle prévue")
        prevue = CollePrevue.objects.get(colleur=self.martin, matiere=info)
        self.assertEqual((prevue.groupe, prevue.fictifs), (None, 1))
        # page complète : l'élève fictif est proposé
        reponse = self.client.get(reverse("colledeclarer_colleur", args=(self.mpsi.pk,)), {"prevue": prevue.pk})
        self.assertEqual(reponse.context["declaration"].formset.initial, [{"eleve": "0"}])
        # saisie rapide : note sans élève
        reponse = self.post_htmx(reverse("prevuenoter_colleur", args=(prevue.pk,)), {"note-f1": "14"})
        self.assertNotification(reponse, "1 note enregistrée")
        self.assertFalse(CollePrevue.objects.filter(pk=prevue.pk).exists())
        note = Note.objects.get(colleur=self.martin, matiere=info, semaine=prevue.semaine)
        self.assertEqual((note.eleve, note.note, note.jour, note.heure), (None, 14, 2, 600))

    def test_noter_un_groupe_garde_les_fictifs_du_creneau(self):
        """Noter la colle prévue d'un groupe ne retire pas celle des élèves fictifs du même créneau."""
        semaine = self.semaines[6]
        groupe = CollePrevue.objects.create(colleur=self.martin, classe=self.mpsi, matiere=self.maths, semaine=semaine,
                                            jour=0, heure=600, groupe=self.groupes[0])
        fictif = CollePrevue.objects.create(colleur=self.martin, classe=self.mpsi, matiere=self.maths, semaine=semaine,
                                            jour=0, heure=600, fictifs=1)
        self.post_htmx(reverse("prevuenoter_colleur", args=(groupe.pk,)))
        self.assertFalse(CollePrevue.objects.filter(pk=groupe.pk).exists())
        self.assertTrue(CollePrevue.objects.filter(pk=fictif.pk).exists())
        # choisir un groupe pour la colle des élèves fictifs : ils sont remplacés par le groupe
        self.post_htmx(reverse("prevuegroupe_colleur", args=(fictif.pk,)), {"groupe": self.groupes[1].pk})
        fictif.refresh_from_db()
        self.assertEqual((fictif.groupe, fictif.fictifs), (self.groupes[1], 0))

    def test_noter_des_fictifs_depuis_l_agenda(self):
        lundi = date.today() - timedelta(days=date.today().weekday()) - timedelta(weeks=1)
        semaine = Semaine.objects.filter(lundi=lundi).first() or Semaine.objects.create(lundi=lundi, numero=36)
        Note.objects.filter(semaine=semaine, colleur=self.martin).delete()
        prevue = CollePrevue.objects.create(colleur=self.martin, classe=self.mpsi, matiere=self.maths, semaine=semaine,
                                            jour=0, heure=600, fictifs=2)
        contenu = self.client.get(reverse("agenda_colleur")).content.decode()
        self.assertIn('name="note-f2"', contenu)
        reponse = self.post_htmx(reverse("agendanoter_colleur"), {"creneau": "v{}".format(prevue.pk),
                                                                   "note-f1": "11", "note-f2": "a"})
        self.assertNotification(reponse, "2 notes enregistrées")
        # les notes sans élève sont retrouvées : la ligne montre les notes, plus le formulaire de saisie
        self.assertFragment(reponse, "Élève fictif", 'value="11"', 'value="Abs"')
        self.assertNotIn('name="creneau"', reponse.content.decode())
        self.assertEqual(sorted(Note.objects.filter(semaine=semaine, colleur=self.martin, eleve=None)
                                .values_list("note", flat=True)), [11, ABS])

    def test_duplication_refusee(self):
        reponse = self.dupliquer(4)  # semaine sans colle
        self.assertEqual(reponse["HX-Reswap"], "none")
        self.assertNotification(reponse, "aucune colle à dupliquer")
        self.noter_groupe(self.groupes[2], max(self.semaines), jour=0, heure=600)  # dernière semaine du calendrier
        reponse = self.dupliquer(3)
        self.assertNotification(reponse, "Aucune semaine de colle après")
        self.assertFalse(self.prevues().exists())

    # ---------- noter une colle prévue ----------

    def test_noter_depuis_le_tableau(self):
        self.dupliquer(3)
        prevue = self.prevues().get()
        eleves = list(Eleve.objects.filter(groupe=prevue.groupe).order_by("user__last_name"))
        contenu = self.client.get(self.adresse).content.decode()
        self.assertIn('form="prevue-{}" name="note-{}"'.format(prevue.pk, eleves[0].pk), contenu)
        # note invalide : refus sans remplacer la page, la colle prévue reste
        adresse = reverse("prevuenoter_colleur", args=(prevue.pk,))
        reponse = self.post_htmx(adresse, {"note-{}".format(eleves[0].pk): "25"})
        self.assertEqual(reponse["HX-Reswap"], "none")
        self.assertNotification(reponse, "Note entière de 0 à 20")
        self.assertTrue(self.prevues().exists())
        reponse = self.post_htmx(adresse, {"note-{}".format(eleves[0].pk): "15", "note-{}".format(eleves[1].pk): "a"})
        self.assertFragment(reponse, 'id="notes-tableau"')
        self.assertNotification(reponse, "3 notes enregistrées")
        self.assertFalse(self.prevues().exists())
        notes = {n.eleve_id: n for n in Note.objects.filter(semaine=prevue.semaine, colleur=self.martin)}
        self.assertEqual([notes[e.pk].note for e in eleves], [15, ABS, NN])
        self.assertEqual(notes[eleves[0].pk].heure, 600)

    def test_noter_sur_la_page_complete(self):
        self.dupliquer(3)
        prevue = self.prevues().get()
        adresse = reverse("colledeclarer_colleur", args=(self.mpsi.pk,))
        reponse = self.client.get(adresse, {"prevue": prevue.pk})
        form = reponse.context["form"]
        self.assertEqual((form.initial["semaine"], form.initial["jour"], form.initial["heures"], form.initial["groupe"]),
                         (6, 0, 10, prevue.groupe_id))
        self.assertContains(reponse, 'name="prevue" value="{}"'.format(prevue.pk))
        donnees = {"prevue": prevue.pk, "semaine": 6, "jour": 0, "heures": 11, "minutes": "00", "groupe": "",
                   "eleves-TOTAL_FORMS": 3, "eleves-INITIAL_FORMS": 0, "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": 3}
        for i, eleve in enumerate(Eleve.objects.filter(groupe=prevue.groupe)):
            donnees.update({"eleves-{}-eleve".format(i): eleve.pk, "eleves-{}-note".format(i): "10",
                            "eleves-{}-commentaire".format(i): "", "eleves-{}-id".format(i): ""})
        self.client.post(adresse, donnees)  # heure changée : la colle prévue est tout de même retirée
        self.assertFalse(self.prevues().exists())
        self.assertEqual(Note.objects.filter(semaine=prevue.semaine, colleur=self.martin, heure=660).count(), 3)

    def test_declarer_au_meme_creneau_retire_la_colle_prevue(self):
        self.dupliquer(3)
        prevue = self.prevues().get()
        self.noter_groupe(prevue.groupe, 6, jour=0, heure=600)  # notes créées hors de la page : pas d'effet
        self.assertTrue(self.prevues().exists())
        donnees = {"semaine": 6, "jour": 0, "heures": 10, "minutes": "00", "groupe": "", "eleves-TOTAL_FORMS": 3,
                   "eleves-INITIAL_FORMS": 0, "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": 3}
        for i in range(3):
            donnees.update({"eleves-{}-eleve".format(i): "0" if i == 0 else "", "eleves-{}-note".format(i): "",
                            "eleves-{}-commentaire".format(i): "", "eleves-{}-id".format(i): ""})
        Note.objects.filter(semaine=self.semaines[6]).delete()
        self.client.post(reverse("colledeclarer_colleur", args=(self.mpsi.pk,)), donnees)
        self.assertFalse(self.prevues().exists())

    def test_noter_depuis_l_agenda(self):
        # colle prévue la semaine dernière (fenêtre de l'agenda : quatre semaines)
        lundi = date.today() - timedelta(days=date.today().weekday()) - timedelta(weeks=1)
        semaine = Semaine.objects.filter(lundi=lundi).first() or Semaine.objects.create(lundi=lundi, numero=36)
        Note.objects.filter(semaine=semaine, colleur=self.martin).delete()
        prevue = CollePrevue.objects.create(colleur=self.martin, classe=self.mpsi, matiere=self.maths, semaine=semaine,
                                            jour=0, heure=600, groupe=self.groupes[0])
        contenu = self.client.get(reverse("agenda_colleur")).content.decode()
        self.assertIn('value="v{}"'.format(prevue.pk), contenu)
        self.assertIn("1 (prévue)", contenu)
        reponse = self.post_htmx(reverse("agendanoter_colleur"), {"creneau": "v{}".format(prevue.pk)})
        self.assertNotification(reponse, "3 notes enregistrées")
        self.assertFalse(CollePrevue.objects.filter(pk=prevue.pk).exists())
        self.assertEqual(set(Note.objects.filter(semaine=semaine, colleur=self.martin, heure=600)
                             .values_list("note", flat=True)), {NN})

    # ---------- autres actions ----------

    def test_groupe_suppression_et_semaine(self):
        self.dupliquer(3)
        prevue = self.prevues().get()
        self.assertFragment(self.get_htmx(reverse("prevuegroupe_colleur", args=(prevue.pk,))), "ec-editeur")
        self.post_htmx(reverse("prevuegroupe_colleur", args=(prevue.pk,)), {"groupe": self.groupes[5].pk})
        self.assertEqual(self.prevues().get().groupe, self.groupes[5])
        # changer le numéro de semaine du bloc déplace aussi les colles prévues
        self.post_htmx(reverse("notesemaine_colleur", args=(self.mpsi.pk, 6)), {"semaine": "9"})
        self.assertEqual(self.prevues().get().semaine.numero, 9)
        # suppression : GET sans effet, POST
        adresse = reverse("prevuesuppr_colleur", args=(prevue.pk,))
        self.assertRedirects(self.client.get(adresse), self.adresse, fetch_redirect_response=False)
        self.assertTrue(self.prevues().exists())
        reponse = self.post_htmx(adresse)
        self.assertNotification(reponse, "Colle prévue supprimée")
        self.assertFalse(self.prevues().exists())

    def test_droits(self):
        prevue = CollePrevue.objects.create(colleur=self.durand, classe=self.mpsi, matiere=self.maths,
                                            semaine=self.semaines[6], jour=0, heure=600, groupe=self.groupes[0])
        for nom in ("prevuenoter_colleur", "prevuegroupe_colleur", "prevuesuppr_colleur"):
            self.assertEqual(self.post_htmx(reverse(nom, args=(prevue.pk,)), {"groupe": self.groupes[1].pk}).status_code,
                             404, nom)
        self.assertEqual(self.client.get(reverse("colledeclarer_colleur", args=(self.mpsi.pk,)),
                                         {"prevue": prevue.pk}).status_code, 404)
        self.assertEqual(self.post_htmx(reverse("agendanoter_colleur"), {"creneau": "v{}".format(prevue.pk)}).status_code,
                         404)
        self.assertTrue(CollePrevue.objects.filter(pk=prevue.pk, groupe=self.groupes[0]).exists())

    def test_ramassage_sans_colles_prevues(self):
        """Les colles prévues ne sont pas des colles effectuées : le ramassage (paiement des heures)
        et le décompte du colleur ne doivent pas en tenir compte."""
        def totaux(ramassage):
            return sorted(Decompte.objects.filter(ramassage=ramassage).values_list("colleur", "classe", "mois", "temps"))
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))
        avant = totaux(Ramassage.objects.get(moisFin=date(2099, 1, 31)))  # relevé avant le second ramassage
        self.dupliquer(3)
        self.dupliquer(5)
        passee = self.semaines[2]  # colle prévue dans le passé aussi, à une date déjà ramassable
        CollePrevue.objects.create(colleur=self.martin, classe=self.mpsi, matiere=self.maths, semaine=passee,
                                   jour=3, heure=600, groupe=self.groupes[4])
        self.assertEqual(self.prevues().count(), 3)
        Ramassage.objects.createOrUpdate(date(2099, 2, 28))
        apres = Ramassage.objects.get(moisFin=date(2099, 2, 28))
        self.assertTrue(avant)
        self.assertEqual(avant, totaux(apres))
        reponse = self.client.get(reverse("decompte_colleur"))
        self.assertEqual(reponse.status_code, 200)

    def test_nouvelle_annee(self):
        # la commande vide les tables en SQL brut : les colles prévues doivent l'être avant les semaines
        self.dupliquer(3)
        with mock.patch("accueil.management.commands.nouvelle_annee.os.listdir", return_value=[]):
            commande = NouvelleAnnee(stdout=StringIO())
            commande.reinit()
        self.assertFalse(CollePrevue.objects.exists())
        self.assertFalse(Semaine.objects.exists())
