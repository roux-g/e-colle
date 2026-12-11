"""Sauvegardes de la base et des fichiers déposés, et restauration (lot 5f).

Utilisé par la page « Sauvegardes » de l'administrateur (administrateur/sauvegardes.py) et par les
commandes `manage.py backup` et `manage.py restore`.

Une sauvegarde est rangée dans `BACKUP_ROOT` sous un identifiant horodaté (« 2026-12-06_14-30-05 ») :
- `ecolle_<id>.json.bz2` : la base (format de `dumpdata`, UTF-8, compressé en bz2), sans les tables
  `auth`, `contenttypes` et `sessions` ;
- `ecolle-media_<id>.tar.xz` (facultatif) : les fichiers déposés (`MEDIA_ROOT`) ;
- `ecolle_<id>.info.json` (facultatif) : version d'e-colle, migrations, origine, nombre d'objets.

Les sauvegardes de la version d'origine restent lisibles : identifiant = date seule, pas de fichier
d'informations, base compressée deux fois (bz2 dans bz2).

Restauration : tout est vérifié avant de toucher à quoi que ce soit (lecture complète de la base,
contenu de l'archive), une sauvegarde de sécurité de l'état actuel est faite, puis la base est
vidée et rechargée **dans une seule transaction** : en cas d'erreur, rien n'est modifié. La base est
vidée en SQL (`sql_flush`), jamais par l'ORM : les signaux `post_delete` effaceraient les fichiers.
"""
import bz2
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from datetime import datetime
from io import StringIO

from django.apps import apps
from django.conf import settings
from django.core import serializers
from django.core.management import call_command
from django.core.management.color import no_style
from django.db import DEFAULT_DB_ALIAS, connections, transaction

logger = logging.getLogger(__name__)

# applications non sauvegardées (recréées par les migrations) et jamais vidées à la restauration
APPS_EXCLUES = ("auth", "contenttypes", "sessions")

IDENTIFIANT = r"\d{4}-\d{2}-\d{2}(?:_\d{2}-\d{2}-\d{2})?(?:-\d+)?"
MOTIF_BASE = re.compile(r"^ecolle_(" + IDENTIFIANT + r")\.json\.bz2$")
MOTIF_IDENTIFIANT = re.compile(r"^" + IDENTIFIANT + r"$")
FICHIER_REGLAGES = "reglages.json"
REGLAGES_DEFAUT = {"limiter": True, "nombre": 10}

ORIGINES = {
    "manuelle": "Manuelle",
    "commande": "Ligne de commande",
    "securite": "Sécurité",
    "importee": "Importée",
    "nouvelle_annee": "Avant nouvelle année",  # accueil/nouvelle_annee.py
}

# choix pour les fichiers déposés lors d'une restauration
FICHIERS_AUCUN, FICHIERS_REMPLACER, FICHIERS_FUSIONNER = "aucun", "remplacer", "fusionner"


class ErreurSauvegarde(Exception):
    """Erreur expliquée à l'utilisateur (message en français)."""


# ---------- emplacement et description des sauvegardes ----------

def dossier():
    chemin = settings.BACKUP_ROOT
    os.makedirs(chemin, exist_ok=True)
    return chemin


def chemin_base(ident):
    return os.path.join(dossier(), "ecolle_{}.json.bz2".format(ident))


def chemin_fichiers(ident):
    return os.path.join(dossier(), "ecolle-media_{}.tar.xz".format(ident))


def chemin_info(ident):
    return os.path.join(dossier(), "ecolle_{}.info.json".format(ident))


