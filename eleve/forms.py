#-*- coding: utf-8 -*-
from django import forms
from accueil.models import Matiere, DevoirRendu, Planche, Semaine
from accueil.semaines import ChampSemaine

class EleveConnexionForm(forms.Form):
	username = forms.CharField(label="Identifiant")
	password = forms.CharField(label="Mot de passe",widget=forms.PasswordInput)

class MatiereForm(forms.Form):
	def __init__(self, classe, *args, planches=False, **kwargs):
		super().__init__(*args, **kwargs)
		if planches:
			query=Matiere.objects.filter(matieresclasse=classe,planche=True).distinct()
		else:
			query=Matiere.objects.filter(matieresclasse=classe).distinct()
		self.fields['matiere']=forms.ModelChoiceField(label="Matière",queryset=query, empty_label="Toutes",required=False)

class CopieForm(forms.ModelForm):
	class Meta:
		model = DevoirRendu
		fields = ['fichier']

	def save(self, *args, **kwargs):
		if self.cleaned_data['fichier'] in (False, None): # si on efface la copie rendue, ou si on ne soumet aucun fichier
			if self.instance.id:
				self.instance.delete()
		else: # sinon on applique la sauvegarde classique
			super().save()

class PlancheForm(forms.ModelForm):
	class Meta:
		model = Planche
		fields=['commentaire']

	def __init__(self, eleve, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.eleve = eleve

	def save(self):
		self.instance.eleve = self.eleve
		super().save()

class FiltreNotesForm(forms.Form):
	"""Filtres de la page des notes de l'élève (en GET) : période, par numéros de semaine, et
	matière. Champ vide = sans limite / toutes les matières. Après validation, cleaned_data contient
	aussi les semaines « semin » et « semax » (False si sans limite), dans l'ordre chronologique."""
	du = forms.IntegerField(label="Du", required=False, widget=ChampSemaine({"aria-label": "Première semaine"}),
		error_messages={"invalid": "Numéro de semaine invalide."})
	au = forms.IntegerField(label="Au", required=False, widget=ChampSemaine({"aria-label": "Dernière semaine"}),
		error_messages={"invalid": "Numéro de semaine invalide."})

	def __init__(self, eleve, *args, **kwargs):
		super().__init__(*args, **kwargs)
		# les matières où l'élève a des notes (choisir une autre matière n'afficherait rien)
		matieres = Matiere.objects.filter(note__eleve=eleve).distinct().order_by('nom', 'lv', 'temps')
		self.fields['matiere'] = forms.ModelChoiceField(label="Matière", queryset=matieres, empty_label="Toutes",
			required=False, error_messages={"invalid_choice": "Matière inconnue."})
		self.fields['matiere'].label_from_instance = nom_matiere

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


def nom_matiere(matiere):
	"""« Anglais (LV1) » : nom d'une matière pour l'élève (sans la durée des colles)."""
	return matiere.nom.title() + (" (LV{})".format(matiere.lv) if matiere.lv else "")
