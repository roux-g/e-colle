"""Résultats d'une classe dans une matière : tableau des notes par élève et par semaine, moyennes,
rangs, statistiques des colleurs, et exports CSV / Excel.

Partagé par les pages « Résultats » du colleur (colleur.views.resultat) et du secrétariat
(secretariat.views.resultats). Remplace `Note.objects.classe2resultat`, qui faisait une requête
par élève et par semaine : ici, une requête pour les notes, une pour les élèves, une pour les
semaines. Rien ne change dans la base.

Règles conservées de l'ancien calcul :
- les élèves affichés sont les élèves actuels de la classe, avec leurs notes dans la matière ;
- une colonne par semaine ayant au moins une note sur la période ;
- moyenne = moyenne des notes chiffrées (0 à 20 : « n.n » = 21 et « Abs » = 22 sont exclues) ;
- rang : du meilleur au moins bon, les moyennes égales (à 1e-6 près) partagent le même rang.

Résultats d'un élève dans toutes ses matières (page « Élèves » du professeur principal,
colleur.views.eleves) : `resultats_eleve`, mêmes cases, moyennes et rangs ; exports de cette page
(`exporter_eleve` : l'élève affiché ; `exporter_synthese` : moyenne et rang de chaque élève de la
classe dans chaque matière).
"""
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django import forms
from django.db.models import Avg, Count, Max, Min, StdDev
from unidecode import unidecode

from accueil.exports import nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.models import Eleve, Matiere, Note, Semaine
from accueil.models.matiere import afficher_nom
from accueil.semaines import FormulairePeriode

# Ordre des élèves, choisi par les en-têtes « Élève » et « Moyenne » du tableau (un clic, puis un
# second pour l'ordre inverse). « moyenne » (meilleure moyenne en haut) garde le sens de l'ancienne
# option « Par moyenne » : les anciennes adresses restent valables.
TRI_ALPHABETIQUE = "alpha"            # A → Z
TRI_ALPHABETIQUE_INVERSE = "-alpha"   # Z → A
TRI_MOYENNE = "moyenne"               # meilleure moyenne en haut
TRI_MOYENNE_INVERSE = "-moyenne"      # plus faible moyenne en haut
CHOIX_TRI = ((TRI_ALPHABETIQUE, "Alphabétique"), (TRI_ALPHABETIQUE_INVERSE, "Alphabétique inverse"),
             (TRI_MOYENNE, "Par moyenne"), (TRI_MOYENNE_INVERSE, "Par moyenne, la plus faible d'abord"))

NON_NOTE, ABSENT = 21, 22


class FiltreResultatsForm(FormulairePeriode):
    """Filtres de la page des résultats (en GET) : période et ordre des élèves (champ caché de la
    bande d'options, changé par les en-têtes du tableau)."""
    tri = forms.ChoiceField(label="Ordre", choices=CHOIX_TRI, required=False, widget=forms.HiddenInput,
                            error_messages={"invalid_choice": "Ordre de tri inconnu."})


# colonne triable : (ordre au premier clic, ordre inverse, aria-sort de chacun, icône de chacun,
# bulle d'aide du lien selon l'ordre qu'il donne)
_COLONNES_TRI = {
    'eleve': (TRI_ALPHABETIQUE, TRI_ALPHABETIQUE_INVERSE, ("ascending", "descending"),
              ("bi-sort-alpha-down", "bi-sort-alpha-up"), ("Trier de A à Z", "Trier de Z à A")),
    'moyenne': (TRI_MOYENNE, TRI_MOYENNE_INVERSE, ("descending", "ascending"),
                ("bi-sort-numeric-down-alt", "bi-sort-numeric-down"),
                ("Meilleure moyenne en premier", "Plus faible moyenne en premier")),
}


def entetes_tri(tri, parametres):
    """Liens des en-têtes triables du tableau des résultats : {'eleve': …, 'moyenne': …}. Chacun
    donne `requete` (`parametres` de l'adresse complétés par l'ordre obtenu en cliquant), `titre`
    (bulle d'aide), `aria` (attribut aria-sort, None si la colonne n'est pas celle du tri), `icone`
    et `actif`."""
    liens = {}
    for colonne, (premier, inverse, arias, icones, titres) in _COLONNES_TRI.items():
        rang = (premier, inverse).index(tri) if tri in (premier, inverse) else None
        suivant = 1 if rang == 0 else 0
        liens[colonne] = {
            'requete': urlencode(dict(parametres, tri=(premier, inverse)[suivant])),
            'titre': titres[suivant],
            'aria': arias[rang] if rang is not None else None,
            'icone': icones[rang] if rang is not None else "bi-arrow-down-up",
            'actif': rang is not None,
        }
    return liens


