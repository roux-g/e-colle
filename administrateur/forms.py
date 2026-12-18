#-*- coding: utf-8 -*-
from django import forms
from accueil.widgets import EditeurRiche, ChampSuggestions, ChoixCouleur, MenuCases
from accueil.models import Classe, Matiere, Etablissement, Semaine, Colleur, Eleve, JourFerie, User, Prof, Config,  Note,  Colle, RestrictedImageField, Information
from django.core.exceptions import ValidationError, NON_FIELD_ERRORS
from django.utils.formats import date_format
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Q
from ecolle.settings import MEDIA_ROOT
from difflib import SequenceMatcher
from os import path, remove
from datetime import date, timedelta
import re
from unidecode import unidecode
from zipfile import ZipFile
from django.core.files.base import ContentFile
from io import BytesIO
from PIL import Image as PILImage


class ConfigForm(forms.ModelForm):
    """Configuration du site (page « Configuration » de l'administrateur). Libellés et aides
    précisés ici, pas dans le modèle : sans migration."""
    class Meta:
        model = Config
        fields=['nom_etablissement','app_mobile','modif_secret_col','modif_secret_groupe','modif_prof_col','default_modif_col',\
        'modif_prof_groupe','default_modif_groupe','message_eleves','mathjax','ects','ects_modif','nom_adresse_etablissement','ville','academie']
        labels = {
            "modif_prof_col": "Les enseignants peuvent modifier le colloscope",
            "default_modif_col": "Droit accordé d'office à chaque nouvel enseignant d'une classe",
            "modif_prof_groupe": "Les enseignants peuvent modifier les groupes de colle",
            "default_modif_groupe": "Droit accordé d'office à chaque nouvel enseignant d'une classe",
            "modif_secret_col": "Le secrétariat peut modifier le colloscope",
            "modif_secret_groupe": "Le secrétariat peut modifier les groupes de colle",
            "message_eleves": "Les élèves peuvent écrire aux colleurs (pas seulement leur répondre)",
            "mathjax": "Mise en forme des formules mathématiques (LaTeX)",
            "app_mobile": "Autoriser l'application mobile",
            "ects": "Gestion des fiches de crédits ECTS",
            "ects_modif": "Modification des matières et coefficients ECTS",
            "nom_adresse_etablissement": "Nom complet et adresse de l'établissement",
        }
        help_texts = {
            "nom_etablissement": "Nom court, repris en tête des documents PDF et dans l'application mobile.",
            "default_modif_col": "Sinon, le droit se donne enseignant par enseignant (page « Professeurs »).",
            "default_modif_groupe": "Sinon, le droit se donne enseignant par enseignant (page « Professeurs »).",
            "mathjax": "Formules écrites entre $ … $ dans les programmes, les commentaires des notes et les devoirs.",
            "nom_adresse_etablissement": "Sur plusieurs lignes, tel qu'il doit figurer sur les fiches.",
            "ville": "Pour la mention « Fait à … » des attestations.",
            "academie": "Pour la signature du recteur sur les attestations.",
        }
        widgets = {"nom_adresse_etablissement": forms.Textarea(attrs={"rows": 3})}


class InformationForm(forms.ModelForm):
    class Meta:
        model = Information
        fields = ["destinataire","message"]
        labels = {"destinataire": "Destinataires", "message": "Message"}
        widgets = {"message": EditeurRiche(barre="complete")}

    def clean(self):
        donnees = super().clean()
        query = Information.objects.filter(expediteur = self.instance.expediteur, destinataire = donnees.get('destinataire'))
        if self.instance.pk:
            query = query.exclude(pk = self.instance.pk)
        if query.exists():
            self.add_error('destinataire', "Il y a déjà une information pour ces destinataires : modifiez-la ou supprimez-la.")
        return donnees


class AdminConnexionForm(forms.Form):
    username = forms.CharField(label="identifiant")
    password = forms.CharField(label="Mot de passe",widget=forms.PasswordInput)


def libelle_matiere(matiere):
    """« Anglais (LV1, 20 min) » : libellé d'une matière dans les listes de choix."""
    precisions = (["LV{}".format(matiere.lv)] if matiere.lv else []) + ["{} min".format(matiere.temps)]
    return "{} ({})".format(matiere.nom_affiche, ", ".join(precisions))


