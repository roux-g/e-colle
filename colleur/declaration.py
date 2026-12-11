"""Déclaration d'une colle par un colleur (lot 1a du chantier « interface ») : une seule page pour
l'horaire, le groupe et les notes des (au plus) trois élèves d'un créneau.

Colles de groupe et colles individuelles : une matière de 20 min par élève se colle par groupes
(choix d'un groupe, trois élèves) ; toute autre durée (informatique d'une heure…), élève par élève
(pas de groupe, un seul élève par colle, comme le colloscope qui y place un élève et non un groupe).

Une « colle » n'existe pas en base : c'est l'ensemble des notes (`Note`) d'un colleur, dans une
classe et une matière, à un même créneau (semaine, date, heure). Ce module regroupe :
- les données utiles à la page (groupes et leurs élèves concernés par la matière, colloscope,
  semaines) et le pré-remplissage de l'horaire ;
- les formulaires (en-tête + un formulaire par élève) et leurs validations ;
- l'enregistrement (création, modification ou suppression des notes du créneau).
"""
from datetime import date, timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms.formsets import formset_factory

from accueil.models import Colle, CollePrevue, Config, Eleve, Groupe, Note, Semaine
from accueil.semaines import ChampSemaine, donnees_semaines, semaine_courante

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
NN, ABS = 21, 22  # valeurs de Note.note pour « non noté » et « absent »
NB_ELEVES = 3  # nombre maximal d'élèves sur un créneau
FICTIF = "0"  # valeur du choix « Élève fictif » (note sans élève, eleve=None)
UNE_HEURE = 60
DUREE_GROUPE = 20  # minutes par élève des colles de groupe ; toute autre durée : colle individuelle


def individuelle(matiere):
    """La matière se colle-t-elle élève par élève (et non par groupes de trois) ?"""
    return matiere.temps != DUREE_GROUPE


def decalage_suivante(matiere):
    """Écart entre une colle et la suivante proposée (« Enregistrer et saisir la suivante ») :
    la durée de la colle pour les colles de 15, 30 ou 45 min, sinon une heure."""
    return matiere.temps if matiere.temps in (15, 30, 45) else UNE_HEURE


# ---------- notes : texte <-> valeur ----------

def texte_note(valeur):
    """Valeur de Note.note -> texte du champ de saisie ('' si aucune)."""
    if valeur is None:
        return ""
    return {NN: "n.n", ABS: "Abs"}.get(valeur, str(valeur))


def lire_note(texte):
    """Texte saisi -> valeur de Note.note. Vide = non noté ; « n », « nn », « n.n » = non noté ;
    « a », « abs » = absent ; sinon un entier de 0 à 20."""
    texte = (texte or "").strip().lower().replace(" ", "")
    if texte in ("", "n", "nn", "n.n", "n.n."):
        return NN
    if texte in ("a", "abs", "abs."):
        return ABS
    if texte.isdigit() and 0 <= int(texte) <= 20:
        return int(texte)
    raise ValidationError("Note entière de 0 à 20, « n.n » ou « Abs ».")


def nom_eleve(eleve):
    """« DUPONT Pierre » (ordre de la liste, nom d'abord)."""
    return "{} {}".format(eleve.user.last_name.upper(), eleve.user.first_name.title())


# ---------- semaines et semestres ----------


def numero_semestre2(classe):
    """Numéro de la première semaine du 2e semestre si la classe change de groupes, sinon None."""
    if not classe.semestres:
        return None
    return Config.objects.get_config().semestre2


def semestre(classe, semaine, semestre2=False):
    """1 ou 2 : quels groupes (groupe ou groupe2 des élèves) valent pour cette semaine."""
    if semestre2 is False:
        semestre2 = numero_semestre2(classe)
    return 2 if semestre2 is not None and semaine is not None and semaine.numero >= semestre2 else 1


def eleve_concerne(eleve, matiere, classe, num_semestre):
    """L'élève suit-il cette matière (langue vivante, option au 2e semestre) ?"""
    if num_semestre == 2 and matiere.pk in (classe.option1_id, classe.option2_id):
        return eleve.option_id == matiere.pk
    if matiere.lv == 1:
        return eleve.lv1_id == matiere.pk
    if matiere.lv == 2:
        return eleve.lv2_id == matiere.pk
    return True


def eleves_classe(classe):
    """Élèves de la classe, par ordre alphabétique."""
    return list(Eleve.objects.filter(classe=classe).select_related("user")
                .order_by("user__last_name", "user__first_name"))


