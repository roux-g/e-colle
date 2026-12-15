"""Remplit une base VIDE avec des données fictives, pour le développement local.

Usage : python manage.py demo [--force]

Comptes créés (tous avec le mot de passe MOT_DE_PASSE_DEMO ci-dessous) :
  - professeur principal de MPSI : p.martin   (maths en MPSI et MP*, et informatique en MPSI :
                                   colles individuelles d'une heure)
  - autres colleurs              : c.durand, s.bernard, l.petit, a.moreau, j.roux
  - élèves                       : prénom.nom, par ex. lea.garnier (voir la liste ELEVES)
Les comptes « admin » et « Secrétariat » sont créés par les migrations,
avec les mots de passe définis dans ecolle/config.py.
"""
import random
from datetime import date, timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accueil.models import (Classe, Colle, Colleur, Config, Creneau, Destinataire, Eleve, Groupe,
                            Information, Matiere, Message, Note, Prof, Semaine, User)

MOT_DE_PASSE_DEMO = "demo-ecolle-2026"  # comptes fictifs, base locale uniquement

PREMIERE_SEMAINE = date(2026, 9, 14)  # un lundi
NB_SEMAINES = 30

MATIERES = [  # nom, couleur, minutes/élève, lv
    ("mathématiques", "#6A5ACD", 20, 0),
    ("physique", "#FF7F50", 20, 0),
    ("anglais", "#DAA520", 20, 1),
    ("français", "#CD5C5C", 20, 0),
    # colles individuelles d'une heure : au colloscope, un élève par créneau au lieu d'un groupe
    ("informatique", "#20B2AA", 60, 0),
]
SEULEMENT_EN_MPSI = {"informatique"}

COLLEURS = [  # login, prénom, nom, matières
    ("p.martin", "pierre", "martin", ["mathématiques", "informatique"]),
    ("c.durand", "claire", "durand", ["mathématiques"]),
    ("s.bernard", "sophie", "bernard", ["physique"]),
    ("l.petit", "louis", "petit", ["physique"]),
    ("a.moreau", "alice", "moreau", ["anglais"]),
    ("j.roux", "julien", "roux", ["français"]),
]

PRENOMS = ["léa", "hugo", "chloé", "lucas", "emma", "nathan", "inès", "louis", "jade", "gabriel",
           "manon", "arthur", "sarah", "jules", "camille", "raphaël", "zoé", "adam", "lina", "tom",
           "alice", "paul", "eva", "noah", "lou", "théo", "rose", "victor", "anna", "maël"]
NOMS = ["garnier", "faure", "rousseau", "blanc", "guerin", "muller", "henry", "roussel", "nicolas",
        "perrin", "morin", "mathieu", "clement", "gauthier", "dumont", "lopez", "fontaine", "chevalier",
        "robin", "masson", "sanchez", "gerard", "nguyen", "boyer", "denis", "lemaire", "duval",
        "joly", "gautier", "roger"]

CLASSES = [  # nom, année, nombre d'élèves
    ("MPSI", 1, 18),
    ("MP*", 2, 12),
]


def sans_accent(texte):
    from unidecode import unidecode
    return unidecode(texte).replace(" ", "")


