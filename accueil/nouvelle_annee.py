"""Remise à zéro entre deux années scolaires : efface les données de l'année, garde les comptes et
la structure (classes, matières…).

Utilisé par la page « Nouvelle année » de l'administrateur (administrateur/nouvelle_annee.py) et par
la commande `manage.py nouvelle_annee`.

Ce qui est effacé est décrit une seule fois, dans `RUBRIQUES` (la page affiche ces rubriques, la
commande vide leurs tables). **Tout nouveau modèle d'`accueil` doit être rangé dans `RUBRIQUES` ou
dans `CONSERVES`** : un test échoue sinon (tests/test_nouvelle_annee.py).

Déroulement : sauvegarde de sécurité (si elle échoue, rien n'est effacé), puis base vidée **dans une
seule transaction** (en cas d'erreur, rien n'est modifié), puis seulement fichiers déposés. Les tables
sont vidées en SQL (`sql_flush`), comme pour la restauration d'une sauvegarde : pas d'ordre à respecter
entre les modèles qui se protègent (PROTECT), et les signaux `post_delete` ne suppriment pas de
fichiers avant que la base soit validée.
"""
import logging
import os
from datetime import date

from django.conf import settings
from django.core.management.color import no_style
from django.db import DEFAULT_DB_ALIAS, connections, transaction

from accueil import sauvegardes
from accueil.models import (TD, Classe, Colle, CollePrevue, Colleur, Config, Cours, Creneau, DecalageGroupes, Decompte,
                            Destinataire, Devoir, DevoirCorrige, DevoirRendu, Document, Eleve, Etablissement, Groupe,
                            Information, JourFerie, Matiere, MatiereECTS, Message, Note, NoteECTS, NoteGlobaleECTS,
                            Planche, Prof, Programme, Ramassage, Semaine, User)

logger = logging.getLogger(__name__)

ORIGINE = "nouvelle_annee"  # origine de la sauvegarde de sécurité (accueil/sauvegardes.py)


class ErreurNouvelleAnnee(Exception):
    """Erreur expliquée à l'utilisateur (message en français) : rien n'a été effacé."""


# ---------- ce qui est effacé, ce qui est conservé ----------

# (libellé, icône, [(modèle, singulier, pluriel) comptés sur la page], autres modèles vidés)
RUBRIQUES = [
    ("Notes de colle", "bi-pencil-square", [(Note, "note", "notes")], []),
    ("Colloscope", "bi-calendar3", [(Colle, "colle", "colles"), (Creneau, "créneau", "créneaux")], [CollePrevue]),
    ("Heures de colle", "bi-cash-coin", [(Ramassage, "ramassage", "ramassages")], [Decompte]),
    ("Calendrier", "bi-calendar-range",
     [(Semaine, "semaine de colle", "semaines de colle"), (JourFerie, "jour férié", "jours fériés")], []),
    ("Programmes et planches", "bi-journal-text",
     [(Programme, "programme", "programmes"), (Planche, "planche", "planches")], []),
    ("Cours et devoirs", "bi-file-earmark-text",
     [(Cours, "cours", "cours"), (TD, "TD", "TD"), (Document, "document", "documents"), (Devoir, "devoir", "devoirs")],
     [DevoirRendu, DevoirCorrige]),
    ("Messagerie", "bi-envelope", [(Message, "message", "messages")], [Destinataire]),
]
EFFACES = [modele for _, _, comptes, autres in RUBRIQUES for modele in [c[0] for c in comptes] + autres]

# gardés d'une année sur l'autre (Groupe : au choix, voir `reinitialiser`)
CONSERVES = [Classe, Colleur, Config, DecalageGroupes, Eleve, Etablissement, Information, Matiere, MatiereECTS,
             NoteECTS, NoteGlobaleECTS, Prof, User]

DOSSIERS_GARDES = ("photos",)  # dossiers de MEDIA_ROOT jamais vidés


def tables_a_vider():
    """Tables des modèles effacés, avec leurs tables de liaison (ManyToMany)."""
    tables = set()
    for modele in EFFACES:
        tables.add(modele._meta.db_table)
        tables.update(champ.m2m_db_table() for champ in modele._meta.local_many_to_many)
    return sorted(tables)


# ---------- état actuel ----------

def fichiers_a_effacer():
    """Chemins des fichiers déposés dans l'année (pièces jointes, programmes, copies…)."""
    racine = settings.MEDIA_ROOT
    chemins = []
    for nom in sorted(os.listdir(racine)) if os.path.isdir(racine) else []:
        if nom in DOSSIERS_GARDES or not os.path.isdir(os.path.join(racine, nom)):
            continue
        for dossier, _, fichiers in os.walk(os.path.join(racine, nom)):
            chemins += [os.path.join(dossier, f) for f in sorted(fichiers) if f != ".gitignore"]
    return chemins


