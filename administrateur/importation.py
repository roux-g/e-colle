"""Import d'élèves ou de colleurs depuis un fichier CSV ou Excel, avec aperçu (lot 5c).

1. Dépôt du fichier (et des valeurs par défaut : classe, matière) : il est lu
   (`accueil.exports.lire_tableau`) et gardé en session.
2. Aperçu : chaque information (nom, prénom, classe…) est associée à une colonne du fichier,
   devinée d'après les en-têtes et modifiable ; le tableau montre ce qui sera créé, ligne par ligne,
   avec les erreurs (classe inconnue, identifiant déjà pris, mot de passe trop faible…). Deux
   issues : créer directement les comptes valides (il faut alors des mots de passe dans le
   fichier), ou ouvrir la page d'ajout pré-remplie pour retoucher (elle sait générer identifiants et
   mots de passe).

Gabarits : administrateur/import_depot.html, import_apercu.html (+ partials/import_tableau.html).
"""
import re
from datetime import datetime

from django import forms
from django.contrib import messages
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
from unidecode import unidecode

from accueil.exports import lire_tableau
from accueil.htmx import rendre
from accueil.models import Classe, Colleur, Eleve, Matiere, User
from administrateur.forms import libelle_matiere, nom_utilisateur, verifier_ine

MAX_LIGNES = 2000


def normaliser(texte):
    """« Prénom de l'élève » → « prenom de l eleve » : pour comparer des en-têtes ou des noms."""
    texte = unidecode(str(texte or "")).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texte).split())


class Type:
    """Ce qui change entre l'import d'élèves et celui de colleurs (à surcharger)."""
    cle = ""                 # « eleves » : clé de session, adresses
    nom, noms = "", ""       # « élève », « élèves »
    champs = []              # (clé, libellé, en-têtes reconnus)
    url_depot = url_apercu = url_liste = url_ajout = ""
    session_ajout = ""       # clé de session des valeurs passées à la page d'ajout

    def formulaire_depot(self, *args, **kwargs):
        raise NotImplementedError

    def analyser(self, lignes, colonnes, defauts):
        raise NotImplementedError

    def creer(self, ligne):
        raise NotImplementedError

    def initial(self, ligne):
        raise NotImplementedError


class FormulaireDepot(forms.Form):
    fichier = forms.FileField(label="Fichier", help_text=(
        "Classeur Excel (.xlsx) ou fichier CSV (séparateur « ; » ou « , »), avec une ligne d'en-têtes "
        "(Nom, Prénom, Classe…)."), widget=forms.ClearableFileInput(attrs={'accept': '.csv,.txt,.xlsx'}))

    def clean_fichier(self):
        fichier = self.cleaned_data['fichier']
        try:
            self.lignes = lire_tableau(fichier)
        except Exception:
            raise ValidationError("Fichier illisible : déposez un classeur Excel (.xlsx) ou un fichier CSV.")
        if len(self.lignes) < 2:
            raise ValidationError("Le fichier ne contient aucune ligne sous la ligne d'en-têtes.")
        if len(self.lignes) > MAX_LIGNES + 1:
            raise ValidationError("Le fichier contient plus de {} lignes.".format(MAX_LIGNES))
        return fichier


class DepotEleves(FormulaireDepot):
    classe = forms.ModelChoiceField(label="Classe par défaut", queryset=Classe.objects.order_by('annee', 'nom'),
                                    empty_label="Aucune", required=False,
                                    help_text="Pour les lignes sans classe (ou si le fichier n'a pas de colonne Classe).")


