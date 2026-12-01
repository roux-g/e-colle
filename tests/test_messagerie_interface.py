"""Messagerie réécrite (lot 2) : règles des destinataires (accueil/messagerie.py), sélecteur,
boîte de réception (filtres, recherche, pages, actions groupées), lecture, suppression, réponses."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from accueil import messagerie
from accueil.models import Classe, Config, Destinataire, Eleve, Message, User

from .outils import ADMIN, COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees


def ecrire(auteur, destinataires, titre="Sujet", corps="<p>Bonjour</p>", lu=False):
    """Crée directement un message (comme le formulaire ou l'application mobile)."""
    message = Message.objects.create(auteur=auteur, titre=titre, corps=corps, luPar="",
                                     listedestinataires="; ".join(str(u) for u in destinataires))
    for user in destinataires:
        Destinataire.objects.create(message=message, user=user, lu=lu)
    return message


class DestinatairesTests(TestAvecDonnees):
    """Qui peut écrire à qui : mêmes règles que l'ancien formulaire, selon le rôle."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.eleve = User.objects.get(username=ELEVE)
        cls.classe = cls.eleve.eleve.classe
        cls.autre_classe = Classe.objects.exclude(pk=cls.classe.pk).first()
        cls.colleur = User.objects.get(username=COLLEUR)
        cls.admin = User.objects.get(username=ADMIN)
        cls.secretariat = User.objects.get(username=SECRETARIAT)

    def tous(self, d):
        return d.utilisateurs(d.par_cle)

    def test_eleve(self):
        d = messagerie.destinataires_possibles(self.eleve)
        joignables = self.tous(d)
        camarades = set(User.objects.filter(eleve__classe=self.classe).exclude(pk=self.eleve.pk).values_list("pk", flat=True))
        self.assertTrue(camarades <= joignables)
        self.assertNotIn(self.eleve.pk, joignables)  # pas à soi-même
        self.assertFalse(joignables & set(User.objects.filter(eleve__classe=self.autre_classe).values_list("pk", flat=True)))
        self.assertNotIn(self.admin.pk, joignables)
        self.assertNotIn(self.secretariat.pk, joignables)
        self.assertIn(self.colleur.pk, d.par_cle["profs:{}".format(self.classe.pk)].users)
        self.assertIn("classe:{}".format(self.classe.pk), d.par_cle)

    def test_groupe(self):
        d = messagerie.destinataires_possibles(self.colleur)
        groupe = self.eleve.eleve.groupe
        choix = d.par_cle["groupe:{}".format(groupe.pk)]
        self.assertEqual(choix.users, set(User.objects.filter(eleve__groupe=groupe).values_list("pk", flat=True)))
        self.assertIn(self.eleve.last_name.upper(), choix.libelle)

    def test_colleur(self):
        d = messagerie.destinataires_possibles(self.colleur)
        joignables = self.tous(d)
        self.assertIn(self.admin.pk, joignables)
        self.assertIn(self.secretariat.pk, joignables)
        self.assertNotIn(self.colleur.pk, joignables)
        for classe in self.colleur.colleur.classes.all():
            self.assertTrue(set(User.objects.filter(eleve__classe=classe).values_list("pk", flat=True)) <= joignables)
        # professeur en MPSI : tous les professeurs de MPSI ; pas professeur en MP* : ceux de ses matières
        mpsi = Classe.objects.get(nom="MPSI")
        autre = Classe.objects.exclude(pk=mpsi.pk).get()
        profs_mpsi = d.par_cle["profs:{}".format(mpsi.pk)].users
        self.assertEqual(profs_mpsi, set(User.objects.filter(colleur__colleurprof__classe=mpsi)
                                         .exclude(pk=self.colleur.pk).values_list("pk", flat=True)))
        profs_autre = d.par_cle["profs:{}".format(autre.pk)].users
        self.assertEqual(profs_autre, set(User.objects.filter(
            colleur__colleurprof__classe=autre, colleur__colleurprof__matiere__in=self.colleur.colleur.matieres.all())
            .values_list("pk", flat=True)))
        # colleurs par matière : seulement là où il est professeur
        self.assertTrue(any(cle.startswith("colleurs:{}:".format(mpsi.pk)) for cle in d.par_cle))
        self.assertFalse(any(cle.startswith("colleurs:{}".format(autre.pk)) for cle in d.par_cle))

    def test_colleur_inactif_exclu(self):
        inactif = User.objects.filter(colleur__isnull=False).exclude(pk=self.colleur.pk).first()
        inactif.is_active = False
        inactif.save()
        self.assertNotIn(inactif.pk, self.tous(messagerie.destinataires_possibles(self.eleve)))

    def test_administration(self):
        for compte in (self.admin, self.secretariat):
            d = messagerie.destinataires_possibles(compte)
            self.assertEqual(d.par_cle["tous:eleves"].users, set(User.objects.filter(eleve__isnull=False).values_list("pk", flat=True)))
            self.assertEqual(d.par_cle["tous:colleurs"].users,
                             set(User.objects.filter(colleur__isnull=False).values_list("pk", flat=True)))

    def test_semestres(self):
        self.classe.semestres = True
        self.classe.save()
        Eleve.objects.filter(classe=self.classe).update(groupe2=self.eleve.eleve.groupe)
        d = messagerie.destinataires_possibles(self.eleve)
        groupe2 = d.par_cle["groupe2:{}".format(self.eleve.eleve.groupe.pk)]
        self.assertIn("2e semestre", groupe2.libelle)
        self.assertEqual(len(groupe2.users), Eleve.objects.filter(classe=self.classe).count() - 1)


class EcrireTests(TestAvecDonnees):
    """Page d'écriture avec le sélecteur de destinataires."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.colleur = User.objects.get(username=COLLEUR)
        cls.eleve = User.objects.get(username=ELEVE)

    def setUp(self):
        self.connecter(COLLEUR)

    def test_page(self):
        groupe = self.eleve.eleve.groupe
        reponse = self.client.get(reverse("ecrire"), {"a": ["groupe:{}".format(groupe.pk), "pirate:1"]})
        self.assertPageEntiere(reponse, "data-ec-destinataires", "Groupes de colle", "ec-noms-destinataires",
                               "messagerie.js", "data-ec-ajouter")
        self.assertEqual(reponse.context["form"]["destinataires"].value(), ["groupe:{}".format(groupe.pk)])
        self.assertContains(reponse, 'data-users="')

    def test_envoi_a_un_groupe(self):
        groupe = self.eleve.eleve.groupe
        reponse = self.client.post(reverse("ecrire"), {
            "destinataires": ["groupe:{}".format(groupe.pk), "u:{}".format(self.eleve.pk)],  # doublon
            "titre": "Colle de groupe", "corps": "<p>Rendez-vous salle 12</p>"})
        self.assertRedirects(reponse, reverse("messages"), fetch_redirect_response=False)
        message = Message.objects.get(titre="Colle de groupe")
        membres = list(User.objects.filter(eleve__groupe=groupe).order_by("last_name", "first_name"))
        self.assertEqual(set(message.messagerecu.values_list("user", flat=True)), {u.pk for u in membres})
        self.assertEqual(message.listedestinataires, "; ".join(str(u) for u in membres))
        self.assertContains(self.client.get(reverse("messages")), "Message envoyé à {} destinataires".format(len(membres)))

    def test_destinataire_interdit(self):
        """Un élève ne peut pas viser un compte hors de ce qui lui est proposé."""
        client = Client()
        self.connecter(ELEVE, client=client)
        admin = User.objects.get(username=ADMIN)
        reponse = client.post(reverse("ecrire"), {"destinataires": ["u:{}".format(admin.pk)],
                                                  "titre": "Intrus", "corps": "x"})
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.context["form"].errors["destinataires"])
        self.assertFalse(Message.objects.filter(titre="Intrus").exists())

    def test_sans_objet(self):
        reponse = self.client.post(reverse("ecrire"), {"destinataires": ["u:{}".format(self.eleve.pk)], "corps": "x"})
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.context["form"].errors["titre"])

    def test_piece_jointe(self):
        fichier = SimpleUploadedFile("programme.txt", b"suites", content_type="text/plain")
        with self.settings(MEDIA_ROOT=self.dossier_temporaire()):
            self.client.post(reverse("ecrire"), {"destinataires": ["u:{}".format(self.eleve.pk)],
                                                 "titre": "Avec pièce jointe", "corps": "x", "pj": fichier})
            message = Message.objects.get(titre="Avec pièce jointe")
            self.assertTrue(message.pj.name.endswith(".txt"))
            lecture = self.client.get(reverse("message", args=[message.pk]))
            self.assertContains(lecture, "Pièce jointe (TXT, 6 o)")

    def dossier_temporaire(self):
        import shutil
        import tempfile
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        return dossier


