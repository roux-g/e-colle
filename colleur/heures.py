"""Heures de colle d'un colleur (page « Mes heures de colle », menu « Décompte »).

Heures effectuées : celles des notes (une note = la durée de sa matière, pour un élève) ; les colles
prévues (CollePrevue) n'en font pas partie. Heures ramassées : celles que le dernier ramassage du
secrétariat a comptées (Decompte, cumul depuis le début de l'année). Les matières de même nom
(durées ou langues différentes) sont regroupées, comme dans les ramassages. Les heures de deux
classes ne sont jamais additionnées : elles peuvent être payées à des taux différents.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from django.db.models import Sum

from accueil.models import Classe, Decompte, Matiere, Note, Ramassage
from accueil.models.matiere import afficheur_noms, cle_matiere


@dataclass
class Heures:
    """Minutes effectuées et ramassées (une case du tableau)."""
    effectuees: int = 0
    ramassees: int = 0

    def __bool__(self):
        return bool(self.effectuees or self.ramassees)


@dataclass
class LigneClasse:
    classe: Classe
    mois: list    # Heures, une par mois du tableau
    total: Heures


def decompte(colleur):
    """(mois, matières) : les mois où le colleur a des heures (premier jour de chacun), communs à
    toutes les matières pour que les tableaux se comparent, et la liste des (nom de la matière,
    [LigneClasse…]). Une classe figure dans une matière si le colleur l'y enseigne, ou s'il y a des
    heures (matière ou classe retirée depuis au colleur)."""
    matieres = {m.pk: m for m in Matiere.objects.all()}
    heures = defaultdict(Heures)  # (nom de la matière en minuscules, classe, mois) -> Heures
    notes = (Note.objects.filter(colleur=colleur).order_by()
             .values_list('matiere_id', 'classe_id', 'date_colle__year', 'date_colle__month')
             .annotate(temps=Sum('matiere__temps')))
    for matiere, classe, annee, numero, temps in notes:
        heures[matieres[matiere].nom.lower(), classe, annee * 12 + numero - 1].effectuees += temps
    dernier = Ramassage.objects.order_by('moisFin').last()
    if dernier is not None:
        for d in Decompte.objects.filter(ramassage=dernier, colleur=colleur):
            heures[matieres[d.matiere_id].nom.lower(), d.classe_id, d.mois].ramassees += d.temps

    mois = sorted({m for _, _, m in heures})  # nombre de mois depuis l'an 0, comme Decompte.mois
    lignes = {(nom, classe) for nom, classe, _ in heures}
    siennes = {m.nom.lower() for m in colleur.matieres.all()}
    for classe in colleur.classes.prefetch_related('matieres'):
        lignes |= {(m.nom.lower(), classe.pk) for m in classe.matieres.all() if m.nom.lower() in siennes}

    afficher, resultat = afficheur_noms(), []
    classes = list(Classe.objects.filter(pk__in={classe for _, classe in lignes}))  # par année puis nom
    for matiere in sorted(matieres.values(), key=cle_matiere):
        nom = matiere.nom.lower()
        concernees = [c for c in classes if (nom, c.pk) in lignes]
        if not concernees or any(cle == nom for cle, _ in resultat):
            continue
        tableau = []
        for classe in concernees:
            cases = [heures.get((nom, classe.pk, m), Heures()) for m in mois]
            tableau.append(LigneClasse(classe, cases, Heures(sum(c.effectuees for c in cases),
                                                             sum(c.ramassees for c in cases))))
        resultat.append((nom, tableau))
    return [date(m // 12, m % 12 + 1, 1) for m in mois], [(afficher(nom), tableau) for nom, tableau in resultat]