def nettoyer(texte):
    """Texte sur une seule ligne, sans espaces superflues (y compris insécables ou retours à la
    ligne laissés par un import)."""
    return " ".join((texte or "").split())


def nom_famille(user):
    return nettoyer(user.last_name).upper()


def prenom(user):
    return nettoyer(user.first_name).title()


def libelle_note(valeur):
    """« 12 », « n.n. » ou « Abs »."""
    return {NON_NOTE: "n.n.", ABSENT: "Abs"}.get(valeur, str(valeur))


@dataclass
class NoteCase:
    """Une note dans une case du tableau (élève × semaine)."""
    note: int
    colleur: str
    commentaire: str

    @property
    def chiffree(self):
        return self.note <= 20

    @property
    def libelle(self):
        return libelle_note(self.note)


class Case(list):
    """Notes d'un élève dans une semaine (liste de NoteCase, dans l'ordre des colles)."""

    @property
    def commentee(self):
        return any(note.commentaire for note in self)

    @property
    def infobulle(self):
        """Texte de l'infobulle : colleur, note et commentaire de chaque note."""
        return "\n\n".join("{} : {}{}".format(note.colleur or "Colleur inconnu", note.libelle,
                                               "\n" + note.commentaire if note.commentaire else "")
                           for note in self)

    @property
    def valeur_export(self):
        """Contenu exporté : la note (nombre) s'il y en a une seule et chiffrée, sinon les notes en
        texte (« 12 | 15 », « Abs »), None si la case est vide."""
        if len(self) == 1 and self[0].chiffree:
            return self[0].note
        return " | ".join(note.libelle for note in self) or None


@dataclass
class LigneResultat:
    eleve: Eleve
    nom: str
    prenom: str
    cases: list  # une Case par semaine affichée
    moyenne: float = None
    rang: int = None
    nb_notes: int = 0

    @property
    def cle_alphabetique(self):
        # sans tenir compte des majuscules ni des accents (« Émile » entre « Dupont » et « Fabre »)
        return (unidecode(self.nom).casefold(), unidecode(self.prenom).casefold(), self.eleve.pk)


@dataclass
class Resultats:
    semaines: list
    lignes: list = field(default_factory=list)

    @property
    def nb_notes(self):
        return sum(ligne.nb_notes for ligne in self.lignes)


def _notes(matiere, classe, semin, semax):
    notes = Note.objects.filter(matiere=matiere, eleve__classe=classe)
    if semin:
        notes = notes.filter(semaine__lundi__gte=semin.lundi)
    if semax:
        notes = notes.filter(semaine__lundi__lte=semax.lundi)
    return notes


def calculer_rangs(lignes):
    """Rang de chaque ligne ayant une moyenne : 1 pour la meilleure, ex aequo au même rang."""
    classees = sorted((ligne for ligne in lignes if ligne.moyenne is not None), key=lambda l: -l.moyenne)
    for i, ligne in enumerate(classees):
        if i and classees[i - 1].moyenne - ligne.moyenne < 1e-6:
            ligne.rang = classees[i - 1].rang
        else:
            ligne.rang = i + 1


def trier(lignes, tri):
    """Trie les lignes sur place : ordre alphabétique (nom, prénom), éventuellement inversé, ou par
    moyenne (meilleure ou plus faible d'abord), les élèves sans moyenne toujours à la fin (puis dans
    l'ordre alphabétique)."""
    if tri in (TRI_MOYENNE, TRI_MOYENNE_INVERSE):
        signe = -1 if tri == TRI_MOYENNE else 1
        lignes.sort(key=lambda l: (l.moyenne is None, signe * (l.moyenne or 0), l.cle_alphabetique))
    else:
        lignes.sort(key=lambda l: l.cle_alphabetique, reverse=tri == TRI_ALPHABETIQUE_INVERSE)


