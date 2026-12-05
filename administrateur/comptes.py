"""Listes des comptes élèves et colleurs de l'administrateur (lot 5b).

Une page = une bande de filtres en haut (formulaire GET, htmx : seule la zone de la liste est
rechargée, l'adresse suit), puis la liste (formulaire POST de la sélection), paginée, avec une barre
d'actions sur la sélection fixée en bas de l'écran. Les filtres sont recopiés en champs cachés dans
le formulaire de la sélection : une action (ou la suppression d'une ligne) renvoie la liste telle
qu'elle était affichée.

Gabarits : administrateur/eleve.html et colleur.html (pages), partials/<eleves|colleurs>_zone.html
(zone rechargée), partials/pagination.html.
"""
from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.http import QueryDict
from django.shortcuts import redirect
from django.urls import reverse

from accueil.htmx import est_htmx, rediriger, rendre
from accueil.models import Classe, Colleur, Eleve, Groupe, Matiere, User
from administrateur.forms import etiquettes_matieres, libelle_matiere
from administrateur.gestion import decompte_objets

PAR_PAGE = 100
GRADES = dict(Colleur.LISTE_GRADES)


def _pluriel(nombre, singulier, pluriel=None):
    return "{} {}".format(nombre, singulier if nombre == 1 else (pluriel or singulier + "s"))


def _noms(objets, maximum=8):
    noms = [str(objet) for objet in objets]
    if len(noms) > maximum:
        return ", ".join(noms[:maximum]) + "…"
    return ", ".join(noms)


# ---------- filtres ----------

class FiltreElevesForm(forms.Form):
    classe = forms.ModelChoiceField(label="Classe", queryset=Classe.objects.order_by('annee', 'nom'),
                                    empty_label="Toutes les classes", required=False)
    q = forms.CharField(label="Rechercher", required=False, max_length=50)
    tri = forms.ChoiceField(label="Trier par", choices=[('nom', "Nom"), ('classe', "Classe")], required=False,
                            widget=forms.RadioSelect)
    ects = forms.BooleanField(label="Données ECTS", required=False)


class FiltreColleursForm(forms.Form):
    matiere = forms.ModelChoiceField(label="Matière", queryset=Matiere.objects.order_by('nom', 'lv', 'temps'),
                                     empty_label="Toutes les matières", required=False)
    classe = forms.ModelChoiceField(label="Classe", queryset=Classe.objects.order_by('annee', 'nom'),
                                    empty_label="Toutes les classes", required=False)
    q = forms.CharField(label="Rechercher", required=False, max_length=50)
    etat = forms.ChoiceField(label="Comptes", choices=[('', "Tous"), ('actifs', "Actifs"), ('inactifs', "Inactifs")],
                             required=False, widget=forms.RadioSelect)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['matiere'].label_from_instance = libelle_matiere


def _parametres(request, donnees, cles_session):
    """Paramètres des filtres : ceux de la requête, ou à défaut ceux retenus en session (classe,
    matière, ordre), comme l'ancienne page. Les choix sont retenus pour la visite suivante (la
    classe sert aussi de valeur par défaut à la page d'ajout)."""
    parametres = donnees.copy()
    for cle, cle_session in cles_session.items():
        if cle in donnees:
            valeur = donnees.get(cle)
            request.session[cle_session] = int(valeur) if valeur and valeur.isdigit() else None
        elif request.session.get(cle_session):
            parametres[cle] = request.session[cle_session]
    return parametres


def _filtres_et_page(request, form, objets, donnees):
    """Pagination et adresses : (page, chaîne des filtres sans la page)."""
    pagination = Paginator(objets, PAR_PAGE)
    page = pagination.get_page(donnees.get('page'))
    filtres = QueryDict(mutable=True)
    if form.is_valid():
        for nom, valeur in form.cleaned_data.items():
            if valeur not in (None, "", False):
                filtres[nom] = valeur.pk if hasattr(valeur, 'pk') else ("1" if valeur is True else valeur)
    return page, filtres