def resume():
    """Ce que la remise à zéro effacerait maintenant : `rubriques` (libelle, icone, detail, vide),
    `fichiers` (nombre), `taille` (octets), `vide` (rien à effacer, groupes non compris)."""
    rubriques = []
    for libelle, icone, comptes, _ in RUBRIQUES:
        nombres = [(modele.objects.count(), singulier, pluriel) for modele, singulier, pluriel in comptes]
        rubriques.append({
            "libelle": libelle, "icone": icone, "vide": not any(n for n, _, _ in nombres),
            "detail": ", ".join("{} {}".format(n, s if n == 1 else p) for n, s, p in nombres if n)})
    chemins = fichiers_a_effacer()
    return {
        "rubriques": rubriques, "fichiers": len(chemins), "taille": sum(os.path.getsize(c) for c in chemins),
        "vide": not chemins and not any(modele.objects.exists() for modele in EFFACES)}


def fin_annee():
    """Lundi de la dernière semaine de colle si elle n'est pas encore passée (l'année est en cours, ou
    la suivante déjà préparée), ou None."""
    return Semaine.objects.filter(lundi__gte=date.today()).order_by("-lundi").values_list("lundi", flat=True).first()


# ---------- remise à zéro ----------

def vider_base(groupes=False, session_a_garder=None):
    """Vide les tables de l'année en une seule transaction, et les groupes de colle si `groupes`.
    Déconnecte tout le monde, sauf la session `session_a_garder`."""
    from django.contrib.sessions.models import Session
    connexion = connections[DEFAULT_DB_ALIAS]
    with transaction.atomic(using=DEFAULT_DB_ALIAS):
        # en premier : PostgreSQL refuse TRUNCATE sur une table déjà modifiée dans la transaction
        # (sans remise à zéro des compteurs : le TRUNCATE de MySQL validerait la transaction)
        connexion.ops.execute_sql_flush(connexion.ops.sql_flush(
            no_style(), tables_a_vider(), reset_sequences=False, allow_cascade=False))
        if groupes:
            Eleve.objects.update(groupe=None, groupe2=None)
            Groupe.objects.all().delete()
        sessions = Session.objects.all()
        if session_a_garder:
            sessions = sessions.exclude(session_key=session_a_garder)
        sessions.delete()


def compacter():
    """Rend au disque la place des lignes effacées (SQLite seulement : TRUNCATE le fait sous
    PostgreSQL). Simple confort : un échec est noté dans le journal, sans plus."""
    connexion = connections[DEFAULT_DB_ALIAS]
    if connexion.vendor != "sqlite" or connexion.in_atomic_block:
        return
    try:
        with connexion.cursor() as cursor:
            cursor.execute("VACUUM")
    except Exception:
        logger.warning("Compactage de la base impossible", exc_info=True)


def effacer_fichiers():
    """Supprime les fichiers déposés dans l'année ; renvoie les chemins (relatifs à MEDIA_ROOT) de
    ceux qui n'ont pas pu l'être."""
    restants = []
    for chemin in fichiers_a_effacer():
        try:
            os.remove(chemin)
        except OSError:
            logger.warning("Fichier déposé impossible à supprimer : %s", chemin, exc_info=True)
            restants.append(os.path.relpath(chemin, settings.MEDIA_ROOT).replace(os.sep, "/"))
    return restants


def reinitialiser(groupes=False, fichiers=True, session_a_garder=None):
    """Remise à zéro complète. `groupes` : vider aussi les groupes de colle ; `fichiers` : inclure les
    fichiers déposés dans la sauvegarde de sécurité (ils sont effacés dans tous les cas).
    Renvoie un dict : securite (Sauvegarde), restants (fichiers non supprimés), supprimees (anciennes
    sauvegardes effacées par la conservation). Lève ErreurNouvelleAnnee si rien n'a été effacé."""
    try:
        securite = sauvegardes.creer_sauvegarde(fichiers=fichiers, origine=ORIGINE)
    except Exception as e:
        logger.exception("Sauvegarde avant la nouvelle année impossible")
        raise ErreurNouvelleAnnee("La sauvegarde de sécurité a échoué ({}) : opération annulée, rien n'a été "
                                  "effacé.".format(e)) from e
    try:
        vider_base(groupes=groupes, session_a_garder=session_a_garder)
    except Exception as e:
        logger.exception("Remise à zéro de la base impossible")
        raise ErreurNouvelleAnnee("La remise à zéro a échoué ({}) : la base et les fichiers n'ont pas été "
                                  "modifiés.".format(e)) from e
    restants = effacer_fichiers()
    compacter()
    return {"securite": securite, "restants": restants,
            "supprimees": sauvegardes.appliquer_conservation(proteger={securite.ident})}
