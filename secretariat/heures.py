"""Récapitulatif des heures de colle (page « Récapitulatif » du secrétariat) : calcul, tableau
affiché et exports CSV / Excel.

Les heures comptées sont celles des notes (une note = la durée de sa matière, pour un élève) dont
la date tombe dans la période choisie, sans tenir compte des ramassages ; les colles prévues
(CollePrevue) n'en font pas partie. Elles sont réparties par **catégorie** de classe (année et
effectif : 1re année de moins de 20 élèves, de 20 à 35, de plus de 35, idem en 2e année), car
ces heures sont payées différemment : on ne les additionne jamais d'une catégorie à l'autre.

Trois regroupements : par matière (matières de même nom confondues, comme dans la version
d'origine), par classe ou par colleur ; chacun peut être détaillé par colleur ou par matière (sauf
par lui-même) ou pas du tout. Avec un détail, chaque groupe montre ses lignes de détail, suivies
d'une ligne de total ; sans détail, il ne reste que les totaux, une ligne par groupe. Une ligne
« Total général » termine le tableau.

Lignes de détail selon le regroupement :
- matière, détail par colleur : établissement, grade, colleur ;
- classe, détail par colleur : matière, établissement, grade, colleur (une ligne par colleur et
  par matière : un colleur de deux matières dans la classe a deux lignes) ;
- classe, détail par matière : matière (heures de tous les colleurs de la matière) ;
- colleur, détail par matière : matière.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from django import forms
from django.db.models import Count, Max, Min, Sum
from django.db.models.functions import Lower

from accueil.exports import nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.models import Classe, Colleur, Note, Semaine
from accueil.models.matiere import afficheur_noms

NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
             "octobre", "novembre", "décembre"]

PAR_MATIERE, PAR_CLASSE, PAR_COLLEUR = "matiere", "classe", "colleur"
REGROUPEMENTS = [(PAR_MATIERE, "Matière"), (PAR_CLASSE, "Classe"), (PAR_COLLEUR, "Colleur")]
SANS_DETAIL = "rien"
DETAILS = [(SANS_DETAIL, "Rien"), (PAR_COLLEUR, "Colleur"), (PAR_MATIERE, "Matière")]
ETABLISSEMENT = "Établissement"
GRADES = dict(Colleur.LISTE_GRADES)
INCONNU = "Inconnu"


# ---------- catégories de classes ----------

@dataclass(frozen=True)
class Categorie:
    """Catégorie de paiement : année de la classe et tranche d'effectif (0 : moins de 20 élèves,
    1 : de 20 à 35, 2 : plus de 35), comme dans la version d'origine et les PDF de ramassage."""
    annee: int
    tranche: int

    @property
    def libelle_annee(self):
        return "1re année" if self.annee == 1 else "{}e année".format(self.annee)

    @property
    def libelle_effectif(self):
        return ["eff<20", "20≤eff≤35", "eff>35"][self.tranche]

    @property
    def libelle(self):
        return "{}, {}".format(self.libelle_annee, self.libelle_effectif)


def tranche_effectif(effectif):
    return 0 if effectif < 20 else (1 if effectif <= 35 else 2)


def categories_des_classes():
    """{pk de classe: Categorie} d'après l'année et l'effectif actuel de chaque classe, et la liste
    triée des catégories qui existent (seules colonnes du tableau)."""
    par_classe = {classe.pk: Categorie(classe.annee, tranche_effectif(classe.effectif))
                  for classe in Classe.objects.annotate(effectif=Count('classeeleve'))}
    return par_classe, sorted(set(par_classe.values()), key=lambda c: (c.annee, c.tranche))


# ---------- période (mois) ----------

