"""Page « Mon compte » (lot 3) : sections indépendantes (mot de passe, adresse électronique, rangs
des élèves, droits des collègues) et bascule du thème du menu du compte."""
from unittest import mock

from django.test import Client
from django.urls import reverse

from accueil.forms import regles_mot_de_passe
from accueil.models import Classe, Colleur, Config, Matiere, Prof, User

from .outils import ADMIN, COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees

PROFIL = reverse("profil")
MOTDEPASSE = reverse("profil_motdepasse")
ADRESSE = reverse("profil_adresse")
RANGS = reverse("profil_rangs")
THEME = reverse("theme")
NOUVEAU = "Tournesol-Vert-42!"


class AffichageTests(TestAvecDonnees):

    def test_eleve(self):
        self.connecter(ELEVE)
        reponse = self.client.get(PROFIL)
        self.assertPageEntiere(reponse, "Mon compte", 'id="compte-motdepasse"', 'id="compte-adresse"',
                               "Mot de passe actuel", "Confirmation du nouveau mot de passe",
                               'autocomplete="current-password"', 'data-regle="longueur"', "compte.js",
                               ELEVE)
        contenu = reponse.content.decode()
        self.assertNotIn('id="compte-rangs"', contenu)
        self.assertNotIn('id="compte-droits"', contenu)
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn('class="accueil"', contenu)
        self.assertNotIn('name="css"', contenu.split('id="contenu"')[1])  # thème : seulement dans le menu

    def test_professeur_principal(self):
        self.connecter(COLLEUR)
        reponse = self.client.get(PROFIL)
        mpsi = Classe.objects.get(nom="MPSI")
        self.assertPageEntiere(reponse, 'id="compte-rangs"', 'id="compte-droits"',
                               'id="compte-droits-{}"'.format(mpsi.pk), "Sophie BERNARD",
                               "Modifier les groupes", "Modifier le colloscope",
                               'hx-post="{}" hx-trigger="change" hx-swap="none"'.format(
                                   reverse("profil_droits", args=(mpsi.pk,))))
        contenu = reponse.content.decode()
        # seulement sa classe, et pas lui-même
        self.assertNotIn("Claire DURAND", contenu)
        self.assertNotIn('value="{}"'.format(User.objects.get(username=COLLEUR).colleur_id), contenu.split('id="compte-droits"')[1])

    def test_professeur_non_principal(self):
        self.connecter("s.bernard")
        reponse = self.client.get(PROFIL)
        self.assertPageEntiere(reponse, 'id="compte-rangs"', "MPSI · Physique")
        self.assertNotIn('id="compte-droits"', reponse.content.decode())

    def test_colleur_sans_enseignement(self):
        self.connecter("l.petit")
        contenu = self.client.get(PROFIL).content.decode()
        self.assertNotIn('id="compte-rangs"', contenu)
        self.assertNotIn('id="compte-droits"', contenu)

    def test_admin_et_secretariat(self):
        for nom in (ADMIN, SECRETARIAT):
            client = Client()
            self.connecter(nom, client=client)
            self.assertPageEntiere(client.get(PROFIL), 'id="compte-motdepasse"', 'id="compte-adresse"')

    def test_anonyme(self):
        self.assertRedirects(self.client.get(PROFIL), "/?next=" + PROFIL, fetch_redirect_response=False)
        reponse = self.client.post(MOTDEPASSE, {})
        self.assertEqual(reponse.status_code, 302)

    def test_menu_du_compte(self):
        self.connecter(ELEVE)
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn("Mon compte</a>", contenu)
        self.assertIn('action="{}"'.format(THEME), contenu)
        self.assertIn('data-bs-auto-close="outside"', contenu)
        self.assertIn('value="auto" data-ec-theme class="btn btn-outline-secondary active" aria-pressed="true"', contenu)

    def test_regles_affichees(self):
        with mock.patch("ecolle.settings.PASSWORDMIN", 12), mock.patch("ecolle.settings.PASSWORDSPEC", [1, 2, 0, 1]):
            regles = regles_mot_de_passe()
        self.assertEqual(regles, [
            ("longueur", 12, "au moins 12 caractères"),
            ("minuscules", 1, "au moins 1 lettre minuscule"),
            ("majuscules", 2, "au moins 2 lettres majuscules"),
            ("ponctuation", 1, "au moins 1 signe de ponctuation"),
            ("lettres", 0, "pas uniquement des chiffres"),
        ])


class MotDePasseTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ELEVE)
        self.user = User.objects.get(username=ELEVE)
        self.ancien = self.user.password

    def donnees(self, actuel=None, nouveau=NOUVEAU, confirmation=None):
        from accueil.management.commands.demo import MOT_DE_PASSE_DEMO
        return {"old_password": MOT_DE_PASSE_DEMO if actuel is None else actuel,
                "new_password1": nouveau, "new_password2": nouveau if confirmation is None else confirmation}

    def assertInchange(self):
        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.ancien)

    def test_changement(self):
        autre = Client()  # une autre connexion du même compte (autre appareil)
        self.connecter(ELEVE, client=autre)
        reponse = self.post_htmx(MOTDEPASSE, self.donnees())
        self.assertFragment(reponse, 'id="compte-motdepasse"')
        self.assertNotIn(NOUVEAU, reponse.content.decode())
        self.assertNotification(reponse, "Mot de passe modifié")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NOUVEAU))
        # cette session reste ouverte, l'autre est fermée
        self.assertEqual(self.client.get(PROFIL).status_code, 200)
        self.assertEqual(autre.get(PROFIL).status_code, 302)

    def test_changement_sans_htmx(self):
        reponse = self.client.post(MOTDEPASSE, self.donnees())
        self.assertRedirects(reponse, PROFIL, fetch_redirect_response=False)
        self.assertIn("Mot de passe modifié", self.client.get(PROFIL).content.decode())

    def test_mot_de_passe_actuel_faux(self):
        reponse = self.post_htmx(MOTDEPASSE, self.donnees(actuel="pas-le-bon"))
        self.assertFragment(reponse, "Le mot de passe actuel est incorrect.", "is-invalid")
        self.assertInchange()

    def test_mot_de_passe_actuel_absent(self):
        reponse = self.post_htmx(MOTDEPASSE, self.donnees(actuel=""))
        self.assertFragment(reponse, "is-invalid")
        self.assertInchange()

    def test_confirmation_differente(self):
        reponse = self.post_htmx(MOTDEPASSE, self.donnees(confirmation=NOUVEAU + "x"))
        self.assertFragment(reponse, "Les deux saisies du nouveau mot de passe sont différentes.")
        self.assertInchange()

    def test_regles_du_site(self):
        for refuse in ("court", "12345678901234", "motdepasse"):
            reponse = self.post_htmx(MOTDEPASSE, self.donnees(nouveau=refuse))
            self.assertFragment(reponse, "is-invalid")
            self.assertInchange()

    def test_sans_javascript_erreur_page_entiere(self):
        reponse = self.client.post(MOTDEPASSE, self.donnees(actuel="pas-le-bon"))
        self.assertPageEntiere(reponse, "Le mot de passe actuel est incorrect.", 'id="compte-adresse"')

    def test_get_ne_modifie_rien(self):
        reponse = self.client.get(MOTDEPASSE, self.donnees())
        self.assertRedirects(reponse, PROFIL, fetch_redirect_response=False)
        self.assertInchange()


class AdresseTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ELEVE)

    def email(self):
        return User.objects.get(username=ELEVE).email

    def test_enregistrement(self):
        reponse = self.post_htmx(ADRESSE, {"email": "lea@example.org"})
        self.assertFragment(reponse, 'id="compte-adresse"', 'value="lea@example.org"')
        self.assertNotification(reponse, "Adresse électronique enregistrée.")
        self.assertEqual(self.email(), "lea@example.org")

    def test_effacement(self):
        User.objects.filter(username=ELEVE).update(email="lea@example.org")
        reponse = self.post_htmx(ADRESSE, {"email": ""})
        self.assertNotification(reponse, "Adresse électronique effacée.")
        self.assertEqual(self.email(), "")

    def test_adresse_invalide(self):
        reponse = self.post_htmx(ADRESSE, {"email": "pas une adresse"})
        self.assertFragment(reponse, "is-invalid")
        self.assertEqual(self.email(), "")

    def test_sans_htmx(self):
        reponse = self.client.post(ADRESSE, {"email": "lea@example.org"})
        self.assertRedirects(reponse, PROFIL, fetch_redirect_response=False)


