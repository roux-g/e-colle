"""Messagerie : envoi d'un message, lecture, réponse avec citation, droits d'accès."""
from django.test import Client
from django.urls import reverse

from accueil.models import Classe, Config, Destinataire, Eleve, Message, User

from .outils import COLLEUR, TestAvecDonnees


class MessagerieTests(TestAvecDonnees):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.mpsi = Classe.objects.get(nom="MPSI")
        eleves = Eleve.objects.filter(classe=cls.mpsi).select_related("user").order_by("pk")
        cls.eleve = eleves[0]
        cls.autre_eleve = eleves[1]
        cls.colleur = User.objects.get(username=COLLEUR)

    def setUp(self):
        self.client_eleve = Client()
        self.connecter(COLLEUR)
        self.connecter(self.eleve.user.username, client=self.client_eleve)

    def envoyer(self, corps="<p>Bonjour, <strong>colle</strong> déplacée.</p>", titre="Colle de jeudi"):
        """Le colleur écrit à l'élève ; renvoie le message créé."""
        reponse = self.client.post(reverse("ecrire"), {
            "titre": titre,
            "corps": corps,
            "destinataires": ["u:{}".format(self.eleve.user.pk)],
        })
        self.assertRedirects(reponse, reverse("messages"), fetch_redirect_response=False)
        return Message.objects.get(titre=titre)

    def test_page_ecrire(self):
        reponse = self.client.get(reverse("ecrire"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "quill")  # éditeur riche (form.media)

    def test_envoi(self):
        message = self.envoyer()
        self.assertEqual(message.auteur, self.colleur)
        self.assertEqual(list(Destinataire.objects.filter(message=message).values_list("user", flat=True)),
                         [self.eleve.user.pk])
        self.assertEqual(message.listedestinataires, str(self.eleve.user))
        # le message apparaît dans la liste des messages envoyés du colleur
        self.assertContains(self.client.get(reverse("messages")), "Colle de jeudi")

    def test_envoi_sans_destinataire(self):
        reponse = self.client.post(reverse("ecrire"), {"titre": "Sans destinataire", "corps": "x"})
        self.assertEqual(reponse.status_code, 200)
        self.assertFalse(Message.objects.filter(titre="Sans destinataire").exists())

    def test_lecture(self):
        message = self.envoyer()
        liste = self.client_eleve.get(reverse("messages"))
        self.assertContains(liste, "Colle de jeudi")
        reponse = self.client_eleve.get(reverse("message", args=[message.pk]))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "<strong>colle</strong>", html=False)
        # le message est marqué comme lu
        self.assertTrue(Destinataire.objects.get(message=message, user=self.eleve.user).lu)
        message.refresh_from_db()
        self.assertIn(str(self.eleve.user), message.luPar)
        # l'auteur voit aussi son message
        self.assertEqual(self.client.get(reverse("message", args=[message.pk])).status_code, 200)

    def test_lecture_nettoie_le_html(self):
        message = self.envoyer(corps='<p onclick="vol()">texte</p><script>alert("xss")</script>')
        reponse = self.client_eleve.get(reverse("message", args=[message.pk]))
        self.assertContains(reponse, "<p>texte</p>", html=False)
        self.assertNotContains(reponse, 'alert("xss")')
        self.assertNotContains(reponse, "vol()")

    def test_message_d_un_autre(self):
        """Un élève qui n'est pas destinataire ne peut ni lire ni répondre."""
        message = self.envoyer()
        autre = Client()
        self.connecter(self.autre_eleve.user.username, client=autre)
        self.assertEqual(autre.get(reverse("message", args=[message.pk])).status_code, 404)
        self.assertEqual(autre.get(reverse("repondre", args=[message.pk])).status_code, 404)

    def test_reponse_avec_citation(self):
        message = self.envoyer()
        # le formulaire de réponse est prérempli avec le message d'origine cité
        page = self.client_eleve.get(reverse("repondre", args=[message.pk]))
        self.assertEqual(page.status_code, 200)
        corps_initial = page.context["form"]["corps"].value()
        self.assertIn("<blockquote>", corps_initial)
        self.assertIn("{} a écrit".format(self.colleur), corps_initial)
        self.assertIn("<strong>colle</strong>", corps_initial)
        self.assertEqual(page.context["form"]["titre"].value(), "Re: Colle de jeudi")

        reponse = self.client_eleve.post(reverse("repondre", args=[message.pk]), {
            "destinataires": page.context["form"]["destinataires"].value(),
            "titre": "Re: Colle de jeudi",
            "corps": "<p>Merci !</p>" + corps_initial,
        })
        self.assertRedirects(reponse, reverse("messages"), fetch_redirect_response=False)
        envoi = Message.objects.get(auteur=self.eleve.user, titre="Re: Colle de jeudi")
        self.assertEqual(list(envoi.messagerecu.values_list("user", flat=True)), [self.colleur.pk])
        self.assertIn("<blockquote>", envoi.corps)
        self.assertEqual(Destinataire.objects.get(message=message, user=self.eleve.user).reponses, 1)

        # le colleur reçoit et lit la réponse
        self.assertContains(self.client.get(reverse("messages")), "Re: Colle de jeudi")
        lecture = self.client.get(reverse("message", args=[envoi.pk]))
        self.assertContains(lecture, "Merci !")
        self.assertContains(lecture, "<blockquote>", html=False)

    def test_repondre_a_tous(self):
        message = self.envoyer()
        page = self.client_eleve.get(reverse("repondreatous", args=[message.pk]))
        self.assertEqual(page.status_code, 200)
        self.assertIn("<blockquote>", page.context["form"]["corps"].value())

    def test_eleve_ne_peut_pas_ecrire_si_interdit(self):
        config = Config.objects.get_config()
        config.message_eleves = False
        config.save()
        self.assertEqual(self.client_eleve.get(reverse("ecrire")).status_code, 403)
        # mais peut encore répondre une première fois
        message = self.envoyer()
        self.assertEqual(self.client_eleve.get(reverse("repondre", args=[message.pk])).status_code, 200)

    def test_suppression_de_la_liste(self):
        message = self.envoyer()
        reponse = self.client_eleve.post(reverse("messages"), {"message": [message.pk]})
        self.assertRedirects(reponse, reverse("messages"), fetch_redirect_response=False)
        self.assertFalse(Destinataire.objects.filter(message=message, user=self.eleve.user).exists())
        self.assertNotContains(self.client_eleve.get(reverse("messages")), "Colle de jeudi")
