"""Test de fumée : pour chaque rôle, parcourt tous les liens internes accessibles depuis sa page
d'accueil et vérifie qu'aucune page ne provoque d'erreur serveur (500)."""
import re
from collections import deque
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

from django.urls import Resolver404, resolve, reverse

from accueil.models import Config

from .outils import ADMIN, COLLEUR, ELEVE, SECRETARIAT, TestAvecDonnees
from .test_connexion import filtre_ip

# liens à ne pas suivre : suppressions et actions irréversibles, fichiers générés (PDF, CSV),
# sauvegarde/restauration, déconnexion, appels AJAX du colloscope (et ses href="false", gérés en
# JavaScript), fichiers statiques
EXCLUSIONS = re.compile(r"""(?ix)
    suppr | efface | vide/ | swap | ramasse/
  | pdf | csv | xlsx | publipostage | attestation | ects/fiche | qrcodepng
  | sauve | sauvegarde | restaure | nouvelle_annee | configconfirm
  | /ajax/ | logout | /false$
  | ^/static/ | ^/media/
""")

# nombre maximal de pages visitées par vue (nom d'URL) : chaque vue est testée, mais sans
# parcourir toutes ses variantes (une page par semaine, par élève…)
VISITES_PAR_VUE = 3
LIMITE_PAGES = 1000  # garde-fou contre une exploration sans fin


class _Liens(HTMLParser):
    def __init__(self):
        super().__init__()
        self.liens = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.liens.append(href)


def liens_internes(url_page, html):
    analyseur = _Liens()
    analyseur.feed(html)
    for href in analyseur.liens:
        url = urldefrag(urljoin(url_page, href)).url
        morceaux = urlsplit(url)
        if morceaux.scheme not in ("", "http") or morceaux.netloc not in ("", "testserver"):
            continue
        chemin = morceaux.path + ("?" + morceaux.query if morceaux.query else "")
        if chemin.startswith("/") and not EXCLUSIONS.search(chemin):
            yield chemin


class FumeeTests(TestAvecDonnees):

    def explorer(self, username, depart):
        """Parcours en largeur des pages accessibles ; renvoie (pages visitées, erreurs)."""
        reponse = self.connecter(username)
        self.assertEqual(reponse.status_code, 302, "connexion de {} impossible".format(username))
        vus = {depart}
        a_visiter = deque([depart])
        par_vue = {}
        erreurs = []
        nb = 0
        while a_visiter and nb < LIMITE_PAGES:
            url = a_visiter.popleft()
            nb += 1
            try:
                reponse = self.client.get(url)
            except Exception as e:  # le client de test relance les exceptions des vues
                erreurs.append("{} : exception {!r}".format(url, e))
                continue
            if reponse.status_code >= 500:
                erreurs.append("{} : statut {}".format(url, reponse.status_code))
                continue
            if reponse.status_code != 200 or "html" not in reponse.get("Content-Type", ""):
                continue
            for lien in liens_internes(url, reponse.content.decode(reponse.charset or "utf-8")):
                if lien in vus:
                    continue
                try:
                    vue = resolve(urlsplit(lien).path).url_name
                except Resolver404:
                    vue = lien
                if par_vue.get(vue, 0) >= VISITES_PAR_VUE:
                    continue
                par_vue[vue] = par_vue.get(vue, 0) + 1
                vus.add(lien)
                a_visiter.append(lien)
        self.assertLess(nb, LIMITE_PAGES, "exploration interrompue : limite de pages atteinte")
        return vus, erreurs

    def verifier_role(self, username, vue_accueil, minimum):
        vus, erreurs = self.explorer(username, reverse(vue_accueil))
        self.assertFalse(erreurs, "\n".join(erreurs))
        # s'assurer que l'exploration a réellement parcouru l'espace du rôle
        self.assertGreaterEqual(len(vus), minimum, sorted(vus))

    def test_eleve(self):
        self.verifier_role(ELEVE, "action_eleve", 10)

    def test_colleur(self):
        self.verifier_role(COLLEUR, "action_colleur", 30)

    def test_secretariat(self):
        self.verifier_role(SECRETARIAT, "action_secret", 15)

    def test_admin(self):
        with filtre_ip():
            self.verifier_role(ADMIN, "action_admin", 20)


class FumeeOptionsTests(FumeeTests):
    """Même exploration avec les options de configuration activées : ECTS, modification des
    groupes et du colloscope par le secrétariat, messages des élèves."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        config = Config.objects.get_config()
        config.ects = True
        config.ects_modif = 3  # professeur principal et secrétariat
        config.modif_secret_col = True
        config.modif_secret_groupe = True
        config.message_eleves = True
        config.save()
