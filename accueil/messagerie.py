"""Messagerie : règles communes aux vues de accueil/views.py (lot 2 du chantier interface).

- `destinataires_possibles(user)` : à qui un utilisateur peut écrire, selon son rôle, sous forme de
  « choix » (une personne, un groupe de colle, les élèves d'une classe…) ; chaque choix connaît
  les comptes qu'il désigne. Les règles sont celles de l'ancien formulaire d'écriture.
- `destinataires_reponse(message, user, tous)` : participants d'une réponse.
- `droits_reponse`, `marquer_lu`, `supprimer_pour` : lecture, réponse et suppression d'un message.
- `boite(user, …)` : messages envoyés et reçus d'un utilisateur, filtrés.

L'application mobile (app_mobile/views.py) lit et écrit les mêmes tables `Message` et
`Destinataire` : ne rien changer à ce qui y est stocké.
"""
from dataclasses import dataclass, field

from django.db.models import Exists, OuterRef, Q

from accueil.models import Classe, Colleur, Config, Destinataire, Eleve, Matiere, Message, Prof, User

ADMINISTRATION = ("admin", "Secrétariat")

RACCOURCIS = "Raccourcis"
GROUPES = "Groupes de colle"
PROFESSEURS = "Professeurs et colleurs"
ELEVES = "Élèves"
PARTICIPANTS = "Participants"


def est_administration(user):
    """True pour les comptes administrateur et secrétariat (reconnus par leur nom)."""
    return user.username in ADMINISTRATION


@dataclass
class Choix:
    """Une entrée du sélecteur de destinataires."""
    cle: str  # valeur envoyée par le formulaire (« u:12 », « groupe:3 »…)
    libelle: str  # texte complet, affiché dans la liste
    court: str  # texte de l'étiquette, une fois choisi
    users: set = field(default_factory=set)  # identifiants des comptes désignés
    recherche: str = ""  # mots de recherche en plus du libellé
    raccourci: bool = False  # proposé en bouton sous le champ


class Destinataires:
    """Choix de destinataires rangés par rubrique (groupes d'options du sélecteur)."""

    def __init__(self):
        self.rubriques = {}  # titre -> [Choix], dans l'ordre d'ajout
        self.par_cle = {}

    def ajouter(self, rubrique, choix):
        if choix.cle in self.par_cle:  # même personne vue par deux chemins : on fusionne
            self.par_cle[choix.cle].users |= choix.users
            return
        self.rubriques.setdefault(rubrique, []).append(choix)
        self.par_cle[choix.cle] = choix

    def retirer(self, user_pk):
        """Retire un compte de tous les choix (on ne s'écrit pas à soi-même) et supprime les choix
        devenus vides."""
        for titre, liste in list(self.rubriques.items()):
            for choix in liste:
                choix.users.discard(user_pk)
            liste[:] = [choix for choix in liste if choix.users]
            if not liste:
                del self.rubriques[titre]
        self.par_cle = {cle: choix for cle, choix in self.par_cle.items() if choix.users}

    def choices(self):
        """Choix pour un champ de formulaire Django, groupés par rubrique."""
        return [(titre, [(choix.cle, choix.libelle) for choix in liste]) for titre, liste in self.rubriques.items()]

    def raccourcis(self):
        return [choix for liste in self.rubriques.values() for choix in liste if choix.raccourci]

    def utilisateurs(self, cles):
        """Identifiants des comptes désignés par les clés choisies (union, sans doublon)."""
        users = set()
        for cle in cles:
            if cle in self.par_cle:
                users |= self.par_cle[cle].users
        return users

    def __bool__(self):
        return bool(self.par_cle)


def _de(matiere):
    """« de physique », « d'anglais »."""
    nom = matiere.nom.lower()
    return ("d'" if nom[:1] in "aeiouyhéèêâîô" else "de ") + nom


def _noms_famille(eleves):
    return ", ".join(eleve.user.last_name.upper() for eleve in eleves)


