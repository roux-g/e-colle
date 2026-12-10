"""Lanceur de développement d'e-colle (poste local uniquement).

- crée et remplit la base de démonstration au premier lancement ;
- affiche les comptes de test ;
- démarre le serveur Django et ouvre e-colle dans le navigateur ;
- arrête le serveur quand on ferme la fenêtre ou qu'on appuie sur Ctrl+C.

Utilisation : double-cliquer sur lancer-ecolle.bat à la racine du projet
(ou : .venv\\python.exe outils\\lanceur.py).

Mode « partage » (partager-ecolle.bat, ou option --partage) : rend en plus le serveur accessible
à une autre personne, à distance, par un tunnel Cloudflare gratuit (programme cloudflared, proposé
à l'installation s'il manque). Le lanceur affiche l'adresse https://….trycloudflare.com à lui
transmettre ; elle change à chaque lancement et cesse de fonctionner quand on ferme la fenêtre.
Le serveur tourne alors sans pages d'erreur détaillées et, sauf accord au démarrage, l'espace
administrateur reste réservé au poste local (réglages : ecolle/settings.py, « Mode partage »).
"""
import glob
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOTE, PORT = "127.0.0.1", 8000
URL = "http://{}:{}/".format(HOTE, PORT)
PARTAGE = "--partage" in sys.argv[1:]

sys.path.insert(0, RACINE)
os.chdir(RACINE)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ecolle.settings")


def titre(texte):
    print("\n" + texte)
    print("-" * len(texte))


def serveur_actif():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((HOTE, PORT)) == 0


def manage(*arguments):
    """Lance une commande manage.py et s'arrête en cas d'échec."""
    resultat = subprocess.run([sys.executable, "manage.py", *arguments])
    if resultat.returncode != 0:
        sys.exit("La commande « manage.py {} » a échoué.".format(" ".join(arguments)))


def verifier_configuration():
    if not os.path.isfile(os.path.join(RACINE, "ecolle", "config.py")):
        sys.exit("Fichier ecolle/config.py introuvable : la configuration locale n'est pas en place "
                 "(voir CLAUDE.md, section « Environnement local »).")


def preparer_base():
    """Applique les migrations en attente et crée les données de démonstration si la base est vide."""
    titre("Préparation de la base de données")
    manage("migrate", "--verbosity", "0")
    import django
    django.setup()
    from accueil.models import Classe
    if not Classe.objects.exists():
        print("Base vide : création des données de démonstration...")
        manage("demo")
    else:
        print("Base prête.")


def afficher_comptes():
    from django.conf import settings
    from accueil.models import Classe, User

    chemin_demo = os.path.join(RACINE, "accueil", "management", "commands", "demo.py")
    with open(chemin_demo, encoding="utf-8") as fichier:
        trouve = re.search(r'MOT_DE_PASSE_DEMO = "([^"]+)"', fichier.read())
    mdp_demo = trouve.group(1) if trouve else "(voir accueil/management/commands/demo.py)"

    lignes = [
        ("Administrateur", "admin", settings.DEFAULT_ADMIN_PASSWD + "  (mot de passe initial)"),
        ("Secrétariat", "Secrétariat", settings.DEFAULT_SECRETARIAT_PASSWD + "  (mot de passe initial)"),
    ]
    for classe in Classe.objects.order_by("annee", "nom"):
        if classe.profprincipal_id:
            prof = User.objects.filter(colleur=classe.profprincipal).first()
            if prof:
                lignes.append(("Colleur, prof. principal de " + classe.nom, prof.username, mdp_demo))
    for classe in Classe.objects.order_by("annee", "nom"):
        eleve = User.objects.filter(eleve__classe=classe).order_by("last_name").first()
        if eleve:
            lignes.append(("Élève de " + classe.nom, eleve.username, mdp_demo))

    titre("Comptes de test (une seule page de connexion pour tous les rôles)")
    largeur = max(len(role) for role, _, _ in lignes)
    largeur_id = max(len(identifiant) for _, identifiant, _ in lignes)
    for role, identifiant, mdp in lignes:
        print("  {}  {}  {}".format(role.ljust(largeur), identifiant.ljust(largeur_id), mdp))
    print("\n  Les autres colleurs et élèves ont le même mot de passe ; leurs identifiants sont")
    print("  visibles dans l'espace administrateur (Comptes > Élèves / Colleurs).")