def contexte_eleves(request, donnees):
    """Contexte de la liste des élèves pour les paramètres `donnees` (GET de la page, ou champs
    cachés du formulaire de la sélection)."""
    tri_session = {'c': 'classe', 'e': 'nom'}.get(request.session.get('tri'))
    parametres = _parametres(request, donnees, {'classe': 'classe'})
    if 'tri' not in parametres and tri_session:
        parametres['tri'] = tri_session
    form = FiltreElevesForm(parametres)
    classe = q = None
    tri, ects = 'nom', False
    if form.is_valid():
        classe, q, ects = form.cleaned_data['classe'], form.cleaned_data['q'].strip(), form.cleaned_data['ects']
        tri = form.cleaned_data['tri'] or 'nom'
        if 'tri' in donnees:
            request.session['tri'] = 'c' if tri == 'classe' else 'e'
    eleves = Eleve.objects.select_related('user', 'classe', 'lv1', 'lv2', 'option')
    if classe:
        eleves = eleves.filter(classe=classe)
    if q:
        eleves = eleves.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__username__icontains=q))
    if tri == 'classe' and not classe:
        eleves = eleves.order_by('classe__annee', 'classe__nom', 'user__last_name', 'user__first_name')
    else:
        eleves = eleves.order_by('user__last_name', 'user__first_name', 'classe__nom')
    page, filtres = _filtres_et_page(request, form, eleves, parametres)
    return {
        'filtre': form, 'page': page, 'eleves': page.object_list, 'classe': classe, 'q': q, 'ects': ects,
        'tri_classe': tri == 'classe' and not classe, 'filtres': filtres, 'filtres_url': filtres.urlencode(),
        'classes': Classe.objects.order_by('annee', 'nom'),
        'lv1': Matiere.objects.filter(lv=1).order_by('nom'), 'lv2': Matiere.objects.filter(lv=2).order_by('nom'),
        'options': Matiere.objects.filter(Q(classeoption1__isnull=False) | Q(classeoption2__isnull=False)).distinct().order_by('nom'),
    }


def contexte_colleurs(request, donnees):
    parametres = _parametres(request, donnees, {'classe': 'classe', 'matiere': 'matiere'})
    form = FiltreColleursForm(parametres)
    colleurs = Colleur.objects.select_related('user', 'etablissement').prefetch_related('matieres', 'classes')
    matiere = classe = None
    if form.is_valid():
        matiere, classe, q, etat = (form.cleaned_data[x] for x in ('matiere', 'classe', 'q', 'etat'))
        if matiere:
            colleurs = colleurs.filter(matieres=matiere)
        if classe:
            colleurs = colleurs.filter(classes=classe)
        q = q.strip()
        if q:
            colleurs = colleurs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__username__icontains=q))
        if etat:
            colleurs = colleurs.filter(user__is_active=etat == 'actifs')
    colleurs = colleurs.distinct().order_by('user__last_name', 'user__first_name', 'pk')
    page, filtres = _filtres_et_page(request, form, colleurs, parametres)
    for colleur in page.object_list:
        colleur.nom_grade = GRADES.get(colleur.grade, "")
        colleur.etiquettes = etiquettes_matieres(colleur.matieres.all())  # durée précisée pour deux matières de même nom
    return {'filtre': form, 'page': page, 'colleurs': page.object_list, 'matiere': matiere, 'classe': classe,
            'filtres': filtres, 'filtres_url': filtres.urlencode()}


# ---------- rendu ----------

def page_eleves(request, donnees):
    return rendre(request, 'administrateur/eleve.html', contexte_eleves(request, donnees),
                  fragment='administrateur/partials/eleves_zone.html')


def page_colleurs(request, donnees):
    return rendre(request, 'administrateur/colleur.html', contexte_colleurs(request, donnees),
                  fragment='administrateur/partials/colleurs_zone.html')


