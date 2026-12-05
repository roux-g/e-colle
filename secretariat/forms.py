#-*- coding: utf-8 -*-
from django import forms
from django.forms.widgets import SelectDateWidget
from django.db.models import Max, Min
from accueil.models import Matiere, Classe, Semaine, Ramassage, Colleur
from datetime import date, timedelta, datetime
from django.core.exceptions import ValidationError
from accueil.resultats import FiltreResultatsForm
from accueil.semaines import FormulairePeriode

def mois():
    """Renvoie les mois min et max (+1 mois) des semaines de colle. Renvoie le mois courant en double si aucune semaine n'est définie"""
    try:
        moisMin=Semaine.objects.aggregate(Min('lundi'))
        moisMax=Semaine.objects.aggregate(Max('lundi'))
        moisMin=date(moisMin['lundi__min'].year+moisMin['lundi__min'].month//12,moisMin['lundi__min'].month%12+1,1)-timedelta(days=1) # dernier jour du mois
        moisMax=moisMax['lundi__max']+timedelta(days=35)
        moisMax=date(moisMax.year+moisMax.month//12,moisMax.month%12+1,1)-timedelta(days=1) # dernier jour du mois
    except Exception:
        hui=date.today()
        moisMin=moisMax=date(hui.year+hui.month//12,hui.month%12+1,1)-timedelta(days=1)
    return moisMin,moisMax

def incremente_mois(moment):
        """ajoute un mois à moment"""
        moment += timedelta(days=1)
        return date(moment.year+moment.month//12,moment.month%12+1,1) - timedelta(days=1)

class RamassageForm(forms.Form):
    """Nouveau ramassage : date de fin (incluse) des colles ramassées."""
    moisFin = forms.DateField(label="Colles jusqu'au (inclus)", initial=date.today,
                              widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    def clean(self):
        """Vérifie qu'il n'existe pas de ramassage à la même date ou à une date postérieure"""
        donnees = super().clean()
        fin = donnees.get('moisFin')
        if fin:
            if Ramassage.objects.filter(moisFin=fin).exists():
                raise ValidationError("Il existe déjà un ramassage jusqu'à cette date.")
            if Ramassage.objects.filter(moisFin__gt=fin).exists():
                raise ValidationError("Il existe déjà un ramassage à une date postérieure.")
        return donnees

    def save(self):
        """Sauvegarde du ramassage (avec création du décompte associé)"""
        Ramassage.objects.createOrUpdate(self.cleaned_data['moisFin'])

class MatiereClasseSelectForm(forms.Form):
    matiere=forms.ModelChoiceField(label="Matière",queryset=Matiere.objects.order_by('nom'),required=True,empty_label=None)
    classe=forms.ModelChoiceField(label="Classe",queryset=Classe.objects.order_by('nom'),required=True,empty_label=None)

class FiltreNotesSecretariatForm(FormulairePeriode):
    """Filtres de la page des notes (en GET) : colleur (liste filtrable), matière et classe parmi
    celles du colleur (vides : toutes), période (accueil.semaines.FormulairePeriode)."""
    colleur = forms.ModelChoiceField(label="Colleur", queryset=Colleur.objects.select_related('user').order_by(
        'user__last_name', 'user__first_name'), required=False, empty_label="",
        widget=forms.Select(attrs={'data-ec-liste': '', 'data-ec-liste-vide': "Nom du colleur"}))
    matiere = forms.ModelChoiceField(label="Matière", queryset=Matiere.objects.none(), required=False, empty_label="Toutes")
    classe = forms.ModelChoiceField(label="Classe", queryset=Classe.objects.none(), required=False, empty_label="Toutes")

    def __init__(self, colleur, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['colleur'].label_from_instance = lambda c: "{} {}".format(c.user.last_name.upper(), c.user.first_name.title())
        if colleur:
            self.fields['matiere'].queryset = colleur.matieres.order_by('nom', 'lv', 'temps')
            self.fields['classe'].queryset = colleur.classes.order_by('annee', 'nom')
        self.fields['matiere'].label_from_instance = nom_matiere_duree
        self.order_fields(['colleur', 'matiere', 'classe'])

class FiltreResultatsSecretariatForm(FiltreResultatsForm):
    """Filtres de la page des résultats du secrétariat : classe et matière (parmi `matieres`,
    celles de la classe), en plus de la période et de l'ordre (accueil.resultats)."""

    def __init__(self, matieres, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['classe'] = forms.ModelChoiceField(label="Classe", queryset=Classe.objects.order_by('nom'), empty_label=None)
        self.fields['matiere'] = forms.ModelChoiceField(label="Matière", queryset=matieres, empty_label=None)
        self.fields['matiere'].label_from_instance = nom_matiere_duree
        self.order_fields(['classe', 'matiere'])


def nom_matiere_duree(matiere):
    """« Anglais (LV1, 20 min) » : deux matières de même nom diffèrent par la langue ou la durée."""
    return "{} ({})".format(matiere.nom.title(), ", ".join((["LV{}".format(matiere.lv)] if matiere.lv else []) + ["{} min".format(matiere.temps)]))

class SelectClasseSemaineForm(forms.Form):
    classes = forms.ModelMultipleChoiceField(queryset=Classe.objects.all(),label="classes",widget=forms.CheckboxSelectMultiple,required=True)
    query=Semaine.objects.all()
    try:
        semin = forms.ModelChoiceField(queryset=query,label="semaine de départ",initial=query[0])
        semax = forms.ModelChoiceField(queryset=query,label="semaine de fin",initial=query[len(query)-1])
    except Exception:
        semin = forms.ModelChoiceField(queryset=query,label="semaine de départ")
        semax = forms.ModelChoiceField(queryset=query,label="semaine de fin")
