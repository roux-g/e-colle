"""Semaines modèles (lot 1d du chantier « interface ») : colles prévues par un colleur en dupliquant
une semaine du tableau des notes, avec rotation des groupes.

Une colle prévue (`CollePrevue`) n'est pas une note : elle ne compte ni dans le ramassage, ni dans
les moyennes, et n'est visible ni des élèves ni de l'application mobile. La noter (tableau des
notes, agenda ou page complète) crée les notes par la déclaration d'une colle
(colleur/declaration.py), qui supprime alors les colles prévues du même créneau.

Saisie rapide (tableau des notes, agenda) : la première note tapée enregistre toute la colle (les
autres élèves reçoivent n.n), seulement le jour de la colle ou après. Elle peut être annulée pendant
quelques minutes (`memoriser_annulation`, `annuler_saisie`) : les notes créées sont supprimées et
les colles prévues retirées sont recréées.
"""
import time
from datetime import date, timedelta
from itertools import groupby

from django.core.exceptions import ValidationError
from django.db import transaction

from accueil.models import CollePrevue, DecalageGroupes, Eleve, Groupe, Note, Semaine

from .declaration import (FICTIF, NB_ELEVES, Declaration, eleve_concerne, groupes_par_semestre, individuelle, nom_eleve,
                          semestre)

DECALAGE_MAX = 30
DELAI_ANNULATION = 15 * 60  # secondes pendant lesquelles une saisie rapide peut être annulée
CLE_ANNULATION = "annulation_saisie"  # clé de la session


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


def places_prevue(prevue):
    """Places de la colle prévue, au plus 3 : [(clé, élève)], ses élèves (clé : pk de l'élève) puis
    ses élèves fictifs (clé « f1 », « f2 »…, élève None). La clé nomme le champ de note
    (« note-<clé> ») des saisies rapides."""
    places = [(str(e.pk), e) for e in eleves_prevue(prevue)]
    places += [("f{}".format(i), None) for i in range(1, prevue.fictifs + 1)]
    return places[:NB_ELEVES]


def date_prevue(prevue):
    return prevue.semaine.lundi + timedelta(days=prevue.jour)


def a_venir(prevue):
    """La colle prévue n'a pas encore eu lieu : pas de saisie rapide de ses notes (une touche tapée
    par erreur en ferait une colle réelle). La page complète reste possible (colle avancée)."""
    return date_prevue(prevue) > date.today()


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


def _groupes_complets(eleves, membres_par_groupe, num):
    """Groupes dont tous les membres concernés par la matière figurent parmi `eleves` (élèves notés à
    un même créneau). Renvoie (groupes complets, élèves restants)."""
    presents = {e.pk for e in eleves if e is not None}
    complets = []
    for eleve in eleves:
        groupe = None if eleve is None else (eleve.groupe2 if num == 2 else eleve.groupe)
        if groupe is None or groupe in complets:
            continue
        membres = membres_par_groupe.get(groupe.pk, [])
        if membres and all(m.pk in presents for m in membres):
            complets.append(groupe)
    dans_un_groupe = {m.pk for g in complets for m in membres_par_groupe[g.pk]}
    restants = [e for e in eleves if e is None or e.pk not in dans_un_groupe]
    return complets, restants