class RangsTests(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.prof = Prof.objects.get(colleur__user__username=COLLEUR, classe=self.mpsi)
        self.autre = Prof.objects.get(colleur__user__username="s.bernard", classe=self.mpsi)

    def rang(self, prof=None):
        return "rang_{}".format((prof or self.prof).pk)

    def test_bascule_affichee(self):
        self.connecter(COLLEUR)
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn('class="btn-check" name="{}" value="afficher" id="id_{}_0" autocomplete="off" checked'.format(
            self.rang(), self.rang()), contenu)
        self.assertIn('value="masquer"', contenu)
        # enregistrement automatique à chaque changement ; bouton seulement sans JavaScript
        self.assertIn('hx-post="{}" hx-trigger="change" hx-swap="none"'.format(RANGS), contenu)
        self.assertIn('<button type="submit" class="btn btn-primary mt-3" data-ec-sans-js>', contenu)

    def test_masquer_et_afficher(self):
        self.connecter(COLLEUR)
        reponse = self.post_htmx(RANGS, {self.rang(): "masquer"})
        self.assertFragment(reponse, 'id="compte-rangs"', 'value="masquer" id="id_{}_1" autocomplete="off" checked'.format(self.rang()))
        self.assertNotification(reponse, "Rang masqué aux élèves : MPSI · Mathématiques.")
        self.prof.refresh_from_db()
        self.assertTrue(self.prof.cacherang)
        reponse = self.post_htmx(RANGS, {self.rang(): "afficher"})
        self.assertNotification(reponse, "Rang affiché aux élèves : MPSI · Mathématiques.")
        self.prof.refresh_from_db()
        self.assertFalse(self.prof.cacherang)
        self.assertNotification(self.post_htmx(RANGS, {self.rang(): "afficher"}), "Aucun changement.")

    def test_valeur_absente_ou_invalide(self):
        self.connecter(COLLEUR)
        for donnees in ({}, {self.rang(): "peut-etre"}):
            reponse = self.post_htmx(RANGS, donnees)
            self.assertFragment(reponse, 'id="compte-rangs"', "invalid-feedback")
            self.assertNotification(reponse, "Choix invalide")
            self.prof.refresh_from_db()
            self.assertFalse(self.prof.cacherang)

    def test_enseignement_d_un_autre(self):
        self.connecter(COLLEUR)
        self.post_htmx(RANGS, {self.rang(): "afficher", self.rang(self.autre): "masquer"})
        self.autre.refresh_from_db()
        self.assertFalse(self.autre.cacherang)

    def test_eleve_et_colleur_sans_enseignement(self):
        for nom in (ELEVE, "l.petit"):
            client = Client()
            self.connecter(nom, client=client)
            self.assertEqual(client.post(RANGS, {self.rang(): "masquer"}).status_code, 404)
        self.prof.refresh_from_db()
        self.assertFalse(self.prof.cacherang)


class DroitsTests(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.mpstar = Classe.objects.exclude(pk=self.mpsi.pk).get()
        self.url = reverse("profil_droits", args=(self.mpsi.pk,))
        self.bernard = Colleur.objects.get(user__username="s.bernard")
        self.petit = Colleur.objects.get(user__username="l.petit")
        self.martin = Colleur.objects.get(user__username=COLLEUR)

    def droits(self, colleur, classe=None):
        return set(Prof.objects.filter(colleur=colleur, classe=classe or self.mpsi)
                   .values_list("modifgroupe", "modifcolloscope"))

    def test_accorder_et_retirer(self):
        self.connecter(COLLEUR)
        reponse = self.post_htmx(self.url, {"groupe": [self.bernard.pk]})
        self.assertFragment(reponse, 'id="compte-droits-{}"'.format(self.mpsi.pk), "checked")
        self.assertNotification(reponse, "Sophie BERNARD peut désormais modifier les groupes de colle de MPSI.")
        self.assertEqual(self.droits(self.bernard), {(True, False)})
        reponse = self.post_htmx(self.url, {"colloscope": [self.bernard.pk]})
        self.assertNotification(reponse, "Sophie BERNARD ne peut plus modifier les groupes de colle de MPSI.<br>"
                                         "Sophie BERNARD peut désormais modifier le colloscope de MPSI.")
        self.assertEqual(self.droits(self.bernard), {(False, True)})
        # les rangées du professeur principal ne sont pas touchées
        self.assertEqual(self.droits(self.martin), {(True, True)})

    def test_deux_professeurs_dans_la_meme_matiere(self):
        """Bug de l'ancien formulaire : seul le premier professeur d'une matière était regardé."""
        physique = Matiere.objects.get(nom="physique")
        Prof.objects.create(colleur=self.petit, classe=self.mpsi, matiere=physique,
                            modifgroupe=False, modifcolloscope=False)
        self.connecter(COLLEUR)
        self.post_htmx(self.url, {"groupe": [self.petit.pk], "colloscope": [self.petit.pk]})
        self.assertEqual(self.droits(self.petit), {(True, True)})
        self.assertEqual(self.droits(self.bernard), {(False, False)})

    def test_toutes_les_rangees_du_collegue(self):
        Prof.objects.create(colleur=self.bernard, classe=self.mpsi, matiere=Matiere.objects.get(nom="anglais"),
                            modifgroupe=False, modifcolloscope=False)
        self.connecter(COLLEUR)
        self.post_htmx(self.url, {"groupe": [self.bernard.pk]})
        self.assertEqual(self.droits(self.bernard), {(True, False)})

    def test_collegue_inactif_non_modifie(self):
        Prof.objects.filter(colleur=self.bernard).update(modifgroupe=True)
        User.objects.filter(colleur=self.bernard).update(is_active=False)
        self.connecter(COLLEUR)
        self.assertNotIn("Sophie BERNARD", self.client.get(PROFIL).content.decode())
        self.post_htmx(self.url, {})
        self.assertEqual(self.droits(self.bernard), {(True, False)})

    def test_droit_non_autorise_par_l_administrateur(self):
        Config.objects.filter(pk=Config.objects.get_config().pk).update(modif_prof_col=False)
        Prof.objects.filter(colleur=self.bernard).update(modifcolloscope=True)
        self.connecter(COLLEUR)
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn("Modifier les groupes", contenu)
        self.assertNotIn("Modifier le colloscope", contenu)
        self.assertIn("ne permet pas aux professeurs de modifier le colloscope", contenu)
        self.post_htmx(self.url, {"groupe": [self.bernard.pk], "colloscope": []})
        self.assertEqual(self.droits(self.bernard), {(True, True)})  # colloscope inchangé

    def test_aucun_droit_de_modification_autorise(self):
        """Reste le droit de voir la page « Élèves », qui ne dépend que du professeur principal."""
        Config.objects.filter(pk=Config.objects.get_config().pk).update(modif_prof_col=False, modif_prof_groupe=False)
        self.connecter(COLLEUR)
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn("ne permet pas aux professeurs de modifier les groupes de colle ni le colloscope", contenu)
        self.assertNotIn("Modifier les groupes", contenu)
        self.assertIn("Voir la page Élèves", contenu)
        self.post_htmx(self.url, {"eleves": [self.bernard.pk]})
        self.assertEqual(set(Prof.objects.filter(colleur=self.bernard, classe=self.mpsi).values_list("voir_eleves", flat=True)), {True})

    def test_voir_la_page_eleves(self):
        Prof.objects.create(colleur=self.bernard, classe=self.mpsi, matiere=Matiere.objects.get(nom="anglais"),
                            modifgroupe=False, modifcolloscope=False)
        self.connecter(COLLEUR)
        self.assertIn('name="eleves" value="{}"'.format(self.bernard.pk), self.client.get(PROFIL).content.decode())
        reponse = self.post_htmx(self.url, {"eleves": [self.bernard.pk]})
        self.assertNotification(reponse, "Sophie BERNARD peut désormais voir la page Élèves de MPSI.")
        # toutes les rangées du collègue dans la classe, et rien d'autre
        self.assertEqual(set(Prof.objects.filter(colleur=self.bernard, classe=self.mpsi)
                             .values_list("voir_eleves", "modifgroupe", "modifcolloscope")), {(True, False, False)})
        self.assertTrue(self.bernard.peut_voir_eleves(self.mpsi))
        reponse = self.post_htmx(self.url, {})
        self.assertNotification(reponse, "Sophie BERNARD ne peut plus voir la page Élèves de MPSI.")
        self.assertFalse(self.bernard.peut_voir_eleves(self.mpsi))

    def test_classe_d_un_autre_professeur_principal(self):
        self.connecter(COLLEUR)
        url = reverse("profil_droits", args=(self.mpstar.pk,))
        self.assertEqual(self.client.post(url, {"groupe": [self.bernard.pk]}).status_code, 404)

    def test_pas_professeur_principal(self):
        self.connecter("s.bernard")
        self.assertEqual(self.client.post(self.url, {"groupe": [self.bernard.pk]}).status_code, 404)
        self.assertEqual(self.droits(self.bernard), {(False, False)})

    def test_eleve_et_classe_sans_professeur_principal(self):
        """Sans colleur, profprincipal=None désignerait les classes sans professeur principal."""
        Classe.objects.filter(pk=self.mpsi.pk).update(profprincipal=None)
        self.connecter(ELEVE)
        self.assertEqual(self.client.post(self.url, {"groupe": [self.bernard.pk]}).status_code, 404)
        self.assertEqual(self.droits(self.bernard), {(False, False)})

    def test_collegue_d_une_autre_classe_refuse(self):
        self.connecter(COLLEUR)
        durand = Colleur.objects.get(user__username="c.durand")
        reponse = self.post_htmx(self.url, {"groupe": [durand.pk]})
        self.assertFragment(reponse, "Choix invalide")
        self.assertNotification(reponse, "Choix invalide")
        self.assertEqual(self.droits(durand, self.mpstar), {(True, True)})

    def test_sans_htmx(self):
        self.connecter(COLLEUR)
        reponse = self.client.post(self.url, {"groupe": [self.bernard.pk]})
        self.assertRedirects(reponse, PROFIL, fetch_redirect_response=False)


class ThemeTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ELEVE)

    def css(self):
        return User.objects.get(username=ELEVE).css

    def test_htmx(self):
        reponse = self.post_htmx(THEME, {"css": "sombre", "next": PROFIL})
        self.assertEqual(reponse.status_code, 204)
        self.assertEqual(self.css(), "sombre")
        self.assertIn('data-theme-pref="sombre"', self.client.get(PROFIL).content.decode())

    def test_sans_javascript(self):
        reponse = self.client.post(THEME, {"css": "clair", "next": PROFIL})
        self.assertRedirects(reponse, PROFIL, fetch_redirect_response=False)
        self.assertEqual(self.css(), "clair")

    def test_adresse_de_retour_externe(self):
        reponse = self.client.post(THEME, {"css": "clair", "next": "https://exemple.invalid/"})
        self.assertRedirects(reponse, "/", fetch_redirect_response=False)

    def test_valeur_invalide(self):
        self.post_htmx(THEME, {"css": "violet"})
        self.assertEqual(self.css(), "auto")

    def test_get(self):
        self.assertRedirects(self.client.get(THEME, {"css": "sombre"}), "/", fetch_redirect_response=False)
        self.assertEqual(self.css(), "auto")

    # palettes : Ardoise par défaut (valeurs sans préfixe), classique en « classique-<mode> »

    def test_palette_par_defaut(self):
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn('data-ec-palette="ardoise"', contenu)
        self.assertIn('data-bs-theme="light"', contenu)
        self.assertIn('data-ec-palette="ardoise"', Client().get("/").content.decode())  # page de connexion

    def test_palette_garde_le_mode(self):
        self.post_htmx(THEME, {"mode": "sombre"})
        self.assertEqual(self.css(), "sombre")
        self.post_htmx(THEME, {"palette": "classique"})
        self.assertEqual(self.css(), "classique-sombre")
        contenu = self.client.get(PROFIL).content.decode()
        self.assertIn('data-ec-palette="classique"', contenu)
        self.assertIn('data-theme-pref="sombre"', contenu)
        self.assertIn('data-bs-theme="dark"', contenu)

    def test_mode_garde_la_palette(self):
        self.post_htmx(THEME, {"palette": "classique"})
        self.post_htmx(THEME, {"mode": "clair"})
        self.assertEqual(self.css(), "classique-clair")
        self.post_htmx(THEME, {"palette": "ardoise"})
        self.assertEqual(self.css(), "clair")

    def test_palette_ou_mode_invalide(self):
        self.post_htmx(THEME, {"palette": "violet"})
        self.post_htmx(THEME, {"mode": "nuit"})
        self.assertEqual(self.css(), "auto")

    def test_lecture_du_theme(self):
        for css, palette, mode in (("auto", "ardoise", "auto"), ("sombre", "ardoise", "sombre"),
                                   ("classique-clair", "classique", "clair"), ("", "ardoise", "auto")):
            user = User(css=css)
            self.assertEqual((user.theme_palette, user.theme_mode), (palette, mode), css)
            if css:
                self.assertEqual(User.valeur_theme(palette, mode), css)
