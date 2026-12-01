#-*- coding: utf-8 -*-
from django import forms
from django.forms.widgets import SelectDateWidget
from django.db.models import Max, Min
from accueil.models import Matiere, Classe, Semaine, Ramassage, Colleur
from datetime import date, timedelta, datetime
from django.core.exceptions import ValidationError
from accueil.resultats import FiltreResultatsForm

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
    moisFin = forms.DateField(label="jusqu'au (inclus)", widget=SelectDateWidget(years=[date.today().year+i-1 for i in range(2)]), initial=datetime.now())

    def clean(self):
        """Vérifie qu'il n'existe pas de ramassage d'un mois identique ou postérieur"""
        if self.cleaned_data:
            if Ramassage.objects.filter(moisFin=self.cleaned_data['moisFin']).exists():
                raise ValidationError('Il existe déjà un ramassage pour ce mois.')
            if Ramassage.objects.filter(moisFin__gt=self.cleaned_data['moisFin']).exists():
                raise ValidationError('Il existe déjà un ramassage postérieur à ce mois')

    def save(self):
        """Sauvegarde du ramassage (avec création du décompte associé)"""
        Ramassage.objects.createOrUpdate(self.cleaned_data['moisFin'])

class MoisForm(forms.Form):
    def __init__(self, moisMin, moisMax, *args, **kwargs):
        super().__init__(*args, **kwargs)
        LISTE_MOIS=["","Janvier","Février","Mars","Avril","Mai","Juin","Juillet","Août","Septembre","Octobre","Novembre","Décembre"]
        nbMois=12*(moisMax.year-moisMin.year)+moisMax.month-moisMin.month+1
        ListeMoisMin=[False]*nbMois
        ListeMoisMax=[False]*nbMois
        for i in range(nbMois):
            moisDebut=date(moisMin.year+(moisMin.month+i-1)//12,(moisMin.month+i-1)%12+1,1)
            moisFin=date(moisMin.year+(moisMin.month+i)//12,(moisMin.month+i)%12+1,1) - timedelta(days=1)
            ListeMoisMin[i]=(moisDebut,"{} {}".format(LISTE_MOIS[moisDebut.month],moisDebut.year))
            ListeMoisMax[i]=(moisFin,"{} {}".format(LISTE_MOIS[moisFin.month],moisFin.year))
        self.fields['moisMin']=forms.ChoiceField(choices=ListeMoisMin,initial=ListeMoisMin[0][0])
        self.fields['moisMax']=forms.ChoiceField(choices=ListeMoisMax,initial=ListeMoisMax[0][0])

class MatiereClasseSelectForm(forms.Form):
    matiere=forms.ModelChoiceField(label="Matière",queryset=Matiere.objects.order_by('nom'),required=True,empty_label=None)
    classe=forms.ModelChoiceField(label="Classe",queryset=Classe.objects.order_by('nom'),required=True,empty_label=None)

class ColleurSelectForm(forms.Form):
    matiere=forms.ModelChoiceField(label="Matière",queryset=Matiere.objects.order_by('nom'),required=False,empty_label="Toutes")
    classe=forms.ModelChoiceField(label="Classe",queryset=Classe.objects.order_by('nom'),required=False,empty_label="Toutes")
    colleur=forms.ModelChoiceField(label="Colleur",queryset=Colleur.objects.order_by("user__last_name","user__first_name"),empty_label=None)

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
