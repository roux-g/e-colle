"""Groupes de colle d'une classe : page commune aux professeurs (colleur/views.py, droit
`modifgroupe`) et au secrétariat (secretariat/views.py, réglage `Config.modif_secret_groupe`).

Les vues de chaque rôle vérifient les droits et passent la classe (ou le groupe) aux fonctions
ci-dessous, qui font tout le reste :

- `page` : une carte par groupe, la marge des élèves sans groupe, des onglets « Semestre 1 /
  Semestre 2 » quand les groupes diffèrent d'un semestre à l'autre (`Classe.semestres`) ;
- `formulaire` : création ou modification d'un groupe dans sa carte (htmx) ; un élève déjà placé
  dans un autre groupe y est proposé et en est retiré ;
- `placer` : glisser-déposer d'un élève (public/javascript/groupes.js) sur un groupe, sur un
  élève (échange) ou dans la marge (retrait du groupe) ;
- `supprimer`, `semestres`, `recopier` : actions en POST ;
- `exporter` (CSV, Excel) et `importer` (CSV ou Excel : colonnes Nom, Prénom, un bloc de lignes
  par groupe, séparés par des lignes vides ; les noms sont rapprochés de ceux des élèves).

Données : un groupe (`Groupe`, numéroté de 1 à 30, unique dans sa classe) ne contient pas ses
élèves ; c'est chaque élève qui pointe vers son groupe du premier semestre (`Eleve.groupe`) et du
second (`Eleve.groupe2`, utilisé seulement si `Classe.semestres`). Une place libre d'un groupe est
un « élève fictif ». Un groupe présent dans le colloscope ne peut pas être supprimé (PROTECT).
"""
from difflib import SequenceMatcher
import re

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from unidecode import unidecode

from accueil.exports import lire_tableau, nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.htmx import est_htmx, rediriger, rendre
from accueil.models import Classe, Colle, Eleve, Groupe

TAILLE_MAX = 3               # élèves par groupe (le colloscope et la saisie des notes colle par trois)
NUMEROS = range(1, 31)       # numéros possibles (choix du champ Groupe.nom)
MAX_LIGNES_IMPORT = 500

PAGE = "mixte/groupes.html"
ZONE = "mixte/partials/groupes_zone.html"
CARTE = "mixte/partials/groupe_carte.html"
FORMULAIRE = "mixte/partials/groupe_formulaire.html"


# ---------- Adresses, semestre, données de la page ----------

class Adresses:
    """Noms des adresses de la page, selon le rôle (colleur ou secrétariat)."""

    def __init__(self, request):
        suffixe = "_colleur" if request.user.colleur else "_secret"
        for nom in ("groupe", "groupecreer", "groupemodif", "groupesuppr", "groupeSwap", "groupecopie",
                    "groupeplacer", "groupecsv", "groupexlsx", "groupeimport"):
            setattr(self, nom, nom + suffixe)
        self.accueil = "action_colleur" if request.user.colleur else "action_secret"


def semestre_demande(classe, valeur):
    """Semestre affiché ou modifié : 2 seulement si les groupes diffèrent d'un semestre à l'autre."""
    return 2 if classe.semestres and str(valeur) == "2" else 1


def champ_groupe(semestre):
    """Champ de l'élève qui porte son groupe pour ce semestre."""
    return "groupe2" if semestre == 2 else "groupe"


def nom_eleve(eleve):
    return "{} {}".format(eleve.user.last_name.upper(), eleve.user.first_name.title())


def langues(eleve):
    """Langues et option de l'élève (pour le choix des groupes d'une matière : LV1, LV2…)."""
    return [m for m in (eleve.lv1, eleve.lv2, eleve.option) if m is not None]


def _avec_langues(eleves):
    """True si les langues aident à composer les groupes : plusieurs LV1, ou des LV2 ou options."""
    return len({e.lv1_id for e in eleves}) > 1 or any(e.lv2_id or e.option_id for e in eleves)


