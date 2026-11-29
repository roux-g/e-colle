"""Semaines modèles (lot 1d du chantier « interface ») : colles prévues par un colleur en dupliquant
une semaine du tableau des notes, avec rotation des groupes.

Une colle prévue (`CollePrevue`) n'est pas une note : elle ne compte ni dans le ramassage, ni dans
les moyennes, et n'est visible ni des élèves ni de l'application mobile. La noter (tableau des
notes, agenda ou page complète) crée les notes par la déclaration d'une colle
(colleur/declaration.py), qui supprime alors les colles prévues du même créneau.
"""
from itertools import groupby

from django.core.exceptions import ValidationError
from django.db import transaction

from accueil.models import CollePrevue, DecalageGroupes, Groupe, Note, Semaine

from .declaration import NB_ELEVES, Declaration, eleve_concerne, groupes_par_semestre, nom_eleve, semestre

DECALAGE_MAX = 30


# ---------- décalage des groupes ----------

def decalage(colleur, classe, matiere):
    reglage = DecalageGroupes.objects.filter(colleur=colleur, classe=classe, matiere=matiere).first()
    return reglage.decalage if reglage else 1


def regler_decalage(colleur, classe, matiere, texte):
    texte = (texte or "").strip().replace("+", "")
    try:
        valeur = int(texte)
    except ValueError:
        raise ValidationError("Décalage : un nombre entier (par exemple 1, 0 ou -1).")
    if abs(valeur) > DECALAGE_MAX:
        raise ValidationError("Décalage : entre -{0} et {0}.".format(DECALAGE_MAX))
    DecalageGroupes.objects.update_or_create(colleur=colleur, classe=classe, matiere=matiere,
                                             defaults={"decalage": valeur})
    return valeur


# ---------- élèves d'une colle prévue ----------

def eleves_prevue(prevue):
    """Élèves de la colle prévue : ceux de son groupe concernés par la matière (au semestre de la
    semaine), sinon sa liste d'élèves ; par ordre alphabétique, au plus 3."""
    if prevue.groupe_id:
        num = semestre(prevue.classe, prevue.semaine)
        membres = prevue.groupe.groupe2eleve if num == 2 else prevue.groupe.groupeeleve
        eleves = [e for e in membres.select_related("user") if eleve_concerne(e, prevue.matiere, prevue.classe, num)]
    else:
        eleves = list(prevue.eleves.select_related("user"))
    eleves.sort(key=lambda e: (e.user.last_name.lower(), e.user.first_name.lower()))
    return eleves[:NB_ELEVES]


def prevues_du_colleur(colleur, **filtres):
    return (CollePrevue.objects.filter(colleur=colleur, **filtres)
            .select_related("semaine", "classe", "matiere", "groupe"))


# ---------- duplication d'une semaine ----------

def semaine_cible(colleur, classe, matiere):
    """Semaine qui suit la dernière semaine ayant des notes ou des colles prévues (None s'il n'y en a
    pas ; la première semaine du calendrier si le tableau est vide)."""
    lundis = list(Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere)
                  .values_list("semaine__lundi", flat=True).order_by("-semaine__lundi")[:1])
    lundis += list(CollePrevue.objects.filter(colleur=colleur, classe=classe, matiere=matiere)
                   .values_list("semaine__lundi", flat=True).order_by("-semaine__lundi")[:1])
    if not lundis:
        return Semaine.objects.order_by("lundi").first()
    return Semaine.objects.filter(lundi__gt=max(lundis)).order_by("lundi").first()


def _groupe_decale(groupe, pas, groupes_cible, tous):
    """Groupe obtenu en avançant de `pas` places (cycliquement) dans la liste des groupes de la
    semaine cible (ceux qui ont des élèves concernés par la matière)."""
    ids = [g["id"] for g in groupes_cible] or [g.pk for g in tous]
    if groupe.pk in ids:
        rang = ids.index(groupe.pk)
    else:  # groupe absent de la liste (autre semestre…) : place d'après son numéro
        rang = sum(1 for g in tous if g.pk in ids and g.nom < groupe.nom)
    return Groupe.objects.get(pk=ids[(rang + pas) % len(ids)])


