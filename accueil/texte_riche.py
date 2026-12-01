"""Texte riche (HTML) des messages et des informations d'accueil.

Le HTML saisi dans l'éditeur (Quill), l'ancien HTML produit par CKEditor et le texte brut envoyé
par l'application mobile sont tous stockés tels quels dans la base ; ils sont nettoyés au moment
de l'affichage par `nettoyer_html`, qui ne garde qu'une liste fermée de balises, d'attributs et de
propriétés de style. Cela protège contre l'injection de code (XSS) quelle que soit la provenance
du contenu, sans modifier les données existantes.
"""
import html
import re

import nh3

BALISES = {
    "p", "br", "div", "span", "strong", "b", "em", "i", "u", "s", "strike", "del", "sub", "sup",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "code", "hr", "a",
    "table", "thead", "tbody", "tr", "th", "td", "font",
}
ATTRIBUTS = {
    "*": {"style"},
    "a": {"href", "title", "target"},
    "ol": {"start"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
    "font": {"color"},
}
PROPRIETES_STYLE = {"color", "background-color", "text-align", "font-weight", "font-style", "text-decoration"}

# un texte est considéré comme du HTML s'il contient au moins une balise connue
_BALISE = re.compile(r"(?i)</?(?:%s)\b[^>]*>" %"|".join(sorted(BALISES | {"img", "script", "style", "iframe"})))


def nettoyer_html(texte):
    """Renvoie un HTML sûr à afficher. Un texte sans balise (application mobile, anciens messages
    en texte brut) est échappé et ses retours à la ligne sont conservés."""
    if not texte:
        return ""
    if not _BALISE.search(texte):
        return html.escape(texte).replace("\r\n", "\n").replace("\n", "<br>")
    return nh3.clean(
        texte,
        tags=BALISES,
        attributes=ATTRIBUTS,
        filter_style_properties=PROPRIETES_STYLE,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
    )


def citer(message):
    """HTML initial d'une réponse : une ligne vide puis le message d'origine en citation."""
    auteur = html.escape(str(message.auteur)) if message.auteur else "Un utilisateur supprimé"
    date = message.date.strftime("%d/%m/%Y à %H:%M") if message.date else ""
    return "<p><br></p><blockquote><p><em>Le {}, {} a écrit :</em></p>{}</blockquote>".format(
        date, auteur, nettoyer_html(message.corps))


_FIN_DE_BLOC = re.compile(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|blockquote|tr)>")


def texte_pour_pdf(texte):
    """Version simplifiée pour les PDF ReportLab (qui ne comprennent qu'un petit sous-ensemble de
    balises) : texte échappé, avec <br/> à la place des fins de paragraphe et de ligne."""
    if not texte:
        return ""
    if not _BALISE.search(texte):
        return html.escape(texte).replace("\r\n", "\n").replace("\n", "<br/>")
    texte = _FIN_DE_BLOC.sub("\n", texte)
    texte = nh3.clean(texte, tags=set()).strip()
    return re.sub(r"\n+", "<br/>", texte)


_CITATION = re.compile(r"(?is)<blockquote\b.*</blockquote>")


def apercu(texte, longueur=140):
    """Début du texte d'un message, sans balises ni citation (liste des messages)."""
    if not texte:
        return ""
    if _BALISE.search(texte):
        sans_citation = _CITATION.sub(" ", texte)
        texte = html.unescape(nh3.clean(_FIN_DE_BLOC.sub(" ", sans_citation or texte), tags=set()))
    texte = " ".join(texte.split())
    return texte if len(texte) <= longueur else texte[:longueur].rsplit(" ", 1)[0] + "…"