def _retour(request, nom_url, page):
    """Après une action : pour htmx, la zone de la liste avec les mêmes filtres ; sinon, retour à la
    page avec ces filtres."""
    if est_htmx(request):
        return page(request, request.POST)
    filtres = QueryDict(mutable=True)
    for cle in ('classe', 'matiere', 'q', 'tri', 'ects', 'etat', 'page'):
        if request.POST.get(cle):
            filtres[cle] = request.POST[cle]
    return redirect(reverse(nom_url) + ("?" + filtres.urlencode() if filtres else ""))


# ---------- suppressions ----------

def _supprimer(objet):
    """Supprime un élève ou un colleur (et son compte) ; renvoie None ou la raison du refus."""
    try:
        with transaction.atomic():
            objet.delete()
    except ProtectedError as erreur:
        return "{} y {}".format(decompte_objets(erreur.protected_objects),
                                "fait référence" if len(erreur.protected_objects) == 1 else "font référence")
    return None


def supprimer_un(request, modele, pk, nom):
    """Suppression d'un élève ou d'un colleur (bouton poubelle d'une ligne), POST uniquement."""
    objet = modele.objects.filter(pk=pk).select_related('user').first()
    if objet is None:
        messages.warning(request, "Ce compte n'existe plus : il a peut-être déjà été supprimé.")
        return
    libelle = str(objet)
    raison = _supprimer(objet)
    if raison:
        messages.error(request, "Impossible de supprimer {} : {}. Pour effacer ses données personnelles en "
                                "gardant ses notes, passez par sa page RGPD (bouclier).".format(libelle, raison))
    else:
        messages.success(request, "{} supprimé : {}.".format(nom, libelle))


def supprimer_plusieurs(request, objets, nom):
    supprimes, refuses = [], []
    for objet in objets:
        (refuses if _supprimer(objet) else supprimes).append(objet)
    if supprimes:
        messages.success(request, "{} supprimé{} : {}.".format(_pluriel(len(supprimes), nom), "s" if len(supprimes) > 1 else "", _noms(supprimes)))
    if refuses:
        messages.error(request, "Impossible de supprimer {} qui {} des notes ou des colles : {}. Pour effacer leurs "
                                "données personnelles en gardant leurs notes, passez par leur page RGPD (bouclier).".format(
                                    _pluriel(len(refuses), nom), "ont" if len(refuses) > 1 else "a", _noms(refuses)))


# ---------- actions sur la sélection ----------

class ActionsElevesForm(forms.Form):
    ACTIONS = ['modifier', 'supprimer', 'classe', 'lv1', 'lv2', 'option', 'redoublant']
    eleve = forms.ModelMultipleChoiceField(queryset=Eleve.objects.select_related('user'),
                                           error_messages={'required': "Sélectionnez au moins un élève."})
    action = forms.ChoiceField(choices=[(x, x) for x in ACTIONS])
    classe_cible = forms.ModelChoiceField(queryset=Classe.objects.all(), required=False)
    lv1_cible = forms.ModelChoiceField(queryset=Matiere.objects.filter(lv=1), required=False)
    lv2_cible = forms.ModelChoiceField(queryset=Matiere.objects.filter(lv=2), required=False)
    option_cible = forms.ModelChoiceField(queryset=Matiere.objects.filter(lv=0), required=False)
    redoublant_cible = forms.TypedChoiceField(choices=[('1', "oui"), ('0', "non")], coerce=lambda x: x == '1', required=False)


