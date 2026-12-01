#-*- coding: utf-8 -*-
from django import forms
from accueil.models import Colleur, Groupe, Matiere, Destinataire, Message, Classe, Eleve, User, Prof
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from accueil.widgets import EditeurRiche

class ConnexionForm(forms.Form):
    username = forms.CharField(label="identifiant")
    password = forms.CharField(label="Mot de passe",
                               widget=forms.PasswordInput)

class ColleurForm(forms.Form):
    def __init__(self,*args,**kwargs):
        self.pk = kwargs.pop('pk')
        super().__init__(*args,**kwargs)
        self.fields['last_name'] = forms.CharField(label="Nom",max_length=30)
        self.fields['first_name'] = forms.CharField(label="Prénom",max_length=30)
        self.fields['password'] = forms.CharField(label="Mot de passe",max_length=30,required=False)
        self.fields['is_active'] = forms.BooleanField(label="actif",required=False)
        self.fields['email'] = forms.EmailField(label="email(facultatif)",max_length=50,required=False)
    

class UserForm(forms.ModelForm):
    motdepasse = forms.CharField(label="Mot de passe",max_length=30,required=False)
    class Meta:
        model = User
        fields=['email','css']

    def clean_motdepasse(self):
        data = self.cleaned_data['motdepasse']
        if data:
            validate_password(data)
        return data

    def save(self):
        user = self.instance
        if self.cleaned_data['motdepasse']:
            user.set_password(self.cleaned_data['motdepasse'])
        user.save()