def resultats_classe(matiere, classe, semin=None, semax=None, tri=TRI_ALPHABETIQUE):
    """Tableau des résultats de la classe dans la matière, de la semaine semin à semax incluses
    (None : sans limite)."""
    notes = list(_notes(matiere, classe, semin, semax)
                 .values('eleve_id', 'semaine_id', 'note', 'commentaire',
                         'colleur__user__first_name', 'colleur__user__last_name')
                 .order_by('date_colle', 'heure', 'pk'))
    semaines = list(Semaine.objects.filter(pk__in={n['semaine_id'] for n in notes}).order_by('lundi'))
    colonne = {semaine.pk: i for i, semaine in enumerate(semaines)}
    lignes = {}
    for eleve in Eleve.objects.filter(classe=classe).select_related('user'):
        lignes[eleve.pk] = LigneResultat(eleve, nom_famille(eleve.user), prenom(eleve.user), [Case() for _ in semaines])
    for n in notes:
        ligne = lignes.get(n['eleve_id'])
        if ligne is None:
            continue
        colleur = " ".join(filter(None, (nettoyer(n['colleur__user__first_name']).title(),
                                         nettoyer(n['colleur__user__last_name']).upper())))
        ligne.cases[colonne[n['semaine_id']]].append(NoteCase(n['note'], colleur, (n['commentaire'] or "").strip()))
        ligne.nb_notes += 1
    lignes = list(lignes.values())
    for ligne in lignes:
        chiffrees = [note.note for case in ligne.cases for note in case if note.chiffree]
        if chiffrees:
            ligne.moyenne = sum(chiffrees) / len(chiffrees)
    calculer_rangs(lignes)
    trier(lignes, tri)
    return Resultats(semaines, lignes)


def _sur_periode(notes, semin, semax):
    if semin:
        notes = notes.filter(semaine__lundi__gte=semin.lundi)
    if semax:
        notes = notes.filter(semaine__lundi__lte=semax.lundi)
    return notes


def _nom_colleur(note):
    return " ".join(filter(None, (nettoyer(note['colleur__user__first_name']).title(),
                                  nettoyer(note['colleur__user__last_name']).upper())))


@dataclass
class LigneMatiere:
    """Une matière dans les résultats d'un élève."""
    matiere: Matiere
    cases: list  # une Case par semaine affichée
    moyenne: float = None
    rang: int = None
    nb_notes: int = 0


def resultats_eleve(eleve, semin=None, semax=None):
    """Résultats d'un élève, de la semaine semin à semax incluses (None : sans limite) : une ligne
    par matière où il a au moins une note sur la période, une colonne par semaine où il en a une.
    Moyenne : notes chiffrées. Rang : parmi les élèves actuels de sa classe, comme sur la page des
    résultats de la classe (resultats_classe), les ex aequo partageant le même rang."""
    notes = list(_sur_periode(Note.objects.filter(eleve=eleve), semin, semax)
                 .values('matiere_id', 'semaine_id', 'note', 'commentaire',
                         'colleur__user__first_name', 'colleur__user__last_name')
                 .order_by('date_colle', 'heure', 'pk'))
    semaines = list(Semaine.objects.filter(pk__in={n['semaine_id'] for n in notes}).order_by('lundi'))
    colonne = {semaine.pk: i for i, semaine in enumerate(semaines)}
    lignes = {matiere.pk: LigneMatiere(matiere, [Case() for _ in semaines])
              for matiere in Matiere.objects.filter(pk__in={n['matiere_id'] for n in notes}).order_by('nom', 'lv', 'temps')}
    for n in notes:
        ligne = lignes[n['matiere_id']]
        ligne.cases[colonne[n['semaine_id']]].append(NoteCase(n['note'], _nom_colleur(n), (n['commentaire'] or "").strip()))
        ligne.nb_notes += 1
    for ligne in lignes.values():
        chiffrees = [note.note for case in ligne.cases for note in case if note.chiffree]
        if chiffrees:
            ligne.moyenne = sum(chiffrees) / len(chiffrees)
    if eleve.classe_id:
        # moyennes des autres élèves de la classe, dans les mêmes matières et sur la même période
        autres = (_sur_periode(Note.objects.filter(eleve__classe=eleve.classe_id, matiere__in=list(lignes), note__lte=20)
                               .exclude(eleve=eleve), semin, semax)
                  .values('matiere', 'eleve').order_by('matiere', 'eleve').annotate(moyenne=Avg('note')))
        meilleurs = {}
        for autre in autres:
            ligne = lignes[autre['matiere']]
            if ligne.moyenne is not None and autre['moyenne'] - ligne.moyenne >= 1e-6:
                meilleurs[ligne.matiere.pk] = meilleurs.get(ligne.matiere.pk, 0) + 1
        for ligne in lignes.values():
            if ligne.moyenne is not None:
                ligne.rang = meilleurs.get(ligne.matiere.pk, 0) + 1
    return Resultats(semaines, list(lignes.values()))