class Sauvegarde:
    """Une sauvegarde présente dans le dossier (base, et éventuellement fichiers et informations)."""

    def __init__(self, ident):
        self.ident = ident
        morceaux = ident.split("-")
        if "_" in ident:
            self.date = datetime.strptime(ident[:19], "%Y-%m-%d_%H-%M-%S")
            self.heure_connue = True
        else:
            self.date = datetime.strptime("-".join(morceaux[:3]), "%Y-%m-%d")
            self.heure_connue = False
        self.chemin_base = chemin_base(ident)
        self.chemin_fichiers = chemin_fichiers(ident)
        self.taille_base = os.path.getsize(self.chemin_base)
        self.a_fichiers = os.path.isfile(self.chemin_fichiers)
        self.taille_fichiers = os.path.getsize(self.chemin_fichiers) if self.a_fichiers else 0
        self.info = {}
        try:
            with open(chemin_info(ident), encoding="utf-8") as f:
                self.info = json.load(f)
        except (OSError, ValueError):
            pass

    @property
    def libelle(self):
        """« du lundi 6 décembre 2026 à 14:30 »"""
        from django.utils.formats import date_format
        texte = "du " + date_format(self.date, "l j F Y")
        if self.heure_connue:
            texte += " à " + date_format(self.date, "H:i")
        return texte

    @property
    def taille(self):
        return self.taille_base + self.taille_fichiers

    @property
    def origine(self):
        return ORIGINES.get(self.info.get("origine"), "")

    @property
    def nom_base(self):
        return os.path.basename(self.chemin_base)

    @property
    def nom_fichiers(self):
        return os.path.basename(self.chemin_fichiers)

    def plus_recente(self, connues=None):
        """Vrai si la sauvegarde vient d'une version d'e-colle plus récente que celle-ci (elle a des
        migrations inconnues) : sa restauration échouera probablement. `connues` : résultat de
        migrations_connues(), à calculer une seule fois pour toute une liste."""
        migrations = self.info.get("migrations")
        if not migrations:
            return False
        connues = migrations_connues() if connues is None else connues
        return any(tuple(m.split(".", 1)) not in connues for m in migrations)


def liste_sauvegardes():
    """Sauvegardes présentes, de la plus récente à la plus ancienne. Les autres fichiers du
    dossier (copiés à la main, fichiers temporaires) sont ignorés."""
    sauvegardes = []
    for nom in os.listdir(dossier()):
        correspondance = MOTIF_BASE.match(nom)
        if correspondance:
            try:
                sauvegardes.append(Sauvegarde(correspondance.group(1)))
            except (OSError, ValueError):
                continue
    return sorted(sauvegardes, key=lambda s: s.ident, reverse=True)


def trouver(ident):
    """La sauvegarde d'identifiant `ident`, ou None."""
    if not ident or not MOTIF_IDENTIFIANT.match(ident) or not os.path.isfile(chemin_base(ident)):
        return None
    try:
        return Sauvegarde(ident)
    except (OSError, ValueError):
        return None


def nouvel_identifiant():
    ident = base = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    numero = 1
    while any(os.path.exists(f(ident)) for f in (chemin_base, chemin_fichiers, chemin_info)):
        numero += 1
        ident = "{}-{}".format(base, numero)
    return ident


def migrations_connues():
    from django.db.migrations.loader import MigrationLoader
    return set(MigrationLoader(None, ignore_no_migrations=True).disk_migrations)


def migrations_appliquees():
    from django.db.migrations.recorder import MigrationRecorder
    recorder = MigrationRecorder(connections[DEFAULT_DB_ALIAS])
    return sorted("{}.{}".format(app, nom) for app, nom in recorder.applied_migrations())


def resume_base():
    """Nombre d'élèves, de colleurs et de notes de la base actuelle."""
    from accueil.models import Colleur, Eleve, Note
    return {"eleves": Eleve.objects.count(), "colleurs": Colleur.objects.count(), "notes": Note.objects.count()}


def resume_objets(objets):
    """Même résumé, d'après le contenu (liste JSON) d'une sauvegarde."""
    compte = {"eleves": 0, "colleurs": 0, "notes": 0}
    modeles = {"accueil.eleve": "eleves", "accueil.colleur": "colleurs", "accueil.note": "notes"}
    for objet in objets:
        cle = modeles.get(str(objet.get("model", "")).lower())
        if cle:
            compte[cle] += 1
    return compte


