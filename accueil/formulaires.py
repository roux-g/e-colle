"""Rendu Bootstrap des formulaires Django (voir CLAUDE.md, section « Interface »).

`{{ form }}` (et `{{ form.champ.as_field_group }}`) utilisent les gabarits de
`templates/partials/formulaire/` : libellé, champ avec la classe Bootstrap adaptée au widget,
texte d'aide, erreur sous le champ, astérisque pour les champs obligatoires et erreurs générales
en alerte en tête.

Les anciens gabarits, qui utilisent `form.as_table` ou affichent les champs un par un
(`{{ form.nom }}`), ne sont pas concernés : leur rendu ne change pas.

Variante « en ligne » pour les petits formulaires de filtre : `template_name = FORMULAIRE_EN_LIGNE`
dans la classe du formulaire, ou `{% include "partials/formulaire/en_ligne.html" with form=… %}`.
"""
from django import forms
from django.forms.boundfield import BoundWidget
from django.forms.renderers import TemplatesSetting

FORMULAIRE = "partials/formulaire/formulaire.html"
FORMULAIRE_EN_LIGNE = "partials/formulaire/en_ligne.html"
CHAMP = "partials/formulaire/champ.html"


class RenduEcolle(TemplatesSetting):
    """Moteur de rendu des formulaires du projet (réglage FORM_RENDERER).

    TemplatesSetting cherche les gabarits avec les réglages TEMPLATES du projet : ceux de
    `templates/partials/formulaire/` comme ceux de Django (application `django.forms`)."""
    form_template_name = FORMULAIRE
    field_template_name = CHAMP


def type_champ(champ):
    """Catégorie d'affichage d'un champ lié (BoundField) :
    « cache », « personnalise » (widget du projet qui a son propre gabarit : palette de couleurs,
    menu de cases), « case » (case à cocher seule), « choix » (boutons radio ou cases multiples),
    « groupe » (plusieurs listes, par exemple jour / mois / année) ou « simple »."""
    widget = champ.field.widget
    if widget.is_hidden:
        return "cache"
    if getattr(widget, "ec_personnalise", False):  # widget à gabarit propre (accueil/widgets.py)
        return "personnalise"
    if isinstance(widget, forms.CheckboxInput):
        return "case"
    if isinstance(widget, (forms.RadioSelect, forms.CheckboxSelectMultiple)):
        return "choix"
    if widget.use_fieldset:  # MultiWidget, SelectDateWidget : plusieurs éléments pour un champ
        return "groupe"
    return "simple"


def classe_widget(widget):
    """Classe Bootstrap d'un widget (pour un MultiWidget, celle de ses sous-widgets)."""
    if isinstance(widget, forms.MultiWidget):
        widget = widget.widgets[0]
    if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
        return "form-check-input"
    if isinstance(widget, (forms.Select, forms.SelectMultiple, forms.NullBooleanSelect, forms.SelectDateWidget)):
        return "form-select"
    type_html = getattr(widget, "input_type", None)
    if type_html == "range":
        return "form-range"
    if type_html == "color":
        return "form-control form-control-color"
    return "form-control"


def _attributs(champ, taille=""):
    """Attributs à ajouter au widget : classes Bootstrap (en conservant celles du widget)."""
    classes = [champ.field.widget.attrs.get("class", ""), classe_widget(champ.field.widget)]
    if taille and classes[1] in ("form-control", "form-select"):
        classes.append("{}-{}".format(classes[1], taille))
    if champ.errors:
        classes.append("is-invalid")
    return {"class": " ".join(c for c in classes if c)}


def widget_bootstrap(champ, taille=""):
    """Rendu HTML du widget d'un champ avec les classes Bootstrap (`taille` : « sm » ou « lg »)."""
    return champ.as_widget(attrs=_attributs(champ, taille))


def options_bootstrap(champ):
    """Options (BoundWidget) d'un champ à boutons radio ou à cases multiples, avec la classe
    `form-check-input` : dans le gabarit, `{{ option.tag }}` et `{{ option.choice_label }}`."""
    widget = champ.field.widget
    attrs = champ.build_widget_attrs(_attributs(champ))
    identifiant = widget.attrs.get("id") or champ.auto_id
    if identifiant:
        attrs["id"] = identifiant
    return [
        BoundWidget(widget, option, champ.form.renderer)
        for option in widget.subwidgets(champ.html_name, champ.value(), attrs=attrs)
    ]