def pids_serveur():
    """Numéros des processus qui écoutent sur HOTE:PORT (Windows : netstat). Il peut y en avoir
    plusieurs : sous Windows, deux « runserver » peuvent ouvrir le même port."""
    try:
        sortie = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                                errors="replace").stdout
    except OSError:
        return []
    pids = []
    for ligne in sortie.splitlines():
        colonnes = ligne.split()
        # colonnes : protocole, adresse locale, adresse distante, état, processus
        if len(colonnes) == 5 and colonnes[1] == "{}:{}".format(HOTE, PORT) and colonnes[2].endswith(":0")                 and colonnes[4].isdigit() and int(colonnes[4]) not in pids:
            pids.append(int(colonnes[4]))
    return pids


def arreter_serveur(pids):
    """Arrête les serveurs (chacun avec son processus de rechargement automatique, qui s'arrête
    quand le serveur s'arrête)."""
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    for _ in range(20):
        if not serveur_actif():
            return True
        time.sleep(0.5)
    return False


def serveur_deja_lance():
    """Un serveur tourne déjà sur le port (lancé par une autre fenêtre du lanceur, ou par l'aperçu
    d'une session Claude, dont la fenêtre est invisible). Propose de l'utiliser ou de l'arrêter.
    Renvoie True s'il faut démarrer un serveur dans cette fenêtre."""
    pids = pids_serveur()
    print("Un serveur tourne déjà sur {}{}.".format(
        URL, " (processus {})".format(", ".join(str(pid) for pid in pids)) if pids else ""))
    print("Il a été lancé ailleurs : par une autre fenêtre de ce lanceur, ou par Claude (aperçu")
    print("d'une session), auquel cas il n'a pas de fenêtre visible.\n")
    print("  Entrée       : l'utiliser tel quel (ouverture du navigateur)")
    if pids:
        print("  A + Entrée   : l'arrêter, puis démarrer un serveur dans cette fenêtre")
        print("  S + Entrée   : l'arrêter, sans en démarrer d'autre")
    choix = input("\nVotre choix : ").strip().lower()
    if pids and choix in ("a", "s"):
        if not arreter_serveur(pids):
            sys.exit("Impossible d'arrêter le serveur : fermez la session Claude qui l'a lancé, ou "
                     "redémarrez l'ordinateur.")
        print("Serveur arrêté.")
        if choix == "a":
            return True
        input("\nAppuyez sur Entrée pour fermer cette fenêtre.")
        return False
    webbrowser.open(URL)
    print("\nCe serveur n'appartient pas à cette fenêtre : la fermer ne l'arrêtera pas.")
    print("Pour l'arrêter plus tard, relancez lancer-ecolle.bat et choisissez S.")
    input("Appuyez sur Entrée pour fermer cette fenêtre.")
    return False


def attendre_serveur(processus):
    """Attend que le serveur qui vient d'être lancé réponde."""
    for _ in range(60):
        if serveur_actif():
            return
        if processus.poll() is not None:
            sys.exit("Le serveur s'est arrêté au démarrage (voir les messages ci-dessus).")
        time.sleep(0.5)
    sys.exit("Le serveur ne répond pas (voir les messages ci-dessus).")


def demarrer():
    titre("Serveur")
    if serveur_actif() and not serveur_deja_lance():
        return
    processus = subprocess.Popen([sys.executable, "manage.py", "runserver", "{}:{}".format(HOTE, PORT)])
    attendre_serveur(processus)
    print("\ne-colle est disponible sur {}".format(URL))
    print("Fermez cette fenêtre ou appuyez sur Ctrl+C pour arrêter le serveur.\n")
    webbrowser.open(URL)
    try:
        processus.wait()
    except KeyboardInterrupt:
        processus.terminate()
        print("\nServeur arrêté.")


# --- Mode partage -------------------------------------------------------------------------------

# adresse attribuée au tunnel (et pas celle du service qui l'attribue, api.trycloudflare.com)
ADRESSE_TUNNEL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


