"""Semaines de colle : semaine en cours, dates affichées et données du sélecteur de semaine.

Le sélecteur de semaine est un composant commun (gabarit `partials/semaine.html`, ecolle.js
section 8) : un champ « numéro de semaine » entouré de flèches ▲▼, les dates de la semaine à côté
et, au choix, un bouton calendrier. Il lit la liste des semaines dans un bloc JSON de la page :
`{{ donnees|json_script:"semaines-donnees" }}` avec `donnees = donnees_semaines()`.
Utilisé par la déclaration d'une colle (colleur) et la page des notes (élève).
"""
from datetime import date, timedelta

from django import forms

from accueil.models import Semaine


def semaine_courante():
    """Semaine de colle en cours : la dernière commencée (pendant les vacances, celle qui les
    précède) ; avant la première semaine, la première."""
    aujourdhui = date.today()
    return (Semaine.objects.filter(lundi__lte=aujourdhui).order_by("-lundi").first()
            or Semaine.objects.order_by("lundi").first())


def dates_semaine(semaine):
    """« 02/09 – 07/09 » : du lundi au samedi ('' si aucune semaine)."""
    if semaine is None:
        return ""
    return "{} – {}".format(semaine.lundi.strftime("%d/%m"), (semaine.lundi + timedelta(days=5)).strftime("%d/%m"))


def donnees_semaines():
    """Données du sélecteur de semaine (à insérer avec json_script)."""
    courante = semaine_courante()
    return {
        "semaines": [{"numero": s.numero, "lundi": s.lundi.isoformat(), "dates": dates_semaine(s)}
                     for s in Semaine.objects.order_by("lundi")],
        "semaineCourante": courante.numero if courante else None,
    }


class ChampSemaine(forms.TextInput):
    """Champ du numéro de semaine : petit champ saisi au clavier (pavé numérique sur téléphone)."""

    def __init__(self, attrs=None):
        base = {"inputmode": "numeric", "autocomplete": "off", "maxlength": 2, "size": 3}
        base.update(attrs or {})
        super().__init__(base)