class BoiteTests(TestAvecDonnees):
    """Boîte de réception : filtres, recherche, pages, actions groupées (htmx ou non)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.colleur = User.objects.get(username=COLLEUR)
        cls.eleve = User.objects.get(username=ELEVE)
        cls.recu = ecrire(cls.colleur, [cls.eleve], titre="Convocation de jeudi")
        cls.envoye = ecrire(cls.eleve, [cls.colleur], titre="Question sur les suites", lu=True)

    def setUp(self):
        self.connecter(ELEVE)

    def titres(self, reponse):
        return [m.titre for m in reponse.context["page"]]

    def test_filtres(self):
        self.assertIn("Convocation de jeudi", self.titres(self.client.get(reverse("messages"))))
        recus = self.titres(self.client.get(reverse("messages"), {"boite": "recus"}))
        self.assertIn("Convocation de jeudi", recus)
        self.assertNotIn("Question sur les suites", recus)
        envoyes = self.titres(self.client.get(reverse("messages"), {"boite": "envoyes"}))
        self.assertEqual(envoyes, ["Question sur les suites"])
        nonlus = self.titres(self.client.get(reverse("messages"), {"boite": "nonlus"}))
        self.assertIn("Convocation de jeudi", nonlus)
        self.assertNotIn("Question sur les suites", nonlus)

    def test_recherche(self):
        self.assertEqual(self.titres(self.client.get(reverse("messages"), {"q": "convocation"})), ["Convocation de jeudi"])
        par_auteur = self.titres(self.client.get(reverse("messages"), {"q": self.colleur.last_name}))
        self.assertIn("Convocation de jeudi", par_auteur)
        self.assertContains(self.client.get(reverse("messages"), {"q": "introuvable"}), "Aucun message ne correspond")

    def test_fragment_htmx(self):
        reponse = self.get_htmx(reverse("messages"), {"boite": "recus"})
        self.assertFragment(reponse, "Convocation de jeudi", 'id="ec-nav-messages"', 'hx-swap-oob="true"')

    def test_pages(self):
        for i in range(30):
            ecrire(self.colleur, [self.eleve], titre="Série {}".format(i), lu=True)
        page1 = self.client.get(reverse("messages"))
        self.assertEqual(len(page1.context["page"]), 25)
        self.assertContains(page1, "page=2")
        page2 = self.client.get(reverse("messages"), {"page": 2})
        self.assertEqual(page2.context["page"].number, 2)
        self.assertFalse(set(self.titres(page1)) & set(self.titres(page2)))

    def test_marquer_lu(self):
        reponse = self.post_htmx(reverse("messages"), {"message": [self.recu.pk], "action": "lu", "boite": "nonlus"})
        self.assertFragment(reponse)
        self.assertNotification(reponse, "marqué comme lu")
        self.assertTrue(Destinataire.objects.get(message=self.recu, user=self.eleve).lu)
        self.recu.refresh_from_db()
        self.assertIn(str(self.eleve), self.recu.luPar)

    def test_suppression_groupee(self):
        reponse = self.post_htmx(reverse("messages"), {"message": [self.recu.pk, self.envoye.pk], "action": "supprimer"})
        self.assertNotification(reponse, "2 messages supprimés")
        self.assertFalse(Destinataire.objects.filter(message=self.recu, user=self.eleve).exists())
        self.envoye.refresh_from_db()
        self.assertFalse(self.envoye.hasAuteur)  # le destinataire le voit encore
        # quand plus personne ne le voit, le message est effacé
        colleur = Client()
        self.connecter(COLLEUR, client=colleur)
        colleur.post(reverse("messages"), {"message": [self.envoye.pk], "action": "supprimer"})
        self.assertFalse(Message.objects.filter(pk=self.envoye.pk).exists())

    def test_suppression_sans_htmx_garde_les_filtres(self):
        reponse = self.client.post(reverse("messages"), {"message": [self.recu.pk], "boite": "recus", "q": "jeudi"})
        self.assertRedirects(reponse, reverse("messages") + "?boite=recus&q=jeudi", fetch_redirect_response=False)

    def test_message_d_un_autre_ignore(self):
        autre = User.objects.filter(eleve__isnull=False).exclude(pk=self.eleve.pk).first()
        etranger = ecrire(self.colleur, [autre], titre="Pas pour toi")
        self.client.post(reverse("messages"), {"message": [etranger.pk], "action": "supprimer"})
        self.assertTrue(Destinataire.objects.filter(message=etranger, user=autre).exists())


class LectureTests(TestAvecDonnees):
    """Page d'un message : réponses permises, suppression en POST."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.colleur = User.objects.get(username=COLLEUR)
        cls.eleve = User.objects.get(username=ELEVE)
        cls.autre = User.objects.filter(eleve__classe=cls.eleve.eleve.classe).exclude(pk=cls.eleve.pk).first()

    def setUp(self):
        self.connecter(ELEVE)

    def test_suppression(self):
        message = ecrire(self.colleur, [self.eleve, self.autre], titre="À supprimer")
        url = reverse("message_supprimer", args=[message.pk])
        self.assertRedirects(self.client.get(url), reverse("message", args=[message.pk]), fetch_redirect_response=False)
        self.assertTrue(Destinataire.objects.filter(message=message, user=self.eleve).exists())
        reponse = self.client.post(url)
        self.assertRedirects(reponse, reverse("messages"), fetch_redirect_response=False)
        self.assertFalse(Destinataire.objects.filter(message=message, user=self.eleve).exists())
        self.assertTrue(Message.objects.filter(pk=message.pk).exists())  # l'auteur et l'autre élève le voient
        self.assertEqual(self.client.post(url).status_code, 404)  # n'est plus visible
        self.assertHxRedirect(self.post_htmx(reverse("message_supprimer", args=[
            ecrire(self.colleur, [self.eleve]).pk])), reverse("messages"))

    def test_lecteurs_visibles_par_l_expediteur_seulement(self):
        message = ecrire(self.colleur, [self.eleve, self.autre], titre="Lecteurs")
        Destinataire.objects.filter(message=message, user=self.autre).update(lu=True)
        reponse = self.client.get(reverse("message", args=[message.pk]))
        self.assertContains(reponse, "Répondre à tous")
        self.assertNotContains(reponse, "Lu par")
        self.assertNotContains(reponse, "destinataires sur")
        colleur = Client()
        self.connecter(COLLEUR, client=colleur)
        lecture = colleur.get(reverse("message", args=[message.pk]))
        self.assertContains(lecture, "2 destinataires sur 2")  # l'élève vient de le lire
        self.assertContains(colleur.get(reverse("messages")), "2/2")

    def test_lecteurs_caches_dans_l_application_mobile(self):
        """API mobile : « lu par » (readBy) vide pour un message reçu, rempli pour l'auteur."""
        import json
        config = Config.objects.get_config()
        config.app_mobile = True
        config.save()
        message = ecrire(self.colleur, [self.eleve, self.autre], titre="Lecteurs mobile")
        message.luPar = "{}; ".format(self.autre)
        message.save()
        recus = json.loads(self.client.get(reverse("messages_app_mobile")).content)["messagesrecus"]
        recu = next(m for m in recus if m["pk"] == message.pk)
        self.assertEqual(recu["readBy"], "")
        self.assertEqual(recu["title"], "Lecteurs mobile")  # le reste du format est inchangé
        colleur = Client()
        self.connecter(COLLEUR, client=colleur)
        envoyes = json.loads(colleur.get(reverse("messages_app_mobile")).content)["messagesenvoyes"]
        self.assertIn(str(self.autre), next(m for m in envoyes if m["pk"] == message.pk)["readBy"])

    def test_pas_de_reponse_a_l_administration(self):
        admin = User.objects.get(username=ADMIN)
        message = ecrire(admin, [self.eleve], titre="Information")
        reponse = self.client.get(reverse("message", args=[message.pk]))
        self.assertNotContains(reponse, reverse("repondre", args=[message.pk]))
        self.assertNotContains(reponse, reverse("repondreatous", args=[message.pk]))
        self.assertEqual(self.client.get(reverse("repondre", args=[message.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("repondreatous", args=[message.pk])).status_code, 403)

    def test_eleve_une_seule_reponse(self):
        config = Config.objects.get_config()
        config.message_eleves = False
        config.save()
        message = ecrire(self.colleur, [self.eleve], titre="Une réponse")
        page = self.client.get(reverse("repondre", args=[message.pk]))
        self.client.post(reverse("repondre", args=[message.pk]), {
            "destinataires": page.context["form"]["destinataires"].value(), "titre": "Re: Une réponse", "corps": "ok"})
        self.assertTrue(Message.objects.filter(auteur=self.eleve, titre="Re: Une réponse").exists())
        self.assertEqual(self.client.get(reverse("repondre", args=[message.pk])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("message", args=[message.pk])), "Répondre")
        self.assertNotContains(self.client.get(reverse("messages")), reverse("ecrire"))

    def test_repondre_a_tous_en_retirant_un_participant(self):
        message = ecrire(self.colleur, [self.eleve, self.autre], titre="Groupe")
        page = self.client.get(reverse("repondreatous", args=[message.pk]))
        self.assertEqual(set(page.context["form"]["destinataires"].value()),
                         {"u:{}".format(self.colleur.pk), "u:{}".format(self.autre.pk)})
        self.client.post(reverse("repondreatous", args=[message.pk]), {
            "destinataires": ["u:{}".format(self.colleur.pk)], "titre": "Re: Groupe", "corps": "seulement au colleur"})
        reponse = Message.objects.get(auteur=self.eleve, titre="Re: Groupe")
        self.assertEqual(list(reponse.messagerecu.values_list("user", flat=True)), [self.colleur.pk])
        # un participant ne peut pas être remplacé par quelqu'un d'autre
        tiers = User.objects.filter(eleve__isnull=False).exclude(pk__in=[self.eleve.pk, self.autre.pk]).first()
        refus = self.client.post(reverse("repondreatous", args=[message.pk]), {
            "destinataires": ["u:{}".format(tiers.pk)], "titre": "Re: Groupe 2", "corps": "x"})
        self.assertEqual(refus.status_code, 200)
        self.assertFalse(Message.objects.filter(titre="Re: Groupe 2").exists())

    def test_reponse_a_son_propre_message(self):
        message = ecrire(self.eleve, [self.colleur, self.autre], titre="Envoyé")
        self.assertEqual(self.client.get(reverse("repondre", args=[message.pk])).status_code, 404)
        page = self.client.get(reverse("repondreatous", args=[message.pk]))
        self.assertEqual(set(page.context["form"]["destinataires"].value()),
                         {"u:{}".format(self.colleur.pk), "u:{}".format(self.autre.pk)})
        self.assertEqual(page.context["form"]["titre"].value(), "Re: Envoyé")
        # pas de « Re: Re: »
        reponse = ecrire(self.colleur, [self.eleve], titre="Re: Envoyé")
        self.assertEqual(self.client.get(reverse("repondre", args=[reponse.pk])).context["form"]["titre"].value(),
                         "Re: Envoyé")

    def test_apercu(self):
        from accueil.texte_riche import apercu
        self.assertEqual(apercu("<p>Merci&nbsp;!</p><blockquote><p>ancien</p></blockquote>"), "Merci !")
        self.assertEqual(apercu("texte brut\nsur deux lignes"), "texte brut sur deux lignes")
        self.assertTrue(apercu("mot " * 100).endswith("…"))
