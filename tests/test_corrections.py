"""Corrections de bugs relevés lors de la revue de sécurité (sans lien avec la sécurité) :
planches des autres colleurs, date limite de rendu des devoirs, copies corrigées de l'API mobile,
recherche de colleurs."""
import json
from datetime import date, datetime, time, timedelta

from django.test import Client
from django.urls import reverse

from accueil.models import (Classe, Colleur, Config, Devoir, DevoirCorrige, DevoirRendu, Eleve, Matiere,
                            Planche, Semaine, User)

from .outils import COLLEUR, TestAvecDonnees


class CorrectionsTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        cls.maths = Matiere.objects.get(nom="mathématiques")
        cls.martin = User.objects.get(username=COLLEUR).colleur
        cls.durand = User.objects.get(username="c.durand").colleur
        cls.eleve = Eleve.objects.filter(classe=cls.mpsi).first()

    def client_de(self, username):
        client = Client()
        self.connecter(username, client=client)
        return client

    def test_planches_filtrees_par_colleur(self):
        """La page « planches » du professeur plantait (500) dès qu'un colleur était choisi, et le
        filtre par colleur n'était pas appliqué."""
        self.durand.classes.add(self.mpsi)
        semaine = Semaine.objects.first()
        for colleur, commentaire in ((self.martin, "PLANCHE-MARTIN"), (self.durand, "PLANCHE-DURAND")):
            planche = Planche.objects.create(colleur=colleur, matiere=self.maths, semaine=semaine,
                                             commentaire=commentaire)
            planche.classes.set([self.mpsi])
        client = self.client_de(COLLEUR)
        reponse = client.get(reverse("prof_planches"))
        self.assertContains(reponse, "PLANCHE-MARTIN")
        self.assertContains(reponse, "PLANCHE-DURAND")
        session = client.session
        session["colleur"] = self.durand.pk
        session.save()
        reponse = client.get(reverse("prof_planches"))
        self.assertContains(reponse, "PLANCHE-DURAND")
        self.assertNotContains(reponse, "PLANCHE-MARTIN")

    def test_limite_passee(self):
        jour = date(2026, 3, 10)
        avant = datetime(2026, 3, 10, 17, 59)
        apres = datetime(2026, 3, 10, 18, 0)
        self.assertFalse(Devoir.limite_passee(jour, time(18, 0), avant))
        self.assertTrue(Devoir.limite_passee(jour, time(18, 0), apres))
        # sans heure : jusqu'à la fin du jour ; sans jour : pas de date limite
        self.assertFalse(Devoir.limite_passee(jour, None, datetime(2026, 3, 10, 23, 59)))
        self.assertTrue(Devoir.limite_passee(jour, None, datetime(2026, 3, 11, 0, 0)))
        self.assertFalse(Devoir.limite_passee(None, None, apres))
        self.assertFalse(Devoir.limite_passee(None, time(18, 0), apres))
        # chaînes renvoyées par SQLite en SQL brut
        self.assertTrue(Devoir.limite_passee("2026-03-10", "18:00:00", apres))

    def test_depot_copie_sans_date_limite(self):
        """Un élève qui avait rendu sa copie d'un devoir sans date limite obtenait une erreur 500."""
        sans_limite = Devoir.objects.create(classe=self.mpsi, matiere=self.maths, numero=1)
        sans_heure = Devoir.objects.create(classe=self.mpsi, matiere=self.maths, numero=2,
                                           a_rendre_jour=date.today())
        depasse = Devoir.objects.create(classe=self.mpsi, matiere=self.maths, numero=3,
                                        a_rendre_jour=date.today() - timedelta(days=1), a_rendre_heure=time(18, 0))
        client = self.client_de(self.eleve.user.username)
        for devoir in (sans_limite, sans_heure, depasse):
            self.assertEqual(client.get(reverse("depot_copie", args=[devoir.pk])).status_code, 200)
            DevoirRendu.objects.create(eleve=self.eleve, devoir=devoir, fichier="devoir/copie.pdf")
        self.assertEqual(client.get(reverse("depot_copie", args=[sans_limite.pk])).status_code, 200)
        self.assertEqual(client.get(reverse("depot_copie", args=[sans_heure.pk])).status_code, 200)
        self.assertEqual(client.get(reverse("depot_copie", args=[depasse.pk])).status_code, 403)
        # la liste des devoirs propose « Modifier votre copie » pour les deux premiers seulement
        reponse = client.get(reverse("eleve_devoirs"))
        self.assertEqual(reponse.status_code, 200)
        contenu = reponse.content.decode()
        for devoir in (sans_limite, sans_heure):
            self.assertIn(reverse("depot_copie", args=[devoir.pk]), contenu)
        self.assertNotIn(reverse("depot_copie", args=[depasse.pk]), contenu)

    def test_api_mobile_copies_corrigees(self):
        """`documentsprof` renvoyait les copies rendues à la place des copies corrigées."""
        config = Config.objects.get_config()
        config.app_mobile = True
        config.save()
        devoir = Devoir.objects.create(classe=self.mpsi, matiere=self.maths, numero=1)
        rendu = DevoirRendu.objects.create(eleve=self.eleve, devoir=devoir)
        corrige = DevoirCorrige.objects.create(eleve=self.eleve, devoir=devoir, commentaire="Bien")
        self.connecter(COLLEUR)
        donnees = json.loads(self.client.get(reverse("documentsprof_app_mobile")).content)
        self.assertEqual([d["id"] for d in donnees[1]], [rendu.pk])
        self.assertEqual([d["id"] for d in donnees[2]], [corrige.pk])
        self.assertEqual(donnees[2][0]["commentaire"], "Bien")

    def test_recherche_colleurs(self):
        """Avec un filtre de matière ou de classe, la recherche par nom de famille ignorait ce
        filtre ; un nom tapé avec des majuscules ne trouvait rien."""
        physique = Matiere.objects.get(nom="physique")
        noms = lambda colleurs: sorted(c["identifiant"] for c in colleurs)
        self.assertEqual(noms(Colleur.objects.listeColleurs(self.maths, None, "Martin")), ["p.martin"])
        self.assertEqual(noms(Colleur.objects.listeColleurs(self.maths, None, "petit")), [])  # physique
        self.assertEqual(noms(Colleur.objects.listeColleurs(physique, None, "petit")), ["l.petit"])
        self.assertEqual(noms(Colleur.objects.listeColleurs(physique, None, "louis")), ["l.petit"])


