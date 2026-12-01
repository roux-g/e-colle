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


class FormulairePeriode(forms.Form):
    """Période choisie par numéros de semaine (champs « du » et « au », en GET), pour les pages de
    consultation (notes de l'élève, résultats d'une classe). Champ vide = sans limite. Après
    validation, cleaned_data contient aussi les semaines « semin » et « semax » (False si sans
    limite), remises dans l'ordre chronologique si la période a été saisie à l'envers."""
    du = forms.IntegerField(label="Du", required=False, widget=ChampSemaine({"aria-label": "Première semaine"}),
                            error_messages={"invalid": "Numéro de semaine invalide."})
    au = forms.IntegerField(label="Au", required=False, widget=ChampSemaine({"aria-label": "Dernière semaine"}),
                            error_messages={"invalid": "Numéro de semaine invalide."})

    def _semaine(self, nom):
        numero = self.cleaned_data.get(nom)
        if numero is None:
            return False
        semaine = Semaine.objects.filter(numero=numero).first()
        if semaine is None:
            raise forms.ValidationError("La semaine {} n'existe pas.".format(numero))
        return semaine

    def clean_du(self):
        self.cleaned_data['semin'] = self._semaine('du')
        return self.cleaned_data['du']

    def clean_au(self):
        self.cleaned_data['semax'] = self._semaine('au')
        return self.cleaned_data['au']

    def clean(self):
        donnees = super().clean()
        semin, semax = donnees.get('semin'), donnees.get('semax')
        if semin and semax and semin.lundi > semax.lundi:  # période saisie à l'envers
            donnees['semin'], donnees['semax'] = semax, semin
        return donnees


def periode_par_defaut(donnees):
    """Copie modifiable des paramètres GET `donnees`, où une période absente ou vide devient toute
    l'année (de la première à la dernière semaine). annee=1 (bouton « Toute l'année » sans
    JavaScript) remplace la période choisie par toute l'année.
    Renvoie (paramètres, première semaine, dernière semaine)."""
    filtres = donnees.copy()
    premiere, derniere = Semaine.objects.order_by('lundi').first(), Semaine.objects.order_by('lundi').last()
    if filtres.pop('annee', None):
        filtres.pop('du', None)
        filtres.pop('au', None)
    if premiere:
        if not filtres.get('du', '').strip():
            filtres['du'] = premiere.numero
        if not filtres.get('au', '').strip():
            filtres['au'] = derniere.numero
    return filtres, premiere, derniere