def _comparable(nom):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", unidecode(nom or "").lower()).split())


def noms_proches(a, b):
    """Deux noms de matières qui se ressemblent à plus de 90 % (accents, casse et ponctuation
    ignorés) : « Mathématiques » et « Mathematiques », « S.V.T. » et « SVT »."""
    a, b = _comparable(a), _comparable(b)
    return a == b or SequenceMatcher(None, a, b).ratio() > 0.9


def _distance(a, b):
    """Nombre minimal de lettres à ajouter, retirer, remplacer ou intervertir (deux voisines) pour
    passer de `a` à `b` (distance de Damerau-Levenshtein restreinte)."""
    precedente, ligne = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        avant, precedente, ligne = precedente, ligne, [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            ligne[j] = min(precedente[j] + 1, ligne[j - 1] + 1, precedente[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                ligne[j] = min(ligne[j], avant[j - 2] + 1)
    return ligne[-1]


def faute_de_frappe_probable(a, b):
    """Deux noms de matières différents (casse ignorée) mais si proches qu'il s'agit sans doute de la
    même matière mal saisie : `noms_proches` (accents, ponctuation : « S.V.T. » et « SVT »), ou une
    lettre de différence (ajoutée, retirée, remplacée ou deux lettres interverties : « Physique » et
    « Phyisque ») dès 4 lettres, deux dès 8 lettres."""
    if a.lower() == b.lower():
        return False
    if noms_proches(a, b):
        return True
    a, b = _comparable(a).replace(" ", ""), _comparable(b).replace(" ", "")  # « S.V.T. » → « svt »
    if a == b:
        return True
    longueur = min(len(a), len(b))
    tolerance = 2 if longueur >= 8 else 1 if longueur >= 4 else 0
    return tolerance > 0 and abs(len(a) - len(b)) <= tolerance and _distance(a, b) <= tolerance


def noms_existants():
    """Noms des matières existantes, sans doublon (casse ignorée : celui de la plus ancienne
    matière), par ordre alphabétique."""
    noms = {}
    for nom in Matiere.objects.order_by('pk').values_list('nom', flat=True):
        noms.setdefault(nom.lower(), nom)
    return sorted(noms.values(), key=_comparable)


def matieres_proches(matieres):
    """{pk: [noms]} : pour chaque matière, les noms des autres matières très semblables sans être
    identiques une fois mis en minuscules (`faute_de_frappe_probable` : « Mathématiques » et
    « Mathematiques », « Physique » et « Phyisque ») : probable faute de frappe, puisque le nom
    sert à regrouper les heures d'une même matière."""
    matieres = list(matieres)
    proches = {}
    for m in matieres:
        noms = []
        for o in matieres:
            if faute_de_frappe_probable(o.nom, m.nom) and o.nom_affiche not in noms:
                noms.append(o.nom_affiche)
        if noms:
            proches[m.pk] = noms
    return proches


def etiquettes_matieres(matieres):
    """[(matière, libellé)] pour afficher les matières d'une classe ou d'un colleur : le nom
    affiché, suivi de la durée quand une autre matière de la liste porte (presque) le même nom avec
    une autre durée (« Mathématiques (20 min) », « Mathématiques (30 min) »)."""
    matieres = list(matieres)
    etiquettes = []
    for m in matieres:
        homonyme = any(o.pk != m.pk and o.temps != m.temps and noms_proches(o.nom_affiche, m.nom_affiche) for o in matieres)
        etiquettes.append((m, "{} ({} min)".format(m.nom_affiche, m.temps) if homonyme else m.nom_affiche))
    return etiquettes


class ClasseForm(forms.ModelForm):
    """Ajout ou modification d'une classe. À l'ajout, la case `gabarit` permet de reprendre les
    matières et les options d'une classe existante (`modele`) au lieu de les choisir."""
    gabarit = forms.BooleanField(label="Mêmes matières qu'une autre classe", required=False)
    modele = forms.ModelChoiceField(label="Classe modèle", queryset=Classe.objects.order_by('annee', 'nom'), required=False)

    class Meta:
        model = Classe
        fields = ['nom', 'annee', 'gabarit', 'modele', 'matieres', 'option1', 'option2']
        labels = {'nom': "Nom", 'annee': "Année", 'matieres': "Matières", 'option1': "Option 1", 'option2': "Option 2"}
        widgets = {'matieres': MenuCases(vide="Aucune matière")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk or not Classe.objects.exists():
            del self.fields['gabarit'], self.fields['modele']
        self.fields['nom'].widget.attrs['autocomplete'] = 'off'
        self.fields['matieres'].queryset = Matiere.objects.order_by('nom', 'lv', 'temps')
        self.fields['matieres'].label_from_instance = libelle_matiere
        for champ in ('option1', 'option2'):
            self.fields[champ].queryset = Matiere.objects.filter(lv=0).order_by('nom', 'temps')
            self.fields[champ].empty_label = "Aucune"
            self.fields[champ].label_from_instance = libelle_matiere

    def clean_matieres(self):
        """Pour une classe existante : on ne retire pas une matière qui a des notes ou des colles
        dans cette classe."""
        matieres = self.cleaned_data['matieres']
        if not self.instance.pk:
            return matieres
        gardees = {x.pk for x in matieres}
        for modele, filtre, quoi in ((Note, {'classe': self.instance}, "des notes"),
                                     (Colle, {'creneau__classe': self.instance}, "des colles")):
            utilisees = set(modele.objects.filter(**filtre).values_list('matiere__pk', flat=True).distinct())
            retirees = Matiere.objects.filter(pk__in=utilisees - gardees)
            if retirees:
                raise ValidationError("Impossible de retirer {} : {} dans cette classe.".format(
                    ", ".join(sorted(libelle_matiere(m) for m in retirees)),
                    ("cette matière a " if len(retirees) == 1 else "ces matières ont ") + quoi))
        return matieres

    def clean(self):
        donnees = super().clean()
        if donnees.get('gabarit'):
            if not donnees.get('modele'):
                self.add_error('modele', "Choisissez la classe dont reprendre les matières.")
            return donnees
        matieres = donnees.get('matieres')
        if matieres is not None:
            for champ in ('option1', 'option2'):
                if donnees.get(champ) and donnees[champ] not in matieres:
                    self.add_error(champ, "Cette option doit faire partie des matières de la classe.")
        return donnees

    def save(self, commit=True):
        modele = self.cleaned_data.get('modele') if self.cleaned_data.get('gabarit') else None
        if modele is None:
            return super().save(commit)
        with transaction.atomic():
            classe = Classe.objects.create(nom=self.cleaned_data['nom'], annee=self.cleaned_data['annee'],
                                           option1=modele.option1, option2=modele.option2)
            classe.matieres.set(modele.matieres.all())
        self.instance = classe
        return classe


class MatiereForm(forms.ModelForm):
    class Meta:
        model = Matiere
        fields = ['nom', 'lv', 'temps', 'couleur', 'planche']
        labels = {'nom': "Nom", 'lv': "Langue vivante", 'temps': "Durée de colle par élève",
                  'couleur': "Couleur", 'planche': "Planches"}
        help_texts = {
            'temps': "20 min : colles par groupes de trois élèves ; autre durée : colles élève par élève.",
            'planche': "Les colleurs peuvent proposer des planches (créneaux auxquels les élèves s'inscrivent).",
        }
        widgets = {'couleur': ChoixCouleur, 'nom': ChampSuggestions(attrs={'autocomplete': 'off'})}
        error_messages = {NON_FIELD_ERRORS: {
            'unique_together': "Cette matière existe déjà (même nom, même langue et même durée)."}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # noms déjà utilisés, proposés à la frappe : reprendre une matière existante (avec une
        # autre durée ou langue) sans faute de frappe
        self.fields['nom'].widget.suggestions = noms_existants()

    def save(self, commit=True):
        matiere = super().save(commit=False)
        # libellé technique de la version d'origine (« Physique(20min) »), plus affiché
        matiere.nomcomplet = str(matiere)[:Matiere._meta.get_field('nomcomplet').max_length]
        if commit:
            matiere.save()
        return matiere


class EtabForm(forms.ModelForm):
    class Meta:
        model = Etablissement
        fields = ['nom']
        labels = {'nom': "Nom"}
        widgets = {'nom': forms.TextInput(attrs={'autocomplete': 'off', 'placeholder': "ex. Lycée Fermat, Toulouse"})}
        error_messages = {'nom': {'unique': "Cet établissement existe déjà."}}


class SemaineForm(forms.Form):
    """Ajout ou modification d'une semaine de colle. Formulaire simple (pas ModelForm) : le
    modèle limite les numéros à 36 (choix), alors que la génération en crée jusqu'à 40."""
    numero = forms.IntegerField(label="Numéro", min_value=1, max_value=52)
    lundi = forms.DateField(label="Lundi", widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                            help_text="Premier jour de la semaine (un lundi).")

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance or Semaine()
        if instance is not None:
            kwargs.setdefault('initial', {'numero': instance.numero, 'lundi': instance.lundi})
        super().__init__(*args, **kwargs)

    def clean_numero(self):
        numero = self.cleaned_data['numero']
        if Semaine.objects.filter(numero=numero).exclude(pk=self.instance.pk).exists():
            raise ValidationError("La semaine n°{} existe déjà.".format(numero))
        return numero

    def clean_lundi(self):
        lundi = self.cleaned_data['lundi']
        if lundi.weekday():
            raise ValidationError("Le {} n'est pas un lundi.".format(lundi.strftime('%d/%m/%Y')))
        if Semaine.objects.filter(lundi=lundi).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Une semaine commence déjà ce lundi.")
        return lundi

    def save(self):
        self.instance.numero = self.cleaned_data['numero']
        self.instance.lundi = self.cleaned_data['lundi']
        self.instance.save()
        return self.instance


class SemestreForm(forms.Form):
    semestre = forms.TypedChoiceField(label="Première semaine du second semestre", coerce=int, empty_value=0,
                                      required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['semestre'].choices = [(0, "Pas de second semestre")] + [
            (s.numero, "S{} · semaine du {}".format(s.numero, date_format(s.lundi, "j F Y")))
            for s in Semaine.objects.order_by('numero')]

    def save(self):
        Config.objects.all().update(semestre2=self.cleaned_data['semestre'] or 0)


def lundi_de(jour):
    return jour - timedelta(days=jour.weekday())


class GenereSemainesForm(forms.Form):
    """Génération de toutes les semaines de colle de l'année : première semaine, nombre de
    semaines de colle et semaines de vacances (cochées dans la liste des lundis qui suivent)."""
    NB_LUNDIS = 60  # lundis proposés après la première semaine (vacances)
    premiere_semaine = forms.DateField(label="Première semaine de colle", widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                                       help_text="N'importe quel jour de la semaine : on retient son lundi.")
    nb_semaines = forms.IntegerField(label="Nombre de semaines de colle", min_value=1, max_value=40,
                                     widget=forms.NumberInput(attrs={'class': 'ec-champ-court'}))
    vacances = forms.MultipleChoiceField(label="Semaines sans colle (vacances)", required=False,
                                         widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lundis = []
        premiere = self['premiere_semaine'].value()
        try:
            premiere = premiere if isinstance(premiere, date) else date.fromisoformat(premiere)
        except (TypeError, ValueError):
            premiere = None
        if premiere is not None:
            premiere = lundi_de(premiere)
            self.lundis = [premiere + timedelta(days=7 * i) for i in range(self.NB_LUNDIS)]
        self.fields['vacances'].choices = [(l.isoformat(), l.isoformat()) for l in self.lundis]

    def apercu(self):
        """Pour l'aperçu de la page : chaque lundi depuis la première semaine jusqu'à la dernière
        semaine de colle (plus deux après), avec le numéro de la semaine de colle ou None (vacances
        cochées, ou après la fin), et un résumé."""
        try:
            nombre = max(0, min(int(self['nb_semaines'].value()), 40))
        except (TypeError, ValueError):
            nombre = 0
        vacances = set(self['vacances'].value() or [])
        lignes, numero, apres = [], 0, 0
        for lundi in self.lundis:
            if numero >= nombre:
                if apres >= 2:
                    break
                apres += 1
            vacance = lundi.isoformat() in vacances and numero < nombre
            if not vacance and numero < nombre:
                numero += 1
                lignes.append({'lundi': lundi, 'samedi': lundi + timedelta(days=5), 'numero': numero, 'vacances': False, 'apres': False})
            else:
                lignes.append({'lundi': lundi, 'samedi': lundi + timedelta(days=5), 'numero': None, 'vacances': vacance, 'apres': not vacance})
        colles = [ligne for ligne in lignes if ligne['numero']]
        return {'lignes': lignes, 'premiere': colles[0] if colles else None, 'derniere': colles[-1] if colles else None,
                'nb_vacances': sum(1 for ligne in lignes if ligne['vacances']), 'complet': numero == nombre and nombre > 0}

    def clean(self):
        donnees = super().clean()
        if donnees.get('premiere_semaine') and donnees.get('nb_semaines') and not self.apercu()['complet']:
            raise ValidationError("Trop de semaines de vacances cochées : le calendrier dépasse {} semaines.".format(self.NB_LUNDIS))
        return donnees

    def save(self):
        premiere = lundi_de(self.cleaned_data['premiere_semaine'])
        vacances = {date.fromisoformat(x) for x in self.cleaned_data['vacances']}
        semaines, lundi = [], premiere
        while len(semaines) < self.cleaned_data['nb_semaines']:
            if lundi not in vacances:
                semaines.append(Semaine(numero=len(semaines) + 1, lundi=lundi))
            lundi += timedelta(days=7)
        Semaine.objects.bulk_create(semaines)
        return semaines


class JourFerieForm(forms.ModelForm):
    class Meta:
        model = JourFerie
        fields=['date','nom']
        labels = {'nom': "Nom"}
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'nom': forms.TextInput(attrs={'placeholder': "ex. Toussaint", 'autocomplete': 'off'}),
        }
        error_messages = {'date': {'unique': "Ce jour est déjà dans la liste des jours fériés."}}

def nom_utilisateur(prenom, nom):
    """Identifiant proposé pour une personne : « prenom.nom » sans accents, ni espaces, ni apostrophes."""
    texte = "{}.{}".format(unidecode(prenom or "").lower().strip(), unidecode(nom or "").lower().strip())
    texte = re.sub(r"\s+", "-", texte)
    return re.sub(r"[^a-z0-9.@+_-]", "", texte)


def verifier_ine(numero):
    """Numéro INE : 11 caractères, 9 premiers chiffres, dernier une lettre majuscule."""
    if len(numero) != 11:
        raise ValidationError("Le numéro INE comporte 11 caractères.")
    if not numero[:9].isdigit():
        raise ValidationError("Les 9 premiers caractères du numéro INE sont des chiffres.")
    if not ("A" <= numero[-1] <= "Z"):
        raise ValidationError("Le dernier caractère du numéro INE est une lettre majuscule.")


def _verifier_mot_de_passe(form, mot_de_passe):
    """Règles de mot de passe du site (longueur minimale, PASSWORDSPEC…), comme à la page « Mon compte »."""
    utilisateur = User(first_name=form.cleaned_data.get('first_name', ""), last_name=form.cleaned_data.get('last_name', ""),
                       username=form.cleaned_data.get('username', ""), email=form.cleaned_data.get('email', ""))
    validate_password(mot_de_passe, utilisateur)


class CompteForm(forms.Form):
    """Champs communs aux comptes élève et colleur (ajout ou modification). `compte` : l'élève ou
    le colleur modifié, None pour un ajout (le mot de passe est alors obligatoire)."""
    last_name = forms.CharField(label="Nom", max_length=30)
    first_name = forms.CharField(label="Prénom", max_length=30)
    username = forms.CharField(label="Identifiant", max_length=150)
    password = forms.CharField(label="Mot de passe", max_length=128, required=False,
                               widget=forms.TextInput(attrs={'autocomplete': 'off', 'spellcheck': 'false'}))
    email = forms.EmailField(label="Adresse électronique", max_length=254, required=False)

    def __init__(self, *args, compte=None, **kwargs):
        self.compte = compte
        super().__init__(*args, **kwargs)
        if compte is None:
            self.fields['password'].required = True
        else:
            self.fields['password'].label = "Nouveau mot de passe"
            self.fields['password'].help_text = "Laisser vide pour ne pas le changer."
        for champ in ('last_name', 'first_name', 'username', 'email'):
            self.fields[champ].widget.attrs['autocomplete'] = 'off'

    def clean_username(self):
        identifiant = self.cleaned_data['username'].strip()
        deja = User.objects.filter(username=identifiant)
        if self.compte is not None:
            deja = deja.exclude(pk=self.compte.user.pk)
        if deja.exists():
            raise ValidationError("Cet identifiant est déjà pris.")
        return identifiant

    def clean(self):
        donnees = super().clean()
        if donnees.get('password'):
            try:
                _verifier_mot_de_passe(self, donnees['password'])
            except ValidationError as erreur:
                self.add_error('password', erreur)
        return donnees

    def enregistrer_utilisateur(self, user):
        user.last_name = self.cleaned_data['last_name'].lower()
        user.first_name = self.cleaned_data['first_name'].lower()
        user.username = self.cleaned_data['username']
        user.email = self.cleaned_data['email']
        if self.cleaned_data['password']:
            user.set_password(self.cleaned_data['password'])


class EleveForm(CompteForm):
    classe = forms.ModelChoiceField(label="Classe", queryset=Classe.objects.order_by('annee', 'nom'), empty_label=None)
    lv1 = forms.ModelChoiceField(label="LV1", queryset=Matiere.objects.filter(lv=1).order_by('nom'), empty_label="Aucune", required=False)
    lv2 = forms.ModelChoiceField(label="LV2", queryset=Matiere.objects.filter(lv=2).order_by('nom'), empty_label="Aucune", required=False)
    option = forms.ModelChoiceField(label="Option", queryset=Matiere.objects.filter(lv=0).order_by('nom'), empty_label="Aucune", required=False)
    cube = forms.BooleanField(label="Redoublant (2e année)", required=False)
    photo = RestrictedImageField(label="Photo", required=False, max_upload_size=5000000,
                                 help_text="JPG ou PNG, idéalement 300 × 400 pixels.")
    ddn = forms.DateField(label="Date de naissance", required=False, input_formats=['%Y-%m-%d', '%d/%m/%Y'],
                          widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    ldn = forms.CharField(label="Lieu de naissance", required=False, max_length=50)
    ine = forms.CharField(label="Numéro INE", required=False, max_length=11)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in ('lv1', 'lv2', 'option'):
            self.fields[champ].label_from_instance = libelle_matiere

    def clean_ine(self):
        numero = self.cleaned_data['ine'].strip()
        if numero:
            verifier_ine(numero)
        return numero

    def clean(self):
        donnees = super().clean()
        classe = donnees.get('classe')
        if classe is not None:
            matieres = set(classe.matieres.all())
            for champ in ('lv1', 'lv2'):
                if donnees.get(champ) and donnees[champ] not in matieres:
                    self.add_error(champ, "Cette langue n'est pas enseignée en {}.".format(classe.nom))
            if donnees.get('option') and donnees['option'] not in (classe.option1, classe.option2):
                self.add_error('option', "Ce n'est pas une option de {}.".format(classe.nom))
        return donnees

    def save(self):
        """Crée ou met à jour l'élève et son compte ; renvoie l'élève."""
        d = self.cleaned_data
        eleve = self.compte or Eleve()
        user = eleve.user if self.compte else User()
        if self.compte and eleve.classe_id != d['classe'].pk:
            # changement de classe : l'élève quitte ses groupes, effacés s'ils deviennent vides
            groupes = [g for g in (eleve.groupe, eleve.groupe2) if g is not None]
            eleve.groupe = eleve.groupe2 = None
            eleve.save()
            for groupe in groupes:
                if not Eleve.objects.filter(Q(groupe=groupe) | Q(groupe2=groupe)).exists():
                    try:
                        with transaction.atomic():
                            groupe.delete()
                    except Exception:
                        pass
        eleve.classe = d['classe']
        eleve.lv1, eleve.lv2, eleve.option = d['lv1'], d['lv2'], d['option']
        eleve.cube = d['cube'] and d['classe'].annee == 2
        eleve.ddn, eleve.ldn, eleve.ine = d['ddn'], d['ldn'], d['ine'] or None
        if d['photo'] is not None:  # nouvelle photo, ou case « effacer » cochée (False)
            if eleve.photo:
                ancienne = path.join(MEDIA_ROOT, eleve.photo.name)
                if path.isfile(ancienne):
                    remove(ancienne)
            eleve.photo = d['photo'] or None
        eleve.save()
        self.enregistrer_utilisateur(user)
        user.eleve = eleve
        user.save()
        return eleve


class ColleurForm(CompteForm):
    grade = forms.TypedChoiceField(label="Grade", choices=Colleur.LISTE_GRADES, coerce=int, initial=3)
    etablissement = forms.ModelChoiceField(label="Établissement", queryset=Etablissement.objects.order_by('nom'),
                                           empty_label="Non renseigné", required=False)
    is_active = forms.BooleanField(label="Compte actif", required=False, initial=True,
                                   help_text="Un compte inactif ne peut plus se connecter.")
    matiere = forms.ModelMultipleChoiceField(label="Matières", queryset=Matiere.objects.order_by('nom', 'lv', 'temps'),
                                             required=False, widget=MenuCases(vide="Aucune matière"))
    classe = forms.ModelMultipleChoiceField(label="Classes", queryset=Classe.objects.order_by('annee', 'nom'),
                                            required=False, widget=MenuCases(vide="Aucune classe"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['matiere'].label_from_instance = libelle_matiere

    def save(self):
        d = self.cleaned_data
        colleur = self.compte or Colleur()
        user = colleur.user if self.compte else User()
        colleur.grade, colleur.etablissement = d['grade'], d['etablissement']
        colleur.save()
        colleur.matieres.set(d['matiere'])
        colleur.classes.set(d['classe'])
        self.enregistrer_utilisateur(user)
        user.is_active = d['is_active']
        user.colleur = colleur
        user.save()
        return colleur


class ComptesFormSet(forms.BaseFormSet):
    """Plusieurs comptes (élèves ou colleurs) ajoutés ou modifiés d'un coup. `comptes` : les
    élèves ou colleurs modifiés (dans l'ordre des formulaires) ; vide pour un ajout."""

    def __init__(self, *args, comptes=(), **kwargs):
        self.comptes = list(comptes)
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs['compte'] = self.comptes[index] if index is not None and index < len(self.comptes) else None
        return kwargs

    def clean(self):
        if any(self.errors):
            return
        identifiants = [form.cleaned_data['username'] for form in self.forms if form.cleaned_data]
        doublons = sorted({x for x in identifiants if identifiants.count(x) > 1})
        if doublons:
            raise ValidationError("Le même identifiant est donné à plusieurs personnes : {}.".format(", ".join(doublons)))

    def save(self):
        with transaction.atomic():
            return [form.save() for form in self.forms]


def comptes_formset(formulaire):
    return forms.formset_factory(formulaire, formset=ComptesFormSet, extra=0)


class ProfForm(forms.Form):
    """Professeurs d'une classe : pour chaque matière de la classe, les colleurs (actifs, de cette
    matière et de cette classe) qui en sont professeurs, et le professeur principal."""
    def __init__(self, classe, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.classe = classe
        for matiere in classe.matieres.order_by('nom', 'lv', 'temps'):
            query = Colleur.objects.filter(matieres=matiere, classes=classe, user__is_active=True).select_related('user').order_by('user__last_name', 'user__first_name')
            self.fields[str(matiere.pk)] = forms.ModelMultipleChoiceField(label=libelle_matiere(matiere), queryset=query, required=False,
                                                                         widget=forms.CheckboxSelectMultiple)
            self.fields[str(matiere.pk)].matiere = matiere
        query2 = Colleur.objects.filter(classes=classe, user__is_active=True).select_related('user').order_by('user__last_name', 'user__first_name')
        self.fields['profprincipal'] = forms.ModelChoiceField(label="Professeur principal", queryset=query2, required=False,
                                                              empty_label="Aucun", help_text="Choisi parmi les professeurs cochés.")

    def clean(self):
        """Vérifie que le prof principal est bien choisi parmi les profs de la classe"""
        profprinc = self.cleaned_data.get('profprincipal')
        if profprinc is not None and profprinc not in [colleur for matiere in self.classe.matieres.all() for colleur in self.cleaned_data.get(str(matiere.pk), [])]:
            self.add_error('profprincipal', "Le professeur principal doit faire partie des professeurs cochés.")

    def save(self):
        """Sauvegarde en base de données les données du formulaire"""
        for matiere in self.classe.matieres.all():  # on efface les profs correspondants à la classe courante pour lesquels les colleurs ne sont plus prof
            Prof.objects.filter(classe=self.classe,matiere=matiere).exclude(colleur__in=self.cleaned_data[str(matiere.pk)]).delete() 
        matieres_avec_prof=[(matiere,colleur) for matiere in self.classe.matieres.all() for colleur in self.cleaned_data[str(matiere.pk)]] # liste des matieres/colleur
        # on crée / met à jour les nouvelles entités profs
        config=Config.objects.get_config()
        for matiere, colleur in matieres_avec_prof:
            if not Prof.objects.filter(classe=self.classe,matiere=matiere,colleur=colleur).exists():
                Prof.objects.create(classe=self.classe,matiere=matiere,modifgroupe=config.default_modif_groupe,modifcolloscope=config.default_modif_col,colleur=colleur)
        # mise à jour du prof principal
        if self.cleaned_data['profprincipal']:
            self.classe.profprincipal=self.cleaned_data['profprincipal']
        else:
            self.classe.profprincipal = None
        self.classe.save()

class PhotoImportForm(forms.Form):
    """Import des photos des élèves d'une classe : archive zip de fichiers NOM_Prenom.jpg (ou .png)."""
    EXTENSIONS = ("png", "jpg", "jpeg")
    fichier = forms.FileField(label="Archive zip des photos", help_text=(
        "Une photo par élève, nommée NOM_Prénom.jpg (ou .jpeg, .png), accents permis. La photo "
        "d'un élève qui en a déjà une est remplacée."), widget=forms.ClearableFileInput(attrs={'accept': '.zip'}))

    def __init__(self, classe, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.classe = classe
        self.eleves_non_reconnus = []

    def clean_fichier(self):
        fichier = self.cleaned_data['fichier']
        if not fichier.name.lower().endswith(".zip"):
            raise ValidationError("Il faut déposer une archive zip (extension .zip).")
        try:
            with ZipFile(fichier) as archive:
                archive.namelist()
        except Exception:
            raise ValidationError("Ce fichier n'est pas une archive zip lisible.")
        fichier.seek(0)
        return fichier

    def save(self):
        """Enregistre les photos reconnues ; renvoie leur nombre (noms non reconnus dans
        self.eleves_non_reconnus)."""
        self.eleves_non_reconnus = []
        eleves = {(unidecode(eleve.user.last_name.lower()), unidecode(eleve.user.first_name.lower())): eleve
                  for eleve in Eleve.objects.filter(classe=self.classe).select_related('user')}
        nombre = 0
        with ZipFile(self.cleaned_data['fichier'], 'r') as archive:
            for nomfichier in archive.namelist():
                base = path.basename(nomfichier)
                if not base or base.startswith(".") or "." not in base:  # dossiers, fichiers cachés
                    continue
                nom, extension = base.rsplit(".", 1)
                if extension.lower() not in self.EXTENSIONS:
                    self.eleves_non_reconnus.append(base)
                    continue
                cle = tuple(unidecode(nom).lower().split("_", 1))
                eleve = eleves.get(cle)
                if eleve is None:
                    self.eleves_non_reconnus.append(base)
                    continue
                contenu = archive.read(nomfichier)
                try:
                    with PILImage.open(BytesIO(contenu)) as image:
                        image.verify()
                except Exception:
                    self.eleves_non_reconnus.append(base + " (pas une image lisible)")
                    continue
                if eleve.photo:
                    ancienne = path.join(MEDIA_ROOT, eleve.photo.name)
                    if path.isfile(ancienne):
                        remove(ancienne)
                eleve.photo.save(eleve.update_photo(base), ContentFile(contenu), save=False)
                eleve.save()
                nombre += 1
        return nombre