def destinataires_possibles(user):
    """Destinataires auxquels `user` peut écrire un nouveau message, d'après son rôle :

    - administrateur et secrétariat : tous les colleurs, tous les professeurs, tous les élèves, et
      dans chaque classe les professeurs, les colleurs de chaque matière, les groupes et les élèves ;
    - colleur : l'administrateur, le secrétariat et, dans chacune de ses classes, les professeurs
      (tous s'il y est lui-même professeur, sinon ceux de ses matières), les colleurs des matières
      qu'il y enseigne comme professeur, les groupes et les élèves ;
    - élève : dans sa classe, les professeurs, les colleurs de chaque matière, les groupes et les
      élèves.

    Seuls les colleurs actifs sont proposés ; l'utilisateur lui-même est retiré."""
    d = Destinataires()
    if est_administration(user):
        classes = list(Classe.objects.order_by("nom"))
        d.ajouter(RACCOURCIS, Choix(
            "tous:colleurs", "Tous les colleurs", "Tous les colleurs", raccourci=True,
            users=set(User.objects.filter(colleur__isnull=False, is_active=True).values_list("pk", flat=True))))
        d.ajouter(RACCOURCIS, Choix(
            "tous:profs", "Tous les professeurs", "Tous les professeurs", raccourci=True,
            users=set(User.objects.filter(colleur__colleurprof__isnull=False, is_active=True)
                      .values_list("pk", flat=True))))
        d.ajouter(RACCOURCIS, Choix(
            "tous:eleves", "Tous les élèves", "Tous les élèves", raccourci=True,
            users=set(User.objects.filter(eleve__isnull=False).values_list("pk", flat=True))))
    elif user.colleur_id:
        classes = list(user.colleur.classes.order_by("nom"))
        for nom, libelle in (("admin", "Administrateur"), ("Secrétariat", "Secrétariat")):
            compte = User.objects.filter(username=nom).first()
            if compte:
                d.ajouter(RACCOURCIS, Choix("u:{}".format(compte.pk), libelle, libelle, {compte.pk},
                                            recherche="administration", raccourci=True))
    elif user.eleve_id and user.eleve.classe_id:
        classes = [user.eleve.classe]
    else:
        classes = []
    plusieurs = len(classes) > 1
    roles = {}  # pk d'un colleur -> (User, [rôles]) pour les libellés des personnes
    for classe in classes:
        _ajouter_classe(d, user, classe, plusieurs, raccourcis=len(classes) <= 3, roles=roles)
    for colleur_user, liste in sorted(roles.values(), key=lambda r: (r[0].last_name.lower(), r[0].first_name.lower())):
        libelle = "{} — {}".format(colleur_user, ", ".join(liste))
        d.ajouter(PROFESSEURS, Choix("u:{}".format(colleur_user.pk), libelle, str(colleur_user), {colleur_user.pk},
                                     recherche=libelle))
    # élèves en dernier : la liste la plus longue
    eleves = d.rubriques.pop(ELEVES, [])
    if eleves:
        eleves.sort(key=lambda choix: choix.recherche)
        d.rubriques[ELEVES] = eleves
    d.retirer(user.pk)
    return d


