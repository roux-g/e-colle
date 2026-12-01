"""Lanceur de développement d'e-colle (poste local uniquement).

- crée et remplit la base de démonstration au premier lancement ;
- affiche les comptes de test ;
- démarre le serveur Django et ouvre e-colle dans le navigateur ;
- arrête le serveur quand on ferme la fenêtre ou qu'on appuie sur Ctrl+C.

Utilisation : double-cliquer sur lancer-ecolle.bat à la racine du projet
(ou : .venv\\python.exe outils\\lanceur.py).
"""
import os
import re
import socket
import subprocess
import sys
import time
import webbrowser

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOTE, PORT = "127.0.0.1", 8000
URL = "http://{}:{}/".format(HOTE, PORT)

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


def demarrer():
    titre("Serveur")
    if serveur_actif() and not serveur_deja_lance():
        return
    processus = subprocess.Popen([sys.executable, "manage.py", "runserver", "{}:{}".format(HOTE, PORT)])
    for _ in range(60):
        if serveur_actif():
            break
        if processus.poll() is not None:
            sys.exit("Le serveur s'est arrêté au démarrage (voir les messages ci-dessus).")
        time.sleep(0.5)
    print("\ne-colle est disponible sur {}".format(URL))
    print("Fermez cette fenêtre ou appuyez sur Ctrl+C pour arrêter le serveur.\n")
    webbrowser.open(URL)
    try:
        processus.wait()
    except KeyboardInterrupt:
        processus.terminate()
        print("\nServeur arrêté.")


if __name__ == "__main__":
    verifier_configuration()
    preparer_base()
    afficher_comptes()
    demarrer()
