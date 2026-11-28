"""Fondations de l'interface (lot 0 de doc/chantier-interface.md) : rendu Bootstrap des formulaires,
aides htmx (accueil/htmx.py), notifications des réponses htmx, éléments communs de base.html."""
import re

from django import forms
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.backends.db import SessionStore
from django.template import Context, Template
from django.test import Client, RequestFactory, SimpleTestCase
from django.urls import reverse

from accueil.formulaires import FORMULAIRE_EN_LIGNE
from accueil.htmx import est_htmx, rediriger, rendre
from accueil.models import User

from .outils import ADMIN, COLLEUR, HTMX, TestAvecDonnees


class Exemple(forms.Form):
    nom = forms.CharField(label="Nom", max_length=10, help_text="Dix caractères au plus")
    remarque = forms.CharField(label="Remarque", required=False, widget=forms.Textarea)
    actif = forms.BooleanField(label="Actif", required=False)
    niveau = forms.ChoiceField(label="Niveau", choices=[(1, "un"), (2, "deux")])
    mode = forms.ChoiceField(label="Mode", choices=[("a", "A"), ("b", "B")], widget=forms.RadioSelect)
    jour = forms.DateField(label="Jour", required=False, widget=forms.SelectDateWidget)
    cache = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean(self):
        if self.cleaned_data.get("nom") == "interdit":
            raise forms.ValidationError("Erreur générale du formulaire.")
        return self.cleaned_data


class ExempleEnLigne(forms.Form):
    template_name = FORMULAIRE_EN_LIGNE
    recherche = forms.CharField(label="Recherche", required=False)
    classe = forms.ChoiceField(label="Classe", choices=[("", "Toutes"), ("1", "MPSI")], required=False)


class RenduFormulairesTests(SimpleTestCase):
    """{{ form }} produit du Bootstrap ; form.as_table (anciens gabarits) ne change pas."""

    def test_champs_bootstrap(self):
        html = str(Exemple())
        self.assertInHTML('<label class="form-label" for="id_nom">Nom<span class="ec-requis" aria-hidden="true">*</span></label>', html)
        self.assertIn('class="form-control"', html)  # texte et zone de texte
        self.assertRegex(html, r'<textarea[^>]*class="form-control"')
        self.assertRegex(html, r'<select name="niveau" class="form-select"')
        self.assertRegex(html, r'<input type="checkbox" name="actif" class="form-check-input"')
        self.assertRegex(html, r'<input type="radio" name="mode" value="a" class="form-check-input"')
        self.assertRegex(html, r'<select name="jour_day" class="form-select"')
        self.assertIn('<legend class="form-label fs-6">Mode', html)
        self.assertIn('<div class="form-text" id="id_nom_helptext">Dix caractères au plus</div>', html)
        self.assertIn('<input type="hidden" name="cache" id="id_cache">', html)
        # pas d'astérisque pour un champ facultatif
        self.assertNotRegex(html, r'Remarque<span class="ec-requis"')
        self.assertNotIn("alert-danger", html)

    def test_erreurs(self):
        form = Exemple({"nom": "beaucoup trop long", "niveau": "1", "mode": "a"})
        self.assertFalse(form.is_valid())
        html = str(form)
        self.assertRegex(html, r'name="nom"[^>]*class="form-control is-invalid"[^>]*aria-invalid="true"')
        self.assertRegex(html, r'aria-describedby="id_nom_helptext id_nom_error"')
        self.assertIn('<div class="invalid-feedback d-block" id="id_nom_error">', html)
        self.assertIn("alert-danger", html)  # résumé en tête
        self.assertIn("corrigez les champs signalés", html)

    def test_erreur_generale(self):
        form = Exemple({"nom": "interdit", "niveau": "1", "mode": "a"})
        self.assertFalse(form.is_valid())
        html = str(form)
        self.assertIn("Erreur générale du formulaire.", html)
        self.assertIn('class="alert alert-danger', html)

    def test_as_table_inchange(self):
        form = Exemple({"nom": "beaucoup trop long"})
        form.is_valid()
        html = form.as_table()
        self.assertIn('<th><label for="id_nom">Nom\xa0:</label></th>', html)
        self.assertIn('<ul class="errorlist" id="id_nom_error">', html)
        self.assertNotIn("form-control", html)
        self.assertNotIn("form-select", html)
        self.assertNotIn("invalid-feedback", html)
        # un champ affiché seul ({{ form.nom }}) non plus
        self.assertNotIn("form-control", str(form["nom"]))

    def test_variante_en_ligne(self):
        html = str(ExempleEnLigne())
        self.assertIn('class="row g-2 align-items-end ec-formulaire-en-ligne"', html)
        self.assertIn('<div class="col-12 col-sm-auto">', html)
        self.assertRegex(html, r'name="recherche"[^>]*class="form-control form-control-sm"')
        self.assertRegex(html, r'name="classe" class="form-select form-select-sm"')
        inclus = Template('{% include "partials/formulaire/en_ligne.html" with form=f %}').render(Context({"f": Exemple()}))
        self.assertIn("ec-formulaire-en-ligne", inclus)
        self.assertIn('form-check-inline', inclus)


