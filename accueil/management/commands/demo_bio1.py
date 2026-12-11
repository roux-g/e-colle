"""Ajoute à une base de démonstration une classe SANS groupes de colle (développement local).

Usage : python manage.py demo_bio1

Certaines classes ne répartissent pas leurs élèves en groupes de colle. Cette commande complète une
base existante (elle ne modifie ni n'efface aucune donnée) pour essayer ce cas :
  - classe BIO1 (créée si elle n'existe pas) : 24 élèves, aucun groupe, pas de colloscope ;
  - un colleur de mathématiques (20 min par élève), n.fabre, collant seulement dans cette classe ;
  - ses notes pour les semaines passées : deux colles de trois élèves par semaine, les trios
    changeant à chaque tour de classe.
Mot de passe de tous les comptes créés : MOT_DE_PASSE_DEMO (accueil/management/commands/demo.py).

Elle est séparée de la commande `demo`, dont dépendent les tests automatisés.
"""
import random
from datetime import date, timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accueil.models import Classe, Colleur, Eleve, Matiere, Note, Semaine, User

from .demo import MOT_DE_PASSE_DEMO, sans_accent

CLASSE = "BIO1"
MATIERE = "mathématiques"
COLLEUR = ("n.fabre", "nadia", "fabre")  # login, prénom, nom
CRENEAUX = [(1, 1020), (3, 1020)]  # jour (0 : lundi), heure en minutes : mardi et jeudi à 17h
NB_PAR_COLLE = 3

ELEVES = [("agathe", "aubert"), ("basile", "baron"), ("capucine", "besson"), ("clément", "bouvier"),
          ("diane", "carpentier"), ("elias", "charles"), ("élise", "collin"), ("félix", "cordier"),
          ("gaspard", "delmas"), ("héloïse", "etienne"), ("irène", "fleury"), ("joseph", "germain"),
          ("juliette", "guillot"), ("léon", "huet"), ("louise", "jacquet"), ("margaux", "lacroix"),
          ("martin", "leclerc"), ("mathilde", "marchal"), ("nina", "meunier"), ("oscar", "olivier"),
          ("romane", "poirier"), ("samuel", "renard"), ("solène", "tessier"), ("valentin", "vidal")]


class Command(BaseCommand):
    help = "Ajoute une classe sans groupes de colle (BIO1) à la base de démonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        hasard = random.Random(2026)
        matiere = Matiere.objects.filter(nom__iexact=MATIERE, temps=20).first()
        semaines = list(Semaine.objects.order_by("lundi"))
        if matiere is None or not semaines:
            raise CommandError("Il manque les mathématiques (20 min) ou les semaines de colle : "
                               "lancez d'abord la commande demo.")
        if Eleve.objects.filter(classe__nom=CLASSE).exists():
            raise CommandError("La classe {} a déjà des élèves : abandon.".format(CLASSE))
        logins = ["{}.{}".format(sans_accent(prenom), sans_accent(nom)) for prenom, nom in ELEVES]
        pris = User.objects.filter(username__in=logins + [COLLEUR[0]]).values_list("username", flat=True)
        if pris:
            raise CommandError("Identifiants déjà utilisés : {}.".format(", ".join(pris)))

        mdp = make_password(MOT_DE_PASSE_DEMO)
        classe, _ = Classe.objects.get_or_create(nom=CLASSE, defaults={"annee": 1})
        classe.matieres.add(matiere)

        login, prenom, nom = COLLEUR
        colleur = Colleur.objects.create(grade=3)
        colleur.matieres.add(matiere)
        colleur.classes.add(classe)
        User.objects.create(username=login, first_name=prenom, last_name=nom, password=mdp, email="",
                            colleur=colleur)

        lv1 = classe.matieres.filter(lv=1).first()
        eleves = []
        for i, ((prenom, nom), login) in enumerate(zip(ELEVES, logins)):
            eleve = Eleve.objects.create(classe=classe, lv1=lv1, ddn=date(2008, 1 + i % 12, 1 + i))
            User.objects.create(username=login, first_name=prenom, last_name=nom, password=mdp, email="",
                                eleve=eleve)
            eleves.append(eleve)

        # chaque élève passe une fois par tour de classe ; l'ordre est retiré au sort à chaque tour
        nb_notes, file = 0, []
        for semaine in semaines:
            for jour, heure in CRENEAUX:
                if semaine.lundi + timedelta(days=jour) >= date.today():
                    continue
                if len(file) < NB_PAR_COLLE:
                    file = hasard.sample(eleves, len(eleves))
                for eleve in [file.pop() for _ in range(NB_PAR_COLLE)]:
                    note = Note(colleur=colleur, matiere=matiere, semaine=semaine, rattrapee=False, jour=jour,
                                heure=heure, eleve=eleve, classe=classe,
                                note=hasard.choices([hasard.randint(4, 20), 22], weights=[30, 1])[0])
                    note.update()
                    note.save()
                    nb_notes += 1

        self.stdout.write(self.style.SUCCESS(
            "Classe {} complétée : {} élèves sans groupe, le colleur {} ({}), {} notes.".format(
                CLASSE, len(eleves), COLLEUR[0], matiere.nom, nb_notes)))