def groupes_par_semestre(classe, matiere, eleves=None):
    """{1: [groupe, ...], 2: [...]} (2 seulement si les groupes changent au 2e semestre). Chaque
    groupe : {"id", "nom", "eleves": [pk...], "libelle": "8 : DUPONT Pierre, MARTIN Olivier"},
    avec seulement les élèves concernés par la matière ; les groupes sans élève concerné sont omis."""
    eleves = eleves_classe(classe) if eleves is None else eleves
    groupes = list(Groupe.objects.filter(classe=classe).order_by("nom"))
    resultat = {}
    for num in ((1, 2) if classe.semestres else (1,)):
        liste = []
        for groupe in groupes:
            membres = [e for e in eleves
                       if (e.groupe2_id if num == 2 else e.groupe_id) == groupe.pk
                       and eleve_concerne(e, matiere, classe, num)]
            if membres:
                liste.append({"id": groupe.pk, "nom": groupe.nom, "eleves": [e.pk for e in membres],
                              "libelle": "{} : {}".format(groupe.nom, ", ".join(nom_eleve(e) for e in membres))})
        resultat[num] = liste
    return resultat


def cle_creneau(numero_semaine, jour, heure):
    return "{}-{}-{}".format(numero_semaine, jour, heure)


def colloscope_du_colleur(colleur, classe, matiere):
    """{"semaine-jour-heure": id du groupe} : colles de groupe prévues au colloscope pour ce
    colleur, dans cette classe et cette matière (suggestion du groupe selon l'horaire)."""
    colles = (Colle.objects.filter(colleur=colleur, matiere=matiere, creneau__classe=classe, groupe__isnull=False)
              .values_list("semaine__numero", "creneau__jour", "creneau__heure", "groupe_id"))
    return {cle_creneau(s, j, h): g for s, j, h, g in colles}


def colloscope_eleves_du_colleur(colleur, classe, matiere):
    """{"semaine-jour-heure": id de l'élève} : colles individuelles prévues au colloscope pour ce
    colleur, dans cette classe et cette matière (suggestion de l'élève selon l'horaire)."""
    colles = (Colle.objects.filter(colleur=colleur, matiere=matiere, creneau__classe=classe, eleve__isnull=False)
              .values_list("semaine__numero", "creneau__jour", "creneau__heure", "eleve_id"))
    return {cle_creneau(s, j, h): e for s, j, h, e in colles}


def colloscope_de(colleur, classe, matiere):
    """Colles prévues au colloscope, par horaire : groupes (colles de groupe) ou élèves (colles
    individuelles)."""
    if individuelle(matiere):
        return colloscope_eleves_du_colleur(colleur, classe, matiere)
    return colloscope_du_colleur(colleur, classe, matiere)


