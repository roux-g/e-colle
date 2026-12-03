"""Agenda du colleur (lot 1c du chantier « interface ») : colles prévues au colloscope et planches,
avec les élèves concernés et la saisie rapide de leurs notes.

`Colle.objects.agenda` (SQL brut, inchangé) fournit les lignes ; ce module les complète en Python :
date de la colle (recalculée : sous SQLite, `date_plus_jour` renvoyait NULL, d'où les colonnes Date
et Noter vides de l'ancienne page ; corrigé dans `accueil/models/autre.py`), élèves concernés par la
matière et notes déjà saisies. La saisie rapide réutilise la déclaration d'une colle
(colleur/declaration.py) et donc tous ses contrôles. L'agenda montre aussi les colles prévues du
colleur (lot 1d, colleur/prevues.py), qui ne viennent pas du colloscope.
"""
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.urls import reverse

from accueil.models import Colle, CollePrevue, Eleve, Note, Planche

from .prevues import eleves_prevue, noter as noter_prevue
from .declaration import NB_ELEVES, Declaration, eleve_concerne, nom_eleve, numero_semestre2, semestre, texte_note


class Creneau:
    """Une ligne de l'agenda : la colle (ou planche) et ses élèves, avec leurs notes éventuelles."""

    def __init__(self, ligne, classe, matiere, semaine, jour, heure, eleves, colles=(), planche=None, prevue=None,
                 fictifs=0):
        self.ligne = ligne  # dictionnaire renvoyé par Colle.objects.agenda (ou équivalent, colle prévue)
        self.prevue = prevue
        self.classe, self.matiere, self.semaine, self.jour, self.heure = classe, matiere, semaine, jour, heure
        self.eleves = eleves
        self.fictifs = fictifs  # élèves fictifs d'une colle prévue
        self.colles = list(colles)
        self.planche = planche
        self.date = semaine.lundi + timedelta(days=jour)
        self.notes = {}  # clé de la place (voir places) -> Note

    @property
    def places(self):
        """[(clé, élève)] : les élèves (clé : pk de l'élève), puis les élèves fictifs (clé « f1 »,
        « f2 »…, élève None) ; au plus 3. La clé nomme le champ de note « note-<clé> »."""
        places = [(str(e.pk), e) for e in self.eleves]
        places += [("f{}".format(i), None) for i in range(1, self.fictifs + 1)]
        return places[:NB_ELEVES]

    @property
    def cle(self):
        """Identifiant de la ligne (envoyé avec la saisie rapide) : « c1,2 », « p3 » (planche) ou
        « v4 » (colle prévue)."""
        if self.prevue is not None:
            return "v{}".format(self.prevue.pk)
        if self.planche is not None:
            return "p{}".format(self.planche.pk)
        return "c" + ",".join(str(c.pk) for c in self.colles)

    @property
    def ident(self):
        """Identifiant HTML de la cellule des notes."""
        return "agenda-" + self.cle.replace(",", "-")

    @property
    def groupe(self):
        """Texte de la colonne Groupe."""
        if self.prevue is not None:
            return "{} (prévue)".format(self.prevue.groupe.nom) if self.prevue.groupe_id else "Prévue"
        if self.planche is not None:
            return "Planche"
        noms = sorted({c.groupe.nom for c in self.colles if c.groupe_id})
        if noms:
            return ", ".join(str(n) for n in noms)
        return "Individuel" if any(c.eleve_id for c in self.colles) else "Classe"

    @property
    def adresse_complete(self):
        """Page complète (déclaration ou modification de la colle, pré-remplie)."""
        if self.notee:
            return reverse("collemodifier_colleur", args=(self.premiere_note().pk,))
        if self.prevue is not None:
            return "{}?prevue={}".format(reverse("colledeclarer_colleur", args=(self.classe.pk,)), self.prevue.pk)
        if self.planche is not None:
            return reverse("planchenote_colleur", args=(self.planche.pk,))
        if len(self.colles) == 1 and self.colles[0].eleve_id and not self.colles[0].groupe_id:
            return reverse("collenoteeleve_colleur", args=(self.colles[0].pk,))
        return reverse("collenote_colleur", args=(",".join(str(c.pk) for c in self.colles),))

    @property
    def passee(self):
        return self.date is not None and self.date <= date.today()

    @property
    def aujourdhui(self):
        return self.date == date.today()

    @property
    def notee(self):
        return bool(self.notes)

    def eleves_notes(self):
        """[(clé de la place, nom, note ou None, texte de la note)] pour le gabarit."""
        resultat = []
        for cle, eleve in self.places:
            note = self.notes.get(cle)
            nom = "{} {}".format(eleve.user.first_name.title(), eleve.user.last_name.upper()) if eleve else "Élève fictif"
            resultat.append((cle, nom, note, texte_note(note.note) if note else ""))
        return resultat

    def premiere_note(self):
        return next(iter(self.notes.values()), None)


