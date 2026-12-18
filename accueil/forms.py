#-*- coding: utf-8 -*-
from django import forms
from django.conf import settings
from accueil.models import Colleur, Groupe, Matiere, Destinataire, Message, Classe, Eleve, User, Prof
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.db.models import Q
from accueil.widgets import EditeurRiche

class ResterConnecteMixin:
    """Case « Rester connecté » d'un formulaire de connexion (accueil.securite.rester_connecte) ;
    absente si DUREE_SESSION_LONGUE vaut 0."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if settings.DUREE_SESSION_LONGUE:
            self.fields['rester_connecte'] = forms.BooleanField(label="Rester connecté", required=False)


class ConnexionForm(ResterConnecteMixin, forms.Form):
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
    

# ---------- Mon compte (lot 3) : un formulaire par section de la page « Mon compte » ----------

class ThemeForm(forms.ModelForm):
    """Thème de l'interface (bascule du menu du compte, base.html)."""
    class Meta:
        model = User
        fields = ['css']


class AdresseForm(forms.ModelForm):
    """Adresse électronique du compte (facultative)."""
    class Meta:
        model = User
        fields = ['email']
        labels = {'email': "Adresse électronique"}
        help_texts = {'email': "Facultative. Elle figure dans les listes et les exports de "
                               "l'administration ; e-colle n'envoie pas de courriel."}


class MotDePasseForm(PasswordChangeForm):
    """Changement de mot de passe : le mot de passe actuel est exigé (point M8 de doc/securite.md),
    le nouveau est saisi deux fois et passe par les validateurs de AUTH_PASSWORD_VALIDATORS
    (longueur minimale PASSWORDMIN, règles PASSWORDSPEC, mots de passe courants…)."""

    error_messages = {
        **PasswordChangeForm.error_messages,
        'password_incorrect': "Le mot de passe actuel est incorrect.",
        'password_mismatch': "Les deux saisies du nouveau mot de passe sont différentes.",
    }

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields['old_password'].label = "Mot de passe actuel"
        self.fields['old_password'].widget.attrs.pop('autofocus', None)
        self.fields['new_password1'].label = "Nouveau mot de passe"
        self.fields['new_password1'].help_text = ""  # règles affichées par la page (regles_mot_de_passe)
        self.fields['new_password2'].label = "Confirmation du nouveau mot de passe"
        self.fields['new_password2'].help_text = ""


def regles_mot_de_passe():
    """Règles de mot de passe du site, pour les afficher (et les vérifier en direct dans le
    navigateur, public/javascript/compte.js) : liste de (code, minimum, texte). La validation qui
    compte reste celle du serveur (AUTH_PASSWORD_VALIDATORS)."""
    from ecolle.settings import PASSWORDMIN, PASSWORDSPEC
    regles = [('longueur', PASSWORDMIN, "au moins {} caractères".format(PASSWORDMIN))]
    if PASSWORDSPEC:
        for code, minimum, singulier, pluriel in zip(
                ('minuscules', 'majuscules', 'chiffres', 'ponctuation'), PASSWORDSPEC,
                ("lettre minuscule", "lettre majuscule", "chiffre", "signe de ponctuation"),
                ("lettres minuscules", "lettres majuscules", "chiffres", "signes de ponctuation")):
            if minimum:
                regles.append((code, minimum, "au moins {} {}".format(minimum, singulier if minimum == 1 else pluriel)))
    regles.append(('lettres', 0, "pas uniquement des chiffres"))
    return regles


