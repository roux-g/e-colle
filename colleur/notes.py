"""Tableau des notes d'un colleur dans une classe (lot 1b du chantier « interface ») : données du
tableau et modifications sur place (note, élève, groupe d'une colle, semaine d'un bloc).

Les fonctions `changer_*` lèvent ValidationError avec un message clair si la modification est
refusée ; elles ne vérifient pas les droits (les vues ne leur passent que des notes du colleur,
dans sa matière courante et ses classes).
"""
from datetime import date, timedelta
from itertools import groupby

from django.core.exceptions import ValidationError
from django.db import transaction

from accueil.models import CollePrevue, Decompte, Eleve, Groupe, Note, Programme, Ramassage, Semaine

from .prevues import eleves_prevue, places_prevue
from .declaration import (FICTIF, NB_ELEVES, NN, individuelle, eleves_classe, groupes_par_semestre, lire_note, nom_eleve,
                          numero_semestre2, semestre, texte_note)

SANS_GROUPE = 1000  # rang des élèves sans groupe (et des élèves fictifs) dans une colle


# ---------- données du tableau ----------

def groupe_de(note, num_semestre):
    """Groupe actuel de l'élève de la note (selon le semestre de la semaine), ou None."""
    if note.eleve is None:
        return None
    return note.eleve.groupe2 if num_semestre == 2 else note.eleve.groupe


def ramassages_des_notes(notes, colleur, classe, matiere):
    """Pour chaque note, le premier ramassage (paiement des heures, fait par le secrétariat) qui
    l'a comptée, ou None : {pk de la note: Ramassage ou None}.

    Rien n'est enregistré note par note : un ramassage compte, au moment où il est fait, toutes les
    notes dont la date de colle est au plus tard son « mois de fin » (moisFin, inclus), et garde le
    total par colleur, classe, matière et mois (Decompte). Une note a donc été ramassée si un
    ramassage couvrant sa date a été fait (Ramassage.date, mise à jour à chaque refonte) après sa
    saisie (Note.date_enreg). Les deux n'étant comparables qu'au jour près, le cas d'une note saisie
    le jour même du ramassage se tranche par le décompte de ce ramassage : il dit combien de notes
    du mois il a comptées ; les premières saisies (identifiants croissants) sont celles-là.
    Approximation : une note supprimée, ou dont la date a été changée après le ramassage, peut
    fausser ce dernier cas."""
    ramassages = [(r, r.date.date()) for r in Ramassage.objects.order_by("moisFin")]
    resultat = {note.pk: None for note in notes}
    if not ramassages or not notes:
        return resultat
    decomptes = {(d.ramassage_id, d.mois): d.temps for d in
                 Decompte.objects.filter(colleur=colleur, classe=classe, matiere=matiere)}
    duree = matiere.temps or 1
    for ramassage, jour in ramassages:
        restantes = [n for n in notes if resultat[n.pk] is None and n.date_colle <= ramassage.moisFin]
        douteuses = {}  # mois -> notes saisies le jour du ramassage
        for note in restantes:
            if note.date_enreg < jour:
                resultat[note.pk] = ramassage
            elif note.date_enreg == jour:
                douteuses.setdefault(note.date_colle.year * 12 + note.date_colle.month - 1, []).append(note)
        for mois, liste in douteuses.items():
            comptees = decomptes.get((ramassage.pk, mois), 0) // duree
            sures = sum(1 for n in notes if n.date_colle.year * 12 + n.date_colle.month - 1 == mois
                        and n.date_colle <= ramassage.moisFin and n.date_enreg < jour)
            for note in sorted(liste, key=lambda n: n.pk)[:max(0, comptees - sures)]:
                resultat[note.pk] = ramassage
    return resultat