def ecrire_info(ident, **info):
    info.setdefault("version", getattr(settings, "VERSION_ECOLLE", ""))
    with open(chemin_info(ident), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)


# ---------- réglage de conservation ----------

def reglages():
    """Réglage de conservation : {"limiter": bool, "nombre": int}. Rangé dans le dossier des
    sauvegardes (et non dans la base) : une restauration ne le change pas."""
    valeurs = dict(REGLAGES_DEFAUT)
    try:
        with open(os.path.join(dossier(), FICHIER_REGLAGES), encoding="utf-8") as f:
            lu = json.load(f)
        valeurs["limiter"] = bool(lu.get("limiter", valeurs["limiter"]))
        valeurs["nombre"] = max(1, int(lu.get("nombre", valeurs["nombre"])))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return valeurs


def enregistrer_reglages(limiter, nombre):
    with open(os.path.join(dossier(), FICHIER_REGLAGES), "w", encoding="utf-8") as f:
        json.dump({"limiter": bool(limiter), "nombre": int(nombre)}, f)


def appliquer_conservation(proteger=()):
    """Supprime les sauvegardes au-delà du nombre à conserver (sauf celles de `proteger`).
    Renvoie les sauvegardes supprimées."""
    regle = reglages()
    if not regle["limiter"]:
        return []
    supprimees = []
    for sauvegarde in liste_sauvegardes()[regle["nombre"]:]:
        if sauvegarde.ident not in proteger:
            supprimer(sauvegarde.ident)
            supprimees.append(sauvegarde)
    return supprimees


def supprimer(ident):
    """Supprime les fichiers d'une sauvegarde (base, fichiers déposés, informations)."""
    for chemin in (chemin_base(ident), chemin_fichiers(ident), chemin_info(ident)):
        if os.path.isfile(chemin):
            os.remove(chemin)


# ---------- restes d'opérations échouées ----------

# fichiers temporaires de la version d'origine (sauvegarde et restauration), laissés en cas
# d'échec : ils contiennent une partie des données (élèves, notes)
RESTES_ANCIENS = ("ecolle.json", "e-colle.json")
# fichiers temporaires de cette version (.partiel, dossiers .restauration-…) : plus récents que ce
# délai (en secondes), ils peuvent appartenir à une opération en cours
DELAI_RESTES = 3600


def nettoyer_restes():
    """Supprime du dossier les restes de sauvegardes ou de restaurations interrompues ; renvoie
    leurs noms. Appelé au début de chaque sauvegarde."""
    supprimes = []
    for nom in sorted(os.listdir(dossier())):
        chemin = os.path.join(dossier(), nom)
        temporaire = nom.endswith(".partiel") or nom.startswith(".restauration-")
        try:
            if not (nom in RESTES_ANCIENS or (temporaire and time.time() - os.path.getmtime(chemin) > DELAI_RESTES)):
                continue
            if os.path.isdir(chemin):
                shutil.rmtree(chemin)
            else:
                os.remove(chemin)
        except OSError:
            logger.warning("Reste d'une ancienne sauvegarde impossible à supprimer : %s", chemin, exc_info=True)
            continue
        supprimes.append(nom)
    return supprimes


# ---------- création ----------

def _sauver_base(destination):
    temporaire = destination + ".partiel"
    try:
        # encodage explicite : sous Apache (LANG=C), l'encodage par défaut est l'ASCII
        with bz2.open(temporaire, "wt", encoding="utf-8") as flux:
            call_command("dumpdata", exclude=list(APPS_EXCLUES), format="json", database=DEFAULT_DB_ALIAS,
                         stdout=flux, verbosity=0)
        os.replace(temporaire, destination)
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)