def contexte(request, classe, semestre, **extra):
    """Contexte commun de la page et de ses fragments."""
    champ = champ_groupe(semestre)
    eleves = list(Eleve.objects.filter(classe=classe).select_related("user", "lv1", "lv2", "option")
                  .order_by("user__last_name", "user__first_name"))
    groupes = list(Groupe.objects.filter(classe=classe).order_by("nom"))
    par_groupe = {g.pk: [] for g in groupes}
    sans_groupe = []
    for eleve in eleves:
        eleve.les_langues = langues(eleve)
        par_groupe.get(getattr(eleve, champ + "_id"), sans_groupe).append(eleve)
    for groupe in groupes:
        groupe.eleves = par_groupe[groupe.pk]
        groupe.places = range(max(0, TAILLE_MAX - len(groupe.eleves)))
    ctx = {
        "classe": classe, "semestre": semestre, "groupes": groupes, "sans_groupe": sans_groupe,
        "nb_eleves": len(eleves), "avec_langues": _avec_langues(eleves), "n": Adresses(request),
        "taille_max": TAILLE_MAX, "nb_max": len(NUMEROS), "mis_a_jour": set(),
        "url_page": _url_page(request, classe, semestre),
        # boutons de l'en-tête renvoyés hors bande avec la zone (requête htmx, sauf restauration
        # de l'historique, qui recharge la page entière)
        "oob": est_htmx(request) and not request.headers.get("HX-History-Restore-Request"),
    }
    ctx.update(extra)
    return ctx


def _url_page(request, classe, semestre):
    url = reverse(Adresses(request).groupe, args=(classe.pk,))
    return url + "?semestre=2" if semestre == 2 else url


def _zone(request, classe, semestre, **extra):
    """Réponse après une modification : la zone des groupes (htmx), sinon retour à la page."""
    if est_htmx(request):
        return rendre(request, ZONE, contexte(request, classe, semestre, **extra))
    return redirect(_url_page(request, classe, semestre))


# ---------- Page ----------

def page(request, classe):
    """Page des groupes ; avec htmx (onglets des semestres), la zone des groupes seule."""
    semestre = semestre_demande(classe, request.GET.get("semestre"))
    return rendre(request, PAGE, contexte(request, classe, semestre), fragment=ZONE)


# ---------- Création et modification d'un groupe ----------

class SelectEleves(forms.Select):
    """Liste des élèves : les langues de chacun servent aussi à la recherche (ecolle.js, section 7)."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        eleve = getattr(value, "instance", None)
        if eleve is not None:
            option["attrs"]["data-recherche"] = " ".join(m.nom_affiche for m in langues(eleve))
        return option


class ChampEleve(forms.ModelChoiceField):
    """Élève de la classe, avec son groupe actuel s'il est dans un autre groupe : « JOLY Victor (G3) »."""

    def __init__(self, *args, champ, groupe, **kwargs):
        super().__init__(*args, **kwargs)
        self.champ, self.groupe = champ, groupe

    def label_from_instance(self, eleve):
        libelle = nom_eleve(eleve)
        actuel = getattr(eleve, self.champ)
        if actuel is not None and (self.groupe is None or actuel.pk != self.groupe.pk):
            libelle += " (G{})".format(actuel.nom)
        return libelle