def _ajouter_classe(d, user, classe, plusieurs, raccourcis, roles):
    """Ajoute à `d` les destinataires d'une classe (voir destinataires_possibles)."""
    en = " en {}".format(classe.nom) if plusieurs else ""
    de = " de {}".format(classe.nom)
    eleves = list(Eleve.objects.filter(classe=classe).select_related("user", "groupe", "groupe2"))

    # professeurs de la classe
    profs = Prof.objects.filter(classe=classe, colleur__user__is_active=True).select_related("colleur__user", "matiere")
    if user.colleur_id and not est_administration(user):
        if not Prof.objects.filter(classe=classe, colleur=user.colleur).exists():
            profs = profs.filter(matiere__in=user.colleur.matieres.all())
        matieres = Matiere.objects.filter(matiereprof__colleur=user.colleur, matiereprof__classe=classe)
    elif user.eleve_id:
        profs = profs.filter(matiere__in=classe.matieres.all())
        matieres = classe.matieres.all()
    else:
        matieres = classe.matieres.all()
    profs = list(profs)
    matieres = list(matieres.distinct().order_by("nom"))

    if eleves:
        d.ajouter(RACCOURCIS, Choix("classe:{}".format(classe.pk), "Élèves" + de, "Élèves" + de,
                                    {eleve.user.pk for eleve in eleves}, recherche="classe entière",
                                    raccourci=raccourcis))
    if profs:
        d.ajouter(RACCOURCIS, Choix("profs:{}".format(classe.pk), "Professeurs" + de, "Professeurs" + de,
                                    {prof.colleur.user.pk for prof in profs}, raccourci=raccourcis))
    for prof in profs:
        colleur_user = prof.colleur.user
        roles.setdefault(prof.colleur_id, (colleur_user, []))[1].append(
            "prof. {}{}".format(_de(prof.matiere), en))

    # colleurs, par matière
    colleurs = list(Colleur.objects.filter(classes=classe, user__is_active=True)
                    .select_related("user").prefetch_related("matieres"))
    tous_colleurs = set()
    for matiere in matieres:
        dans_matiere = [colleur for colleur in colleurs if matiere in colleur.matieres.all()]
        if not dans_matiere:
            continue
        tous_colleurs |= {colleur.user.pk for colleur in dans_matiere}
        texte = "Colleurs {}{}".format(_de(matiere), en)
        d.ajouter(RACCOURCIS, Choix("colleurs:{}:{}".format(classe.pk, matiere.pk), texte, texte,
                                    {colleur.user.pk for colleur in dans_matiere}))
        for colleur in dans_matiere:
            liste = roles.setdefault(colleur.pk, (colleur.user, []))[1]
            if "prof. {}{}".format(_de(matiere), en) not in liste:
                liste.append("colle {}{}".format(_de(matiere), en))
    if len(matieres) > 1 and tous_colleurs:
        d.ajouter(RACCOURCIS, Choix("colleurs:{}".format(classe.pk), "Tous les colleurs" + de,
                                    "Colleurs" + de, tous_colleurs))

    # groupes de colle (les deux semestres si la classe a des groupes différents)
    semestres = [("groupe", "groupe", "")]
    if classe.semestres:
        semestres = [("groupe", "groupe", " (1er semestre)"), ("groupe2", "groupe2", " (2e semestre)")]
    for prefixe, attribut, periode in semestres:
        groupes = {}
        for eleve in eleves:
            groupe = getattr(eleve, attribut)
            if groupe is not None:
                groupes.setdefault(groupe, []).append(eleve)
        for groupe, membres in sorted(groupes.items(), key=lambda g: g[0].nom):
            nom = "Groupe {}{}{}".format(groupe.nom, " de " + classe.nom if plusieurs else "", periode)
            d.ajouter(GROUPES, Choix(
                "{}:{}".format(prefixe, groupe.pk), "{} : {}".format(nom, _noms_famille(membres)),
                nom.replace(" (1er semestre)", " (S1)").replace(" (2e semestre)", " (S2)"),
                {eleve.user.pk for eleve in membres},
                recherche=" ".join(str(eleve.user) for eleve in membres)))

    # élèves un par un
    for eleve in eleves:
        precisions = ([classe.nom] if plusieurs else []) + (["groupe {}".format(eleve.groupe.nom)] if eleve.groupe else [])
        libelle = str(eleve.user) + (" — " + ", ".join(precisions) if precisions else "")
        d.ajouter(ELEVES, Choix("u:{}".format(eleve.user.pk), libelle, str(eleve.user), {eleve.user.pk},
                                recherche="{} {}".format(eleve.user.last_name.lower(), eleve.user.first_name.lower())))