def _sauver_fichiers(destination):
    temporaire = destination + ".partiel"
    racine = settings.MEDIA_ROOT
    try:
        with tarfile.open(temporaire, "w:xz") as archive:
            for dossier_courant, _, fichiers in os.walk(racine):
                for nom in sorted(fichiers):
                    if nom == ".gitignore":
                        continue
                    chemin = os.path.join(dossier_courant, nom)
                    archive.add(chemin, os.path.relpath(chemin, racine).replace(os.sep, "/"))
        os.replace(temporaire, destination)
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)


def creer_sauvegarde(fichiers=False, origine="manuelle", **info):
    """Sauvegarde la base (et les fichiers déposés si `fichiers`) ; renvoie la Sauvegarde.
    Rien ne reste dans le dossier si elle échoue. Les restes d'anciennes opérations échouées sont
    supprimés au passage (attribut `restes` de la Sauvegarde renvoyée)."""
    restes = nettoyer_restes()
    ident = nouvel_identifiant()
    try:
        _sauver_base(chemin_base(ident))
        if fichiers:
            _sauver_fichiers(chemin_fichiers(ident))
        ecrire_info(ident, origine=origine, date=datetime.now().isoformat(timespec="seconds"),
                    migrations=migrations_appliquees(), resume=resume_base(), fichiers=bool(fichiers), **info)
    except Exception:
        supprimer(ident)
        raise
    sauvegarde = Sauvegarde(ident)
    sauvegarde.restes = restes
    return sauvegarde


# ---------- lecture et vérification ----------

def lire_base(chemin):
    """Contenu JSON (texte) d'un fichier de base. Accepte l'ancien format, compressé deux fois."""
    try:
        with bz2.open(chemin, "rb") as f:
            donnees = f.read()
        if donnees[:3] == b"BZh":  # sauvegarde de la version d'origine : bz2 dans bz2
            donnees = bz2.decompress(donnees)
        return donnees.decode("utf-8")
    except (OSError, EOFError, ValueError) as e:
        raise ErreurSauvegarde("Fichier de sauvegarde illisible ({}).".format(e)) from e


def verifier_base(texte):
    """Vérifie qu'une sauvegarde peut être chargée dans la base actuelle (modèles et champs connus,
    valeurs valides) et qu'elle contient le compte administrateur. Renvoie la liste JSON."""
    try:
        objets = json.loads(texte)
    except ValueError as e:
        raise ErreurSauvegarde("Ce fichier ne contient pas une sauvegarde e-colle (JSON invalide).") from e
    if not isinstance(objets, list) or not all(isinstance(o, dict) and "model" in o for o in objets):
        raise ErreurSauvegarde("Ce fichier ne contient pas une sauvegarde e-colle.")
    try:
        for _ in serializers.deserialize("json", texte):
            pass
    except Exception as e:
        raise ErreurSauvegarde("Cette sauvegarde ne correspond pas à cette version d'e-colle ({}).".format(e)) from e
    if not any(str(o["model"]).lower() == "accueil.user" and o.get("fields", {}).get("username") == "admin"
               for o in objets):
        raise ErreurSauvegarde("Cette sauvegarde ne contient pas le compte administrateur : "
                               "après restauration, plus personne ne pourrait administrer e-colle.")
    return objets


def verifier_archive(chemin):
    """Vérifie l'archive des fichiers déposés : lisible, et seulement des fichiers et dossiers
    ordinaires à l'intérieur de MEDIA_ROOT (pas de chemin absolu, de « .. » ni de lien)."""
    try:
        with tarfile.open(chemin, "r:xz") as archive:
            for membre in archive.getmembers():
                nom = membre.name.replace("\\", "/")
                if not (membre.isfile() or membre.isdir()) or nom.startswith("/") or ".." in nom.split("/") \
                        or re.match(r"^[A-Za-z]:", nom):
                    raise ErreurSauvegarde("L'archive des fichiers contient un élément refusé : {}".format(membre.name))
    except (tarfile.TarError, OSError, EOFError) as e:
        raise ErreurSauvegarde("Archive des fichiers illisible ({}).".format(e)) from e