def dupliquer(colleur, classe, matiere, numero_source):
    """Crée, pour la semaine qui suit la dernière semaine du tableau, des colles prévues sur le
    modèle de la semaine `numero_source` (mêmes jours et heures). Un groupe complet (tous ses élèves
    concernés par la matière sont notés à ce créneau) devient un autre groupe, décalé de décalage ×
    (écart entre les numéros de semaine de colle) ; chacun des autres élèves (groupe incomplet, colle
    individuelle, élève sans groupe ou fictif) devient un élève fictif, l'élève futur n'étant pas
    connu. Renvoie (semaine cible, nombre de colles prévues créées)."""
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
    par_groupe = not individuelle(matiere)  # une colle individuelle n'a pas de groupe à faire tourner

    # membres de chaque groupe concernés par la matière, au semestre de la semaine source
    membres_par_groupe = {}
    for eleve in Eleve.objects.filter(classe=classe):
        groupe_id = eleve.groupe2_id if num_source == 2 else eleve.groupe_id
        if groupe_id and eleve_concerne(eleve, matiere, classe, num_source):
            membres_par_groupe.setdefault(groupe_id, []).append(eleve)

    # colles de la semaine source : (jour, heure) -> [groupes complets], [élèves des autres lignes (None : fictif)]
    modeles = {}
    notes = Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere, semaine=source) \
        .select_related("eleve__groupe", "eleve__groupe2").order_by("pk")
    lignes = {}
    for note in notes:
        lignes.setdefault((note.jour, note.heure), []).append(note.eleve)
    for creneau, eleves in lignes.items():
        groupes, restants = _groupes_complets(eleves, membres_par_groupe, num_source) if par_groupe else ([], eleves)
        modeles[creneau] = (groupes, len(restants))
    for prevue in prevues_du_colleur(colleur, classe=classe, matiere=matiere, semaine=source):
        groupes, fictifs = modeles.get((prevue.jour, prevue.heure), ([], 0))
        if prevue.groupe is not None and par_groupe:  # colle prévue de groupe : un groupe complet
            if prevue.groupe not in groupes:
                groupes = groupes + [prevue.groupe]
            fictifs += prevue.fictifs
        else:
            fictifs += len(places_prevue(prevue))
        modeles[(prevue.jour, prevue.heure)] = (groupes, fictifs)
    if not modeles:
        raise ValidationError("La semaine {} n'a aucune colle à dupliquer.".format(numero_source))

    nombre = 0
    with transaction.atomic():
        for (jour, heure), (groupes, fictifs) in sorted(modeles.items(), key=lambda m: m[0]):
            for groupe in groupes:
                CollePrevue.objects.create(colleur=colleur, classe=classe, matiere=matiere, semaine=cible, jour=jour,
                                           heure=heure, groupe=_groupe_decale(groupe, pas, groupes_cible, tous))
                nombre += 1
            if fictifs:
                CollePrevue.objects.create(colleur=colleur, classe=classe, matiere=matiere, semaine=cible, jour=jour,
                                           heure=heure, fictifs=min(fictifs, NB_ELEVES))
                nombre += 1
    return cible, nombre


# ---------- noter une colle prévue ----------

def noter(colleur, prevue, valeurs):
    """Crée les notes de la colle prévue (valeur vide = n.n) avec les contrôles de la déclaration ;
    la colle prévue est alors supprimée. `valeurs` : {clé de la place (places_prevue) : texte}.
    Renvoie la déclaration, dont `anciennes_places` donne, pour chaque note créée, la place qu'elle
    occupait dans le tableau (« p<pk de la colle prévue>-<clé> », data-ec-ancienne : le focus et les
    notes tapées pendant l'enregistrement y sont remis). Lève ValidationError."""
    places = places_prevue(prevue)
    if not places:
        raise ValidationError("Aucun élève pour cette colle : utilisez la page complète.")
    if a_venir(prevue):
        raise ValidationError("Cette colle n'a pas encore eu lieu : pour la noter dès maintenant, utilisez la page "
                              "complète (crayon).")
    donnees = {"semaine": prevue.semaine.numero, "jour": prevue.jour, "heures": prevue.heure // 60,
               "minutes": prevue.heure % 60, "groupe": "", "eleves-TOTAL_FORMS": NB_ELEVES,
               "eleves-INITIAL_FORMS": 0, "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": NB_ELEVES}
    for i in range(NB_ELEVES):
        cle, eleve = places[i] if i < len(places) else (None, None)
        donnees["eleves-{}-eleve".format(i)] = "" if cle is None else (str(eleve.pk) if eleve else FICTIF)
        donnees["eleves-{}-note".format(i)] = valeurs.get(cle, "") if cle else ""
        donnees["eleves-{}-commentaire".format(i)] = ""
        donnees["eleves-{}-id".format(i)] = ""
    declaration = Declaration(colleur, prevue.classe, prevue.matiere, data=donnees, prevue=prevue)
    if not declaration.is_valid():
        noms = [nom_eleve(e) if e else "Élève fictif" for _, e in places]
        raise ValidationError(erreurs_declaration(declaration, noms) or ["Saisie refusée."])
    declaration.save()
    declaration.anciennes_places = {note.pk: "p{}-{}".format(prevue.pk, cle)
                                    for (cle, _), note in zip(places, declaration.notes_enregistrees) if note}
    return declaration