def trouver_cloudflared():
    """Chemin du programme cloudflared, ou None. Juste après une installation par winget, le PATH de
    cette fenêtre n'est pas à jour : on regarde aussi les dossiers d'installation habituels."""
    chemin = shutil.which("cloudflared")
    if chemin:
        return chemin
    candidats = []
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(variable):
            candidats.append(os.path.join(os.environ[variable], "cloudflared", "cloudflared.exe"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        winget = os.path.join(local, "Microsoft", "WinGet")
        candidats.append(os.path.join(winget, "Links", "cloudflared.exe"))
        candidats += glob.glob(os.path.join(winget, "Packages", "Cloudflare.cloudflared*", "**",
                                            "cloudflared*.exe"), recursive=True)
    return next((chemin for chemin in candidats if os.path.isfile(chemin)), None)


def installer_cloudflared():
    """Propose d'installer cloudflared par winget ; renvoie son chemin."""
    titre("Programme de partage")
    print("Le partage passe par « cloudflared », programme gratuit de l'entreprise Cloudflare, qui")
    print("n'est pas encore installé sur cet ordinateur.")
    if not shutil.which("winget"):
        sys.exit("\nInstallez-le depuis la page officielle de Cloudflare (rechercher « cloudflared "
                 "download » ; version Windows, fichier .msi), puis relancez partager-ecolle.bat.")
    print("Il peut être installé maintenant par winget, l'outil d'installation de Windows")
    print("(Windows demandera peut-être une autorisation ; winget, la première fois, de valider ses")
    print("conditions d'utilisation en tapant Y puis Entrée).\n")
    print("  I + Entrée   : l'installer")
    print("  Entrée       : abandonner")
    if input("\nVotre choix : ").strip().lower() != "i":
        sys.exit("Partage abandonné.")
    subprocess.run(["winget", "install", "--id", "Cloudflare.cloudflared", "--exact"])
    chemin = trouver_cloudflared()
    if not chemin:
        sys.exit("\ncloudflared reste introuvable : si l'installation a réussi, fermez cette fenêtre "
                 "et relancez partager-ecolle.bat.")
    print("\ncloudflared est installé.")
    return chemin


def mots_de_passe_publies():
    """Comptes admin / Secrétariat dont le mot de passe est encore celui publié dans le code
    d'e-colle (ecolle/config_default.py) : n'importe qui pourrait s'y connecter avec le lien."""
    from accueil.models import User
    from ecolle import config_default
    comptes = (("admin", config_default.DEFAULT_ADMIN_PASSWD),
               ("Secrétariat", config_default.DEFAULT_SECRETARIAT_PASSWD))
    return [nom for nom, mdp in comptes
            if (user := User.objects.filter(username=nom).first()) and user.check_password(mdp)]


def choisir_acces_admin():
    titre("Espace administrateur")
    print("L'espace administrateur permet de tout modifier dans e-colle. Par défaut, il reste")
    print("réservé à cet ordinateur : la personne invitée ne peut pas s'y connecter.\n")
    print("  Entrée       : le garder réservé à cet ordinateur")
    print("  O + Entrée   : l'ouvrir aussi à la personne invitée")
    return input("\nVotre choix : ").strip().lower() == "o"


def lancer_tunnel(cloudflared):
    """Démarre le tunnel ; renvoie (processus, adresse publique). La sortie de cloudflared est lue
    en continu (sinon il se bloquerait) ; seules ses dernières lignes sont gardées, en cas d'échec."""
    tunnel = subprocess.Popen([cloudflared, "tunnel", "--no-autoupdate", "--url", URL],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace")
    journal, adresse, trouvee = [], [], threading.Event()

    def lire():
        for ligne in tunnel.stdout:
            journal.append(ligne.rstrip())
            del journal[:-30]
            correspondance = ADRESSE_TUNNEL.search(ligne)
            if correspondance and not adresse:
                adresse.append(correspondance.group(0))
                trouvee.set()

    threading.Thread(target=lire, daemon=True).start()
    for _ in range(120):
        if trouvee.wait(0.5):
            return tunnel, adresse[0]
        if tunnel.poll() is not None:
            break
    tunnel.kill()
    print("\n".join(journal))
    return None, None


def copier(texte):
    """Copie le texte dans le presse-papiers de Windows ; renvoie True si cela a marché."""
    try:
        return subprocess.run(["clip"], input=texte, text=True).returncode == 0
    except OSError:
        return False


def partager(cloudflared):
    titre("Serveur partagé")
    if serveur_actif():
        # un serveur lancé autrement refuse les visites du tunnel : il faut le remplacer
        pids = pids_serveur()
        print("Un serveur e-colle tourne déjà (lancé par lancer-ecolle.bat, ou par Claude, auquel cas")
        print("il n'a pas de fenêtre visible). Il doit être arrêté pour démarrer le serveur partagé.")
        if not pids:
            sys.exit("Impossible de l'identifier : fermez la fenêtre qui l'a lancé, puis relancez "
                     "partager-ecolle.bat.")
        input("\nEntrée : l'arrêter et continuer (ou fermez cette fenêtre pour abandonner) ")
        if not arreter_serveur(pids):
            sys.exit("Impossible d'arrêter le serveur : fermez la session Claude qui l'a lancé, ou "
                     "redémarrez l'ordinateur.")

    admin = choisir_acces_admin()
    publies = [nom for nom in mots_de_passe_publies() if admin or nom != "admin"]

    titre("Démarrage")
    environnement = dict(os.environ, ECOLLE_PARTAGE="1")
    if admin:
        environnement["ECOLLE_PARTAGE_ADMIN"] = "1"
    serveur = subprocess.Popen([sys.executable, "manage.py", "runserver", "--insecure",
                                "{}:{}".format(HOTE, PORT)], env=environnement)
    attendre_serveur(serveur)
    print("Ouverture du tunnel (quelques secondes)...")
    tunnel, adresse = lancer_tunnel(cloudflared)
    if tunnel is None:
        arreter_serveur([serveur.pid])
        sys.exit("\nLe tunnel n'a pas pu s'ouvrir (messages de cloudflared ci-dessus) : vérifiez la "
                 "connexion à Internet et réessayez.")

    titre("e-colle est partagé")
    print("\n    {}\n".format(adresse))
    if copier(adresse):
        print("  Cette adresse est déjà copiée : collez-la (Ctrl+V) dans un courriel ou un message.")
    print("  - Ne la transmettez qu'à la personne invitée, avec un identifiant et le mot de passe")
    print("    de démonstration (liste ci-dessus).")
    print("  - Si la page ne s'ouvre pas tout de suite chez elle, attendre une minute et réessayer.")
    print("  - L'adresse change à chaque lancement du partage.")
    print("  - Données fictives uniquement : ce qu'elle modifie l'est dans votre base.")
    print("  - Espace administrateur : {}.".format(
        "ouvert à la personne invitée" if admin else "réservé à cet ordinateur"))
    for nom in publies:
        print("\n  ATTENTION : le compte « {} » a encore son mot de passe initial, publié dans le".format(nom))
        print("  code d'e-colle. Changez-le (menu du compte > Mon compte) si vous ne voulez pas que")
        print("  quelqu'un d'autre puisse s'y connecter avec ce lien.")
    print("\nPour vous, e-colle reste aussi sur {}".format(URL))
    print("Fermez cette fenêtre ou appuyez sur Ctrl+C pour arrêter le partage et le serveur.\n")
    webbrowser.open(URL)
    try:
        while serveur.poll() is None and tunnel.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        tunnel.kill()
        arreter_serveur([serveur.pid])
        print("\nPartage arrêté.")
        return
    cause = "tunnel" if tunnel.poll() is not None else "serveur"
    tunnel.kill()
    arreter_serveur([serveur.pid])
    print("\nLe {} s'est arrêté (voir les messages ci-dessus) : fin du partage.".format(cause))
    input("Appuyez sur Entrée pour fermer cette fenêtre.")


if __name__ == "__main__":
    verifier_configuration()
    cloudflared = (trouver_cloudflared() or installer_cloudflared()) if PARTAGE else None
    preparer_base()
    afficher_comptes()
    if PARTAGE:
        partager(cloudflared)
    else:
        demarrer()