class RamassageTests(TestAvecDonnees):
    """Ramassage (paiement des heures) : le recalcul d'un ramassage effaçait la ligne de décompte
    dont l'identifiant valait celui du ramassage (filtre pk= au lieu de ramassage=)."""

    def decomptes(self, ramassage):
        from accueil.models import Decompte
        return sorted(Decompte.objects.filter(ramassage=ramassage).values_list("colleur", "classe", "matiere", "mois",
                                                                               "temps"))

    def test_nouveau_ramassage_ne_touche_pas_aux_precedents(self):
        from accueil.models import Ramassage
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))
        premier = Ramassage.objects.get(moisFin=date(2099, 1, 31))
        avant = self.decomptes(premier)
        self.assertTrue(avant)
        Ramassage.objects.createOrUpdate(date(2099, 2, 28))
        self.assertEqual(self.decomptes(premier), avant)

    def test_recalcul_d_un_ramassage_existant(self):
        from accueil.models import Note, Ramassage
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))
        ramassage = Ramassage.objects.get(moisFin=date(2099, 1, 31))
        avant = self.decomptes(ramassage)
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))  # échouait (contrainte d'unicité)
        self.assertEqual(self.decomptes(ramassage), avant)
        # une note supprimée entre-temps : le recalcul en tient compte
        note = Note.objects.select_related("matiere").first()
        note.delete()
        Ramassage.objects.createOrUpdate(date(2099, 1, 31))
        self.assertEqual(sum(d[4] for d in self.decomptes(ramassage)), sum(d[4] for d in avant) - note.matiere.temps)
        self.assertEqual(Ramassage.objects.count(), 1)