class Command(BaseCommand):
    help = "Remplit une base vide avec des données fictives (développement local uniquement)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true",
                            help="ne pas vérifier que la base est vide")

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["force"] and (Classe.objects.exists() or Colleur.objects.exists()):
            raise CommandError("La base contient déjà des classes ou des colleurs : abandon "
                               "(supprimez db.sqlite3 puis relancez migrate, ou utilisez --force).")
        random.seed(2026)
        mdp = make_password(MOT_DE_PASSE_DEMO)

        config = Config.objects.get_config()
        config.nom_etablissement = "Lycée de démonstration"
        config.ville = "Lyon"
        config.academie = "Lyon"
        config.message_eleves = True
        config.save()

        semaines = [Semaine.objects.create(numero=i + 1, lundi=PREMIERE_SEMAINE + timedelta(weeks=i))
                    for i in range(NB_SEMAINES)]

        matieres = {}
        for nom, couleur, temps, lv in MATIERES:
            matiere = Matiere(nom=nom, couleur=couleur, temps=temps, lv=lv)
            matiere.nomcomplet = str(matiere)  # comme le formulaire de l'administrateur
            matiere.save()
            matieres[nom] = matiere

        classes = []
        for nom, annee, _ in CLASSES:
            classe = Classe.objects.create(nom=nom, annee=annee)
            classe.matieres.set(m for n, m in matieres.items() if nom == "MPSI" or n not in SEULEMENT_EN_MPSI)
            classes.append(classe)

        colleurs = {}
        for login, prenom, nom, mats in COLLEURS:
            colleur = Colleur.objects.create(grade=3)
            colleur.matieres.set(matieres[m] for m in mats)
            colleur.classes.set(classes)
            User.objects.create(username=login, first_name=prenom, last_name=nom, password=mdp,
                                email="", colleur=colleur)
            colleurs[login] = colleur

        # professeurs des classes (enseignants titulaires)
        mpsi, mpstar = classes
        Prof.objects.create(colleur=colleurs["p.martin"], classe=mpsi, matiere=matieres["mathématiques"],
                            modifgroupe=True, modifcolloscope=True)
        Prof.objects.create(colleur=colleurs["c.durand"], classe=mpstar, matiere=matieres["mathématiques"],
                            modifgroupe=True, modifcolloscope=True)
        Prof.objects.create(colleur=colleurs["s.bernard"], classe=mpsi, matiere=matieres["physique"],
                            modifgroupe=False, modifcolloscope=False)
        mpsi.profprincipal = colleurs["p.martin"]
        mpsi.save()
        mpstar.profprincipal = colleurs["c.durand"]
        mpstar.save()

        # élèves, répartis en groupes de 3
        noms_eleves = [(p, n) for p, n in zip(PRENOMS, NOMS)]
        random.shuffle(noms_eleves)
        eleves_par_classe = {}
        debut = 0
        for classe, (_, _, nb) in zip(classes, CLASSES):
            groupes = [Groupe.objects.create(nom=i + 1, classe=classe) for i in range(nb // 3)]
            eleves = []
            for i, (prenom, nom) in enumerate(noms_eleves[debut:debut + nb]):
                eleve = Eleve.objects.create(classe=classe, groupe=groupes[i // 3],
                                             lv1=matieres["anglais"], ddn=date(2007 + (classe.annee == 1), 1 + i % 12, 1 + i))
                User.objects.create(username="{}.{}".format(sans_accent(prenom), sans_accent(nom)),
                                    first_name=prenom, last_name=nom, password=mdp, email="", eleve=eleve)
                eleves.append(eleve)
            eleves_par_classe[classe.pk] = (groupes, eleves)
            debut += nb

        # créneaux + colloscope : chaque matière a un créneau par groupe, avec rotation des groupes
        aujourdhui = date.today()
        planning = {  # classe -> liste (matière, colleur, jour, heure en minutes)
            mpsi.pk: [("mathématiques", "p.martin", 0, 1020), ("mathématiques", "c.durand", 1, 1020),
                      ("physique", "s.bernard", 2, 840), ("physique", "l.petit", 3, 1020),
                      ("anglais", "a.moreau", 3, 960), ("français", "j.roux", 4, 960),
                      ("informatique", "p.martin", 1, 840), ("informatique", "p.martin", 1, 900)],
            mpstar.pk: [("mathématiques", "c.durand", 0, 960), ("mathématiques", "p.martin", 2, 1020),
                        ("physique", "l.petit", 1, 960), ("anglais", "a.moreau", 4, 1020)],
        }
        nb_notes = 0
        for classe in classes:
            groupes, eleves = eleves_par_classe[classe.pk]
            individuelles = 0  # rang du créneau parmi ceux des colles individuelles
            for k, (mat, login, jour, heure) in enumerate(planning[classe.pk]):
                creneau = Creneau.objects.create(classe=classe, jour=jour, heure=heure,
                                                 salle="B{}".format(101 + k))
                individuelle = matieres[mat].temps != 20
                for s, semaine in enumerate(semaines):
                    if individuelle:  # un élève par colle, à tour de rôle
                        eleve = eleves[(2 * s + individuelles) % len(eleves)]
                        Colle.objects.create(creneau=creneau, colleur=colleurs[login], matiere=matieres[mat],
                                             eleve=eleve, classe=classe, semaine=semaine)
                        notes_eleves = [eleve]
                    else:
                        groupe = groupes[(s + k) % len(groupes)]
                        Colle.objects.create(creneau=creneau, colleur=colleurs[login], matiere=matieres[mat],
                                             groupe=groupe, classe=classe, semaine=semaine)
                        notes_eleves = groupe.groupeeleve.all()
                    # notes pour les colles déjà passées
                    if semaine.lundi + timedelta(days=jour) < aujourdhui:
                        for eleve in notes_eleves:
                            note = Note(colleur=colleurs[login], matiere=matieres[mat], semaine=semaine,
                                        rattrapee=False, jour=jour, heure=heure, eleve=eleve, classe=classe,
                                        note=random.choices([random.randint(4, 20), 22], weights=[30, 1])[0])
                            note.update()
                            note.save()
                            nb_notes += 1
                individuelles += individuelle

        # informations et messages
        Information.objects.create(expediteur=1, destinataire=3,
                                   message="<p>Bienvenue sur l'instance de <strong>démonstration</strong> d'e-colle.</p>")
        martin = User.objects.get(username="p.martin")
        destinataires = [eleve.user for eleve in eleves_par_classe[mpsi.pk][1]]
        message = Message.objects.create(auteur=martin, titre="Programme de colle semaine prochaine",
                                         corps="Bonjour,<br>le programme porte sur les suites numériques.",
                                         listedestinataires="; ".join(str(u) for u in destinataires), luPar="")
        for u in destinataires:
            Destinataire.objects.create(message=message, user=u)

        self.stdout.write(self.style.SUCCESS(
            "Données de démonstration créées : {} classes, {} colleurs, {} élèves, {} notes.".format(
                len(classes), len(colleurs), sum(len(e) for _, e in eleves_par_classe.values()), nb_notes)))
        self.stdout.write("Mot de passe des comptes fictifs : voir MOT_DE_PASSE_DEMO dans "
                          "accueil/management/commands/demo.py")