# ---------- annulation d'une saisie rapide ----------

def memoriser_annulation(session, declaration):
    """Retient de quoi annuler la saisie rapide qui vient d'être enregistrée (une seule à la fois)."""
    session[CLE_ANNULATION] = {"notes": [n.pk for n in declaration.notes_enregistrees if n],
                               "prevues": declaration.prevues_retirees, "quand": time.time()}


def recreer_prevues(colleur, instantanes):
    """Recrée des colles prévues décrites par declaration.instantane_prevue, dans les classes et
    matières du colleur seulement. Renvoie le nombre de colles recréées."""
    nombre = 0
    for d in instantanes:
        classe = colleur.classes.filter(pk=d["classe"]).first()
        matiere = colleur.matieres.filter(pk=d["matiere"]).first()
        semaine = Semaine.objects.filter(pk=d["semaine"]).first()
        if classe is None or matiere is None or semaine is None:
            continue
        prevue = CollePrevue.objects.create(
            colleur=colleur, classe=classe, matiere=matiere, semaine=semaine, jour=d["jour"], heure=d["heure"],
            groupe=Groupe.objects.filter(pk=d["groupe"], classe=classe).first() if d["groupe"] else None,
            fictifs=min(d["fictifs"], NB_ELEVES))
        prevue.eleves.set(Eleve.objects.filter(pk__in=d["eleves"], classe=classe))
        nombre += 1
    return nombre


def annuler_saisie(colleur, session):
    """Annule la dernière saisie rapide retenue par memoriser_annulation : supprime ses notes et
    recrée les colles prévues qu'elle avait retirées. Renvoie (notes supprimées, colles prévues
    recréées). Lève ValidationError s'il n'y a rien à annuler."""
    donnees = session.pop(CLE_ANNULATION, None)
    if not donnees or time.time() - donnees.get("quand", 0) > DELAI_ANNULATION:
        raise ValidationError("Plus rien à annuler : la saisie a déjà été annulée, ou date de plus de {} minutes. "
                              "Supprimez les notes dans le tableau.".format(DELAI_ANNULATION // 60))
    notes = list(Note.objects.filter(pk__in=donnees["notes"], colleur=colleur))
    with transaction.atomic():
        for note in notes:
            note.delete()
        recreees = recreer_prevues(colleur, donnees["prevues"])
    return len(notes), recreees


def erreurs_declaration(declaration, noms):
    """Messages d'erreur d'une déclaration refusée, à afficher en notification (`noms` : nom de
    l'élève de chaque formulaire)."""
    erreurs = list(declaration.form.non_field_errors())
    for champ, liste in declaration.form.errors.items():
        if champ != "__all__":
            erreurs += liste
    for i, f in enumerate(declaration.formset):
        nom = noms[i] if i < len(noms) else ""
        erreurs += ["{} : {}".format(nom, e) for liste in f.errors.values() for e in liste]
    return erreurs


def changer_groupe_prevue(prevue, valeur):
    groupes = groupes_par_semestre(prevue.classe, prevue.matiere)[semestre(prevue.classe, prevue.semaine)]
    groupe = next((g for g in groupes if str(g["id"]) == str(valeur)), None)
    if groupe is None:
        raise ValidationError("Groupe inconnu, ou sans élève concerné par cette matière.")
    prevue.groupe_id = groupe["id"]
    prevue.fictifs = 0  # le groupe choisi remplace les élèves fictifs
    prevue.save(update_fields=["groupe", "fictifs"])
    prevue.eleves.clear()