class FormulaireGroupe(forms.Form):
    """Numéro du groupe et ses élèves (au plus TAILLE_MAX ; une case vide = élève fictif) pour un
    semestre. Un élève choisi qui appartient à un autre groupe le quitte."""
    nom = forms.TypedChoiceField(label="Numéro", coerce=int)

    def __init__(self, classe, groupe, semestre, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.classe, self.groupe, self.semestre = classe, groupe, semestre
        self.champ = champ_groupe(semestre)
        pris = set(Groupe.objects.filter(classe=classe).values_list("nom", flat=True))
        if groupe is not None:
            pris.discard(groupe.nom)
        libres = [n for n in NUMEROS if n not in pris]
        self.fields["nom"].choices = [(n, n) for n in libres]
        self.fields["nom"].widget.attrs["class"] = "ec-champ-court"
        if groupe is not None:
            self.fields["nom"].initial = groupe.nom
        elif libres:
            self.fields["nom"].initial = libres[0]
        eleves = Eleve.objects.filter(classe=classe).select_related("user", "lv1", "lv2", "option", self.champ) \
            .order_by("user__last_name", "user__first_name")
        membres = list(eleves.filter(**{self.champ: groupe})) if groupe is not None else []
        for i in range(TAILLE_MAX):
            self.fields["eleve{}".format(i)] = ChampEleve(
                queryset=eleves, required=False, empty_label="Élève fictif", label="Élève {}".format(i + 1),
                champ=self.champ, groupe=groupe,
                initial=membres[i] if i < len(membres) else None,
                widget=SelectEleves(attrs={"data-ec-liste": "", "data-ec-liste-vide": "Nom, prénom ou langue (vide : élève fictif)"}))

    def eleves(self):
        return [self.cleaned_data[nom] for nom in self.noms_eleves() if self.cleaned_data.get(nom)]

    @staticmethod
    def noms_eleves():
        return ["eleve{}".format(i) for i in range(TAILLE_MAX)]

    def champs_eleves(self):
        return [self[nom] for nom in self.noms_eleves()]

    def clean(self):
        donnees = super().clean()
        eleves = [donnees[nom] for nom in self.noms_eleves() if donnees.get(nom)]
        if len(eleves) > len(set(eleves)):
            raise ValidationError("Un élève ne peut apparaître qu'une fois dans un groupe.")
        return donnees

    @transaction.atomic
    def save(self):
        """Enregistre le groupe ; renvoie (groupe, [(élève, ancien groupe)] des élèves déplacés)."""
        groupe = self.groupe
        if groupe is None:
            groupe = Groupe.objects.create(nom=self.cleaned_data["nom"], classe=self.classe)
        elif groupe.nom != self.cleaned_data["nom"]:
            groupe.nom = self.cleaned_data["nom"]
            groupe.save(update_fields=["nom"])
        choisis = self.eleves()
        deplaces = [(e, getattr(e, self.champ)) for e in choisis
                    if getattr(e, self.champ + "_id") not in (None, groupe.pk)]
        Eleve.objects.filter(**{self.champ: groupe}).exclude(pk__in=[e.pk for e in choisis]).update(**{self.champ: None})
        Eleve.objects.filter(pk__in=[e.pk for e in choisis]).update(**{self.champ: groupe})
        return groupe, deplaces


def formulaire(request, classe, groupe=None):
    """Création (groupe None) ou modification d'un groupe. GET : le formulaire, dans la carte du
    groupe (htmx) ou sur une page à part (sans JavaScript) ; POST : enregistrement, puis la zone des
    groupes (htmx, qui la remplace grâce à HX-Retarget) ou retour à la page."""
    semestre = semestre_demande(classe, request.POST.get("semestre") or request.GET.get("semestre"))
    form = FormulaireGroupe(classe, groupe, semestre, request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            groupe, deplaces = form.save()
        except IntegrityError:  # numéro pris entre l'affichage et l'envoi
            form.add_error("nom", "Ce numéro vient d'être pris : choisissez-en un autre.")
        else:
            texte = "Groupe {} enregistré.".format(groupe.nom)
            if deplaces:
                texte += " " + " ; ".join("{} a quitté le groupe {}".format(nom_eleve(e), ancien.nom) for e, ancien in deplaces) + "."
            messages.success(request, texte)
            reponse = _zone(request, classe, semestre, mis_a_jour={groupe.pk})
            if est_htmx(request):
                reponse["HX-Retarget"] = "#groupes-zone"
                reponse["HX-Reswap"] = "outerHTML"
            return reponse
    ctx = contexte(request, classe, semestre, form=form, groupe=groupe)
    return rendre(request, "mixte/groupe_formulaire.html", ctx, fragment=FORMULAIRE)


# ---------- Glisser-déposer ----------

def _entier(valeur):
    """Identifiant envoyé par le navigateur : un entier, sinon None (et donc une erreur 404)."""
    return int(valeur) if str(valeur or "").isdigit() else None


def placer(request, classe):
    """Déplace un élève (POST `eleve`) dans le groupe `groupe` (vide : sans groupe), ou l'échange
    avec l'élève `echange` d'un autre groupe."""
    semestre = semestre_demande(classe, request.POST.get("semestre"))
    if request.method != "POST":
        return redirect(_url_page(request, classe, semestre))
    champ = champ_groupe(semestre)
    eleve = get_object_or_404(Eleve.objects.select_related("user", champ), pk=_entier(request.POST.get("eleve")), classe=classe)
    depart = getattr(eleve, champ)
    touches = {depart.pk} if depart else set()
    if request.POST.get("echange"):
        autre = get_object_or_404(Eleve.objects.select_related("user", champ), pk=_entier(request.POST["echange"]), classe=classe)
        arrivee = getattr(autre, champ)
        if arrivee is None or autre.pk == eleve.pk:
            return _zone(request, classe, semestre)
        with transaction.atomic():
            Eleve.objects.filter(pk=eleve.pk).update(**{champ: arrivee})
            Eleve.objects.filter(pk=autre.pk).update(**{champ: depart})
        touches.add(arrivee.pk)
        return _zone(request, classe, semestre, mis_a_jour=touches)
    arrivee = None
    if request.POST.get("groupe"):
        arrivee = get_object_or_404(Groupe, pk=_entier(request.POST["groupe"]), classe=classe)
        if depart is not None and depart.pk == arrivee.pk:
            return _zone(request, classe, semestre)
        if Eleve.objects.filter(**{champ: arrivee}).count() >= TAILLE_MAX:
            messages.warning(request, "Le groupe {} est complet : déposez l'élève sur celui qu'il doit remplacer."
                             .format(arrivee.nom))
            return _zone(request, classe, semestre)
        touches.add(arrivee.pk)
    elif depart is None:
        return _zone(request, classe, semestre)
    Eleve.objects.filter(pk=eleve.pk).update(**{champ: arrivee})
    return _zone(request, classe, semestre, mis_a_jour=touches)


# ---------- Suppression, semestres ----------

def supprimer(request, groupe):
    """Supprime un groupe (POST) ; ses élèves deviennent « sans groupe ». Refusé s'il figure dans le
    colloscope."""
    classe = groupe.classe
    semestre = semestre_demande(classe, request.POST.get("semestre"))
    if request.method != "POST":
        return redirect(_url_page(request, classe, semestre))
    try:
        with transaction.atomic():
            groupe.delete()
    except ProtectedError:
        colles = Colle.objects.filter(groupe=groupe).count()
        messages.error(request, "Impossible de supprimer le groupe {} : il figure dans {} colle{} du colloscope. "
                       "Retirez-le d'abord du colloscope.".format(groupe.nom, colles, "s" if colles > 1 else ""))
    else:
        messages.success(request, "Groupe {} supprimé.".format(groupe.nom))
    return _zone(request, classe, semestre)


def semestres(request, classe):
    """Case « Groupes différents au second semestre » (POST). À l'activation, si aucun élève n'a
    de groupe au second semestre, les groupes du premier y sont recopiés."""
    if request.method == "POST":
        activer = request.POST.get("semestres") == "on"
        if activer != classe.semestres:
            Classe.objects.filter(pk=classe.pk).update(semestres=activer)
            if not activer:
                messages.success(request, "Les groupes sont désormais les mêmes aux deux semestres. "
                                 "La composition du second semestre est conservée si vous recochez la case.")
            elif Eleve.objects.filter(classe=classe, groupe2__isnull=False).exists():
                messages.success(request, "Les groupes du second semestre ont repris leur composition précédente.")
            else:
                Eleve.objects.filter(classe=classe).update(groupe2=F("groupe"))
                messages.success(request, "Groupes différents au second semestre : ceux du premier semestre y ont été recopiés.")
    return rediriger(request, Adresses(request).groupe, classe.pk)


def recopier(request, classe):
    """Remplace les groupes du second semestre par ceux du premier (POST)."""
    if request.method == "POST" and classe.semestres:
        Eleve.objects.filter(classe=classe).update(groupe2=F("groupe"))
        messages.success(request, "Les groupes du premier semestre ont été recopiés au second.")
    return rediriger(request, _url_page(request, classe, 2 if classe.semestres else 1))


# ---------- Exports ----------

def _tableau_export(classe):
    """En-têtes et lignes des exports (même présentation que l'ancien export CSV)."""
    lignes = []
    groupes = Groupe.objects.filter(classe=classe).order_by("nom")
    if classe.semestres:
        entetes = ["semestre 1", "groupe", "eleve 1", "eleve 2", "eleve 3", "semestre 2", "groupe", "eleve 1", "eleve 2", "eleve 3"]
        for groupe in groupes:
            eleves = [nom_eleve(e) for e in groupe.groupeeleve.select_related("user").order_by("user__last_name", "user__first_name")]
            eleves2 = [nom_eleve(e) for e in groupe.groupe2eleve.select_related("user").order_by("user__last_name", "user__first_name")]
            lignes.append([None, groupe.nom] + (eleves + [None] * 3)[:max(3, len(eleves))] + [None, groupe.nom] + eleves2)
    else:
        entetes = ["groupe", "eleve 1", "eleve 2", "eleve 3"]
        for groupe in groupes:
            lignes.append([groupe.nom] + [nom_eleve(e) for e in groupe.groupeeleve.select_related("user").order_by("user__last_name", "user__first_name")])
    return entetes, lignes


def exporter(request, classe, format_="csv"):
    entetes, lignes = _tableau_export(classe)
    if format_ == "xlsx":
        return reponse_xlsx(nom_de_fichier("groupes", classe.nom, extension="xlsx"), entetes, lignes,
                            feuille="Groupes " + classe.nom, titre="Groupes de colle de " + classe.nom)
    return reponse_csv(nom_de_fichier("groupes", classe.nom, extension="csv"), entetes, lignes)


# ---------- Import ----------

PARTICULES = {"de", "du", "des", "la", "le", "les", "d", "l", "van", "von", "der", "den", "da", "di", "del", "dos"}
SEUIL = 0.8  # ressemblance minimale (difflib) de deux noms « légèrement différents »


def cle(texte):
    """« L'Héritier-Faure » → « lheritier faure » : sans accents, apostrophes ni ponctuation."""
    texte = unidecode(str(texte or "")).lower().replace("'", "").replace("`", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texte).split())


def _compact(texte):
    return texte.replace(" ", "")


def _parties(texte):
    """Parties d'un nom composé, sans les particules : « lheritier faure » → [lheritier, faure]."""
    mots = texte.split()
    return [m for m in mots if m not in PARTICULES and len(m) > 1] or mots


def _ressemblance(a, b):
    if not a or not b:
        return 0
    return 1 if a == b else SequenceMatcher(None, a, b).ratio()


class LigneImport:
    """Une ligne du fichier : nom et prénom lus, groupe (numéro du bloc), élève trouvé."""

    def __init__(self, nom, prenom, groupe):
        self.nom, self.prenom, self.groupe = nom, prenom, groupe
        self.cle_nom, self.cle_prenom = cle(nom), cle(prenom)
        self.eleve = None
        self.approchee = False
        self.doublon = False  # même élève qu'une ligne précédente

    def __str__(self):
        return " ".join(x for x in (self.nom, self.prenom) if x)


def _score(ligne, eleve, niveau):
    """Ressemblance (0 : aucune) entre une ligne du fichier et un élève, au niveau demandé :
    1 = identiques (accents, casse et ponctuation mis à part ; nom et prénom éventuellement
    inversés, ou écrits dans une seule case) ; 2 = légères différences ; 3 = une seule partie d'un
    nom composé (« Faure » pour « L'Héritier-Faure »), légères différences comprises."""
    nom, prenom = eleve.cle_nom, eleve.cle_prenom
    n, p = _compact(ligne.cle_nom), _compact(ligne.cle_prenom)
    if not p:  # nom et prénom dans la même case
        entiers = (_compact(nom + prenom), _compact(prenom + nom))
        if niveau == 1:
            return 1 if n in entiers else 0
        if niveau == 2:
            ressemblance = max(_ressemblance(n, x) for x in entiers)
            return ressemblance if ressemblance >= SEUIL else 0
        mots = ligne.cle_nom.split()  # « NOM Prénom » ou « Prénom NOM » : on essaie les deux découpages
        if len(mots) < 2:
            return 0
        essais = (LigneImport(" ".join(mots[:-1]), mots[-1], 0), LigneImport(" ".join(mots[1:]), mots[0], 0))
        return max(_score(essai, eleve, 3) for essai in essais)
    paires = ((n, p), (p, n))  # colonnes éventuellement inversées
    if niveau == 1:
        return 1 if any(a == _compact(nom) and b == _compact(prenom) for a, b in paires) else 0
    if niveau == 2:
        meilleur = 0
        for a, b in paires:
            sn, sp = _ressemblance(a, _compact(nom)), _ressemblance(b, _compact(prenom))
            if sn >= SEUIL and sp >= SEUIL:
                meilleur = max(meilleur, (sn + sp) / 2)
        return meilleur
    # niveau 3 : une partie du nom de famille (dans un sens ou dans l'autre), prénom ressemblant
    # (ou une partie d'un prénom composé)
    sn = max((_ressemblance(a, b) for a in _parties(ligne.cle_nom) for b in _parties(nom)), default=0)
    sp = max([_ressemblance(p, _compact(prenom))] +
             [_ressemblance(a, b) for a in _parties(ligne.cle_prenom) for b in _parties(prenom)])
    if sn >= SEUIL and sp >= SEUIL and (len(_parties(ligne.cle_nom)) > 1 or len(_parties(nom)) > 1 or
                                        len(_parties(ligne.cle_prenom)) > 1 or len(_parties(prenom)) > 1):
        return (sn + sp) / 2
    return 0


def rapprocher(lignes, eleves):
    """Associe à chaque ligne un élève de `eleves` (attribut `eleve`), par niveaux successifs
    (voir `_score`) : toutes les correspondances exactes d'abord, pour qu'une correspondance
    approchée ne prenne pas l'élève d'une autre ligne. Une ligne qui correspond autant à plusieurs
    élèves, ou exactement à l'élève d'une ligne précédente (doublon), reste sans élève. Renvoie les
    lignes sans élève."""
    for eleve in eleves:
        eleve.cle_nom, eleve.cle_prenom = cle(eleve.user.last_name), cle(eleve.user.first_name)
    pris = set()
    for niveau in (1, 2, 3):
        for ligne in lignes:
            if ligne.eleve is not None or ligne.doublon:
                continue
            if niveau == 1 and any(e.pk in pris and _score(ligne, e, 1) for e in eleves):
                ligne.doublon = True
                continue
            scores = sorted(((_score(ligne, e, niveau), e) for e in eleves if e.pk not in pris),
                            key=lambda x: -x[0])
            scores = [(s, e) for s, e in scores if s > 0]
            if not scores or (len(scores) > 1 and scores[1][0] >= scores[0][0] - 0.02):
                continue
            ligne.eleve = scores[0][1]
            ligne.approchee = niveau > 1
            pris.add(ligne.eleve.pk)
    return [ligne for ligne in lignes if ligne.eleve is None]


ENTETES_NOM = {"nom", "noms", "nom de famille", "nom eleve", "nom de l eleve", "eleve", "eleves"}


def lire_groupes(lignes):
    """Blocs de lignes (listes de LigneImport, un bloc par groupe) d'un tableau à deux colonnes
    Nom, Prénom, dont les groupes sont séparés par une ou plusieurs lignes vides. Une ligne
    d'en-têtes au début est ignorée."""
    blocs, bloc = [], []
    for i, ligne in enumerate(lignes):
        nom, prenom = (list(ligne[:2]) + ["", ""])[:2]
        nom, prenom = str(nom).strip(), str(prenom).strip()
        if not nom and not prenom:
            if bloc:
                blocs.append(bloc)
                bloc = []
            continue
        if not blocs and not bloc and (cle(nom) in ENTETES_NOM or cle(prenom).startswith("prenom")):
            continue  # en-têtes
        bloc.append((nom, prenom))
    if bloc:
        blocs.append(bloc)
    return [[LigneImport(nom, prenom, numero) for nom, prenom in bloc] for numero, bloc in enumerate(blocs, start=1)]


class FormulaireImport(forms.Form):
    fichier = forms.FileField(label="Fichier", widget=forms.ClearableFileInput(attrs={"accept": ".csv,.txt,.xlsx"}),
                              help_text="Classeur Excel (.xlsx) ou fichier CSV (séparateur « ; » ou « , »).")

    def __init__(self, classe, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if classe.semestres:
            self.fields["semestre"] = forms.TypedChoiceField(
                label="Semestre", coerce=int, choices=[(1, "Premier semestre"), (2, "Second semestre")],
                widget=forms.RadioSelect, initial=1)

    def clean_fichier(self):
        fichier = self.cleaned_data["fichier"]
        try:
            lignes = lire_tableau(fichier, garder_vides=True)
        except Exception:
            raise ValidationError("Fichier illisible : déposez un classeur Excel (.xlsx) ou un fichier CSV.")
        if len(lignes) > MAX_LIGNES_IMPORT:
            raise ValidationError("Le fichier contient plus de {} lignes.".format(MAX_LIGNES_IMPORT))
        self.blocs = lire_groupes(lignes)
        if not self.blocs:
            raise ValidationError("Le fichier ne contient aucun élève.")
        if len(self.blocs) > len(NUMEROS):
            raise ValidationError("Le fichier contient {} groupes ; il y en a au plus {}.".format(len(self.blocs), len(NUMEROS)))
        trop = [str(bloc[0].groupe) for bloc in self.blocs if len(bloc) > TAILLE_MAX]
        if trop:
            raise ValidationError("Un groupe compte au plus {} élèves ; dans le fichier, le{} groupe{} {} en compte{} davantage. "
                                  "Séparez les groupes par une ligne vide.".format(
                                      TAILLE_MAX, "s" if len(trop) > 1 else "", "s" if len(trop) > 1 else "",
                                      ", ".join(trop), "nt" if len(trop) > 1 else ""))
        return fichier


@transaction.atomic
def appliquer_import(classe, blocs, semestre):
    """Remplace la composition des groupes du semestre par celle des blocs (groupe 1 = premier
    bloc…). Les élèves absents du fichier, ou non reconnus, n'ont plus de groupe ; les groupes
    au-delà du dernier bloc sont gardés, vides. Renvoie (lignes sans élève, lignes approchées,
    numéros des groupes vidés)."""
    champ = champ_groupe(semestre)
    lignes = [ligne for bloc in blocs for ligne in bloc]
    eleves = list(Eleve.objects.filter(classe=classe).select_related("user"))
    sans_eleve = rapprocher(lignes, eleves)
    Eleve.objects.filter(classe=classe).update(**{champ: None})
    for bloc in blocs:
        groupe, _ = Groupe.objects.get_or_create(classe=classe, nom=bloc[0].groupe)
        Eleve.objects.filter(pk__in=[l.eleve.pk for l in bloc if l.eleve]).update(**{champ: groupe})
    vides = list(Groupe.objects.filter(classe=classe, nom__gt=len(blocs)).values_list("nom", flat=True))
    return sans_eleve, [l for l in lignes if l.approchee], vides


def importer(request, classe):
    """Import des groupes depuis un fichier (page à part, avec le format attendu)."""
    semestre = semestre_demande(classe, request.GET.get("semestre"))
    form = FormulaireImport(classe, request.POST or None, request.FILES or None, initial={"semestre": semestre})
    if request.method == "POST" and form.is_valid():
        semestre = semestre_demande(classe, form.cleaned_data.get("semestre", 1))
        sans_eleve, approchees, vides = appliquer_import(classe, form.blocs, semestre)
        places = sum(1 for bloc in form.blocs for l in bloc if l.eleve)
        texte = "Groupes importés : {} élève{} placé{} dans {} groupe{}.".format(
            places, "s" if places > 1 else "", "s" if places > 1 else "", len(form.blocs), "s" if len(form.blocs) > 1 else "")
        if vides:
            texte += " Absent{} du fichier, le{} groupe{} {} {} désormais vide{}.".format(
                *(("s", "s", "s") if len(vides) > 1 else ("", "", "")), ", ".join(map(str, vides)),
                "sont" if len(vides) > 1 else "est", "s" if len(vides) > 1 else "")
        messages.success(request, texte)
        if sans_eleve:
            messages.warning(request, "Aucun élève de {} ne correspond à : {}.".format(
                classe.nom, " ; ".join("{} (groupe {}{})".format(l, l.groupe, ", en double" if l.doublon else "")
                                       for l in sans_eleve)))
        if approchees:
            messages.info(request, "Correspondances approchées, à vérifier : {}.".format(
                " ; ".join("« {} » → {}".format(l, nom_eleve(l.eleve)) for l in approchees)))
        return redirect(_url_page(request, classe, semestre))
    return rendre(request, "mixte/groupes_import.html", contexte(request, classe, semestre, form=form))
