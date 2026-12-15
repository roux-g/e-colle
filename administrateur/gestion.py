"""Pages de gestion « liste + marge » de l'administrateur (lot 5) : classes, matières,
établissements, semaines de colle et jours fériés.

Chaque page montre le tableau des objets à droite et, dans la marge de gauche, le formulaire
d'ajout. Le crayon d'une ligne charge dans la marge le même formulaire pour modifier l'objet (htmx ;
sans JavaScript, l'adresse de modification affiche la page avec ce formulaire). La poubelle envoie
un POST, après confirmation ; une suppression impossible (objet utilisé ailleurs) est expliquée.

Une page = une sous-classe de `Gestion` (ce qui change d'une page à l'autre) ; les vues appellent
`page_gestion` et `suppression`. Gabarits : administrateur/gestion.html (page),
partials/gestion_formulaire.html (carte de la marge, fragment htmx), et la liste propre à chaque
page (partials/<prefixe>_liste.html), renvoyée seule après une suppression et « hors bande » après
un ajout ou une modification.
"""
from collections import Counter
from datetime import date, timedelta

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Prefetch, ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.formats import date_format
from unidecode import unidecode

from accueil.htmx import est_htmx, rendre
from accueil.models import Classe, Config, Eleve, Etablissement, Groupe, JourFerie, Matiere, Semaine
from administrateur.forms import (ClasseForm, EtabForm, JourFerieForm, MatiereForm, SemaineForm, SemestreForm,
                                  etiquettes_matieres, libelle_matiere, matieres_proches)

PAGE = 'administrateur/gestion.html'
MARGE = 'administrateur/partials/gestion_formulaire.html'
APRES_SUPPRESSION = 'administrateur/partials/gestion_suppression.html'

# noms des objets qui empêchent une suppression (on_delete=PROTECT), au singulier et au pluriel
NOMS_OBJETS = {
    'note': ("note", "notes"), 'colle': ("colle du colloscope", "colles du colloscope"),
    'creneau': ("créneau", "créneaux"), 'programme': ("programme", "programmes"),
    'eleve': ("élève", "élèves"), 'colleur': ("colleur", "colleurs"), 'planche': ("planche", "planches"),
    'devoir': ("devoir", "devoirs"), 'td': ("TD", "TD"), 'cours': ("cours", "cours"),
    'document': ("document", "documents"), 'ramassage': ("ramassage", "ramassages"),
    'decompte': ("décompte de ramassage", "décomptes de ramassage"),
}


def decompte_objets(objets):
    """« 152 notes et 3 programmes » pour une liste d'objets (ProtectedError.protected_objects)."""
    compte = Counter(objet._meta.model_name for objet in objets)
    morceaux = []
    for nom, nombre in compte.most_common():
        singulier, pluriel = NOMS_OBJETS.get(nom, (nom, nom + "s"))
        morceaux.append("{} {}".format(nombre, singulier if nombre == 1 else pluriel))
    if len(morceaux) > 1:
        return ", ".join(morceaux[:-1]) + " et " + morceaux[-1]
    return morceaux[0] if morceaux else "d'autres données"