def statistiques_colleurs(matiere, classe, semin=None, semax=None):
    """Statistiques par colleur (moyenne, min, max, écart-type des notes chiffrées, heures de
    colle), puis pour l'ensemble (« Global ») : (global, liste par colleur). Comme avant, elles
    portent sur les notes de la classe (élèves fictifs compris pour les heures)."""
    notes = Note.objects.filter(classe=classe, matiere=matiere)
    if semin:
        notes = notes.filter(semaine__lundi__gte=semin.lundi)
    if semax:
        notes = notes.filter(semaine__lundi__lte=semax.lundi)
    calculs = dict(moyenne=Avg('note'), minimum=Min('note'), maximum=Max('note'), ecart_type=StdDev('note'))
    chiffrees = notes.exclude(note__gt=20)
    par_colleur = {x['colleur']: x for x in chiffrees.values('colleur').order_by('colleur').annotate(**calculs)}
    lignes = []
    for x in (notes.values('colleur', 'colleur__user__first_name', 'colleur__user__last_name')
              .order_by('colleur__user__last_name', 'colleur__user__first_name').annotate(nb=Count('pk'))):
        ligne = dict(par_colleur.get(x['colleur'], {}))
        ligne['nom'] = " ".join(filter(None, (nettoyer(x['colleur__user__first_name']).title(),
                                              nettoyer(x['colleur__user__last_name']).upper())))
        ligne['heures'] = x['nb'] * matiere.temps
        lignes.append(ligne)
    total = chiffrees.aggregate(**calculs)
    total['heures'] = notes.count() * matiere.temps
    return total, lignes


# ---------- exports ----------

def _tableau_export(resultats):
    entetes = ["Nom", "Prénom", "Rang", "Moyenne"] + ["S{}".format(s.numero) for s in resultats.semaines]
    lignes = [[ligne.nom, ligne.prenom, ligne.rang, ligne.moyenne] + [case.valeur_export for case in ligne.cases]
              for ligne in resultats.lignes]
    return entetes, lignes


def _nom_export(classe, matiere, semin, semax, extension):
    periode = "S{}-S{}".format(semin.numero, semax.numero) if semin and semax else ""
    return nom_de_fichier("resultats", classe.nom, matiere.nom, periode, extension=extension)


def exporter(format_, classe, matiere, semin, semax, tri=TRI_ALPHABETIQUE):
    """Réponse HTTP : fichier CSV (format_ = "csv") ou Excel ("xlsx") des résultats."""
    resultats = resultats_classe(matiere, classe, semin, semax, tri)
    entetes, lignes = _tableau_export(resultats)
    nom = _nom_export(classe, matiere, semin, semax, format_)
    if format_ == "xlsx":
        titre = "Résultats de {} en {}".format(classe.nom, matiere.nom_affiche)
        if semin and semax:
            titre += ", semaines {} à {}".format(semin.numero, semax.numero)
        return reponse_xlsx(nom, entetes, lignes, feuille="{} {}".format(classe.nom, matiere.nom_affiche),
                            titre=titre, colonnes_fixes=4, formats={3: "0.00"})
    return reponse_csv(nom, entetes, lignes)


# ---------- exports de la page « Élèves » (colleur.views.elevesExport) ----------

