"""Tableau des notes d'un colleur dans une classe (lot 1b du chantier « interface ») : données du
tableau et modifications sur place (note, élève, groupe d'une colle, semaine d'un bloc).

Les fonctions `changer_*` lèvent ValidationError avec un message clair si la modification est
refusée ; elles ne vérifient pas les droits (les vues ne leur passent que des notes du colleur,
dans sa matière courante et ses classes).
"""
from itertools import groupby

from django.core.exceptions import ValidationError
from django.db import transaction

from accueil.models import Eleve, Groupe, Note, Programme, Semaine

from .declaration import (FICTIF, NB_ELEVES, NN, eleves_classe, groupes_par_semestre, lire_note, nom_eleve,
                          numero_semestre2, semestre, texte_note)

SANS_GROUPE = 1000  # rang des élèves sans groupe (et des élèves fictifs) dans une colle


# ---------- données du tableau ----------

def groupe_de(note, num_semestre):
    """Groupe actuel de l'élève de la note (selon le semestre de la semaine), ou None."""
    if note.eleve is None:
        return None
    return note.eleve.groupe2 if num_semestre == 2 else note.eleve.groupe


def tableau(colleur, classe, matiere):
    """Lignes du tableau des notes : semaines de la plus récente à la plus ancienne, colles dans
    l'ordre chronologique de la semaine, puis élèves par groupe et par nom. Chaque ligne porte la
    note et, sur la première ligne d'une semaine, d'une colle ou d'un groupe, la cellule fusionnée
    correspondante (avec son nombre de lignes). Renvoie (lignes, avec_groupes, avec_programmes)."""
    notes = list(Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere)
                 .select_related("semaine", "eleve__user", "eleve__groupe", "eleve__groupe2"))
    semestre2 = numero_semestre2(classe)
    programmes = {}
    for programme in Programme.objects.filter(classe=classe, matiere=matiere).prefetch_related("semaine"):
        for semaine in programme.semaine.all():
            programmes.setdefault(semaine.pk, programme)
    avec_groupes = Groupe.objects.filter(classe=classe).exists()

    def rang(note):
        groupe = groupe_de(note, semestre(classe, note.semaine, semestre2))
        nom = (note.eleve.user.last_name.lower(), note.eleve.user.first_name.lower()) if note.eleve else ("~", "")
        return (groupe.nom if groupe else SANS_GROUPE, nom, note.pk)

    notes.sort(key=lambda n: (-n.semaine.numero, n.date_colle, n.heure) + rang(n))
    lignes = []
    for numero, (semaine, notes_semaine) in enumerate(groupby(notes, key=lambda n: n.semaine)):
        notes_semaine = list(notes_semaine)
        num_semestre = semestre(classe, semaine, semestre2)
        premiere_semaine = True
        for (date_colle, heure), notes_colle in groupby(notes_semaine, key=lambda n: (n.date_colle, n.heure)):
            notes_colle = list(notes_colle)
            premiere_colle = True
            for groupe, notes_groupe in groupby(notes_colle, key=lambda n: groupe_de(n, num_semestre)):
                notes_groupe = list(notes_groupe)
                for i, note in enumerate(notes_groupe):
                    ligne = {"note": note, "texte": texte_note(note.note), "paire": numero % 2 == 1}
                    if premiere_semaine:
                        ligne["semaine"] = {"semaine": semaine, "lignes": len(notes_semaine),
                                            "programme": programmes.get(semaine.pk)}
                    if premiere_colle:
                        ligne["colle"] = {"date": date_colle, "heure": heure, "lignes": len(notes_colle),
                                          "rattrapee": note.rattrapee}
                    if i == 0:
                        ligne["groupe"] = {"groupe": groupe, "lignes": len(notes_groupe)}
                    premiere_semaine = premiere_colle = False
                    lignes.append(ligne)
    return lignes, avec_groupes, bool(programmes)


# ---------- modifications sur place ----------

def colle_de(note):
    """Notes de la même colle (même colleur, classe, matière, semaine, date et heure)."""
    return Note.objects.filter(colleur=note.colleur, classe=note.classe, matiere=note.matiere, semaine=note.semaine,
                               date_colle=note.date_colle, heure=note.heure)


def verifier_semaine_eleves(note, eleves, exclues):
    """Colles de 20 min : un élève n'est noté qu'une fois par semaine dans la matière."""
    if note.matiere.temps != 20 or not eleves:
        return
    deja = (Note.objects.filter(semaine=note.semaine, matiere=note.matiere, colleur=note.colleur, eleve__in=eleves)
            .exclude(pk__in=exclues).select_related("eleve__user"))
    noms = sorted({nom_eleve(n.eleve) for n in deja})
    if noms:
        raise ValidationError("Déjà noté(e)s cette semaine dans cette matière : {}.".format(", ".join(noms)))


def changer_valeur(note, texte):
    note.note = lire_note(texte)
    note.save(update_fields=["note"])


def choix_eleves(classe):
    return [(FICTIF, "Élève fictif")] + [(str(e.pk), nom_eleve(e)) for e in eleves_classe(classe)]