class Gestion:
    """Description d'une page de gestion (à surcharger)."""
    prefixe = ""             # identifiants HTML : <prefixe>-formulaire, <prefixe>-liste
    modele = None
    formulaire = None
    titre = ""               # titre de la page
    sous_titre = ""
    icone = ""               # icône Bootstrap du titre
    url_liste = url_modif = url_suppr = ""
    nom = ""                 # « matière »
    feminin = True
    liste = ""               # gabarit partiel de la liste
    champs = 'administrateur/partials/gestion_champs.html'  # corps du formulaire de la marge
    marge_avant = None       # gabarit partiel placé au-dessus du formulaire, dans la marge
    javascript = ()          # scripts propres à la page (public/javascript/…)

    # ---------- textes ----------

    @property
    def le_nom(self):
        return ("l'" if self.nom[0] in "aeéèiouhAEÉIOU" else ("la " if self.feminin else "le ")) + self.nom

    @property
    def un_nom(self):
        return ("une " if self.feminin else "un ") + self.nom

    def accord(self, participe):
        return participe + ("e" if self.feminin else "")

    def libelle(self, objet):
        return str(objet)

    def question(self, objet):
        return "Supprimer {} « {} » ?".format(self.le_nom, self.libelle(objet))

    # ---------- données ----------

    def objets(self):
        return self.modele.objects.all()

    def lignes(self):
        """Objets de la liste, avec leur libellé et la question de confirmation de suppression."""
        lignes = list(self.objets())
        for objet in lignes:
            objet.ec_libelle = self.libelle(objet)
            objet.ec_question = self.question(objet)
        return lignes

    def contexte(self):
        """Contexte propre à la page."""
        return {}

    def creer_formulaire(self, donnees=None, objet=None):
        return self.formulaire(donnees, instance=objet)

    def supprimer(self, objet):
        """Supprime l'objet ; renvoie None, ou la raison pour laquelle c'est impossible."""
        try:
            with transaction.atomic():
                objet.delete()
        except ProtectedError as erreur:
            return "Impossible de supprimer {} « {} » : {} y {}.".format(
                self.le_nom, self.libelle(objet), decompte_objets(erreur.protected_objects),
                "fait référence" if len(erreur.protected_objects) == 1 else "font référence")
        return None

    # ---------- rendu ----------

    def contexte_page(self, form=None, objet=None, mis_a_jour=None, hors_bande=False):
        if form is not None and objet is None:  # formulaire d'ajout : vers la liste ; sinon vers la modification
            url_formulaire = reverse(self.url_liste)
        else:
            url_formulaire = reverse(self.url_modif, args=(objet.pk,)) if objet else None
        return {
            'g': self, 'form': form, 'objet': objet, 'objet_libelle': self.libelle(objet) if objet else "",
            'url_formulaire': url_formulaire, 'objets': self.lignes(), 'mis_a_jour': mis_a_jour,
            'liste_hors_bande': hors_bande, **self.contexte(),
        }


def _focaliser(form):
    """Met le curseur dans le premier champ visible du formulaire (attribut autofocus, que htmx
    applique après l'insertion)."""
    for champ in form.visible_fields():
        champ.field.widget.attrs['autofocus'] = True
        return


def page_gestion(request, g, pk=None):
    """Page de gestion : ajout (pk=None) ou modification de l'objet pk dans la marge.

    GET : page entière, ou seulement la carte de la marge pour htmx (crayon, bouton Annuler).
    POST valide : redirection vers la liste, ou pour htmx la marge revenue à l'ajout et la liste
    mise à jour hors bande, avec la ligne enregistrée mise en évidence."""
    objet = get_object_or_404(g.modele, pk=pk) if pk is not None else None
    form = g.creer_formulaire(request.POST or None, objet)
    if request.method == "POST" and form.is_valid():
        enregistre = form.save()
        messages.success(request, "{} {} : {}.".format(
            g.nom.capitalize(), g.accord("modifié" if objet else "ajouté"), g.libelle(enregistre)))
        if not est_htmx(request):
            return redirect(g.url_liste)
        form = g.creer_formulaire()
        _focaliser(form)  # pour enchaîner les ajouts
        contexte = g.contexte_page(form, None, mis_a_jour=enregistre, hors_bande=True)
    else:
        if objet is not None and request.method == "GET" and est_htmx(request):
            _focaliser(form)
        contexte = g.contexte_page(form, objet)
    return rendre(request, PAGE, contexte, fragment=MARGE)


def suppression(request, g, pk):
    """Suppression en POST (un GET ramène à la liste sans rien changer). Pour htmx, renvoie la
    liste à jour (et la marge qui en dépend, hors bande)."""
    if request.method != "POST":
        return redirect(g.url_liste)
    objet = g.modele.objects.filter(pk=pk).first()
    if objet is None:
        messages.warning(request, "{} n'existe plus : {} a peut-être déjà été {}.".format(
            g.le_nom.capitalize(), "elle" if g.feminin else "il", g.accord("supprimé")))
    else:
        libelle = g.libelle(objet)
        raison = g.supprimer(objet)
        if raison:
            messages.error(request, raison)
        else:
            messages.success(request, "{} {} : {}.".format(g.nom.capitalize(), g.accord("supprimé"), libelle))
    if not est_htmx(request):
        return redirect(g.url_liste)
    return rendre(request, PAGE, g.contexte_page(), fragment=APRES_SUPPRESSION)


