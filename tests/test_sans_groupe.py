"""Classe sans groupes de colle : commande `demo_bio1` (accueil/management/commands/demo_bio1.py) et
pages du colleur dans cette classe (nouvelle colle, tableau des notes, semaine dupliquée dont on choisit
les élèves dans le tableau)."""
from io import StringIO

from django.core.management import CommandError, call_command
from django.urls import reverse

from accueil.models import Classe, Colle, CollePrevue, Colleur, Eleve, Groupe, Matiere, Note, Semaine

from .outils import COLLEUR, TestAvecDonnees
from .test_fumee import FumeeTests as _Fumee

COLLEUR_BIO1 = "n.fabre"
ELEVE_BIO1 = "agathe.aubert"

explorer = _Fumee.explorer
del _Fumee  # sinon ses tests seraient rejoués ici


class SansGroupeTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.notes_avant = Note.objects.count()
        call_command("demo_bio1", stdout=StringIO())
        cls.classe = Classe.objects.get(nom="BIO1")
        cls.fabre = Colleur.objects.get(user__username=COLLEUR_BIO1)
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.eleves = list(Eleve.objects.filter(classe=cls.classe).order_by("user__last_name"))

    def test_donnees(self):
        eleves = Eleve.objects.filter(classe=self.classe)
        self.assertEqual(eleves.count(), 24)
        self.assertFalse(eleves.exclude(groupe=None, groupe2=None).exists())
        self.assertFalse(Groupe.objects.filter(classe=self.classe).exists())
        self.assertFalse(Colle.objects.filter(creneau__classe=self.classe).exists())
        notes = Note.objects.filter(classe=self.classe)
        # les données des autres classes ne changent pas
        self.assertEqual(Note.objects.count() - notes.count(), self.notes_avant)
        self.assertEqual(set(notes.values_list("matiere__nom", "matiere__temps")) - {("mathématiques", 20)}, set())
        # un élève n'est noté qu'une fois par semaine
        self.assertEqual(notes.values("eleve", "semaine").distinct().count(), notes.count())

    def test_relance_refusee(self):
        avant = (Eleve.objects.count(), Note.objects.count())
        with self.assertRaises(CommandError):
            call_command("demo_bio1", stdout=StringIO())
        self.assertEqual((Eleve.objects.count(), Note.objects.count()), avant)

    def test_parcours(self):
        """Aucune erreur serveur dans les espaces du colleur et d'un élève de la classe."""
        for username, accueil, minimum in ((COLLEUR_BIO1, "action_colleur", 12), (ELEVE_BIO1, "action_eleve", 5)):
            with self.subTest(username):
                self.client.logout()
                vus, erreurs = explorer(self, username, reverse(accueil))
                self.assertFalse(erreurs, "\n".join(erreurs))
                self.assertGreaterEqual(len(vus), minimum, sorted(vus))

    def test_declarer_sans_groupe(self):
        """Une colle se déclare en choisissant directement les élèves ; le tableau n'a pas de
        colonne « Groupe »."""
        self.connecter(COLLEUR_BIO1)
        eleves = list(Eleve.objects.filter(classe=self.classe)[:3])
        donnees = {"semaine": 20, "jour": 1, "heures": 10, "minutes": "00", "groupe": "",
                   "eleves-TOTAL_FORMS": 3, "eleves-INITIAL_FORMS": 0}
        for i, eleve in enumerate(eleves):
            donnees.update({"eleves-{}-eleve".format(i): eleve.pk, "eleves-{}-note".format(i): 10 + i})
        tableau = reverse("note_colleur", args=(self.classe.pk,))
        reponse = self.client.post(reverse("colledeclarer_colleur", args=(self.classe.pk,)), donnees)
        self.assertRedirects(reponse, tableau, fetch_redirect_response=False)
        notes = Note.objects.filter(classe=self.classe, semaine__numero=20, matiere=Matiere.objects.get(nom="mathématiques"))
        self.assertEqual(set(notes.values_list("eleve", "note")), {(e.pk, 10 + i) for i, e in enumerate(eleves)})
        reponse = self.client.get(tableau)
        self.assertFalse(reponse.context["avec_groupes"])

    def test_pas_de_bloc_groupe(self):
        """Pages sans groupes : ni choix d'un groupe, ni décalage ; inchangées pour une classe qui en a."""
        self.connecter(COLLEUR_BIO1)
        reponse = self.client.get(reverse("colledeclarer_colleur", args=(self.classe.pk,)))
        self.assertNotContains(reponse, "groupe de colle")
        self.assertNotContains(reponse, 'name="groupe"')
        self.assertContains(reponse, 'name="eleves-2-eleve"')
        reponse = self.client.get(reverse("note_colleur", args=(self.classe.pk,)))
        self.assertNotContains(reponse, 'name="decalage"')
        self.assertNotContains(reponse, "groupes décalés")
        self.assertContains(reponse, "élèves à choisir")
        self.client.logout()
        mpsi = Classe.objects.get(nom="MPSI")
        self.connecter(COLLEUR)
        self.assertContains(self.client.get(reverse("colledeclarer_colleur", args=(mpsi.pk,))), 'name="groupe"')
        reponse = self.client.get(reverse("note_colleur", args=(mpsi.pk,)))
        self.assertContains(reponse, 'name="decalage"')
        self.assertContains(reponse, "groupes décalés de +1")

    # ---------- colles prévues : choix des élèves dans le tableau ----------

    def prevue(self, numero=2, jour=1, fictifs=3, **champs):
        """Colle prévue dans une semaine passée (saisie rapide possible), vidée des notes de n.fabre."""
        Note.objects.filter(colleur=self.fabre, semaine__numero=numero).delete()
        return CollePrevue.objects.create(colleur=self.fabre, classe=self.classe, matiere=self.maths, jour=jour, heure=1020,
                                          semaine=Semaine.objects.get(numero=numero), fictifs=fictifs, **champs)

    def choisir(self, prevue, cle, eleve, **notes):
        return self.post_htmx(reverse("prevueeleve_colleur", args=(prevue.pk, cle)),
                              dict({"note-" + c: v for c, v in notes.items()}, eleve=eleve.pk if eleve else "0"))

    def contenu(self, prevue):
        prevue.refresh_from_db()
        return set(prevue.eleves.all()), prevue.fictifs

    def test_dupliquer_choisir_noter(self):
        self.connecter(COLLEUR_BIO1)
        derniere = Note.objects.filter(classe=self.classe).order_by("-semaine__numero").first().semaine.numero
        # semaine suivante, en général à venir (« Colle prévue, à venir ») : élèves à choisir quand même
        self.assertFragment(self.post_htmx(reverse("notedupliquer_colleur", args=(self.classe.pk, derniere))),
                            "Colle prévue")
        prevue = CollePrevue.objects.filter(colleur=self.fabre).order_by("jour").first()
        self.assertEqual(self.contenu(prevue), (set(), 3))
        # placée dans une semaine passée (semaine 2) : champs de note dans le tableau
        Note.objects.filter(colleur=self.fabre, semaine__numero=2).delete()
        CollePrevue.objects.filter(pk=prevue.pk).update(semaine=Semaine.objects.get(numero=2))
        prevue.refresh_from_db()
        reponse = self.get_htmx(reverse("prevueeleve_colleur", args=(prevue.pk, "f1")))
        self.assertFragment(reponse, "ec-editeur", "AUBERT Agathe", "hx-include=\"[form=&#x27;prevue-{}&#x27;]\"".format(prevue.pk))
        a, b, c = self.eleves[:3]
        # la note tapée pour la place suit l'élève choisi ; les autres places gardent la leur
        reponse = self.choisir(prevue, "f1", a, f1="12", f2="7", f3="")
        self.assertEqual(self.contenu(prevue), ({a}, 2))
        self.assertFragment(reponse, 'name="note-{}" value="12"'.format(a.pk), 'name="note-f1" value="7"',
                            'name="note-f2" value=""')
        self.choisir(prevue, "f1", b)
        self.choisir(prevue, "f1", c)
        self.assertEqual(self.contenu(prevue), ({a, b, c}, 0))
        reponse = self.post_htmx(reverse("prevuenoter_colleur", args=(prevue.pk,)),
                                 {"note-{}".format(a.pk): "12", "note-{}".format(b.pk): "7", "note-{}".format(c.pk): "abs"})
        self.assertNotification(reponse, "3 notes enregistrées")
        self.assertNotIn("sans élève", reponse.content.decode())
        notes = Note.objects.filter(classe=self.classe, semaine=prevue.semaine, jour=prevue.jour)
        self.assertEqual(set(notes.values_list("eleve", "note")), {(a.pk, 12), (b.pk, 7), (c.pk, 22)})

    def test_remplacer_un_eleve_prevu(self):
        self.connecter(COLLEUR_BIO1)
        a, b = self.eleves[:2]
        prevue = self.prevue(fictifs=1)
        prevue.eleves.add(a)
        reponse = self.choisir(prevue, str(a.pk), b, **{str(a.pk): "9", "f1": "15"})
        self.assertEqual(self.contenu(prevue), ({b}, 1))
        self.assertFragment(reponse, 'name="note-{}" value="9"'.format(b.pk), 'name="note-f1" value="15"')
        self.choisir(prevue, str(b.pk), None)  # redevient un élève fictif
        self.assertEqual(self.contenu(prevue), (set(), 2))

    def test_choix_refuses(self):
        self.connecter(COLLEUR_BIO1)
        a, b = self.eleves[:2]
        prevue = self.prevue(fictifs=1)
        prevue.eleves.add(a)
        autre = self.prevue(jour=3)
        self.assertNotification(self.choisir(prevue, "f1", a), "fait déjà partie de cette colle")
        self.assertNotification(self.choisir(autre, "f1", a, f1="8"), "déjà dans une autre colle prévue cette semaine")
        self.assertNotification(self.choisir(autre, "f1", Eleve.objects.filter(classe__nom="MPSI").first()), "Élève inconnu")
        self.assertNotification(self.choisir(autre, "999999", b), "rechargez la page")
        Note.objects.create(colleur=self.fabre, classe=self.classe, matiere=self.maths, semaine=autre.semaine, jour=0,
                            heure=600, eleve=b, note=10, rattrapee=False, date_colle=autre.semaine.lundi)
        self.assertNotification(self.choisir(autre, "f1", b), "Déjà noté(e)s cette semaine")
        self.assertEqual((self.contenu(prevue), self.contenu(autre)), (({a}, 1), (set(), 3)))

    def test_droits(self):
        prevue = self.prevue()
        adresse = reverse("prevueeleve_colleur", args=(prevue.pk, "f1"))
        self.connecter(COLLEUR)  # colle prévue d'un autre colleur
        self.assertEqual(self.get_htmx(adresse).status_code, 404)
        self.assertEqual(self.post_htmx(adresse, {"eleve": self.eleves[0].pk}).status_code, 404)
        self.assertEqual(self.contenu(prevue), (set(), 3))

    def test_avertissement_sans_eleve(self):
        """Noter sans choisir les élèves reste possible (élèves fictifs), mais le colleur est averti."""
        self.connecter(COLLEUR_BIO1)
        prevue = self.prevue(fictifs=1)
        reponse = self.post_htmx(reverse("prevuenoter_colleur", args=(prevue.pk,)), {"note-f1": "12"})
        self.assertNotification(reponse, "1 note sans élève")
        self.assertEqual(Note.objects.get(classe=self.classe, semaine=prevue.semaine).eleve, None)