def changer_eleve(note, valeur):
    """Attribue la note à un autre élève de la classe (ou à un élève fictif)."""
    if valeur == FICTIF:
        eleve = None
    else:
        eleve = Eleve.objects.filter(pk=valeur if str(valeur).isdigit() else None, classe=note.classe).first()
        if eleve is None:
            raise ValidationError("Élève inconnu dans cette classe.")
        if colle_de(note).exclude(pk=note.pk).filter(eleve=eleve).exists():
            raise ValidationError("{} fait déjà partie de cette colle.".format(nom_eleve(eleve)))
        verifier_semaine_eleves(note, [eleve], [note.pk])
    note.eleve = eleve
    note.save(update_fields=["eleve"])


def groupes_de_la_semaine(note):
    """Groupes proposés pour la colle de cette note (ceux du semestre de la semaine)."""
    groupes = groupes_par_semestre(note.classe, note.matiere)
    return groupes[semestre(note.classe, note.semaine)]


def notes_du_groupe(note):
    """Notes de la même colle dont l'élève est (actuellement) dans le même groupe que celui de
    `note` : ce que remplace un changement de groupe."""
    num_semestre = semestre(note.classe, note.semaine)
    groupe = groupe_de(note, num_semestre)
    colle = colle_de(note).select_related("eleve__user", "eleve__groupe", "eleve__groupe2")
    return [n for n in colle if groupe_de(n, num_semestre) == groupe]


def changer_groupe(note, valeur, confirme=False):
    """Remplace les élèves du groupe de `note`, dans sa colle, par ceux d'un autre groupe : les
    notes des élèves qui partent sont effacées, les nouveaux élèves reçoivent « n.n ». Sans
    `confirme`, renvoie la liste des notes qui seraient perdues (autres que « n.n ») et ne fait rien
    s'il y en a ; sinon renvoie []."""
    groupe = next((g for g in groupes_de_la_semaine(note) if str(g["id"]) == str(valeur)), None)
    if groupe is None:
        raise ValidationError("Groupe inconnu, ou sans élève concerné par cette matière.")
    nouveaux = groupe["eleves"][:NB_ELEVES]
    anciennes = notes_du_groupe(note)
    exclues = [n.pk for n in anciennes]
    if colle_de(note).exclude(pk__in=exclues).filter(eleve__in=nouveaux).exists():
        raise ValidationError("Un élève du groupe {} fait déjà partie de cette colle.".format(groupe["nom"]))
    deja = Note.objects.filter(date_colle=note.date_colle, colleur=note.colleur, heure=note.heure).exclude(pk__in=exclues)
    if deja.count() + len(nouveaux) > NB_ELEVES:
        raise ValidationError("Au plus {} élèves par créneau : le groupe {} ne tient pas dans cette colle.".format(
            NB_ELEVES, groupe["nom"]))
    verifier_semaine_eleves(note, nouveaux, exclues)
    perdues = [n for n in anciennes if n.eleve_id not in nouveaux and n.note != NN]
    if perdues and not confirme:
        return perdues
    with transaction.atomic():
        gardes = set()
        for ancienne in anciennes:
            if ancienne.eleve_id in nouveaux:
                gardes.add(ancienne.eleve_id)
            else:
                ancienne.delete()
        for pk in nouveaux:
            if pk not in gardes:
                Note.objects.create(colleur=note.colleur, matiere=note.matiere, classe=note.classe,
                                    semaine=note.semaine, jour=note.jour, heure=note.heure, rattrapee=note.rattrapee,
                                    date_colle=note.date_colle, eleve_id=pk, note=NN, commentaire="")
    return []


def changer_semaine(colleur, classe, matiere, ancien, texte):
    """Déplace toutes les notes d'une semaine (du tableau) vers une autre semaine ; les dates des
    colles non rattrapées sont recalculées. Renvoie la nouvelle semaine."""
    texte = (texte or "").strip()
    if not texte.isdigit():
        raise ValidationError("Numéro de semaine : un nombre entier.")
    nouvelle = Semaine.objects.filter(numero=int(texte)).first()
    if nouvelle is None:
        raise ValidationError("La semaine {} n'existe pas dans le calendrier des colles.".format(texte))
    notes = list(Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine__numero=ancien))
    if nouvelle.numero == ancien or not notes:
        return nouvelle
    if Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine=nouvelle).exists():
        raise ValidationError("La semaine {} a déjà des notes dans ce tableau.".format(nouvelle.numero))
    for note in notes:
        note.semaine = nouvelle
        note.update()
    exclues = [n.pk for n in notes]
    for (date_colle, heure), groupe in groupby(sorted(notes, key=lambda n: (n.date_colle, n.heure)),
                                               key=lambda n: (n.date_colle, n.heure)):
        deja = Note.objects.filter(colleur=colleur, date_colle=date_colle, heure=heure).exclude(pk__in=exclues).count()
        if deja + len(list(groupe)) > NB_ELEVES:
            raise ValidationError("Vous avez déjà des colles le {} à {}h{:02d} : au plus {} élèves par créneau.".format(
                date_colle.strftime("%d/%m"), heure // 60, heure % 60, NB_ELEVES))
    with transaction.atomic():
        for note in notes:
            note.save(update_fields=["semaine", "date_colle"])
    return nouvelle