def horaire_initial(colleur, classe, matiere):
    """Pré-remplissage d'une nouvelle colle : même semaine et même jour que la dernière colle
    déclarée par ce colleur dans cette classe et cette matière, une heure plus tard (15, 30 ou
    45 min pour les colles de cette durée : decalage_suivante) ; sans colle précédente, la semaine
    en cours (et le jour d'aujourd'hui), sans heure."""
    derniere = (Note.objects.filter(colleur=colleur, classe=classe, matiere=matiere)
                .select_related("semaine").order_by("-pk").first())
    if derniere is not None:
        heure = min(derniere.heure + decalage_suivante(matiere), 23 * 60 + 45)
        return {"semaine": derniere.semaine.numero, "jour": derniere.jour,
                "heures": heure // 60, "minutes": "{:02d}".format(heure % 60)}
    courante = semaine_courante()
    jour = date.today().weekday()
    initial = {"jour": jour if jour < 6 else 0}  # le dimanche : lundi
    if courante is not None:
        initial["semaine"] = courante.numero
    return initial


# ---------- formulaires ----------

class ChampTexte(forms.TextInput):
    """Petit champ numérique saisi au clavier (pavé numérique sur téléphone)."""

    def __init__(self, attrs=None):
        base = {"inputmode": "numeric", "autocomplete": "off"}
        base.update(attrs or {})
        super().__init__(base)


class DeclarationColleForm(forms.Form):
    """En-tête d'une colle : horaire et groupe. Le groupe ne sert qu'à remplir les élèves."""
    semaine = forms.IntegerField(label="Semaine", widget=ChampSemaine(),
                                 error_messages={"required": "Indiquez la semaine.",
                                                 "invalid": "Numéro de semaine invalide."})
    jour = forms.TypedChoiceField(label="Jour", choices=list(enumerate(JOURS)), coerce=int)
    heures = forms.IntegerField(label="Heure", min_value=0, max_value=23,
                                widget=ChampTexte({"maxlength": 2, "size": 2, "aria-label": "Heure"}),
                                error_messages={"required": "Indiquez l'heure."})
    minutes = forms.IntegerField(label="Minutes", min_value=0, max_value=59, required=False,
                                 widget=ChampTexte({"maxlength": 2, "size": 2, "aria-label": "Minutes"}))
    rattrapee = forms.BooleanField(label="Colle rattrapée", required=False)
    date_colle = forms.DateField(label="Date du rattrapage", required=False,
                                 widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    groupe = forms.TypedChoiceField(label="Groupe de colle", required=False, coerce=int, empty_value=None)

    def __init__(self, *args, groupes=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groupe"].choices = [("", "")] + [(g["id"], g["libelle"]) for g in groupes]
        self.fields["groupe"].widget.attrs.update({
            "data-ec-liste": "", "data-ec-liste-vide": "Numéro du groupe ou nom d'un élève"})

    def clean_semaine(self):
        numero = self.cleaned_data["semaine"]
        semaine = Semaine.objects.filter(numero=numero).first()
        if semaine is None:
            raise ValidationError("La semaine {} n'existe pas dans le calendrier des colles.".format(numero))
        return semaine

    def clean(self):
        donnees = super().clean()
        if "heures" in donnees:
            # minutes arrondies au quart d'heure le plus proche (00, 15, 30 ou 45)
            heure = donnees["heures"] * 60 + round((donnees.get("minutes") or 0) / 15) * 15
            donnees["heure"] = min(heure, 23 * 60 + 45)
        if donnees.get("rattrapee"):
            if not donnees.get("date_colle"):
                self.add_error("date_colle", "Indiquez la date à laquelle la colle a été rattrapée.")
        elif "semaine" in donnees and "jour" in donnees:
            donnees["date_colle"] = donnees["semaine"].lundi + timedelta(days=donnees["jour"])
        return donnees


class EleveColleForm(forms.Form):
    """Un élève du créneau : qui, sa note, un commentaire. `id` : note existante (modification)."""
    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    eleve = forms.ChoiceField(label="Élève", required=False)
    note = forms.CharField(label="Note", required=False, max_length=5,
                           widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off",
                                                         "size": 3, "placeholder": "n.n"}))
    commentaire = forms.CharField(label="Commentaire", required=False, max_length=2000,
                                  widget=forms.Textarea(attrs={"rows": 5}))

    def __init__(self, *args, choix_eleves=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["eleve"].choices = choix_eleves
        self.fields["eleve"].widget.attrs.update({"data-ec-liste": "", "data-ec-liste-vide": "Nom ou prénom"})

    def clean_note(self):
        return lire_note(self.cleaned_data["note"])

    def clean(self):
        donnees = super().clean()
        if not donnees.get("eleve") and (self.data.get(self.add_prefix("note"), "").strip()
                                         or donnees.get("commentaire")):
            self.add_error("eleve", "Choisissez l'élève (ou « Élève fictif »).")
        return donnees

    @property
    def utilise(self):
        """Le formulaire désigne un élève (le créneau compte cet élève)."""
        return bool(self.cleaned_data.get("eleve"))


class BaseElevesColleFormSet(forms.BaseFormSet):
    pass


def formset_eleves(nb_blocs, nb_initiaux):
    """Formulaires des élèves : nb_blocs affichés (3 pour une colle de groupe, 1 pour une colle
    individuelle) ; à l'envoi, jusqu'à NB_ELEVES formulaires sont acceptés (saisie rapide de
    l'agenda), le nombre d'élèves étant contrôlé par Declaration.valider_creneau."""
    return formset_factory(EleveColleForm, formset=BaseElevesColleFormSet, extra=max(nb_blocs - nb_initiaux, 0),
                           max_num=NB_ELEVES, validate_max=True)


# ---------- la déclaration complète ----------

def instantane_prevue(prevue):
    """Description d'une colle prévue (lot 1d), qui permet de la recréer après sa suppression
    (colleur.prevues.recreer_prevues) ; enregistrable dans la session (JSON)."""
    return {"classe": prevue.classe_id, "matiere": prevue.matiere_id, "semaine": prevue.semaine_id, "jour": prevue.jour,
            "heure": prevue.heure, "groupe": prevue.groupe_id, "eleves": [e.pk for e in prevue.eleves.all()],
            "fictifs": prevue.fictifs}


class Declaration:
    """Formulaire d'en-tête + formulaires des élèves d'un créneau, pour une nouvelle colle
    (`notes` vide) ou la modification d'une colle existante (`notes` : ses notes)."""

    def __init__(self, colleur, classe, matiere, data=None, notes=(), initial=None, initial_eleves=None, prevue=None):
        self.colleur, self.classe, self.matiere = colleur, classe, matiere
        self.individuelle = individuelle(matiere)
        self.prevue = prevue  # colle prévue (lot 1d) que cette déclaration note : supprimée à l'enregistrement
        self.notes = list(notes)
        self.eleves = eleves_classe(classe)
        # élèves des notes modifiées qui auraient quitté la classe : gardés dans la liste
        connus = {e.pk for e in self.eleves}
        autres = [n.eleve for n in self.notes if n.eleve_id and n.eleve_id not in connus]
        self.choix_eleves = ([("", ""), (FICTIF, "Élève fictif")]
                             + [(str(e.pk), nom_eleve(e)) for e in self.eleves + autres])
        self.semestre2 = numero_semestre2(classe)
        self.groupes = groupes_par_semestre(classe, matiere, self.eleves)
        # choix d'un groupe : seulement s'il y en a un à proposer (certaines classes n'en ont pas)
        self.avec_groupes = not self.individuelle and any(self.groupes.values())
        if data is None and initial is None:
            initial = self.initial_depuis_notes() if self.notes else horaire_initial(colleur, classe, matiere)
        initial = initial or {}
        if initial_eleves is None and self.notes:
            initial_eleves = self.initial_eleves_depuis_notes()
        # élèves affichés : 3 pour une colle de groupe ; 1 pour une colle individuelle (ou autant
        # que de notes déjà enregistrées sur ce créneau, pour n'en perdre aucune)
        # (ou autant que d'élèves de la colle prévue que l'on note, élèves fictifs compris)
        self.nb_blocs = NB_ELEVES
        if self.individuelle:
            self.nb_blocs = max(1, len(self.notes), len(initial_eleves or []) if prevue is not None else 0)
        semaine = Semaine.objects.filter(numero=initial.get("semaine")).first() if initial.get("semaine") else None
        self.semestre_initial = semestre(classe, semaine, self.semestre2)
        self.suggere = False  # groupe (ou élève) proposé d'après le colloscope
        if data is None and not self.notes and not initial_eleves and semaine and self.individuelle:
            # suggestion : l'élève prévu au colloscope à cet horaire
            eleve = self.suggestion(semaine.numero, initial.get("jour"), initial.get("heures"), initial.get("minutes"))
            if eleve in connus:
                initial_eleves = [{"eleve": str(eleve)}]
                self.suggere = True
        elif data is None and not self.notes and not initial.get("groupe") and not initial_eleves and semaine:
            # suggestion : le groupe prévu au colloscope à cet horaire
            groupe = self.suggestion(semaine.numero, initial.get("jour"), initial.get("heures"), initial.get("minutes"))
            if groupe and self.eleves_du_groupe(groupe, self.semestre_initial):
                initial["groupe"] = groupe
                initial_eleves = None
                self.suggere = True
        if data is None and initial.get("groupe") and not initial_eleves and not self.individuelle:
            initial_eleves = [{"eleve": str(pk)} for pk in self.eleves_du_groupe(initial["groupe"], self.semestre_initial)]
        if data is not None:
            semaine = Semaine.objects.filter(numero=data.get("semaine")).first() if str(data.get("semaine", "")).isdigit() else None
            self.semestre_initial = semestre(classe, semaine, self.semestre2)
        # groupes proposés : ceux du semestre affiché, plus ceux qui n'existent qu'à l'autre semestre
        groupes = list(self.groupes[self.semestre_initial])
        ids = {g["id"] for g in groupes}
        groupes += [g for liste in self.groupes.values() for g in liste if g["id"] not in ids]
        self.form = DeclarationColleForm(data, initial=initial, groupes=groupes)
        if initial_eleves:
            initial_eleves = initial_eleves[:self.nb_blocs]
        self.formset = formset_eleves(self.nb_blocs, len(initial_eleves or []))(
            data, initial=initial_eleves, prefix="eleves", form_kwargs={"choix_eleves": self.choix_eleves})
        self.resultat = None

    # --- pré-remplissage ---

    def initial_depuis_notes(self):
        note = self.notes[0]
        initial = {"semaine": note.semaine.numero, "jour": note.jour, "heures": note.heure // 60,
                   "minutes": "{:02d}".format(note.heure % 60), "rattrapee": note.rattrapee,
                   "date_colle": note.date_colle}
        # groupe affiché si les élèves notés sont exactement ceux d'un groupe
        eleves = {n.eleve_id for n in self.notes}
        for groupe in self.groupes.get(semestre(self.classe, note.semaine, self.semestre2), []):
            if set(groupe["eleves"]) == eleves:
                initial["groupe"] = groupe["id"]
        return initial

    def initial_eleves_depuis_notes(self):
        return [{"id": n.pk, "eleve": str(n.eleve_id) if n.eleve_id else FICTIF,
                 "note": texte_note(n.note), "commentaire": n.commentaire or ""} for n in self.notes]

    def eleves_du_groupe(self, id_groupe, num_semestre):
        for groupe in self.groupes.get(num_semestre, []):
            if groupe["id"] == id_groupe:
                return groupe["eleves"][:NB_ELEVES]
        return []

    def suggestion(self, numero_semaine, jour, heures, minutes):
        """Groupe (ou, colle individuelle, élève) prévu au colloscope à cet horaire (id) ou None."""
        try:
            heure = int(heures) * 60 + int(minutes or 0)
        except (TypeError, ValueError):
            return None
        return colloscope_de(self.colleur, self.classe, self.matiere).get(
            cle_creneau(numero_semaine, jour, heure))

    def recharger_groupe(self, data):
        """Sans JavaScript (bouton « Charger les élèves du groupe ») : réaffiche le formulaire avec
        les élèves du groupe choisi, sans rien enregistrer."""
        initial = {cle: data.get(cle) for cle in ("semaine", "jour", "heures", "minutes", "date_colle")}
        initial["rattrapee"] = bool(data.get("rattrapee"))
        try:
            initial["groupe"] = int(data.get("groupe"))
        except (TypeError, ValueError):
            initial["groupe"] = None
        semaine = Semaine.objects.filter(numero=data.get("semaine")).first() if str(data.get("semaine", "")).isdigit() else None
        eleves = self.eleves_du_groupe(initial["groupe"], semestre(self.classe, semaine, self.semestre2))
        ids = [data.get("eleves-{}-id".format(i)) for i in range(NB_ELEVES)]
        initial_eleves = [{"id": ids[i], "eleve": str(eleves[i]) if i < len(eleves) else ""} for i in range(NB_ELEVES)]
        return Declaration(self.colleur, self.classe, self.matiere, notes=self.notes,
                           initial=initial, initial_eleves=initial_eleves, prevue=self.prevue)

    # --- validation ---

    def is_valid(self):
        valide = self.form.is_valid() & self.formset.is_valid()
        if not valide:
            return False
        try:
            self.valider_creneau()
        except ValidationError as erreur:
            self.form.add_error(None, erreur)
            return False
        return True

    def valider_creneau(self):
        donnees = self.form.cleaned_data
        utilises = [f for f in self.formset if f.utilise]
        if not utilises:
            raise ValidationError("Indiquez au moins un élève.")
        if len(utilises) > self.nb_blocs:
            raise ValidationError("Un seul élève par colle en {} (colle individuelle de {} min).".format(
                self.matiere.nom_affiche.title(), self.matiere.temps))
        existants = {n.pk for n in self.notes}
        for f in utilises:
            if f.cleaned_data.get("id") and f.cleaned_data["id"] not in existants:
                raise ValidationError("Note inconnue : rechargez la page.")
        eleves = [f.cleaned_data["eleve"] for f in utilises if f.cleaned_data["eleve"] != FICTIF]
        if len(eleves) != len(set(eleves)):
            raise ValidationError("Un même élève figure deux fois.")
        autres = Note.objects.exclude(pk__in=existants)
        deja = autres.filter(date_colle=donnees["date_colle"], colleur=self.colleur, heure=donnees["heure"]).count()
        if deja + len(utilises) > NB_ELEVES:
            raise ValidationError(
                "Vous avez déjà {} note(s) sur ce créneau ({} à {}h{:02d}) : au plus {} élèves par créneau.".format(
                    deja, donnees["date_colle"].strftime("%d/%m/%Y"), donnees["heure"] // 60, donnees["heure"] % 60,
                    NB_ELEVES))
        if not self.individuelle and eleves:
            notes = (autres.filter(semaine=donnees["semaine"], matiere=self.matiere, colleur=self.colleur, eleve__in=eleves)
                     .select_related("eleve__user"))
            noms = sorted({nom_eleve(n.eleve) for n in notes})
            if noms:
                raise ValidationError("Déjà noté(e)s cette semaine dans cette matière : {}.".format(", ".join(noms)))

    # --- enregistrement ---

    @transaction.atomic
    def save(self):
        """Crée, modifie ou supprime les notes du créneau. Renvoie (créées, modifiées, supprimées)."""
        donnees = self.form.cleaned_data
        existants = {n.pk: n for n in self.notes}
        eleves = {str(e.pk): e for e in self.eleves}
        eleves.update({str(n.eleve_id): n.eleve for n in self.notes if n.eleve_id})
        gardees, creees, modifiees = set(), 0, 0
        self.notes_enregistrees = []  # note de chaque formulaire d'élève (None s'il est vide)
        for f in self.formset:
            if not f.utilise:
                self.notes_enregistrees.append(None)
                continue
            note = existants.get(f.cleaned_data.get("id"))
            if note is None:
                note = Note(colleur=self.colleur, matiere=self.matiere, classe=self.classe)
                creees += 1
            else:
                gardees.add(note.pk)
                modifiees += 1
            note.semaine = donnees["semaine"]
            note.jour = donnees["jour"]
            note.heure = donnees["heure"]
            note.rattrapee = donnees["rattrapee"]
            note.date_colle = donnees["date_colle"]
            note.eleve = None if f.cleaned_data["eleve"] == FICTIF else eleves[f.cleaned_data["eleve"]]
            note.note = f.cleaned_data["note"]
            note.commentaire = f.cleaned_data["commentaire"]
            note.update()
            note.save()
            self.notes_enregistrees.append(note)
        supprimees = [n for pk, n in existants.items() if pk not in gardees]
        for note in supprimees:
            note.delete()
        # la colle est notée : la colle prévue (lot 1d) que l'on notait n'a plus lieu d'être (les autres
        # colles prévues du créneau, par exemple ses élèves fictifs, restent à noter) ; une colle
        # déclarée sans colle prévue remplace celles de son créneau
        if self.prevue is not None:
            retirees = CollePrevue.objects.filter(pk=self.prevue.pk, colleur=self.colleur)
        else:
            retirees = CollePrevue.objects.filter(colleur=self.colleur, classe=self.classe, matiere=self.matiere,
                                                  semaine=donnees["semaine"], jour=donnees["jour"], heure=donnees["heure"])
        # gardées de quoi les recréer (annulation d'une saisie rapide, colleur/prevues.py)
        self.prevues_retirees = [instantane_prevue(p) for p in retirees.prefetch_related("eleves")]
        retirees.delete()
        self.resultat = (creees, modifiees, len(supprimees))
        return self.resultat

    def resume(self):
        """Texte de confirmation après l'enregistrement."""
        donnees = self.form.cleaned_data
        creees, modifiees, supprimees = self.resultat
        parties = []
        if creees:
            parties.append("{} note{} enregistrée{}".format(creees, "s" * (creees > 1), "s" * (creees > 1)))
        if modifiees:
            parties.append("{} note{} modifiée{}".format(modifiees, "s" * (modifiees > 1), "s" * (modifiees > 1)))
        if supprimees:
            parties.append("{} note{} supprimée{}".format(supprimees, "s" * (supprimees > 1), "s" * (supprimees > 1)))
        return "Colle du {} {} à {}h{:02d} (semaine {}) : {}.".format(
            JOURS[donnees["jour"]], donnees["date_colle"].strftime("%d/%m"), donnees["heure"] // 60,
            donnees["heure"] % 60, donnees["semaine"].numero, ", ".join(parties))

    def sans_eleve(self):
        """Nombre de notes enregistrées sans élève (élèves fictifs)."""
        return sum(1 for f in self.formset if f.utilise and f.cleaned_data["eleve"] == FICTIF)

    # --- données de la page (JavaScript) ---

    def donnees_page(self):
        return dict(donnees_semaines(), **{
            "semestre2": self.semestre2,
            "groupes": {str(k): v for k, v in self.groupes.items()},
            "individuelle": self.individuelle,  # pas de groupe, un seul élève
            "colloscope": colloscope_de(self.colleur, self.classe, self.matiere),
            "note_par_defaut": self.colleur.note_par_defaut,  # préférence du colleur (flèches ▲▼)
        })