def _eleves_des_colles(colles, eleves_par_classe, semestre2):
    """Élèves concernés par des colles du colloscope d'un même créneau (au plus 3)."""
    eleves = []
    for colle in colles:
        classe = colle.creneau.classe
        num = semestre(classe, colle.semaine, semestre2.get(classe.pk))
        if colle.groupe_id:
            eleves += [e for e in eleves_par_classe.get(classe.pk, [])
                       if (e.groupe2_id if num == 2 else e.groupe_id) == colle.groupe_id
                       and eleve_concerne(e, colle.matiere, classe, num)]
        elif colle.eleve_id:
            eleves.append(colle.eleve)
    uniques = list({e.pk: e for e in eleves if e is not None}.values())
    uniques.sort(key=lambda e: (e.user.last_name.lower(), e.user.first_name.lower()))
    return uniques[:NB_ELEVES]


def creneau_prevu(prevue):
    """Ligne de l'agenda pour une colle prévue (lot 1d)."""
    ligne = {"heure": prevue.heure, "couleur": prevue.matiere.couleur, "nom_matiere": prevue.matiere.nom,
             "nom_classe": prevue.classe.nom, "salle": None, "titre": None, "fichier": None, "detail": None}
    return Creneau(ligne, prevue.classe, prevue.matiere, prevue.semaine, prevue.jour, prevue.heure,
                   eleves_prevue(prevue), prevue=prevue, fictifs=prevue.fictifs)


def creneaux(colleur, lignes=None, prevues=True):
    """Lignes de l'agenda du colleur, complétées (liste de Creneau, dans l'ordre de l'agenda) ;
    `prevues` : ajouter les colles prévues du colleur."""
    lignes = Colle.objects.agenda(colleur) if lignes is None else lignes
    ids_colles = {int(i) for ligne in lignes if not ligne["is_planche"] for i in str(ligne["id_colles"]).split(",")}
    ids_planches = {ligne["id_planche"] for ligne in lignes if ligne["is_planche"]}
    colles = {c.pk: c for c in Colle.objects.filter(pk__in=ids_colles, colleur=colleur)
              .select_related("creneau__classe", "matiere", "semaine", "groupe", "eleve__user")}
    planches = {p.pk: p for p in Planche.objects.filter(pk__in=ids_planches, colleur=colleur)
                .select_related("eleve__user", "eleve__classe", "matiere", "semaine")}
    classes = {c.creneau.classe for c in colles.values()}
    eleves_par_classe = {}
    for eleve in Eleve.objects.filter(classe__in=classes).select_related("user"):
        eleves_par_classe.setdefault(eleve.classe_id, []).append(eleve)
    semestre2 = {classe.pk: numero_semestre2(classe) for classe in classes}

    resultat = []
    for ligne in lignes:
        if ligne["is_planche"]:
            planche = planches.get(ligne["id_planche"])
            if planche is None:
                continue
            resultat.append(Creneau(ligne, planche.eleve.classe, planche.matiere, planche.semaine, planche.jour,
                                    planche.heure, [planche.eleve], planche=planche))
        else:
            liste = [colles[int(i)] for i in str(ligne["id_colles"]).split(",") if int(i) in colles]
            if not liste:
                continue
            premiere = liste[0]
            resultat.append(Creneau(ligne, premiere.creneau.classe, premiere.matiere, premiere.semaine,
                                    premiere.creneau.jour, premiere.creneau.heure,
                                    _eleves_des_colles(liste, eleves_par_classe, semestre2), colles=liste))
    if prevues:
        debut = date.today() - timedelta(days=28)  # comme l'agenda SQL : depuis quatre semaines
        for prevue in CollePrevue.objects.filter(colleur=colleur, semaine__lundi__gte=debut) \
                .select_related("semaine", "classe", "matiere", "groupe"):
            resultat.append(creneau_prevu(prevue))
    _ajouter_notes(colleur, resultat)
    resultat.sort(key=lambda c: (c.date, c.heure))
    return resultat