def destinataires_reponse(message, user, tous):
    """Participants d'une réponse : l'auteur du message et, pour « répondre à tous », ses autres
    destinataires (sans l'utilisateur lui-même). Tous sont présélectionnés."""
    comptes = []
    if message.auteur_id and message.auteur_id != user.pk:
        comptes.append(message.auteur)
    if tous:
        comptes += [desti.user for desti in message.messagerecu.select_related("user").order_by("user__last_name", "user__first_name")]
    d = Destinataires()
    for compte in comptes:
        d.ajouter(PARTICIPANTS, Choix("u:{}".format(compte.pk), str(compte), str(compte), {compte.pk}))
    d.retirer(user.pk)
    return d


def message_visible(user, message_id):
    """Le message s'il a été envoyé (et non supprimé) ou reçu par `user`, None sinon."""
    return (Message.objects.filter(pk=message_id)
            .filter(Q(auteur=user, hasAuteur=True) | Q(messagerecu__user=user))
            .select_related("auteur").first())


def est_envoye(message, user):
    return message.hasAuteur and message.auteur_id == user.pk


def droits_reponse(message, user):
    """(répondre, répondre à tous) pour un message que `user` peut voir.

    - à un message envoyé : seulement « répondre à tous » (s'il reste des destinataires), interdit
      à un élève quand les élèves ne peuvent pas écrire (Config.message_eleves) ;
    - à un message reçu : pas de réponse à l'administrateur ni au secrétariat ; un élève qui ne peut
      pas écrire peut répondre une seule fois à chaque message reçu."""
    libre = not user.eleve_id or Config.objects.get_config().message_eleves
    if est_envoye(message, user):
        return False, libre and message.messagerecu.exclude(user=user).exists()
    desti = Destinataire.objects.filter(message=message, user=user).first()
    if desti is None or message.auteur is None or est_administration(message.auteur):
        return False, False
    if not libre and desti.reponses:
        return False, False
    return True, True


def marquer_lu(message, user):
    """Marque le message comme lu par `user` s'il en est destinataire (et complète « lu par »)."""
    desti = Destinataire.objects.filter(message=message, user=user, lu=False).first()
    if desti is None:
        return False
    message.luPar = (message.luPar or "") + str(user) + "; "
    message.save(update_fields=["luPar"])
    desti.lu = True
    desti.save(update_fields=["lu"])
    return True


def supprimer_pour(message, user):
    """Retire le message de la messagerie de `user` (envoyé et/ou reçu). Il n'est effacé de la base
    (avec sa pièce jointe) que lorsque plus personne ne le voit."""
    if est_envoye(message, user):
        message.hasAuteur = False
        message.save(update_fields=["hasAuteur"])
    Destinataire.objects.filter(message=message, user=user).delete()
    if not message.hasAuteur and not message.messagerecu.exists():
        message.delete()


BOITES = (
    ("tous", "Tous"),
    ("recus", "Reçus"),
    ("nonlus", "Non lus"),
    ("envoyes", "Envoyés"),
)


def boite(user, filtre="tous", recherche=""):
    """Messages envoyés (non supprimés) et reçus par `user`, du plus récent au plus ancien, annotés
    de `recu` et `non_lu`. `filtre` : une des clés de BOITES ; `recherche` : mots cherchés dans le
    sujet, le nom de l'auteur ou la liste des destinataires."""
    recu = Destinataire.objects.filter(message=OuterRef("pk"), user=user)
    messages = Message.objects.annotate(recu=Exists(recu), non_lu=Exists(recu.filter(lu=False)))
    envoye = Q(auteur=user, hasAuteur=True)
    if filtre == "recus":
        messages = messages.filter(recu=True)
    elif filtre == "nonlus":
        messages = messages.filter(non_lu=True)
    elif filtre == "envoyes":
        messages = messages.filter(envoye)
    else:
        messages = messages.filter(envoye | Q(recu=True))
    for mot in recherche.split():
        messages = messages.filter(Q(titre__icontains=mot) | Q(auteur__first_name__icontains=mot)
                                   | Q(auteur__last_name__icontains=mot) | Q(listedestinataires__icontains=mot))
    return messages.select_related("auteur").order_by("-date", "-pk")