class ColleurMultipleChoiceField(forms.ModelMultipleChoiceField):
    def __init__(self,classe,matiere=False,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.classe=classe
        self.matiere=matiere

    def label_from_instance(self,colleur,*args,**kwargs):
        chaine = str(colleur)
        if not self.matiere:
            chaine += " ("+ " et ".join([str(mat).title() for mat in Matiere.objects.filter(matiereprof__colleur=colleur,matiereprof__classe=self.classe)]) +")"
        return chaine

class UserProfprincipalForm(forms.ModelForm):
    class Meta:
        model = User
        fields=['email','css']

    def __init__(self,colleur,classes,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.classes = classes
        self.fields['motdepasse']=forms.CharField(label="Mot de passe",widget=forms.PasswordInput,required=False)
        for classe in classes:
            self.fields["{}_groupe".format(classe.pk)] = ColleurMultipleChoiceField(classe,label="Droits de modifier les groupes de {}".format(classe.nom.upper()),queryset=Colleur.objects.filter(colleurprof__classe=classe,user__is_active=True).select_related('user').exclude(pk=colleur.pk),widget=forms.CheckboxSelectMultiple,required=False)
            self.fields["{}_colloscope".format(classe.pk)] = ColleurMultipleChoiceField(classe,label="Droits de modifier le colloscope de {}".format(classe.nom.upper()),queryset=Colleur.objects.filter(colleurprof__classe=classe,user__is_active=True).select_related('user').exclude(pk=colleur.pk),widget=forms.CheckboxSelectMultiple,required=False)
        self.fields["cacherang"] = forms.MultipleChoiceField(label="Masquer les rangs des élèves",choices = [(x.pk,"{}/{}".format(x.classe,x.matiere)) for x in Prof.objects.filter(colleur=colleur).all()],widget=forms.CheckboxSelectMultiple,required=False,
            initial = list(Prof.objects.filter(colleur=colleur,cacherang=True).values_list("pk",flat=True)))

    def clean_motdepasse(self):
        data = self.cleaned_data['motdepasse']
        if data:
            validate_password(data)
        return data

    def save(self):
        user = self.instance
        if self.cleaned_data['motdepasse']:
            user.set_password(self.cleaned_data['motdepasse'])
        user.save()
        for classe in self.classes:
            for matiere in classe.matieres.all():
                prof = Prof.objects.filter(classe=classe,matiere=matiere)
                if prof and prof[0].colleur in self.cleaned_data["{}_groupe".format(classe.pk)]:
                    prof.update(modifgroupe=True)
                else:
                    prof.update(modifgroupe=False)
                if prof and prof[0].colleur in self.cleaned_data["{}_colloscope".format(classe.pk)]:
                    prof.update(modifcolloscope=True)
                else:
                    prof.update(modifcolloscope=False)
        for prof in self.cleaned_data['cacherang']:
            Prof.objects.filter(colleur=user.colleur,pk=prof).update(cacherang=True)
        for prof in set(Prof.objects.filter(colleur=user.colleur).values_list('pk',flat=True)) - set(int(x) for x in self.cleaned_data['cacherang']):
            Prof.objects.filter(colleur=user.colleur,pk=prof).update(cacherang=False)

class UserProfForm(forms.ModelForm):
    class Meta:
        model = User
        fields=['email','css']

    def __init__(self,colleur,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['motdepasse']=forms.CharField(label="Mot de passe",widget=forms.PasswordInput,required=False)
        self.fields["cacherang"] = forms.MultipleChoiceField(label="Masquer les rangs des élèves",choices = [(x.pk,"{}/{}".format(x.classe,x.matiere)) for x in Prof.objects.filter(colleur=colleur).all()],widget=forms.CheckboxSelectMultiple,required=False,
            initial = list(Prof.objects.filter(colleur=colleur,cacherang=True).values_list("pk",flat=True)))

    def clean_motdepasse(self):
        data = self.cleaned_data['motdepasse']
        if data:
            validate_password(data)
        return data

    def save(self):
        user = self.instance
        if self.cleaned_data['motdepasse']:
            user.set_password(self.cleaned_data['motdepasse'])
        user.save()
        for prof in self.cleaned_data['cacherang']:
            Prof.objects.filter(colleur=user.colleur,pk=prof).update(cacherang=True)
        for prof in set(Prof.objects.filter(colleur=user.colleur).values_list('pk',flat=True)) - set(int(x) for x in self.cleaned_data['cacherang']):
            Prof.objects.filter(colleur=user.colleur,pk=prof).update(cacherang=False)


# ---------- Messagerie (lot 2 ; règles dans accueil/messagerie.py) ----------

class SelecteurDestinataires(forms.SelectMultiple):
    """Liste à choix multiples des destinataires, groupée par rubrique. Chaque option porte les
    comptes qu'elle désigne (data-users), son étiquette (data-court) et des mots de recherche :
    public/javascript/messagerie.js la remplace par un champ de recherche avec étiquettes et
    compteur. Sans JavaScript, c'est une liste ordinaire (Ctrl + clic pour en choisir plusieurs)."""

    def __init__(self, attrs=None):
        super().__init__(attrs)
        self.destinataires = None

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        choix = self.destinataires.par_cle.get(value) if self.destinataires else None
        if choix:
            option["attrs"].update({
                "data-users": ",".join(str(pk) for pk in sorted(choix.users)),
                "data-court": choix.court,
            })
            if choix.recherche:
                option["attrs"]["data-recherche"] = choix.recherche
        return option


class EcrireForm(forms.ModelForm):
    """Nouveau message ou réponse. `destinataires` : objet accueil.messagerie.Destinataires (les
    choix permis à l'utilisateur). Les comptes réellement visés sont dans `self.utilisateurs` après
    validation."""

    class Meta:
        model = Message
        fields = ['titre', 'corps', 'pj']
        labels = {'titre': "Objet", 'corps': "Message"}
        widgets = {'corps': EditeurRiche()}

    def __init__(self, user, destinataires, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.destinataires = destinataires
        widget = SelecteurDestinataires(attrs={
            'data-ec-destinataires': '', 'size': 12,
            'data-ec-vide': "Nom, groupe, classe, matière…",
        })
        widget.destinataires = destinataires
        self.fields['destinataires'] = forms.MultipleChoiceField(
            label="À", choices=destinataires.choices(), widget=widget,
            error_messages={'required': "Choisissez au moins un destinataire."},
        )
        self.order_fields(['destinataires', 'titre', 'corps', 'pj'])
        self.fields['titre'].required = True
        self.fields['titre'].widget.attrs['autocomplete'] = 'off'

    def clean_destinataires(self):
        cles = self.cleaned_data['destinataires']
        self.utilisateurs = self.destinataires.utilisateurs(cles) - {self.user.pk}
        if not self.utilisateurs:
            raise ValidationError("Choisissez au moins un destinataire.")
        return cles

    def noms(self):
        """{pk: nom} des comptes proposés, pour le compteur et la liste des destinataires."""
        pks = set()
        for choix in self.destinataires.par_cle.values():
            pks |= choix.users
        return {user.pk: str(user) for user in User.objects.filter(pk__in=pks)}

    def save(self):
        comptes = sorted(User.objects.filter(pk__in=self.utilisateurs),
                         key=lambda u: (u.last_name.lower(), u.first_name.lower()))
        self.instance.auteur = self.user
        self.instance.listedestinataires = "; ".join(str(compte) for compte in comptes)
        message = super().save()
        Destinataire.objects.bulk_create([Destinataire(user=compte, message=message) for compte in comptes])
        return message