def _ajouter_notes(colleur, liste):
    """Notes déjà saisies pour chaque créneau : même colleur, matière, semaine et élève (de
    préférence au même jour et à la même heure) ; pour les élèves fictifs, notes sans élève du même
    jour et de la même heure."""
    semaines = {c.semaine.pk for c in liste}
    notes, fictives = {}, {}
    for note in Note.objects.filter(colleur=colleur, semaine__in=semaines).order_by("pk"):
        if note.eleve_id is None:
            fictives.setdefault((note.matiere_id, note.semaine_id, note.jour, note.heure), []).append(note)
        else:
            notes.setdefault((note.matiere_id, note.semaine_id, note.eleve_id), []).append(note)
    for creneau in liste:
        sans_eleve = iter(fictives.get((creneau.matiere.pk, creneau.semaine.pk, creneau.jour, creneau.heure), []))
        for cle, eleve in creneau.places:
            if eleve is None:
                note = next(sans_eleve, None)
                if note is not None:
                    creneau.notes[cle] = note
                continue
            candidates = notes.get((creneau.matiere.pk, creneau.semaine.pk, eleve.pk), [])
            candidates.sort(key=lambda n: (n.jour != creneau.jour or n.heure != creneau.heure, n.pk))
            if candidates:
                creneau.notes[cle] = candidates[0]


def creneau_par_cle(colleur, cle):
    """Créneau de l'agenda désigné par sa clé (« c1,2 » ou « p3 »), s'il appartient au colleur."""
    if not cle or cle[0] not in "cpv" or not all(x.isdigit() for x in cle[1:].split(",")):
        return None
    if cle[0] == "v":
        prevue = (CollePrevue.objects.filter(pk=cle[1:], colleur=colleur, matiere__in=colleur.matieres.all())
                  .select_related("semaine", "classe", "matiere", "groupe").first())
        if prevue is None:
            return None
        creneau = creneau_prevu(prevue)
        _ajouter_notes(colleur, [creneau])
        return creneau
    if cle[0] == "p":
        lignes = [l for l in Colle.objects.agenda(colleur) if l["is_planche"] and str(l["id_planche"]) == cle[1:]]
    else:
        ids = set(cle[1:].split(","))
        lignes = [l for l in Colle.objects.agenda(colleur)
                  if not l["is_planche"] and set(str(l["id_colles"]).split(",")) == ids]
    liste = creneaux(colleur, lignes, prevues=False)
    return liste[0] if liste else None


def actualiser(colleur, creneau):
    """Notes du créneau relues après une saisie."""
    creneau.notes = {}
    _ajouter_notes(colleur, [creneau])
    return creneau


def noter(colleur, creneau, valeurs):
    """Saisie rapide depuis l'agenda : crée les notes des élèves du créneau (valeur vide = n.n),
    avec les contrôles de la déclaration d'une colle. `valeurs` : {pk élève: texte}. Renvoie la
    déclaration enregistrée ; lève ValidationError avec la liste des erreurs sinon."""
    if not creneau.passee:
        raise ValidationError("Cette colle n'a pas encore eu lieu.")
    if creneau.notee:
        raise ValidationError("Cette colle a déjà des notes : modifiez-les directement.")
    if not creneau.places:
        raise ValidationError("Aucun élève pour cette colle : utilisez la page complète.")
    if creneau.prevue is not None:
        return noter_prevue(colleur, creneau.prevue, valeurs)
    donnees = {"semaine": creneau.semaine.numero, "jour": creneau.jour, "heures": creneau.heure // 60,
               "minutes": creneau.heure % 60, "groupe": "", "eleves-TOTAL_FORMS": NB_ELEVES,
               "eleves-INITIAL_FORMS": 0, "eleves-MIN_NUM_FORMS": 0, "eleves-MAX_NUM_FORMS": NB_ELEVES}
    for i in range(NB_ELEVES):
        eleve = creneau.eleves[i] if i < len(creneau.eleves) else None
        donnees["eleves-{}-eleve".format(i)] = str(eleve.pk) if eleve else ""
        donnees["eleves-{}-note".format(i)] = valeurs.get(str(eleve.pk), "") if eleve else ""
        donnees["eleves-{}-commentaire".format(i)] = ""
        donnees["eleves-{}-id".format(i)] = ""
    declaration = Declaration(colleur, creneau.classe, creneau.matiere, data=donnees)
    if not declaration.is_valid():
        erreurs = list(declaration.form.non_field_errors())
        for champ, liste in declaration.form.errors.items():
            if champ != "__all__":
                erreurs += liste
        for i, f in enumerate(declaration.formset):
            nom = nom_eleve(creneau.eleves[i]) if i < len(creneau.eleves) else ""
            erreurs += ["{} : {}".format(nom, e) for liste in f.errors.values() for e in liste]
        raise ValidationError(erreurs or ["Saisie refusée."])
    declaration.save()
    return declaration