def libelles_matieres(matieres):
    """Nom affiché de chaque matière (avec sa langue vivante), la durée précisée pour celles qui
    portent le même nom (« Physique (20 min) », « Physique (30 min) ») : liste dans le même ordre."""
    noms = ["{} LV{}".format(afficher_nom(m.nom), m.lv) if m.lv else afficher_nom(m.nom) for m in matieres]
    return ["{} ({} min)".format(nom, m.temps) if noms.count(nom) > 1 else nom for m, nom in zip(matieres, noms)]


def _periode_titre(semin, semax):
    return ", semaines {} à {}".format(semin.numero, semax.numero) if semin and semax else ""


def _periode_fichier(semin, semax):
    return "S{}-S{}".format(semin.numero, semax.numero) if semin and semax else ""


def exporter_eleve(format_, eleve, semin, semax):
    """Fichier CSV ou Excel des résultats d'un élève (tableau de la page « Élèves ») : une ligne
    par matière, avec rang, moyenne et notes de chaque semaine."""
    resultats = resultats_eleve(eleve, semin, semax)
    libelles = libelles_matieres([ligne.matiere for ligne in resultats.lignes])
    entetes = ["Matière", "Rang", "Moyenne"] + ["S{}".format(s.numero) for s in resultats.semaines]
    lignes = [[libelle, ligne.rang, ligne.moyenne] + [case.valeur_export for case in ligne.cases]
              for libelle, ligne in zip(libelles, resultats.lignes)]
    nom, prenom_ = nom_famille(eleve.user), prenom(eleve.user)
    fichier = nom_de_fichier("resultats", nom, prenom_, _periode_fichier(semin, semax), extension=format_)
    if format_ == "xlsx":
        return reponse_xlsx(fichier, entetes, lignes, feuille="{} {}".format(nom, prenom_),
                            titre="Résultats de {} {}{}".format(prenom_, nom, _periode_titre(semin, semax)),
                            colonnes_fixes=3, formats={2: "0.00"})
    return reponse_csv(fichier, entetes, lignes)


def synthese_classe(classe, semin=None, semax=None):
    """Moyenne et rang de chaque élève de la classe dans chaque matière où la classe a au moins une
    note sur la période (mêmes calculs que la page des résultats, resultats_classe) :
    (matières, lignes), une ligne par élève (ordre alphabétique) = (LigneResultat de la première
    matière ou élève, [(moyenne, rang) par matière])."""
    matieres = list(Matiere.objects.filter(
        pk__in=_sur_periode(Note.objects.filter(eleve__classe=classe), semin, semax).values('matiere'))
        .order_by('nom', 'lv', 'temps'))
    par_eleve = {}
    for i, matiere in enumerate(matieres):
        for ligne in resultats_classe(matiere, classe, semin, semax).lignes:
            par_eleve.setdefault(ligne.eleve.pk, (ligne, [(None, None)] * len(matieres)))[1][i] = (ligne.moyenne, ligne.rang)
    if not matieres:  # aucune note : les élèves seuls
        for eleve in Eleve.objects.filter(classe=classe).select_related('user'):
            par_eleve[eleve.pk] = (LigneResultat(eleve, nom_famille(eleve.user), prenom(eleve.user), []), [])
    lignes = sorted(par_eleve.values(), key=lambda x: x[0].cle_alphabetique)
    return matieres, lignes


def exporter_synthese(format_, classe, semin, semax):
    """Fichier CSV ou Excel de synthèse de la classe : une ligne par élève, sa moyenne et son rang
    dans chaque matière."""
    matieres, lignes = synthese_classe(classe, semin, semax)
    entetes = ["Nom", "Prénom"]
    for libelle in libelles_matieres(matieres):
        entetes += ["{} : moyenne".format(libelle), "{} : rang".format(libelle)]
    donnees = [[ligne.nom, ligne.prenom] + [valeur for paire in valeurs for valeur in paire]
               for ligne, valeurs in lignes]
    fichier = nom_de_fichier("synthese", classe.nom, _periode_fichier(semin, semax), extension=format_)
    if format_ == "xlsx":
        return reponse_xlsx(fichier, entetes, donnees, feuille=classe.nom,
                            titre="Synthèse des résultats de {}{}".format(classe.nom, _periode_titre(semin, semax)),
                            colonnes_fixes=2, formats={2 + 2 * i: "0.00" for i in range(len(matieres))})
    return reponse_csv(fichier, entetes, donnees)