# ---------- les pages ----------

class GestionMatieres(Gestion):
    prefixe, modele, formulaire = "matiere", Matiere, MatiereForm
    titre, icone = "Matières", "bi-book"
    url_liste, url_modif, url_suppr = 'gestion_matiere', 'modif_matiere', 'suppr_matiere'
    nom, feminin = "matière", True
    liste = 'administrateur/partials/matiere_liste.html'

    def objets(self):
        """Ordre alphabétique sans tenir compte des majuscules ni des accents (en SQL, « S.V.T. »
        passerait avant « anglais » et « Économie » après « zoologie »), puis langue et durée."""
        matieres = Matiere.objects.annotate(nb_classes=Count('matieresclasse', distinct=True),
                                            nb_colleurs=Count('colleur', distinct=True))
        return sorted(matieres, key=lambda m: (unidecode(m.nom).casefold(), m.lv, m.temps, m.pk))

    def libelle(self, objet):
        return libelle_matiere(objet)

    def lignes(self):
        """Avec, pour chaque matière, les noms très semblables d'autres matières (avertissement de
        faute de frappe dans la liste)."""
        lignes = super().lignes()
        proches = matieres_proches(lignes)
        for objet in lignes:
            noms = ["« {} »".format(nom) for nom in proches.get(objet.pk, [])]
            objet.ec_alerte_proches = "" if not noms else (
                "Possible faute de frappe : le nom de cette matière est très similaire à {}. Si {} "
                "concernent la même matière, éditer les noms pour les faire coïncider.".format(
                    noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1],
                    "les deux lignes" if len(noms) == 1 else "ces lignes"))
        return lignes

    def contexte_page(self, *args, **kwargs):
        contexte = super().contexte_page(*args, **kwargs)
        # colonne d'avertissement seulement s'il y a au moins un nom suspect
        contexte['avec_alertes'] = any(o.ec_alerte_proches for o in contexte['objets'])
        return contexte

    def question(self, objet):
        question = super().question(objet)
        utilisations = []
        for nombre, nom in ((getattr(objet, 'nb_classes', 0), "classe"), (getattr(objet, 'nb_colleurs', 0), "colleur")):
            if nombre:
                utilisations.append("{} {}{}".format(nombre, nom, "s" if nombre > 1 else ""))
        if utilisations:
            question += " Elle sera retirée de " + " et de ".join(utilisations) + "."
        return question


class GestionEtablissements(Gestion):
    prefixe, modele, formulaire = "etab", Etablissement, EtabForm
    titre, icone = "Établissements", "bi-building"
    sous_titre = "Établissements d'exercice des colleurs."
    url_liste, url_modif, url_suppr = 'gestion_etab', 'modif_etab', 'suppr_etab'
    nom, feminin = "établissement", False
    liste = 'administrateur/partials/etab_liste.html'

    def objets(self):
        return Etablissement.objects.annotate(nb_colleurs=Count('colleur')).order_by('nom')

    def libelle(self, objet):
        return objet.nom