def dupliquer(colleur, classe, matiere, numero_source):
    """Crée, pour la semaine qui suit la dernière semaine du tableau, des colles prévues sur le
    modèle de la semaine `numero_source` (mêmes jours et heures), groupes décalés de
    décalage × (écart entre les numéros de semaine de colle). Renvoie (semaine cible, nombre)."""
    source = Semaine.objects.filter(numero=numero_source).first()
    if source is None:
        raise ValidationError("Semaine inconnue.")
    cible = semaine_cible(colleur, classe, matiere)
    if cible is None:
        raise ValidationError("Aucune semaine de colle après la dernière semaine du tableau : ajoutez-en dans le "
                              "calendrier (administrateur) avant de dupliquer.")
    pas = decalage(colleur, classe, matiere) * (cible.numero - source.numero)
    groupes_cible = groupes_par_semestre(classe, matiere)[semestre(classe, cible)]
    tous = list(Groupe.objects.filter(classe=classe).order_by("nom"))
    num_source = semestre(classe, source)

    # colles de la semaine source : (jour, heure) -> [groupes], [élèves sans groupe]
    modeles = {}
    notes = Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine=source) \
        .select_related("eleve__groupe", "eleve__groupe2")
    for note in notes:
        groupes, isoles = modeles.setdefault((note.jour, note.heure), ([], []))
        groupe = None if note.eleve is None else (note.eleve.groupe2 if num_source == 2 else note.eleve.groupe)
        if groupe is not None:
            if groupe not in groupes:
                groupes.append(groupe)
        elif note.eleve is not None:
            isoles.append(note.eleve)
    for prevue in prevues_du_colleur(colleur, classe=classe, matiere=matiere, semaine=source):
        groupes, isoles = modeles.setdefault((prevue.jour, prevue.heure), ([], []))
        if prevue.groupe is not None:
            if prevue.groupe not in groupes:
                groupes.append(prevue.groupe)
        else:
            isoles += list(prevue.eleves.all())
    if not modeles:
        raise ValidationError("La semaine {} n'a aucune colle à dupliquer.".format(numero_source))

    nombre = 0
    with transaction.atomic():
        for (jour, heure), (groupes, isoles) in sorted(modeles.items(), key=lambda m: m[0]):
            for groupe in groupes:
                CollePrevue.objects.create(colleur=colleur, classe=classe, matiere=matiere, semaine=cible, jour=jour,
                                           heure=heure, groupe=_groupe_decale(groupe, pas, groupes_cible, tous))
                nombre += 1
            if isoles:
                prevue = CollePrevue.objects.create(colleur=colleur, classe=classe, matiere=matiere, semaine=cible,
                                                    jour=jour, heure=heure)
                prevue.eleves.set(isoles)
                nombre += 1
    return cible, nombre


# ---------- noter une colle prévue ----------

def noter(colleur, prevue, valeurs):
    """Crée les notes de la colle prévue (valeur vide = n.n) avec les contrôles de la déclaration ;
    la colle prévue est alors supprimée. `valeurs` : {pk élève: texte}. Lève ValidationError."""
    eleves = eleves_prevue(prevue)
    if not eleves:
        raise ValidationError("Aucun élève pour cette colle : utilisez la page complète.")
    donnees = {"semaine": prevue.semaine.numero, "jour": prevue.jour, "heures": prevue.heure // 60,
               "minutes": prevue.heure % 60, "groupe": "", "eleves-TOTAL_FORMS": NB_ELEVES,
               "eleves-INITIAL_FORMS": 0, "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": NB_ELEVES}
    for i in range(NB_ELEVES):
        eleve = eleves[i] if i < len(eleves) else None
        donnees["eleves-{}-eleve".format(i)] = str(eleve.pk) if eleve else ""
        donnees["eleves-{}-note".format(i)] = valeurs.get(eleve.pk, "") if eleve else ""
        donnees["eleves-{}-commentaire".format(i)] = ""
        donnees["eleves-{}-id".format(i)] = ""
    declaration = Declaration(colleur, prevue.classe, prevue.matiere, data=donnees, prevue=prevue)
    if not declaration.is_valid():
        raise ValidationError(erreurs_declaration(declaration, eleves) or ["Saisie refusée."])
    declaration.save()
    return declaration


def erreurs_declaration(declaration, eleves):
    """Messages d'erreur d'une déclaration refusée, à afficher en notification."""
    erreurs = list(declaration.form.non_field_errors())
    for champ, liste in declaration.form.errors.items():
        if champ != "__all__":
            erreurs += liste
    for i, f in enumerate(declaration.formset):
        nom = nom_eleve(eleves[i]) if i < len(eleves) else ""
        erreurs += ["{} : {}".format(nom, e) for liste in f.errors.values() for e in liste]
    return erreurs


def changer_groupe_prevue(prevue, valeur):
    groupes = groupes_par_semestre(prevue.classe, prevue.matiere)[semestre(prevue.classe, prevue.semaine)]
    groupe = next((g for g in groupes if str(g["id"]) == str(valeur)), None)
    if groupe is None:
        raise ValidationError("Groupe inconnu, ou sans élève concerné par cette matière.")
    prevue.groupe_id = groupe["id"]
    prevue.save(update_fields=["groupe"])
    prevue.eleves.clear()