def bornes_mois():
    """Premier et dernier jour à couvrir : du lundi de la première semaine de colle au samedi de
    la dernière, élargis aux dates de colle des notes qui en sortiraient (rattrapages). Le
    dernier mois proposé est donc celui de la dernière colle possible, et non le suivant (comme
    le faisait `accueil.models.ramassage.mois`, qui ajoute cinq semaines). Sans semaine ni note :
    le mois courant."""
    semaines = Semaine.objects.aggregate(Min('lundi'), Max('lundi'))
    notes = Note.objects.aggregate(Min('date_colle'), Max('date_colle'))
    debuts = [d for d in (semaines['lundi__min'], notes['date_colle__min']) if d]
    fins = [d for d in (semaines['lundi__max'] and semaines['lundi__max'] + timedelta(days=5),
                        notes['date_colle__max']) if d]
    if not debuts:
        return date.today(), date.today()
    return min(debuts), max(fins)


def mois_disponibles():
    """Mois de l'année de colle (du mois de la première semaine à celui de la dernière, voir
    `bornes_mois`), sous forme de (« AAAA-MM », « septembre 2026 », premier jour, dernier jour)."""
    premier, dernier = bornes_mois()
    liste = []
    annee, numero = premier.year, premier.month
    while (annee, numero) <= (dernier.year, dernier.month):
        debut = date(annee, numero, 1)
        fin = date(annee + numero // 12, numero % 12 + 1, 1) - timedelta(days=1)
        liste.append(("{:04d}-{:02d}".format(annee, numero), "{} {}".format(NOMS_MOIS[numero - 1], annee), debut, fin))
        annee, numero = annee + numero // 12, numero % 12 + 1
    return liste


def detail_par_defaut(regroupement):
    """Détail proposé d'office : par colleur, sauf pour le regroupement par colleur (par matière)."""
    return PAR_MATIERE if regroupement == PAR_COLLEUR else PAR_COLLEUR


def detail_valable(regroupement, detail):
    """Détail à appliquer au regroupement. Absent, ou « true » / True (case « Détail » cochée des
    anciennes adresses et des options gardées en session) : le détail par défaut ; « false » /
    False : aucun détail. Un détail par le regroupement lui-même (matière par matière) n'a pas de
    sens : on passe à l'autre, comme le faisait l'ancienne case en changeant de libellé."""
    if detail in (None, "", True, "true") or detail == regroupement:
        return detail_par_defaut(regroupement)
    if detail in (False, "false"):
        return SANS_DETAIL
    return detail


class FormulaireRecapitulatif(forms.Form):
    """Options du récapitulatif (en GET) : période (mois de début et de fin), regroupement et
    détail (« Détailler par » : rien, colleur ou matière ; voir `detail_valable`)."""
    du = forms.ChoiceField(label="Du")
    au = forms.ChoiceField(label="Au")
    regroupement = forms.ChoiceField(label="Regrouper par", choices=REGROUPEMENTS, widget=forms.RadioSelect)
    detail = forms.ChoiceField(label="Détailler par", choices=DETAILS, widget=forms.RadioSelect)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mois = mois_disponibles()
        choix = [(cle, libelle) for cle, libelle, _, _ in self.mois]
        self.fields['du'].choices = choix
        self.fields['au'].choices = choix

    def clean(self):
        donnees = super().clean()
        bornes = {cle: (debut, fin) for cle, _, debut, fin in self.mois}
        if donnees.get('du') in bornes and donnees.get('au') in bornes:
            du, au = sorted([donnees['du'], donnees['au']])  # période saisie à l'envers
            donnees['du'], donnees['au'] = du, au
            donnees['debut'], donnees['fin'] = bornes[du][0], bornes[au][1]
        if donnees.get('regroupement') and donnees.get('detail'):
            donnees['detail'] = detail_valable(donnees['regroupement'], donnees['detail'])
        return donnees


def options_par_defaut(donnees):
    """Paramètres complétés : toute l'année, par matière, détaillé par colleur (détail : voir
    `detail_valable`). annee=1 (bouton « Toute l'année » sans JavaScript) remplace la période
    choisie."""
    filtres = donnees.copy()
    mois = mois_disponibles()
    if filtres.pop('annee', None):
        filtres.pop('du', None)
        filtres.pop('au', None)
    if not filtres.get('du'):
        filtres['du'] = mois[0][0]
    if not filtres.get('au'):
        filtres['au'] = mois[-1][0]
    if not filtres.get('regroupement'):
        filtres['regroupement'] = PAR_MATIERE
    filtres['detail'] = detail_valable(filtres['regroupement'], filtres.get('detail'))
    return filtres, mois


# ---------- tableau ----------

@dataclass
class Cellule:
    """Case d'une colonne descriptive ; `fusion` : nombre de lignes couvertes (0 : case couverte
    par celle du dessus, à ne pas écrire)."""
    texte: str
    fusion: int = 1


@dataclass
class Ligne:
    cellules: list      # Cellule, une par colonne descriptive de ligne
    minutes: list       # une valeur par catégorie


@dataclass
class Groupe:
    cellules: list      # textes des colonnes du groupe (« Mathématiques » ; colleur, établissement, grade…)
    sous_titre: str = ""  # par classe : sa catégorie et son effectif
    lignes: list = field(default_factory=list)
    total: list = field(default_factory=list)

    @property
    def libelle(self):
        return self.cellules[0]


@dataclass
class Recapitulatif:
    regroupement: str
    detail: str             # SANS_DETAIL, PAR_COLLEUR ou PAR_MATIERE
    categories: list
    colonnes_groupe: list   # en-têtes des colonnes du groupe
    colonnes_ligne: list    # en-têtes des colonnes de détail (vides sans le détail)
    groupes: list
    total: list

    @property
    def detaille(self):
        return self.detail != SANS_DETAIL

    @property
    def nb_colonnes_texte(self):
        return len(self.colonnes_groupe) + len(self.colonnes_ligne)

    @property
    def vide(self):
        return not self.groupes


def _ordre_nom(texte):
    return (texte or "").lower()


def _fusionner(lignes, nb):
    """Fusionne, dans les `nb` premières colonnes descriptives, les cases identiques consécutives
    (une case n'est fusionnée que si celles de gauche le sont aussi : même établissement, puis
    même grade dans cet établissement…)."""
    for j in range(nb):
        i = 0
        while i < len(lignes):
            k = i + 1
            while (k < len(lignes) and all(lignes[k].cellules[c].texte == lignes[i].cellules[c].texte for c in range(j + 1))
                   and all(lignes[k].cellules[c].fusion == 0 for c in range(j))):
                k += 1
            lignes[i].cellules[j].fusion = k - i
            for m in range(i + 1, k):
                lignes[m].cellules[j].fusion = 0
            i = k


def recapitulatif(debut, fin, regroupement=PAR_MATIERE, detail=None):
    """Heures de colle des notes datées du `debut` au `fin` (inclus), en minutes, regroupées selon
    `regroupement` (PAR_MATIERE, PAR_CLASSE, PAR_COLLEUR) et détaillées selon `detail`
    (SANS_DETAIL, PAR_COLLEUR, PAR_MATIERE ; voir `detail_valable`). La colonne Établissement
    n'est montrée que si les colleurs comptés en ont au moins deux différents."""
    categories_classe, categories = categories_des_classes()
    rang = {categorie: i for i, categorie in enumerate(categories)}
    vide = lambda: [0] * len(categories)
    notes = (Note.objects.filter(date_colle__range=(debut, fin))
             .annotate(nom_matiere=Lower('matiere__nom'))
             .values('nom_matiere', 'colleur_id', 'colleur__user__last_name', 'colleur__user__first_name',
                     'colleur__etablissement__nom', 'colleur__grade', 'classe_id', 'classe__nom', 'classe__annee')
             .annotate(temps=Sum('matiere__temps')).order_by())
    notes = list(notes)
    etablissements = {n['colleur__etablissement__nom'] for n in notes if n['colleur__etablissement__nom']}
    avec_etablissement = len(etablissements) > 1
    effectifs = dict(Classe.objects.annotate(effectif=Count('classeeleve')).values_list('pk', 'effectif'))
    nom_matiere = afficheur_noms()  # regroupement sur le nom en minuscules, affiché tel que saisi

    def colleur(n):
        return "{} {}".format((n['colleur__user__last_name'] or "").upper(), (n['colleur__user__first_name'] or "").title())

    def etablissement(n):
        return n['colleur__etablissement__nom'] or INCONNU

    def grade(n):
        return GRADES.get(n['colleur__grade'], "")

    # clé de groupe, cellules du groupe, ordre ; clé de ligne, cellules de ligne, ordre
    if regroupement == PAR_CLASSE:
        colonnes_groupe = ["Classe"]
        cle_groupe = lambda n: n['classe_id']
        cellules_groupe = lambda n: [n['classe__nom']]
        ordre_groupe = lambda n: (n['classe__annee'], _ordre_nom(n['classe__nom']))
        if detail_valable(regroupement, detail) == PAR_MATIERE:
            colonnes_ligne = ["Matière"]
            cellules_ligne = lambda n: [nom_matiere(n['nom_matiere'])]
        else:
            colonnes_ligne = ["Matière", ETABLISSEMENT, "Grade", "Colleur"]
            cellules_ligne = lambda n: [nom_matiere(n['nom_matiere']), etablissement(n), grade(n), colleur(n)]
    elif regroupement == PAR_COLLEUR:
        colonnes_groupe = ["Colleur", ETABLISSEMENT, "Grade"]
        colonnes_ligne = ["Matière"]
        cle_groupe = lambda n: n['colleur_id']
        cellules_groupe = lambda n: [colleur(n), etablissement(n), grade(n)]
        ordre_groupe = lambda n: (_ordre_nom(n['colleur__user__last_name']), _ordre_nom(n['colleur__user__first_name']), n['colleur_id'])
        cellules_ligne = lambda n: [nom_matiere(n['nom_matiere'])]
    else:
        regroupement = PAR_MATIERE
        colonnes_groupe = ["Matière"]
        colonnes_ligne = [ETABLISSEMENT, "Grade", "Colleur"]
        cle_groupe = lambda n: n['nom_matiere']
        cellules_groupe = lambda n: [nom_matiere(n['nom_matiere'])]
        ordre_groupe = lambda n: (n['nom_matiere'],)
        cellules_ligne = lambda n: [etablissement(n), grade(n), colleur(n)]
    detail = detail_valable(regroupement, detail)
    # ordre des lignes : celui des cellules (établissement inconnu en dernier), puis le colleur
    # pour un détail par colleur (deux homonymes restent sur deux lignes)
    par_colleur = detail == PAR_COLLEUR
    ordre_ligne = lambda n: (tuple((texte == INCONNU, texte.lower()) for texte in cellules_ligne(n))
                             + ((n['colleur_id'],) if par_colleur else ()))

    groupes, ordres, lignes_par_groupe = {}, {}, {}
    for n in notes:
        cle = cle_groupe(n)
        if cle not in groupes:
            sous_titre = ""
            if regroupement == PAR_CLASSE:
                categorie = categories_classe[n['classe_id']]
                effectif = effectifs.get(n['classe_id'], 0)
                sous_titre = "{} · {} élève{}".format(categorie.libelle_annee, effectif, "s" if effectif > 1 else "")
            groupes[cle] = Groupe(cellules_groupe(n), sous_titre, total=vide())
            ordres[cle] = ordre_groupe(n)
            lignes_par_groupe[cle] = {}
        colonne = rang[categories_classe[n['classe_id']]]
        groupes[cle].total[colonne] += n['temps']
        cle_ligne = ordre_ligne(n)
        if cle_ligne not in lignes_par_groupe[cle]:
            lignes_par_groupe[cle][cle_ligne] = Ligne([Cellule(t) for t in cellules_ligne(n)], vide())
        lignes_par_groupe[cle][cle_ligne].minutes[colonne] += n['temps']

    # colonne Établissement masquée : retirée des en-têtes et des cellules
    if not avec_etablissement:
        if ETABLISSEMENT in colonnes_groupe:
            indice = colonnes_groupe.index(ETABLISSEMENT)
            colonnes_groupe = colonnes_groupe[:indice] + colonnes_groupe[indice + 1:]
            for groupe in groupes.values():
                del groupe.cellules[indice]
        if ETABLISSEMENT in colonnes_ligne:
            indice = colonnes_ligne.index(ETABLISSEMENT)
            colonnes_ligne = colonnes_ligne[:indice] + colonnes_ligne[indice + 1:]
            for lignes in lignes_par_groupe.values():
                for ligne in lignes.values():
                    del ligne.cellules[indice]

    liste = []
    for cle in sorted(groupes, key=lambda c: ordres[c]):
        groupe = groupes[cle]
        if detail != SANS_DETAIL:
            groupe.lignes = [lignes_par_groupe[cle][c] for c in sorted(lignes_par_groupe[cle])]
            _fusionner(groupe.lignes, len(colonnes_ligne) - 1)
        liste.append(groupe)
    total = [sum(g.total[i] for g in liste) for i in range(len(categories))]
    return Recapitulatif(regroupement, detail, categories, colonnes_groupe,
                         colonnes_ligne if detail != SANS_DETAIL else [],
                         liste, total)


# ---------- exports ----------

def heures(minutes):
    """Minutes → heures décimales (10 h 30 → 10,5) ; None si aucune heure (case vide)."""
    return minutes / 60 if minutes else None


def lignes_export(recap):
    """(en-têtes, lignes, fusions, lignes en gras) du fichier exporté.

    Avec le détail : une ligne par ligne de détail ; les cases du groupe et les colonnes
    « Total <catégorie> » (somme du groupe) couvrent toutes les lignes du groupe : fusionnées dans
    Excel (`fusions` : (première ligne, colonne, nombre de lignes), indices à partir de 0 dans
    les lignes de données) ; dans le CSV, le nom du groupe est répété (pour filtrer) et les totaux
    n'apparaissent que sur la première ligne (pour ne pas les compter plusieurs fois).
    Sans le détail : une ligne par groupe. Dans les deux cas, une ligne « Total général »."""
    categories = [c.libelle for c in recap.categories]
    entetes = list(recap.colonnes_groupe) + list(recap.colonnes_ligne) + categories
    if recap.detaille:
        entetes += ["Total {}".format(c) for c in categories]
    lignes, fusions = [], []
    nb_groupe, nb_texte = len(recap.colonnes_groupe), recap.nb_colonnes_texte
    for groupe in recap.groupes:
        if not recap.detaille:
            lignes.append(list(groupe.cellules) + [heures(m) for m in groupe.total])
            continue
        premiere = len(lignes)
        for i, ligne in enumerate(groupe.lignes):
            textes = [c.texte for c in ligne.cellules]
            totaux = [heures(m) for m in groupe.total] if i == 0 else [None] * len(categories)
            lignes.append(list(groupe.cellules) + textes + [heures(m) for m in ligne.minutes] + totaux)
        if len(groupe.lignes) > 1:
            fusions += [(premiere, j, len(groupe.lignes)) for j in range(nb_groupe)]
            fusions += [(premiere, nb_texte + len(categories) + j, len(groupe.lignes)) for j in range(len(categories))]
    total = ["Total général"] + [None] * (nb_texte - 1) + [heures(m) for m in recap.total]
    if recap.detaille:
        total += [None] * len(categories)
    lignes.append(total)
    return entetes, lignes, fusions, {len(lignes) - 1}


def exporter(format_, recap, debut, fin):
    """Fichier CSV ou Excel du récapitulatif affiché (accueil/exports.py)."""
    entetes, lignes, fusions, gras = lignes_export(recap)
    morceaux = [recap.regroupement] + (["par", recap.detail] if recap.detaille else [])
    nom = nom_de_fichier("recapitulatif", *morceaux, debut.strftime("%Y-%m"), fin.strftime("%Y-%m"),
                         extension=format_)
    if format_ == "xlsx":
        premiere_heure = recap.nb_colonnes_texte
        formats = {j: "0.00" for j in range(premiere_heure, len(entetes))}
        return reponse_xlsx(nom, entetes, lignes, feuille="Récapitulatif",
                            titre="Heures de colle du {} au {}".format(debut.strftime("%d/%m/%Y"), fin.strftime("%d/%m/%Y")),
                            colonnes_fixes=premiere_heure, formats=formats, fusions=fusions, gras=gras)
    # CSV : nom du groupe répété sur chaque ligne (les fusions n'existent pas)
    return reponse_csv(nom, entetes, lignes)
