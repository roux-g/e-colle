"""Nettoyage du texte riche (accueil/texte_riche.py) : protection contre l'injection de code."""
from datetime import datetime
from types import SimpleNamespace

from django.template import Context, Template
from django.test import SimpleTestCase

from accueil.texte_riche import citer, nettoyer_html, texte_pour_pdf


class NettoyerHtmlTests(SimpleTestCase):

    def test_vide(self):
        self.assertEqual(nettoyer_html(""), "")
        self.assertEqual(nettoyer_html(None), "")

    def test_html_autorise_conserve(self):
        html = "<p>Un <strong>gras</strong>, un <em>italique</em> et <u>souligné</u>.</p><ul><li>point</li></ul>"
        self.assertEqual(nettoyer_html(html), html)

    def test_script_retire(self):
        propre = nettoyer_html("<p>avant</p><script>alert('xss')</script><p>après</p>")
        self.assertNotIn("<script", propre)
        self.assertNotIn("alert", propre)
        self.assertIn("<p>avant</p>", propre)
        self.assertIn("<p>après</p>", propre)

    def test_balises_dangereuses_retirees(self):
        for html in ('<p>x</p><iframe src="https://exemple.org"></iframe>',
                     '<p>x</p><style>body{display:none}</style>',
                     '<p>x</p><img src="x" onerror="alert(1)">',
                     '<p>x</p><object data="x.swf"></object>',
                     '<p>x</p><form action="/"><input name="a"></form>'):
            with self.subTest(html=html):
                propre = nettoyer_html(html)
                for interdit in ("<iframe", "<style", "<img", "onerror", "<object", "<form", "<input"):
                    self.assertNotIn(interdit, propre)
                self.assertIn("<p>x</p>", propre)

    def test_attributs_on_retires(self):
        propre = nettoyer_html('<p onclick="alert(1)" onmouseover="vol()">texte</p>')
        self.assertNotIn("onclick", propre)
        self.assertNotIn("onmouseover", propre)
        self.assertIn("texte", propre)

    def test_liens_javascript_retires(self):
        for href in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", " javascript:alert(1)",
                     "data:text/html;base64,PHNjcmlwdD4=", "vbscript:msgbox(1)"):
            with self.subTest(href=href):
                propre = nettoyer_html('<p><a href="{}">lien</a></p>'.format(href))
                self.assertNotIn("javascript", propre.lower())
                self.assertNotIn("data:", propre)
                self.assertNotIn("vbscript", propre)
                self.assertIn("lien", propre)

    def test_liens_autorises(self):
        for href in ("https://exemple.org/page", "http://exemple.org", "mailto:a@exemple.org"):
            with self.subTest(href=href):
                propre = nettoyer_html('<p><a href="{}">lien</a></p>'.format(href))
                self.assertIn('href="{}"'.format(href), propre)
                self.assertIn('rel="noopener noreferrer"', propre)

    def test_styles(self):
        propre = nettoyer_html('<p style="color: red; position: fixed; background-image: url(x); '
                               'text-align: center">texte</p>')
        self.assertIn("color", propre)
        self.assertIn("text-align", propre)
        self.assertNotIn("position", propre)
        self.assertNotIn("background-image", propre)
        self.assertNotIn("url(", propre)

    def test_attributs_non_autorises_retires(self):
        propre = nettoyer_html('<p class="x" id="y" data-a="z">texte</p>')
        self.assertEqual(propre, "<p>texte</p>")

    def test_texte_brut_echappe(self):
        """Le texte brut (application mobile) est échappé et ses retours à la ligne conservés."""
        self.assertEqual(nettoyer_html("a < b & c > d\r\nligne 2\nligne 3"),
                         "a &lt; b &amp; c &gt; d<br>ligne 2<br>ligne 3")

    def test_texte_brut_avec_chevrons_non_html(self):
        self.assertEqual(nettoyer_html("x<y et y>z"), "x&lt;y et y&gt;z")

    def test_script_seul_detecte_comme_html(self):
        propre = nettoyer_html("<script>alert(1)</script>")
        self.assertNotIn("<script", propre)

    def test_filtre_de_gabarit(self):
        gabarit = Template("{% load customfilter %}{{ corps|texte_riche }}")
        rendu = gabarit.render(Context({"corps": '<p onclick="x()">ok</p><script>alert(1)</script>'}))
        self.assertEqual(rendu, "<p>ok</p>")


class TextePourPdfTests(SimpleTestCase):

    def test_vide(self):
        self.assertEqual(texte_pour_pdf(""), "")
        self.assertEqual(texte_pour_pdf(None), "")

    def test_texte_brut(self):
        self.assertEqual(texte_pour_pdf("a < b\nfin"), "a &lt; b<br/>fin")

    def test_paragraphes_et_retours(self):
        self.assertEqual(texte_pour_pdf("<p>un</p><p>deux<br>trois</p><ul><li>quatre</li></ul>"),
                         "un<br/>deux<br/>trois<br/>quatre")

    def test_balises_retirees_et_texte_echappe(self):
        resultat = texte_pour_pdf("<p><strong>gras</strong> &amp; <em>x &lt; y</em></p><script>alert(1)</script>")
        self.assertNotIn("<strong>", resultat)
        self.assertNotIn("<script", resultat)
        self.assertNotIn("alert", resultat)
        self.assertIn("gras &amp; x &lt; y", resultat)


class CiterTests(SimpleTestCase):

    def message(self, **kwargs):
        valeurs = {"auteur": "Pierre <Martin>", "date": datetime(2026, 11, 3, 14, 5),
                   "corps": "<p>Bonjour</p>"}
        valeurs.update(kwargs)
        return SimpleNamespace(**valeurs)

    def test_citation(self):
        html = citer(self.message())
        self.assertTrue(html.startswith("<p><br></p><blockquote>"))
        self.assertTrue(html.endswith("</blockquote>"))
        self.assertIn("Le 03/11/2026 à 14:05", html)
        self.assertIn("Pierre &lt;Martin&gt; a écrit", html)  # nom d'auteur échappé
        self.assertIn("<p>Bonjour</p>", html)

    def test_corps_nettoye(self):
        html = citer(self.message(corps='<p onclick="x()">ok</p><script>alert(1)</script>'))
        self.assertNotIn("<script", html)
        self.assertNotIn("onclick", html)
        self.assertIn("<p>ok</p>", html)

    def test_corps_texte_brut(self):
        self.assertIn("ligne 1<br>ligne 2", citer(self.message(corps="ligne 1\nligne 2")))

    def test_auteur_supprime(self):
        self.assertIn("Un utilisateur supprimé a écrit", citer(self.message(auteur=None)))