def tableau(colleur, classe, matiere, avec_ramassage=False):
    """Lignes du tableau des notes : semaines de la plus récente à la plus ancienne, colles dans
    l'ordre chronologique de la semaine, puis élèves par groupe et par nom. Chaque ligne porte la
    note (ou, pour une colle prévue du lot 1d, la colle prévue, l'élève et `a_venir` : pas de saisie
rapide avant le jour de la colle) et, sur la première ligne
    d'une semaine, d'une colle ou d'un groupe, la cellule fusionnée correspondante (avec son nombre
    de lignes). Avec avec_ramassage, chaque ligne de note porte aussi le ramassage qui l'a comptée
    (ou None). Renvoie (lignes, avec_groupes, avec_programmes)."""
    notes = list(Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere)
                 .select_related("semaine", "eleve__user", "eleve__groupe", "eleve__groupe2"))
    ramassees = ramassages_des_notes(notes, colleur, classe, matiere) if avec_ramassage else {}
    semestre2 = numero_semestre2(classe)
    programmes = {}
    for programme in Programme.objects.filter(classe=classe, matiere=matiere).prefetch_related("semaine"):
        for semaine in programme.semaine.all():
            programmes.setdefault(semaine.pk, programme)
    # colonne « Groupe » : seulement pour les colles de groupe (20 min), si la classe a des groupes
    avec_groupes = not individuelle(matiere) and Groupe.objects.filter(classe=classe).exists()

    def nom(eleve):
        return (eleve.user.last_name.lower(), eleve.user.first_name.lower()) if eleve else ("~", "")

    # éléments du tableau : notes, puis élèves des colles prévues
    elements = []
    for note in notes:
        groupe = groupe_de(note, semestre(classe, note.semaine, semestre2))
        elements.append({"note": note, "prevue": None, "eleve": note.eleve, "cle": None, "semaine": note.semaine,
                         "date": note.date_colle, "heure": note.heure, "rattrapee": note.rattrapee,
                         "groupe": groupe, "bloc": ("g", groupe.pk if groupe else None)})
    for prevue in CollePrevue.objects.filter(colleur=colleur, classe=classe, matiere=matiere) \
            .select_related("semaine", "classe", "matiere", "groupe"):
        # places de la colle prévue : élèves puis élèves fictifs (clé None : colle sans élève)
        for cle, eleve in places_prevue(prevue) or [(None, None)]:
            elements.append({"note": None, "prevue": prevue, "eleve": eleve, "cle": cle, "semaine": prevue.semaine,
                             "date": prevue.semaine.lundi + timedelta(days=prevue.jour), "heure": prevue.heure,
                             "rattrapee": False, "groupe": prevue.groupe, "bloc": ("p", prevue.pk)})
    elements.sort(key=lambda e: (-e["semaine"].numero, e["date"], e["heure"], e["prevue"] is not None,
                                 e["groupe"].nom if e["groupe"] else SANS_GROUPE, e["bloc"][1] or 0, nom(e["eleve"])))

    lignes = []
    for numero, (semaine, elements_semaine) in enumerate(groupby(elements, key=lambda e: e["semaine"])):
        elements_semaine = list(elements_semaine)
        premiere_semaine = True
        for (date_colle, heure), elements_colle in groupby(elements_semaine, key=lambda e: (e["date"], e["heure"])):
            elements_colle = list(elements_colle)
            premiere_colle = True
            for bloc, elements_groupe in groupby(elements_colle, key=lambda e: e["bloc"]):
                elements_groupe = list(elements_groupe)
                for i, element in enumerate(elements_groupe):
                    note = element["note"]
                    ligne = {"note": note, "prevue": element["prevue"], "eleve": element["eleve"], "cle": element["cle"],
                             "a_venir": element["prevue"] is not None and element["date"] > date.today(),
                             "texte": texte_note(note.note) if note else "", "paire": numero % 2 == 1,
                             "ramassage": ramassees.get(note.pk) if note else None}
                    if premiere_semaine:
                        ligne["semaine"] = {"semaine": semaine, "lignes": len(elements_semaine),
                                            "programme": programmes.get(semaine.pk)}
                    if premiere_colle:
                        ligne["colle"] = {"date": date_colle, "heure": heure, "lignes": len(elements_colle),
                                          "rattrapee": element["rattrapee"],
                                          "virtuelle": all(e["prevue"] is not None for e in elements_colle)}
                    if i == 0:
                        ligne["groupe"] = {"groupe": element["groupe"], "lignes": len(elements_groupe)}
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


def changer_eleve_prevue(prevue, cle, valeur):
    """Choisit l'élève d'une place (clé de places_prevue) d'une colle prévue sans groupe : un élève de
    la classe, ou un élève fictif. Renvoie {ancienne clé: nouvelle clé} des places, pour garder les
    notes tapées mais pas encore enregistrées."""
    if prevue.groupe_id:
        raise ValidationError("Cette colle prévue est celle d'un groupe : choisissez un autre groupe.")
    places = places_prevue(prevue)
    if cle not in dict(places):
        raise ValidationError("Cette colle prévue a changé : rechargez la page.")
    ancien, nouveau = dict(places)[cle], None
    if valeur != FICTIF:
        nouveau = Eleve.objects.filter(pk=valeur if str(valeur).isdigit() else None, classe=prevue.classe).first()
        if nouveau is None:
            raise ValidationError("Élève inconnu dans cette classe.")
        if any(eleve == nouveau for autre, eleve in places if autre != cle):
            raise ValidationError("{} fait déjà partie de cette colle.".format(nom_eleve(nouveau)))
        verifier_semaine_eleves(prevue, [nouveau], [])
        if not individuelle(prevue.matiere):
            for autre in CollePrevue.objects.filter(colleur=prevue.colleur, classe=prevue.classe, matiere=prevue.matiere,
                                                    semaine=prevue.semaine).exclude(pk=prevue.pk):
                if nouveau in eleves_prevue(autre):
                    raise ValidationError("{} est déjà dans une autre colle prévue cette semaine.".format(nom_eleve(nouveau)))
    if nouveau != ancien:
        with transaction.atomic():
            if ancien is not None:
                prevue.eleves.remove(ancien)
            if nouveau is not None:
                prevue.eleves.add(nouveau)
            prevue.fictifs += (nouveau is None) - (ancien is None)
            prevue.save(update_fields=["fictifs"])
    cles, fictifs = {}, 0
    for autre, eleve in places:
        eleve = nouveau if autre == cle else eleve
        fictifs += eleve is None
        cles[autre] = "f{}".format(fictifs) if eleve is None else str(eleve.pk)
    return cles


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
    prevues = CollePrevue.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine__numero=ancien)
    if nouvelle.numero == ancien or not (notes or prevues.exists()):
        return nouvelle
    if (Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine=nouvelle).exists()
            or CollePrevue.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine=nouvelle).exists()):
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
        prevues.update(semaine=nouvelle)
    return nouvelle