def actions_eleves(request):
    """Actions sur les élèves cochés (formulaire de la sélection de la liste)."""
    form = ActionsElevesForm(request.POST)
    if not form.is_valid():
        erreur = form.errors.get('eleve') or ["Action impossible."]
        messages.warning(request, erreur[0])
        return _retour(request, 'gestion_eleve', page_eleves)
    eleves = form.cleaned_data['eleve']
    action = form.cleaned_data['action']
    nb = eleves.count()
    if action == 'modifier':
        return rediriger(request, 'modif_eleve', "-".join(str(pk) for pk in eleves.values_list('pk', flat=True)))
    if action == 'supprimer':
        supprimer_plusieurs(request, eleves.order_by('user__last_name', 'user__first_name'), "élève")
    elif action == 'classe':
        cible = form.cleaned_data['classe_cible']
        if cible is None:
            messages.warning(request, "Choisissez la classe de destination.")
        else:
            with transaction.atomic():
                a_changer = eleves.exclude(classe=cible)
                groupes = set(a_changer.exclude(groupe=None).values_list('groupe', flat=True)) | \
                    set(a_changer.exclude(groupe2=None).values_list('groupe2', flat=True))
                change = a_changer.update(classe=cible, groupe=None, groupe2=None)
                for groupe in Groupe.objects.filter(pk__in=groupes).annotate(
                        nb=Count('groupeeleve'), nb2=Count('groupe2eleve')).filter(nb=0, nb2=0):
                    try:  # groupe devenu vide : effacé, sauf s'il sert au colloscope
                        with transaction.atomic():
                            groupe.delete()
                    except Exception:
                        pass
            messages.success(request, "{} en {}{}.".format(
                _pluriel(change, "élève passé", "élèves passés"), cible.nom,
                " ({} déjà dans cette classe)".format(nb - change) if nb - change else ""))
    else:
        cible = form.cleaned_data[action + '_cible']
        champ = 'cube' if action == 'redoublant' else action
        if action == 'redoublant':
            concernes = eleves.filter(classe__annee=2) if cible else eleves
            texte = "redoublant" if cible else "non redoublant"
            raison = "seuls les élèves de 2e année peuvent être redoublants"
        elif cible is None:
            concernes, texte, raison = eleves, "aucune", ""
        elif action == 'option':
            concernes = eleves.filter(Q(classe__option1=cible) | Q(classe__option2=cible))
            texte, raison = cible.nom.title(), "option absente de leur classe"
        else:
            concernes = eleves.filter(classe__matieres=cible)
            texte, raison = cible.nom.title(), "langue absente de leur classe"
        pks = list(concernes.values_list('pk', flat=True).distinct())
        Eleve.objects.filter(pk__in=pks).update(**{champ: cible})
        intitule = {'lv1': "LV1", 'lv2': "LV2", 'option': "Option", 'redoublant': "Redoublant"}[action]
        if action == 'redoublant':
            message = "{} : {}.".format(_pluriel(len(pks), "élève marqué", "élèves marqués"), texte)
        else:
            message = "{} : {} pour {}.".format(intitule, texte, _pluriel(len(pks), "élève"))
        if nb - len(pks):
            messages.warning(request, message + " {} ignoré{} ({}).".format(
                _pluriel(nb - len(pks), "élève"), "s" if nb - len(pks) > 1 else "", raison))
        else:
            messages.success(request, message)
    return _retour(request, 'gestion_eleve', page_eleves)


class ActionsColleursForm(forms.Form):
    colleur = forms.ModelMultipleChoiceField(queryset=Colleur.objects.select_related('user'),
                                             error_messages={'required': "Sélectionnez au moins un colleur."})
    action = forms.ChoiceField(choices=[(x, x) for x in ('modifier', 'supprimer', 'activer', 'desactiver')])


def actions_colleurs(request):
    form = ActionsColleursForm(request.POST)
    if not form.is_valid():
        erreur = form.errors.get('colleur') or ["Action impossible."]
        messages.warning(request, erreur[0])
        return _retour(request, 'gestion_colleur', page_colleurs)
    colleurs, action = form.cleaned_data['colleur'], form.cleaned_data['action']
    if action == 'modifier':
        return rediriger(request, 'modif_colleur', "-".join(str(pk) for pk in colleurs.values_list('pk', flat=True)))
    if action == 'supprimer':
        supprimer_plusieurs(request, colleurs.order_by('user__last_name', 'user__first_name'), "colleur")
    else:
        actif = action == 'activer'
        nombre = User.objects.filter(colleur__in=colleurs).update(is_active=actif)
        messages.success(request, "{} {}.".format(_pluriel(nombre, "compte"), ("activé" if actif else "désactivé") + ("s" if nombre > 1 else "")))
    return _retour(request, 'gestion_colleur', page_colleurs)