class GestionClasses(Gestion):
    prefixe, modele, formulaire = "classe", Classe, ClasseForm
    titre, icone = "Classes", "bi-people"
    url_liste, url_modif, url_suppr = 'gestion_classe', 'modif_classe', 'suppr_classe'
    nom, feminin = "classe", True
    liste = 'administrateur/partials/classe_liste.html'
    champs = 'administrateur/partials/classe_champs.html'
    javascript = ('javascript/administrateur.js',)

    def objets(self):
        return (Classe.objects.annotate(nb_eleves=Count('classeeleve', distinct=True))
                .prefetch_related(Prefetch('matieres', queryset=Matiere.objects.order_by('nom', 'lv', 'temps')))
                .select_related('option1', 'option2').order_by('annee', 'nom'))

    def lignes(self):
        lignes = super().lignes()
        for classe in lignes:  # durée précisée pour deux matières de même nom
            classe.etiquettes = etiquettes_matieres(classe.matieres.all())
        return lignes

    def libelle(self, objet):
        return objet.nom

    def supprimer(self, objet):
        nb_eleves = Eleve.objects.filter(classe=objet).count()
        if nb_eleves:
            return ("Impossible de supprimer la classe « {} » : elle contient {} élève{}. Changez-les "
                    "d'abord de classe, ou supprimez-les.").format(objet.nom, nb_eleves, "s" if nb_eleves > 1 else "")
        try:
            with transaction.atomic():
                Groupe.objects.filter(classe=objet).delete()
                objet.delete()
        except ProtectedError as erreur:
            return "Impossible de supprimer la classe « {} » : {} y {}.".format(
                objet.nom, decompte_objets(erreur.protected_objects),
                "fait référence" if len(erreur.protected_objects) == 1 else "font référence")
        return None


class GestionSemaines(Gestion):
    prefixe, modele, formulaire = "semaine", Semaine, SemaineForm
    titre, icone = "Semaines de colle", "bi-calendar-range"
    url_liste, url_modif, url_suppr = 'gestion_semaine', 'modif_semaine', 'suppr_semaine'
    nom, feminin = "semaine", True
    liste = 'administrateur/partials/semaine_liste.html'
    marge_avant = 'administrateur/partials/semestre.html'

    def libelle(self, objet):
        return "S{} (semaine du {})".format(objet.numero, date_format(objet.lundi, "j F Y"))

    def creer_formulaire(self, donnees=None, objet=None):
        if objet is None and donnees is None:  # proposition : la semaine qui suit la dernière
            derniere = Semaine.objects.order_by('-lundi').first()
            if derniere is not None:
                numero = (Semaine.objects.order_by('-numero').values_list('numero', flat=True).first() or 0) + 1
                return SemaineForm(initial={'numero': numero, 'lundi': derniere.lundi + timedelta(days=7)})
        return SemaineForm(donnees, instance=objet)

    def lignes(self):
        """Semaines dans l'ordre, avec les semaines sans colle qui les précèdent (vacances), la
        semaine en cours et le début du second semestre."""
        lignes = super().lignes()
        semestre2 = Config.objects.get_config().semestre2
        aujourdhui = date.today()
        precedente = None
        for semaine in lignes:
            semaine.samedi = semaine.lundi + timedelta(days=5)
            semaine.en_cours = semaine.lundi <= aujourdhui < semaine.lundi + timedelta(days=7)
            semaine.debut_s2 = bool(semestre2) and semaine.numero == semestre2
            semaine.vacances = (semaine.lundi - precedente.lundi).days // 7 - 1 if precedente else 0
            precedente = semaine
        return lignes

    def contexte(self):
        return {'form_semestre': SemestreForm(initial={'semestre': Config.objects.get_config().semestre2})}


def _texte_ferie(ferie):
    return "{} ({})".format(ferie.nom, date_format(ferie.date, "l j F Y"))


class GestionFeries(Gestion):
    prefixe, modele, formulaire = "ferie", JourFerie, JourFerieForm
    titre, icone = "Jours fériés", "bi-calendar-x"
    sous_titre = "Jours sans colle, pris en compte lors de la création des colles du colloscope."
    url_liste, url_modif, url_suppr = 'gestion_ferie', 'modif_ferie', 'suppr_ferie'
    nom, feminin = "jour férié", False
    liste = 'administrateur/partials/ferie_liste.html'

    def objets(self):
        return JourFerie.objects.order_by('date', 'nom')

    def libelle(self, objet):
        return _texte_ferie(objet)

    def question(self, objet):
        return "Supprimer le jour férié « {} » du {} ?".format(objet.nom, date_format(objet.date, "j F Y"))


MATIERES, ETABLISSEMENTS, CLASSES, SEMAINES, FERIES = (
    GestionMatieres(), GestionEtablissements(), GestionClasses(), GestionSemaines(), GestionFeries())