# ---------- restauration ----------

def tables_a_vider(connexion):
    tables = set()
    for modele in apps.get_models(include_auto_created=True):
        meta = modele._meta
        if meta.app_label in APPS_EXCLUES or meta.proxy or not meta.managed:
            continue
        tables.add(meta.db_table)
    return sorted(tables & set(connexion.introspection.table_names()))


def restaurer_base(texte, session_a_garder=None):
    """Vide la base et y charge la sauvegarde (texte JSON déjà vérifié), en une seule transaction.
    Déconnecte tout le monde, sauf la session `session_a_garder`."""
    from django.contrib.sessions.models import Session
    connexion = connections[DEFAULT_DB_ALIAS]
    with tempfile.TemporaryDirectory() as temporaire:
        fixture = os.path.join(temporaire, "sauvegarde.json")
        with open(fixture, "w", encoding="utf-8") as f:
            f.write(texte)
        with transaction.atomic(using=DEFAULT_DB_ALIAS):
            # DELETE (ou TRUNCATE sous PostgreSQL) sans remise à zéro des compteurs : reste dans
            # la transaction (TRUNCATE de MySQL validerait la transaction en cours)
            connexion.ops.execute_sql_flush(connexion.ops.sql_flush(
                no_style(), tables_a_vider(connexion), reset_sequences=False, allow_cascade=False))
            call_command("loaddata", fixture, database=DEFAULT_DB_ALIAS, verbosity=0, stdout=StringIO())
            sessions = Session.objects.all()
            if session_a_garder:
                sessions = sessions.exclude(session_key=session_a_garder)
            sessions.delete()


def preparer_fichiers(chemin):
    """Extrait l'archive dans un dossier temporaire (dans le dossier des sauvegardes) ; renvoie
    son chemin."""
    verifier_archive(chemin)
    temporaire = tempfile.mkdtemp(prefix=".restauration-", dir=dossier())
    try:
        with tarfile.open(chemin, "r:xz") as archive:
            if hasattr(tarfile, "data_filter"):
                archive.extractall(temporaire, filter="data")
            else:  # Python sans PEP 706 : l'archive a déjà été vérifiée par verifier_archive
                archive.extractall(temporaire)
    except Exception:
        shutil.rmtree(temporaire, ignore_errors=True)
        raise
    return temporaire


def vider_fichiers():
    """Supprime tous les fichiers déposés (les dossiers et les .gitignore restent)."""
    for dossier_courant, _, fichiers in os.walk(settings.MEDIA_ROOT):
        for nom in fichiers:
            if nom != ".gitignore":
                os.remove(os.path.join(dossier_courant, nom))