class RangsForm(forms.Form):
    """Rang des élèves affiché ou masqué, pour chaque enseignement (classe × matière) du professeur :
    un champ « rang_<pk de Prof> » valant « afficher » ou « masquer » (bascule dans la page)."""
    CHOIX = (('afficher', "Afficher"), ('masquer', "Masquer"))

    def __init__(self, colleur, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.profs = list(Prof.objects.filter(colleur=colleur).select_related('classe', 'matiere')
                          .order_by('classe__nom', 'matiere__nom', 'matiere__pk'))
        for prof in self.profs:
            self.fields['rang_{}'.format(prof.pk)] = forms.ChoiceField(
                label="{} · {}{}".format(prof.classe.nom, prof.matiere.nom_affiche,
                                         " (LV{})".format(prof.matiere.lv) if prof.matiere.lv else ""),
                choices=self.CHOIX,
                widget=forms.RadioSelect, initial='masquer' if prof.cacherang else 'afficher')

    def save(self):
        """Enregistre et renvoie la liste des changements, en clair (pour les notifications)."""
        changements = []
        for prof in self.profs:
            champ = 'rang_{}'.format(prof.pk)
            masque = self.cleaned_data[champ] == 'masquer'
            if prof.cacherang != masque:
                Prof.objects.filter(pk=prof.pk).update(cacherang=masque)
                prof.cacherang = masque
                changements.append("Rang {} aux élèves : {}.".format("masqué" if masque else "affiché",
                                                                     self.fields[champ].label))
        return changements


class DroitsClasseForm(forms.Form):
    """Droits accordés par le professeur principal d'une classe aux autres professeurs actifs de
    cette classe : modifier les groupes de colle, modifier le colloscope, voir la page « Élèves »
    (résultats de chaque élève dans toutes les matières).

    Les droits sont stockés dans les rangées Prof (colleur × classe × matière) ; un colleur les a
    pour la classe dès qu'une de ses rangées les porte (colleur/views.py, modifgroupe et
    modifcolloscope ; Colleur.peut_voir_eleves). On donne donc la même valeur à toutes les rangées
    du colleur dans la classe. Les rangées du professeur principal (qui a tous les droits) et des
    comptes inactifs ne sont pas modifiées. Un droit de modification que l'administrateur
    n'autorise pas (Config.modif_prof_groupe, modif_prof_col) n'est ni affiché ni modifié ; celui
    de voir la page « Élèves » ne dépend que du professeur principal."""
    CHAMPS = {'groupe': 'modifgroupe', 'colloscope': 'modifcolloscope', 'eleves': 'voir_eleves'}
    OBJETS = {'groupe': "modifier les groupes de colle", 'colloscope': "modifier le colloscope",
              'eleves': "voir la page Élèves"}
    groupe = forms.ModelMultipleChoiceField(queryset=Colleur.objects.none(), required=False,
                                            widget=forms.CheckboxSelectMultiple)
    colloscope = forms.ModelMultipleChoiceField(queryset=Colleur.objects.none(), required=False,
                                                widget=forms.CheckboxSelectMultiple)
    eleves = forms.ModelMultipleChoiceField(queryset=Colleur.objects.none(), required=False,
                                            widget=forms.CheckboxSelectMultiple)

    def __init__(self, classe, config, *args, **kwargs):
        kwargs.setdefault('auto_id', 'droits{}_%s'.format(classe.pk))
        super().__init__(*args, **kwargs)
        self.classe = classe
        self.droits = [nom for nom, permis in (('groupe', config.modif_prof_groupe),
                                               ('colloscope', config.modif_prof_col), ('eleves', True)) if permis]
        collegues = {}
        profs = (Prof.objects.filter(classe=classe, colleur__user__is_active=True)
                 .exclude(colleur=classe.profprincipal).select_related('colleur__user', 'matiere')
                 .order_by('colleur__user__last_name', 'colleur__user__first_name', 'matiere__nom'))
        for prof in profs:
            ligne = collegues.setdefault(prof.colleur_id, {'colleur': prof.colleur, 'matieres': [],
                                                           **{nom: False for nom in self.CHAMPS}})
            ligne['matieres'].append(prof.matiere)
            for nom, champ in self.CHAMPS.items():
                ligne[nom] |= getattr(prof, champ)
        self.collegues = list(collegues.values())
        for nom in self.CHAMPS:
            self.fields[nom].queryset = Colleur.objects.filter(pk__in=list(collegues))
            self.fields[nom].initial = [ligne['colleur'].pk for ligne in self.collegues if ligne[nom]]

    def lignes(self):
        """Pour le gabarit : un dictionnaire par collègue (colleur, matières, et pour chaque droit
        permis, l'état de sa case : valeurs envoyées si le formulaire a été soumis, sinon base)."""
        coches = {nom: {str(pk) for pk in (self[nom].value() or [])} for nom in self.droits}
        return [dict(ligne, coches=[(nom, str(ligne['colleur'].pk) in coches[nom]) for nom in self.droits])
                for ligne in self.collegues]

    def save(self):
        """Enregistre et renvoie la liste des changements, en clair (pour les notifications)."""
        changements = []
        for ligne in self.collegues:
            colleur = ligne['colleur']
            valeurs = {nom: colleur in self.cleaned_data[nom] for nom in self.droits}
            if valeurs:
                Prof.objects.filter(classe=self.classe, colleur=colleur).update(
                    **{self.CHAMPS[nom]: valeur for nom, valeur in valeurs.items()})
            for nom, valeur in valeurs.items():
                if valeur != ligne[nom]:
                    changements.append("{} {} {} de {}.".format(
                        colleur, "peut désormais" if valeur else "ne peut plus", self.OBJETS[nom], self.classe.nom))
        return changements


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