class DepotColleurs(FormulaireDepot):
    matiere = forms.ModelChoiceField(label="Matière par défaut", queryset=Matiere.objects.order_by('nom', 'lv', 'temps'),
                                     empty_label="Aucune", required=False,
                                     help_text="Pour les lignes sans matière.")
    classe = forms.ModelChoiceField(label="Classe par défaut", queryset=Classe.objects.order_by('annee', 'nom'),
                                    empty_label="Aucune", required=False, help_text="Pour les lignes sans classe.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['matiere'].label_from_instance = libelle_matiere


def deviner_colonnes(champs, entetes):
    """Colonne du fichier proposée pour chaque information, d'après les en-têtes."""
    normalises = [normaliser(e) for e in entetes]
    colonnes = {}
    for cle, _, reconnus in champs:
        for i, entete in enumerate(normalises):
            if i not in colonnes.values() and entete in reconnus:
                colonnes[cle] = i
                break
    return colonnes


class FormulaireColonnes(forms.Form):
    """Une liste par information : la colonne du fichier qui la contient (ou aucune)."""

    def __init__(self, type_, entetes, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choix = [("", "— aucune —")] + [(str(i), entete or "colonne {}".format(i + 1)) for i, entete in enumerate(entetes)]
        for cle, libelle, _ in type_.champs:
            self.fields[cle] = forms.TypedChoiceField(label=libelle, choices=choix, coerce=int, empty_value=None,
                                                      required=False)

    def colonnes(self):
        if self.is_bound and self.is_valid():
            return {cle: valeur for cle, valeur in self.cleaned_data.items() if valeur is not None}
        return {cle: valeur for cle, valeur in self.initial.items() if valeur is not None}


# ---------- analyse des lignes (commun) ----------

class Ligne:
    """Une ligne du fichier analysée : valeurs retenues, erreurs (la ligne ne sera pas créée) et
    remarques (informations ignorées)."""

    def __init__(self, numero):
        self.numero = numero
        self.valeurs = {}
        self.erreurs = []
        self.remarques = []

    @property
    def valide(self):
        return not self.erreurs


def _cellule(ligne, colonnes, cle):
    i = colonnes.get(cle)
    if i is None or i >= len(ligne):
        return ""
    return ligne[i].strip()


def _identite(resultat, cellules, identifiants_pris, identifiants_fichier, colonnes):
    """Nom, prénom, identifiant (créé si absent), adresse et mot de passe d'une ligne."""
    nom, prenom = cellules('nom'), cellules('prenom')
    if not nom or not prenom:
        resultat.erreurs.append("nom ou prénom manquant")
    identifiant = cellules('identifiant')
    if not identifiant and nom and prenom:
        base = identifiant = nom_utilisateur(prenom, nom)
        suffixe = 2
        while identifiant in identifiants_pris or identifiant in identifiants_fichier:
            identifiant = "{}{}".format(base, suffixe)
            suffixe += 1
        if 'identifiant' in colonnes:  # sinon, tous les identifiants sont créés : inutile de le répéter
            resultat.remarques.append("identifiant créé")
    elif identifiant in identifiants_pris:
        resultat.erreurs.append("identifiant « {} » déjà pris".format(identifiant))
    elif identifiant in identifiants_fichier:
        resultat.erreurs.append("identifiant « {} » en double dans le fichier".format(identifiant))
    if identifiant:
        identifiants_fichier.add(identifiant)
    email = cellules('email')
    if email:
        try:
            validate_email(email)
        except ValidationError:
            resultat.erreurs.append("adresse électronique invalide")
    mot_de_passe = cellules('motdepasse') if 'motdepasse' in colonnes else ""
    if mot_de_passe:
        try:
            validate_password(mot_de_passe, User(first_name=prenom, last_name=nom, username=identifiant, email=email))
        except ValidationError as erreur:
            resultat.erreurs.append("mot de passe refusé : " + " ".join(erreur.messages).rstrip("."))
    resultat.valeurs.update(nom=nom, prenom=prenom, identifiant=identifiant, email=email, motdepasse=mot_de_passe)


def _matieres_par_nom():
    """Matières par nom normalisé (nom seul, et nom complet)."""
    index = {}
    for matiere in Matiere.objects.all():
        for nom in (matiere.nom, matiere.nomcomplet, str(matiere)):
            index.setdefault(normaliser(nom), []).append(matiere)
    return index


def _liste(texte):
    return [x.strip() for x in re.split(r"[;,/]", texte) if x.strip()]


# ---------- élèves ----------

class Eleves(Type):
    cle, nom, noms = "eleves", "élève", "élèves"
    champs = [
        ('nom', "Nom", {"nom", "nom de famille", "nom eleve", "nom de l eleve", "last name", "nom d usage"}),
        ('prenom', "Prénom", {"prenom", "prenom eleve", "prenom de l eleve", "first name", "prenoms"}),
        ('classe', "Classe", {"classe", "division", "nom classe"}),
        ('identifiant', "Identifiant", {"identifiant", "login", "username", "nom d utilisateur", "id"}),
        ('motdepasse', "Mot de passe", {"mot de passe", "motdepasse", "password", "mdp"}),
        ('email', "Adresse électronique", {"email", "e mail", "mail", "adresse mail", "adresse e mail", "courriel",
                                           "adresse electronique", "adresse email"}),
        ('lv1', "LV1", {"lv1", "langue 1", "langue vivante 1"}),
        ('lv2', "LV2", {"lv2", "langue 2", "langue vivante 2"}),
        ('ddn', "Date de naissance", {"date de naissance", "ddn", "naissance", "ne le", "ne e le", "nee le"}),
        ('ldn', "Lieu de naissance", {"lieu de naissance", "ldn", "commune", "commune de naissance", "ville de naissance"}),
        ('ine', "Numéro INE", {"ine", "numero ine", "n ine", "no ine", "num ine", "numero etudiant"}),
    ]
    url_depot, url_apercu, url_liste, url_ajout = 'csv_eleve', 'apercu_eleve', 'gestion_eleve', 'ajout_eleve'
    session_ajout = 'ajout_eleves'

    def formulaire_depot(self, *args, **kwargs):
        return DepotEleves(*args, **kwargs)

    def analyser(self, lignes, colonnes, defauts):
        classes = {normaliser(c.nom): c for c in Classe.objects.prefetch_related('matieres')}
        defaut = Classe.objects.filter(pk=defauts.get('classe')).prefetch_related('matieres').first()
        matieres = _matieres_par_nom()
        pris = set(User.objects.values_list('username', flat=True))
        du_fichier = set()
        resultats = []
        for numero, ligne in enumerate(lignes, start=2):
            r = Ligne(numero)
            cellule = lambda cle: _cellule(ligne, colonnes, cle)
            _identite(r, cellule, pris, du_fichier, colonnes)
            texte_classe = cellule('classe')
            classe = classes.get(normaliser(texte_classe)) if texte_classe else defaut
            if classe is None:
                r.erreurs.append("classe « {} » inconnue".format(texte_classe) if texte_classe else "classe manquante")
            r.valeurs['classe'] = classe
            for cle, lv in (('lv1', 1), ('lv2', 2)):
                texte = cellule(cle)
                langue = None
                if texte:
                    candidates = [m for m in matieres.get(normaliser(texte), []) if m.lv == lv]
                    if classe is not None:
                        candidates = [m for m in candidates if m in classe.matieres.all()]
                    if candidates:
                        langue = candidates[0]
                    else:
                        r.remarques.append("{} « {} » ignorée (absente{})".format(cle.upper(), texte, " de la classe" if classe else ""))
                r.valeurs[cle] = langue
            texte = cellule('ddn')
            r.valeurs['ddn'] = None
            if texte:
                for format_ in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d.%m.%Y'):
                    try:
                        r.valeurs['ddn'] = datetime.strptime(texte, format_).date()
                        break
                    except ValueError:
                        pass
                else:
                    r.erreurs.append("date de naissance « {} » illisible".format(texte))
            r.valeurs['ldn'] = cellule('ldn')
            ine = cellule('ine')
            if ine:
                try:
                    verifier_ine(ine)
                except ValidationError as erreur:
                    r.erreurs.append(erreur.messages[0].rstrip(".").lower())
            r.valeurs['ine'] = ine
            resultats.append(r)
        return resultats

    def creer(self, r):
        v = r.valeurs
        eleve = Eleve.objects.create(classe=v['classe'], lv1=v['lv1'], lv2=v['lv2'], ddn=v['ddn'], ldn=v['ldn'],
                                     ine=v['ine'] or None)
        user = User(username=v['identifiant'], first_name=v['prenom'].lower(), last_name=v['nom'].lower(),
                    email=v['email'], eleve=eleve)
        user.set_password(v['motdepasse'])
        user.save()

    def initial(self, r):
        v = r.valeurs
        return {'last_name': v['nom'], 'first_name': v['prenom'], 'username': v['identifiant'], 'password': v['motdepasse'],
                'email': v['email'], 'classe': v['classe'].pk if v['classe'] else None,
                'lv1': v['lv1'].pk if v['lv1'] else None, 'lv2': v['lv2'].pk if v['lv2'] else None,
                'ddn': v['ddn'].isoformat() if v['ddn'] else "", 'ldn': v['ldn'], 'ine': v['ine']}


# ---------- colleurs ----------

class Colleurs(Type):
    cle, nom, noms = "colleurs", "colleur", "colleurs"
    champs = [
        ('nom', "Nom", {"nom", "nom de famille", "last name", "nom d usage"}),
        ('prenom', "Prénom", {"prenom", "first name", "prenoms"}),
        ('identifiant', "Identifiant", {"identifiant", "login", "username", "nom d utilisateur", "id"}),
        ('motdepasse', "Mot de passe", {"mot de passe", "motdepasse", "password", "mdp"}),
        ('email', "Adresse électronique", {"email", "e mail", "mail", "adresse mail", "adresse e mail", "courriel",
                                           "adresse electronique", "adresse email"}),
        ('matieres', "Matières", {"matieres", "matiere", "discipline", "disciplines"}),
        ('classes', "Classes", {"classes", "classe"}),
    ]
    url_depot, url_apercu, url_liste, url_ajout = 'csv_colleur', 'apercu_colleur', 'gestion_colleur', 'ajout_colleur'
    session_ajout = 'ajout_colleurs'

    def formulaire_depot(self, *args, **kwargs):
        return DepotColleurs(*args, **kwargs)

    def analyser(self, lignes, colonnes, defauts):
        classes = {normaliser(c.nom): c for c in Classe.objects.all()}
        matieres = _matieres_par_nom()
        matiere_defaut = Matiere.objects.filter(pk=defauts.get('matiere')).first()
        classe_defaut = Classe.objects.filter(pk=defauts.get('classe')).first()
        pris = set(User.objects.values_list('username', flat=True))
        du_fichier = set()
        resultats = []
        for numero, ligne in enumerate(lignes, start=2):
            r = Ligne(numero)
            cellule = lambda cle: _cellule(ligne, colonnes, cle)
            _identite(r, cellule, pris, du_fichier, colonnes)
            trouvees = []
            for texte in _liste(cellule('matieres')):
                candidates = matieres.get(normaliser(texte))
                if candidates:
                    trouvees.extend(m for m in candidates[:1] if m not in trouvees)
                else:
                    r.remarques.append("matière « {} » inconnue, ignorée".format(texte))
            if not trouvees and matiere_defaut:
                trouvees = [matiere_defaut]
            r.valeurs['matieres'] = trouvees
            trouvees = []
            for texte in _liste(cellule('classes')):
                classe = classes.get(normaliser(texte))
                if classe:
                    if classe not in trouvees:
                        trouvees.append(classe)
                else:
                    r.remarques.append("classe « {} » inconnue, ignorée".format(texte))
            if not trouvees and classe_defaut:
                trouvees = [classe_defaut]
            r.valeurs['classes'] = trouvees
            resultats.append(r)
        return resultats

    def creer(self, r):
        v = r.valeurs
        colleur = Colleur.objects.create()
        colleur.matieres.set(v['matieres'])
        colleur.classes.set(v['classes'])
        user = User(username=v['identifiant'], first_name=v['prenom'].lower(), last_name=v['nom'].lower(),
                    email=v['email'], colleur=colleur)
        user.set_password(v['motdepasse'])
        user.save()

    def initial(self, r):
        v = r.valeurs
        return {'last_name': v['nom'], 'first_name': v['prenom'], 'username': v['identifiant'], 'password': v['motdepasse'],
                'email': v['email'], 'matiere': [m.pk for m in v['matieres']], 'classe': [c.pk for c in v['classes']],
                'is_active': True, 'grade': 3}


ELEVES, COLLEURS = Eleves(), Colleurs()


# ---------- vues ----------

def depot(request, t):
    """Étape 1 : dépôt du fichier."""
    form = t.formulaire_depot(request.POST or None, request.FILES or None)
    if form.is_valid():
        defauts = {cle: (valeur.pk if valeur else None) for cle, valeur in form.cleaned_data.items() if cle != 'fichier'}
        request.session['import_' + t.cle] = {'fichier': form.cleaned_data['fichier'].name, 'entetes': form.lignes[0],
                                             'lignes': form.lignes[1:], 'defauts': defauts}
        return redirect(t.url_apercu)
    return rendre(request, 'administrateur/import_depot.html', {'t': t, 'form': form})


def apercu(request, t):
    """Étape 2 : choix des colonnes, aperçu (rechargé par htmx à chaque changement), puis création
    des comptes valides ou passage à la page d'ajout."""
    donnees = request.session.get('import_' + t.cle)
    if not donnees:
        messages.info(request, "Déposez d'abord un fichier.")
        return redirect(t.url_depot)
    entetes, lignes = donnees['entetes'], donnees['lignes']
    devinees = deviner_colonnes(t.champs, entetes)
    parametres = request.POST if request.method == "POST" else (request.GET or None)
    form = FormulaireColonnes(t, entetes, parametres, initial=devinees)
    colonnes = form.colonnes()
    resultats = t.analyser(lignes, colonnes, donnees['defauts'])
    valides = [r for r in resultats if r.valide]
    sans_mdp = 'motdepasse' not in colonnes or any(not r.valeurs['motdepasse'] for r in valides)
    if request.method == "POST":
        action = request.POST.get('action')
        if action == 'creer' and valides and not sans_mdp:
            with transaction.atomic():
                for r in valides:
                    t.creer(r)
            del request.session['import_' + t.cle]
            messages.success(request, "{} {} créé{} depuis le fichier {}.".format(
                len(valides), t.noms if len(valides) > 1 else t.nom, "s" if len(valides) > 1 else "", donnees['fichier']))
            if len(valides) < len(resultats):
                messages.warning(request, "{} ligne{} en erreur non importée{}.".format(
                    len(resultats) - len(valides), *(("s", "s") if len(resultats) - len(valides) > 1 else ("", ""))))
            return redirect(t.url_liste)
        if action == 'retoucher':
            request.session[t.session_ajout] = [t.initial(r) for r in resultats]
            return redirect(reverse(t.url_ajout) + "?depuis=import")
        messages.warning(request, "Création impossible : il faut au moins une ligne valide, et un mot de passe pour chacune.")
    contexte = {'t': t, 'form': form, 'fichier': donnees['fichier'], 'resultats': resultats, 'nb_valides': len(valides),
                'nb_erreurs': len(resultats) - len(valides), 'sans_mdp': sans_mdp, 'colonnes': colonnes}
    return rendre(request, 'administrateur/import_apercu.html', contexte,
                  fragment='administrateur/partials/import_tableau.html')