def installer_fichiers(temporaire, remplacer):
    """Place dans MEDIA_ROOT les fichiers extraits dans `temporaire` (en écrasant les fichiers de
    même nom) ; avec `remplacer`, supprime d'abord tous les fichiers actuels."""
    racine = settings.MEDIA_ROOT
    try:
        if remplacer:
            vider_fichiers()
        for dossier_courant, _, fichiers in os.walk(temporaire):
            cible = os.path.join(racine, os.path.relpath(dossier_courant, temporaire))
            os.makedirs(cible, exist_ok=True)
            for nom in fichiers:
                destination = os.path.join(cible, nom)
                if os.path.isfile(destination):
                    os.remove(destination)
                shutil.move(os.path.join(dossier_courant, nom), destination)
    finally:
        shutil.rmtree(temporaire, ignore_errors=True)
    if os.name == "posix" and shutil.which("chgrp"):
        # comme la version d'origine : fichiers lisibles par le groupe « web » d'Apache
        # (utile quand la restauration est lancée en ligne de commande)
        subprocess.run(["chgrp", "-R", "web", racine], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def restaurer(sauvegarde, fichiers=FICHIERS_AUCUN, session_a_garder=None, origine_securite="manuelle"):
    """Restaure une sauvegarde. Étapes : vérifications, sauvegarde de sécurité, base (une
    transaction), fichiers déposés, conservation. Renvoie un dict : securite (Sauvegarde),
    resume (élèves, colleurs, notes), supprimees (sauvegardes effacées par la conservation),
    erreur_fichiers (texte, ou "" si tout s'est bien passé).
    Lève ErreurSauvegarde si rien n'a été modifié."""
    if fichiers not in (FICHIERS_AUCUN, FICHIERS_REMPLACER, FICHIERS_FUSIONNER):
        raise ErreurSauvegarde("Choix inconnu pour les fichiers déposés.")
    if fichiers != FICHIERS_AUCUN and not sauvegarde.a_fichiers:
        raise ErreurSauvegarde("Cette sauvegarde ne contient pas les fichiers déposés.")
    texte = lire_base(sauvegarde.chemin_base)
    objets = verifier_base(texte)
    temporaire = preparer_fichiers(sauvegarde.chemin_fichiers) if fichiers != FICHIERS_AUCUN else None
    try:
        try:
            securite = creer_sauvegarde(fichiers=fichiers != FICHIERS_AUCUN, origine="securite",
                                        avant_restauration=sauvegarde.ident)
        except Exception as e:
            logger.exception("Sauvegarde de sécurité impossible")
            raise ErreurSauvegarde("La sauvegarde de sécurité de l'état actuel a échoué ({}) : "
                                   "restauration annulée, rien n'a été modifié.".format(e)) from e
        try:
            restaurer_base(texte, session_a_garder=session_a_garder)
        except Exception as e:
            logger.exception("Restauration de la base impossible")
            raise ErreurSauvegarde("La restauration de la base a échoué ({}). La base n'a pas été "
                                   "modifiée.".format(e)) from e
    except Exception:
        if temporaire:
            shutil.rmtree(temporaire, ignore_errors=True)
        raise
    erreur_fichiers = ""
    if temporaire:
        try:
            installer_fichiers(temporaire, remplacer=fichiers == FICHIERS_REMPLACER)
        except Exception as e:
            logger.exception("Restauration des fichiers déposés impossible")
            erreur_fichiers = str(e)
    supprimees = appliquer_conservation(proteger={sauvegarde.ident, securite.ident})
    return {"securite": securite, "resume": resume_objets(objets), "supprimees": supprimees,
            "erreur_fichiers": erreur_fichiers}


# ---------- import ----------

def _copier(fichier_envoye, destination):
    with open(destination, "wb") as f:
        for morceau in fichier_envoye.chunks():
            f.write(morceau)


def importer(base, fichiers=None):
    """Ajoute à la liste une sauvegarde envoyée depuis l'ordinateur de l'administrateur (fichier de
    base `.json.bz2` ou `.json`, archive `.tar.xz` facultative), après vérification complète.
    Renvoie la Sauvegarde."""
    ident = nouvel_identifiant()
    destination = chemin_base(ident)
    temporaire = destination + ".partiel"
    try:
        if base.name.lower().endswith(".json"):
            with bz2.open(temporaire, "wb") as f:
                for morceau in base.chunks():
                    f.write(morceau)
        else:
            _copier(base, temporaire)
        objets = verifier_base(lire_base(temporaire))
        if fichiers:
            _copier(fichiers, chemin_fichiers(ident) + ".partiel")
            verifier_archive(chemin_fichiers(ident) + ".partiel")
            os.replace(chemin_fichiers(ident) + ".partiel", chemin_fichiers(ident))
        os.replace(temporaire, destination)
        ecrire_info(ident, origine="importee", version="", date=datetime.now().isoformat(timespec="seconds"),
                    nom_origine=base.name, resume=resume_objets(objets), fichiers=bool(fichiers))
    except Exception:
        for chemin in (temporaire, chemin_fichiers(ident) + ".partiel"):
            if os.path.exists(chemin):
                os.remove(chemin)
        supprimer(ident)
        raise
    return Sauvegarde(ident)