class AidesHtmxTests(TestAvecDonnees):
    """accueil/htmx.py : détection, rendu page / fragment, redirections, notifications."""

    def requete(self, htmx=False, **entetes):
        if htmx:
            entetes.update(HTMX)
        requete = RequestFactory().get("/essai", **entetes)
        requete.user = User.objects.get(username=ADMIN)
        requete.session = SessionStore()
        requete._messages = FallbackStorage(requete)
        return requete

    def test_est_htmx(self):
        self.assertFalse(est_htmx(self.requete()))
        self.assertTrue(est_htmx(self.requete(htmx=True)))

    def test_rendre_page_ou_fragment(self):
        page, fragment = "administrateur/ferie.html", "administrateur/partials/ferie_liste.html"
        contexte = {"feries": []}
        complete = rendre(self.requete(), page, contexte, fragment=fragment)
        self.assertIn(b"<html", complete.content)
        self.assertIn("HX-Request", complete["Vary"])
        partielle = rendre(self.requete(htmx=True), page, contexte, fragment=fragment)
        self.assertNotIn(b"<html", partielle.content)
        self.assertIn(b'id="ferie-liste"', partielle.content)
        self.assertIn("HX-Request", partielle["Vary"])
        # restauration de l'historique par htmx : page entière
        restauration = rendre(self.requete(htmx=True, HTTP_HX_HISTORY_RESTORE_REQUEST="true"), page, contexte,
                              fragment=fragment)
        self.assertIn(b"<html", restauration.content)

    def test_rediriger(self):
        normale = rediriger(self.requete(), "gestion_ferie")
        self.assertEqual(normale.status_code, 302)
        self.assertEqual(normale["Location"], reverse("gestion_ferie"))
        self.assertHxRedirect(rediriger(self.requete(htmx=True), "gestion_ferie"), reverse("gestion_ferie"))

    def test_redirection_ordinaire_convertie(self):
        """Session expirée pendant une requête htmx : changement de page vers la connexion, au lieu
        d'insérer la page de connexion dans un fragment."""
        reponse = self.get_htmx(reverse("gestion_ferie"))
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.headers["HX-Redirect"].startswith(reverse("login_admin")))
        self.assertEqual(reponse.content, b"")
        # sans htmx : redirection ordinaire
        self.assertEqual(self.client.get(reverse("gestion_ferie")).status_code, 302)

    def test_notifications_seulement_pour_htmx(self):
        self.connecter(ADMIN)
        donnees = {"date": "2030-05-01", "nom": "Fête du travail"}
        reponse = self.post_htmx(reverse("gestion_ferie"), donnees)
        self.assertFragment(reponse)
        self.assertNotification(reponse, "Jour férié ajouté : Fête du travail")
        self.assertIn('class="toast ec-toast ec-toast-succes"', reponse.content.decode())
        # le message a été consommé : il ne réapparaît pas sur la page suivante
        self.assertNotIn("Jour férié ajouté", self.client.get(reverse("gestion_ferie")).content.decode())

    def test_message_garde_apres_hx_redirect(self):
        """Avec HX-Redirect, le message est affiché par la page suivante (alerte habituelle)."""
        from accueil.models import JourFerie
        from datetime import date
        ferie = JourFerie.objects.create(date=date(2030, 7, 14), nom="Fête nationale")
        self.connecter(ADMIN)
        reponse = self.post_htmx(reverse("modif_ferie", args=(ferie.pk,)), {"date": "2030-07-14", "nom": "14 juillet"})
        self.assertHxRedirect(reponse, reverse("gestion_ferie"))
        self.assertNotIn(b"ec-toasts", reponse.content)
        page = self.client.get(reverse("gestion_ferie")).content.decode()
        self.assertIn("Jour férié modifié : 14 juillet", page)
        self.assertIn("alert-success", page)


class BaseHtmlTests(TestAvecDonnees):
    """Éléments communs ajoutés à base.html, présents sur toutes les pages (anciennes comprises)."""

    def test_elements_communs(self):
        self.connecter(COLLEUR)
        page = self.client.get(reverse("action_colleur")).content.decode()
        self.assertIn("vendor/htmx/htmx.min.js", page)
        self.assertRegex(page, r"""<body id="body"[^>]*hx-headers='\{"X-CSRFToken": "\w+"\}'""")
        self.assertIn('id="ec-toasts"', page)
        self.assertIn('id="ec-confirmation"', page)

    def test_jeton_csrf_des_requetes_htmx(self):
        """Le jeton de hx-headers (base.html) est accepté pour une requête htmx en POST."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(User.objects.get(username=ADMIN))
        page = client.get(reverse("gestion_ferie")).content.decode()
        jeton = re.search(r'hx-headers=\'\{"X-CSRFToken": "(\w+)"\}\'', page).group(1)
        donnees = {"date": "2030-11-01", "nom": "Toussaint"}
        refus = self.post_htmx(reverse("gestion_ferie"), donnees, client=client)
        self.assertEqual(refus.status_code, 403)
        accepte = self.post_htmx(reverse("gestion_ferie"), donnees, client=client, HTTP_X_CSRFTOKEN=jeton)
        self.assertFragment(accepte, "Toussaint")
