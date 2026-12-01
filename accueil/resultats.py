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
"""
from dataclasses import dataclass, field

from django import forms
from django.db.models import Avg, Count, Max, Min, StdDev
from unidecode import unidecode

from accueil.exports import nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.models import Eleve, Note, Semaine
from accueil.semaines import FormulairePeriode

TRI_ALPHABETIQUE = "alpha"
TRI_MOYENNE = "moyenne"
CHOIX_TRI = ((TRI_ALPHABETIQUE, "Alphabétique"), (TRI_MOYENNE, "Par moyenne"))

NON_NOTE, ABSENT = 21, 22


class FiltreResultatsForm(FormulairePeriode):
    """Filtres de la page des résultats (en GET) : période et ordre des élèves."""
    tri = forms.ChoiceField(label="Ordre", choices=CHOIX_TRI, required=False, widget=forms.RadioSelect,
                            error_messages={"invalid_choice": "Ordre de tri inconnu."})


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
    """Trie les lignes sur place : ordre alphabétique (nom, prénom), ou par moyenne décroissante,
    les élèves sans moyenne à la fin (puis ordre alphabétique)."""
    if tri == TRI_MOYENNE:
        lignes.sort(key=lambda l: (l.moyenne is None, -(l.moyenne or 0), l.cle_alphabetique))
    else:
        lignes.sort(key=lambda l: l.cle_alphabetique)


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
        titre = "Résultats de {} en {}".format(classe.nom, matiere.nom.title())
        if semin and semax:
            titre += ", semaines {} à {}".format(semin.numero, semax.numero)
        return reponse_xlsx(nom, entetes, lignes, feuille="{} {}".format(classe.nom, matiere.nom.title()),
                            titre=titre, colonnes_fixes=4, formats={3: "0.00"})
    return reponse_csv(nom, entetes, lignes)
