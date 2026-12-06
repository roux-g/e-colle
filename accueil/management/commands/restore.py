"""manage.py restore : restauration interactive d'une sauvegarde du dossier backup/.
Même fonctionnement que la page « Sauvegardes » de l'administrateur (accueil/sauvegardes.py) :
vérification préalable, sauvegarde de sécurité, base rechargée en une seule transaction."""
from django.core.management.base import BaseCommand, CommandError

from accueil import sauvegardes
from accueil.sauvegardes import FICHIERS_AUCUN, FICHIERS_FUSIONNER, FICHIERS_REMPLACER, ErreurSauvegarde

CHOIX_FICHIERS = {"1": FICHIERS_AUCUN, "2": FICHIERS_REMPLACER, "3": FICHIERS_FUSIONNER}


class Command(BaseCommand):
    help = "Restaure une sauvegarde du dossier backup/ (choix interactif)."

    def demander(self, question, valides):
        reponse = input(question).strip().lower()
        while reponse not in valides:
            self.stdout.write("Choix invalide, recommencez.")
            reponse = input(question).strip().lower()
        return reponse

    def handle(self, *args, **options):
        liste = sauvegardes.liste_sauvegardes()
        if not liste:
            self.stdout.write("Aucune sauvegarde dans le dossier backup/.")
            return
        for numero, sauvegarde in enumerate(liste, 1):
            self.stdout.write("{} : {}{}".format(numero, sauvegarde.nom_base,
                                                 " (+ fichiers déposés)" if sauvegarde.a_fichiers else ""))
        numeros = [str(n) for n in range(1, len(liste) + 1)]
        reponse = self.demander("Quelle sauvegarde voulez-vous restaurer ? (numéro, ou a pour abandonner) : ",
                                numeros + ["a"])
        if reponse == "a":
            self.stdout.write("Abandon.")
            return
        sauvegarde = liste[int(reponse) - 1]
        fichiers = FICHIERS_AUCUN
        if sauvegarde.a_fichiers:
            self.stdout.write("""Cette sauvegarde contient aussi les fichiers déposés. Que voulez-vous en faire ?
1. les ignorer
2. effacer tous les fichiers déposés actuels et mettre ceux de la sauvegarde à la place
3. garder les fichiers actuels et ajouter ceux de la sauvegarde (en écrasant les doublons)
a. abandonner""")
            reponse = self.demander("Votre choix : ", ["1", "2", "3", "a"])
            if reponse == "a":
                self.stdout.write("Abandon.")
                return
            fichiers = CHOIX_FICHIERS[reponse]
        self.stdout.write("Restauration en cours (une sauvegarde de sécurité de l'état actuel est faite d'abord)…")
        try:
            resultat = sauvegardes.restaurer(sauvegarde, fichiers=fichiers)
        except ErreurSauvegarde as e:
            raise CommandError(str(e))
        resume = resultat["resume"]
        self.stdout.write("Base restaurée : {eleves} élèves, {colleurs} colleurs, {notes} notes.".format(**resume))
        self.stdout.write("Sauvegarde de sécurité de l'état précédent : {}".format(resultat["securite"].nom_base))
        if resultat["erreur_fichiers"]:
            self.stderr.write("Les fichiers déposés n'ont pas pu être restaurés : {}".format(resultat["erreur_fichiers"]))
        elif fichiers != FICHIERS_AUCUN:
            self.stdout.write("Fichiers déposés restaurés.")
        for ancienne in resultat["supprimees"]:
            self.stdout.write("Ancienne sauvegarde supprimée (conservation) : {}".format(ancienne.nom_base))
