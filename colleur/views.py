#-*- coding: utf-8 -*-
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login
from colleur.forms import PreferencesNotesForm, ColleurConnexionForm, ProgrammeForm, FiltreElevesForm, MatiereECTSForm, SelectEleveForm, NoteEleveForm, NoteGlobaleEleveForm, NoteEleveFormSet, NoteGlobaleEleveFormSet, ECTSForm, DevoirForm, CopieForm, CopiesForm, TDForm, CoursForm, DocumentForm, PlancheForm, MultiPlancheForm, SelectPlancheForm, PlancheProfForm
from accueil.models import Config, Colleur, Matiere, Prof, Classe, Note, Eleve, Semaine, Programme, Groupe, Creneau, Colle, MatiereECTS, NoteECTS, NoteGlobaleECTS, Devoir, DevoirCorrige, DevoirRendu, Ramassage, Decompte, TD, Cours, Document, Planche
from mixte import groupes
from mixte.mixte import mixtecolloscope, mixtecolloscopemodif, mixtecreneaudupli, mixtecreneausuppr, mixteajaxcompat, mixteajaxcolloscope, mixteajaxcolloscopeeleve, mixteajaxmajcolleur, mixteajaxcolloscopeeffacer, mixteajaxcolloscopemulti, mixteajaxcolloscopemulticonfirm, mixteRamassagePdfParColleur, mixteCSV, mixteColloscopeImport
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Avg, Min, Max, StdDev, Sum, Count, F
from django.db.models.functions import Lower
from datetime import date
from django.http import Http404, HttpResponse, HttpResponseForbidden, FileResponse
from django.forms.formsets import formset_factory
from django.urls import reverse
from urllib.parse import urlencode, urlsplit
import inspect
from django.urls import resolve, Resolver404
from django.utils.http import url_has_allowed_host_and_scheme
from customfilter.templatetags.customfilter import nom_matiere
from django.core.exceptions import PermissionDenied, ValidationError
from django.views.decorators.http import require_POST
from accueil.htmx import rendre, rediriger, est_htmx, rafraichir
from accueil.securite import rester_connecte
from accueil.resultats import FiltreResultatsForm, TRI_ALPHABETIQUE, entetes_tri, resultats_classe, resultats_eleve, statistiques_colleurs, exporter, exporter_eleve, exporter_synthese, libelles_matieres
from accueil.semaines import donnees_semaines, periode_par_defaut
from colleur.declaration import FICTIF, Declaration, nom_eleve, semestre, texte_note
from colleur.agenda import (creneaux as agenda_creneaux, creneau_par_cle as agenda_creneau, noter as agenda_noter,
                            actualiser as agenda_actualiser)
from colleur.prevues import (dupliquer as dupliquer_semaine, semaine_cible, decalage as decalage_groupes,
                              regler_decalage, places_prevue, noter as noter_prevue, changer_groupe_prevue,
                              memoriser_annulation, annuler_saisie)
from colleur.declaration import groupes_par_semestre
from accueil.models import CollePrevue
from accueil.models.matiere import afficheur_noms
from colleur.notes import (tableau as tableau_notes, changer_valeur, changer_eleve, changer_eleve_prevue, changer_groupe, changer_semaine,
                           choix_eleves, groupe_de, groupes_de_la_semaine)
from pdf.pdf import Pdf, creditsects, attestationects, trombinoscopePdf, publipostage
import json
import os
import csv
from zipfile import ZipFile
from ecolle.settings import MEDIA_ROOT, MEDIA_URL, IMAGEMAGICK
from io import BytesIO
PROF = 1

def is_colleur(user):
    """Renvoie True si l'utilisateur est authentifié et est un colleur, False sinon"""
    if user.is_authenticated and user.is_active:
        return bool(user.colleur)
    return False

def is_colleur_ects(user):
    """Renvoie True si l'utilisateur est authentifié et est un colleur et ECTS est activé, False sinon"""
    return is_colleur(user) and Config.objects.get_config().ects

def is_colleur_modif_ects(user):
    """Renvoie True si l'utilisateur est authentifié et est un colleur et ECTS est activé et si les professeurs principaux ont le droit de modifier les matières ECTS, False sinon"""
    return is_colleur_ects(user) and Config.objects.get_config().ects_modif&PROF!=0

def is_prof(user,matiere,classe):
    """Renvoie True si l'utilisateur est un prof de la classe classe et dans la matière matière et eut modifier les matières/coefficients ECTS, False sinon"""
    if matiere==None:
        return Prof.objects.filter(classe=classe,colleur=user.colleur).exists()
    else:
        return Prof.objects.filter(classe=classe,matiere=matiere,colleur=user.colleur).exists()

def modifgroupe(colleur,classe):
    """Renvoie True si colleur a les drois en modification des groupes dans la classe classe, False sinon"""
    return Config.objects.get_config().modif_prof_groupe and  (classe.profprincipal==colleur or (colleur in Colleur.objects.filter(colleurprof__classe=classe,colleurprof__modifgroupe=True)))

def modifcolloscope(colleur,classe):
    """Renvoie True si colleur a les drois en modification du colloscope dans la classe classe, False sinon"""
    return Config.objects.get_config().modif_prof_col and (classe.profprincipal==colleur or (colleur in Colleur.objects.filter(colleurprof__classe=classe,colleurprof__modifcolloscope=True)))

def is_profprincipal(user,classe=False):
    """Renvoie True si user est professeur principal de la classe classe, False sinon"""
    if classe:
        return classe.profprincipal == user.colleur
    else:
        return bool(user.colleur.classeprofprincipal.all())

def connec(request):
    """Renvoie la vue de la page de connexion des colleurs. Si le colleur est déjà connecté, redirige vers la page d'accueil des colleurs"""
    if is_colleur(request.user):
        return redirect('action_colleur')
    error = False
    form = ColleurConnexionForm(request.POST or None)
    if form.is_valid():
        user = authenticate(username=form.cleaned_data['username'],password=form.cleaned_data['password'])
        if user is not None and user.is_active and user.colleur and user.colleur.matieres.all():
            login(request,user)
            if form.cleaned_data.get('rester_connecte'):
                rester_connecte(request, user)
            request.session['matiere']=user.colleur.matiere_par_defaut().pk
            return redirect('action_colleur')
        else:
            error = True
    return render(request,'colleur/home.html',{'form':form, 'error':error})

def _memoriser_matiere(request, id_matiere):
    """La matière id_matiere (une matière du colleur) devient sa matière courante : en session, et
    sur sa fiche (Colleur.derniere_matiere) pour être reprise à la connexion suivante."""
    request.session['matiere'] = id_matiere
    colleur = request.user.colleur
    if colleur.derniere_matiere_id != id_matiere:
        Colleur.objects.filter(pk=colleur.pk).update(derniere_matiere=id_matiere)
        colleur.derniere_matiere_id = id_matiere


def _page_apres_changement(request, matiere, suivant):
    """Adresse où revenir après un changement de matière : la page d'où vient la demande, si elle
    existe aussi pour la nouvelle matière. Une page d'une classe où le colleur n'a pas cette
    matière ramène à l'accueil (avec un message) ; la page d'une colle, au tableau des notes de la
    classe ; une autre page du colleur qui dépend d'un objet précis (note, programme…), à l'accueil."""
    accueil = reverse('action_colleur')
    if not suivant or not url_has_allowed_host_and_scheme(suivant, allowed_hosts={request.get_host()},
                                                          require_https=request.is_secure()):
        return accueil
    try:
        page = resolve(urlsplit(suivant).path)
    except Resolver404:
        return accueil
    if page.func.__module__ != __name__:
        return suivant  # page commune (messages, compte…) : ne dépend pas de la matière
    parametres = list(inspect.signature(page.func).parameters)[1:]
    if not parametres:
        return suivant  # accueil, agenda, décompte…
    if 'id_classe' not in parametres or parametres.index('id_classe') >= len(page.args):
        return accueil
    id_classe = page.args[parametres.index('id_classe')]
    classe = request.user.colleur.classes.filter(pk=id_classe).first()
    if classe is None or not classe.matieres.filter(pk=matiere.pk).exists():
        if classe is not None:
            messages.info(request, "Vous ne collez pas en {} en {} : retour à l'accueil.".format(
                nom_matiere(matiere), classe.nom))
        return accueil
    if page.url_name == 'colledeclarer_colleur':
        return reverse('note_colleur', args=[classe.pk])
    return suivant


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def changerMatiere(request):
    """Changer de matière courante (boutons « matière » de la barre du haut, des notes et des
    résultats), puis revenir à la page d'où vient la demande (champ `suivant`) si possible."""
    matiere = get_object_or_404(Matiere, pk=request.POST.get('matiere') if str(request.POST.get('matiere', '')).isdigit() else None,
                                colleur=request.user.colleur)
    _memoriser_matiere(request, matiere.pk)
    if 'colleur' in request.session:
        del request.session['colleur']
    return redirect(_page_apres_changement(request, matiere, request.POST.get('suivant')))


@user_passes_test(is_colleur, login_url='accueil')
def changemat(request,id_mat):
    """Ancienne adresse (lien du menu, qui changeait la matière par un simple GET) : renvoie à
    l'accueil sans rien changer ; la matière se change désormais par un POST (changerMatiere)."""
    return redirect('action_colleur')

@user_passes_test(is_colleur, login_url='accueil')
def action(request):
    """Renvoie la vue de la page d'accueil des colleurs"""
    return render(request,"colleur/action.html")

def _classe_et_matiere(request, id_classe):
    """Classe (parmi celles du colleur) et matière courante du colleur (enseignée dans la classe),
    sinon erreur 404."""
    colleur = request.user.colleur
    matiere = get_object_or_404(Matiere, pk=request.session.get('matiere'), colleur=colleur)
    classe = get_object_or_404(colleur.classes.all(), pk=id_classe, matieres=matiere)
    return classe, matiere


# ---------- tableau des notes (lot 1b : colleur/notes.py) ----------

def _contexte_notes(request, classe, matiere, preferences=None, saisies=None, anciennes=None, matiere_changee=False):
    """`saisies` : {(pk d'une colle prévue, clé de la place): note tapée, pas encore enregistrée}, à
    remettre dans le tableau. `anciennes` : {pk d'une note qui vient d'être créée : place qu'elle
    occupait dans la colle prévue} (data-ec-ancienne, ecolle.js section 13). `matiere_changee` :
    le bouton de la matière clignote (_matiere_dans_classe)."""
    colleur = request.user.colleur
    lignes, avec_groupes, avec_programmes = tableau_notes(colleur, classe, matiere,
                                                          avec_ramassage=colleur.afficher_ramassage)
    for ligne in lignes if saisies else []:
        if ligne['prevue'] is not None:
            ligne['texte'] = saisies.get((ligne['prevue'].pk, ligne['cle']), '')
    for ligne in lignes if anciennes else []:
        if ligne['note'] is not None:
            ligne['ancienne'] = anciennes.get(ligne['note'].pk, '')
    return {'classe': classe, 'matiere': matiere, 'lignes': lignes, 'avec_groupes': avec_groupes,
            'avec_programmes': avec_programmes, 'semaine_cible': semaine_cible(colleur, classe, matiere),
            'decalage': decalage_groupes(colleur, classe, matiere), 'colleur': colleur,
            'preferences': preferences or PreferencesNotesForm(instance=colleur),
            'matieres_classe': _matieres_classe(colleur, classe), 'matiere_changee': matiere_changee,
            'classes_colleur': _classes_colleur(colleur)}


def _matieres_classe(colleur, classe):
    """Matières du colleur enseignées dans la classe (choix de la matière sur ses pages)."""
    return list(classe.matieres.filter(colleur=colleur).order_by('nom', 'lv', 'temps'))


def _matiere_dans_classe(request, classe):
    """Matières du colleur dans la classe et matière de la page (pages Notes et Résultats) : la
    matière courante si le colleur l'a dans la classe ; sinon sa matière dans la classe (la
    dernière utilisée si possible), qui devient la matière courante, comme par le bouton de
    matière. Renvoie (matières, matière ou None, changée) : `changee` fait clignoter le bouton de
    la matière (classe ec-clignote) pour signaler le changement."""
    colleur = request.user.colleur
    matieres = _matieres_classe(colleur, classe)
    matiere = next((m for m in matieres if m.pk == request.session.get('matiere')), None)
    changee = False
    if matiere is None and matieres:
        changee = Matiere.objects.filter(pk=request.session.get('matiere')).exists()
        matiere = next((m for m in matieres if m.pk == colleur.derniere_matiere_id), matieres[0])
        _memoriser_matiere(request, matiere.pk)
    return matieres, matiere, changee


def _classes_colleur(colleur):
    """Classes du choix « Classe » (pages Notes et Résultats) : celles où le colleur a au moins une
    matière, toutes matières confondues."""
    return colleur.classes.filter(matieres__in=colleur.matieres.all()).distinct().order_by('nom')


def _tableau(request, classe, matiere, status=None, preferences=None, saisies=None, anciennes=None, matiere_changee=False):
    """Page des notes, ou seulement le tableau pour une requête htmx."""
    return rendre(request, 'colleur/note.html', _contexte_notes(request, classe, matiere, preferences, saisies, anciennes, matiere_changee),
                  fragment='colleur/partials/notes_tableau.html', status=status)


def _note_du_colleur(request, id_note):
    """Note du colleur, dans sa matière courante et l'une de ses classes, sinon erreur 404."""
    colleur = request.user.colleur
    return get_object_or_404(Note.objects.select_related('semaine', 'classe', 'matiere', 'eleve__user'), pk=id_note,
                             colleur=colleur, matiere_id=request.session.get('matiere'), classe__in=colleur.classes.all())


def _apres_modification(request, note):
    """Réponse après une modification structurelle : tableau (htmx) ou retour à la page."""
    if est_htmx(request):
        return _tableau(request, note.classe, note.matiere)
    return redirect('note_colleur', note.classe.pk)


@user_passes_test(is_colleur, login_url='accueil')
def note(request, id_classe):
    """Tableau des notes données par le colleur dans la classe, modifiable sur place. Dans une
    classe où le colleur n'a pas sa matière courante (bouton de la classe), celle-ci passe à sa
    matière dans la classe (_matiere_dans_classe) et le bouton de la matière clignote."""
    classe = get_object_or_404(request.user.colleur.classes.all(), pk=id_classe)
    _, matiere, changee = _matiere_dans_classe(request, classe)
    if matiere is None:
        raise Http404
    return _tableau(request, classe, matiere, matiere_changee=changee)


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def noteValeur(request, id_note):
    """Modifie la valeur d'une note (htmx : renvoie la cellule de la note, ou le champ de l'agenda
    avec contexte=agenda : l'agenda mêle toutes les matières du colleur)."""
    agenda = request.POST.get('contexte') == 'agenda'
    if agenda:
        colleur = request.user.colleur
        note = get_object_or_404(Note.objects.select_related('classe', 'eleve__user'), pk=id_note, colleur=colleur,
                                 matiere__in=colleur.matieres.all(), classe__in=colleur.classes.all())
    else:
        note = _note_du_colleur(request, id_note)
    ancienne = note.note
    try:
        changer_valeur(note, request.POST.get('note', ''))
    except ValidationError as erreur:
        note.note = ancienne
        messages.error(request, " ".join(erreur.messages))
    if not est_htmx(request):
        return redirect('agenda_colleur') if agenda else redirect('note_colleur', note.classe.pk)
    if agenda:
        return render(request, 'colleur/partials/agenda_note.html',
                      {'note': note, 'texte': texte_note(note.note), 'enregistre': note.note != ancienne,
                       'nom': "{} {}".format(note.eleve.user.first_name.title(), note.eleve.user.last_name.upper())
                       if note.eleve else "Élève fictif"})
    return render(request, 'colleur/partials/notes_cellule_note.html',
                  {'note': note, 'texte': texte_note(note.note), 'enregistre': note.note != ancienne})


@user_passes_test(is_colleur, login_url='accueil')
def noteEleve(request, id_note):
    """Change l'élève d'une note. GET (htmx) : éditeur de la cellule ; POST : modification."""
    note = _note_du_colleur(request, id_note)
    if request.method == 'POST':
        try:
            changer_eleve(note, request.POST.get('eleve', ''))
            messages.success(request, "Note attribuée à {}.".format(nom_eleve(note.eleve) if note.eleve else "un élève fictif"))
        except ValidationError as erreur:
            messages.error(request, " ".join(erreur.messages))
        return _apres_modification(request, note)
    if not est_htmx(request):
        return redirect('note_colleur', note.classe.pk)
    return render(request, 'colleur/partials/notes_editeur.html', {
        'note': note, 'champ': 'eleve', 'adresse': reverse('noteeleve_colleur', args=(note.pk,)),
        'choix': choix_eleves(note.classe), 'valeur': str(note.eleve_id) if note.eleve_id else '0',
        'aide': "Nom ou prénom", 'libelle': "Élève"})


@user_passes_test(is_colleur, login_url='accueil')
def noteGroupe(request, id_note):
    """Remplace les élèves d'un groupe de la colle par ceux d'un autre groupe. GET (htmx) :
    éditeur de la cellule ; POST : modification, après confirmation si des notes sont effacées."""
    note = _note_du_colleur(request, id_note)
    if request.method == 'POST':
        valeur = request.POST.get('groupe', '')
        try:
            perdues = changer_groupe(note, valeur, confirme=bool(request.POST.get('confirme')))
        except ValidationError as erreur:
            messages.error(request, " ".join(erreur.messages))
            return _apres_modification(request, note)
        if perdues:  # à confirmer : les notes de ces élèves seront effacées
            if not est_htmx(request):
                messages.warning(request, "Changement de groupe non effectué : il efface des notes, ce qui demande une confirmation.")
                return redirect('note_colleur', note.classe.pk)
            reponse = render(request, 'colleur/partials/notes_confirmation_groupe.html', {
                'note': note, 'groupe': valeur,
                'perdues': [(nom_eleve(n.eleve) if n.eleve else "Élève fictif", texte_note(n.note)) for n in perdues]})
            reponse['HX-Retarget'] = '#groupe-{}'.format(note.pk)
            reponse['HX-Reswap'] = 'innerHTML'
            return reponse
        messages.success(request, "Élèves de la colle remplacés.")
        return _apres_modification(request, note)
    if not est_htmx(request):
        return redirect('note_colleur', note.classe.pk)
    groupe = groupe_de(note, semestre(note.classe, note.semaine))
    return render(request, 'colleur/partials/notes_editeur.html', {
        'note': note, 'champ': 'groupe', 'adresse': reverse('notegroupe_colleur', args=(note.pk,)),
        'choix': [(str(g['id']), g['libelle']) for g in groupes_de_la_semaine(note)],
        'valeur': str(groupe.pk) if groupe else '', 'aide': "Numéro ou nom d'un élève", 'libelle': "Groupe"})


def _refus_htmx(request, erreur):
    """Refus d'une action htmx : notifications d'erreur, sans rien remplacer dans la page (les
    valeurs saisies restent en place)."""
    for message in erreur.messages:
        messages.error(request, message)
    reponse = HttpResponse()
    reponse['HX-Reswap'] = 'none'
    return reponse


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def noteDupliquer(request, id_classe, numero):
    """Prépare la semaine suivant la dernière semaine du tableau sur le modèle de la semaine
    `numero` : colles prévues, groupes décalés (lot 1d)."""
    classe, matiere = _classe_et_matiere(request, id_classe)
    try:
        cible, nombre = dupliquer_semaine(request.user.colleur, classe, matiere, int(numero))
        messages.success(request, "Semaine {} préparée sur le modèle de la semaine {} : {} colle{} prévue{}.".format(
            cible.numero, numero, nombre, "s" * (nombre > 1), "s" * (nombre > 1)))
    except ValidationError as erreur:
        if est_htmx(request):
            return _refus_htmx(request, erreur)
        messages.error(request, " ".join(erreur.messages))
    if est_htmx(request):
        return _tableau(request, classe, matiere)
    return redirect('note_colleur', classe.pk)


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def noteDecalage(request, id_classe):
    """Règle le décalage des groupes utilisé pour dupliquer une semaine (lot 1d)."""
    classe, matiere = _classe_et_matiere(request, id_classe)
    try:
        valeur = regler_decalage(request.user.colleur, classe, matiere, request.POST.get('decalage'))
        messages.success(request, "Décalage des groupes : {:+d} par semaine de colle.".format(valeur))
    except ValidationError as erreur:
        if est_htmx(request):
            return _refus_htmx(request, erreur)
        messages.error(request, " ".join(erreur.messages))
    if est_htmx(request):
        return _tableau(request, classe, matiere)
    return redirect('note_colleur', classe.pk)


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def notePreferences(request, id_classe):
    """Enregistre les préférences du colleur (colonnes affichées, confirmation des suppressions,
    note par défaut), communes à toutes ses classes ; renvoie le tableau de la classe affichée."""
    classe, matiere = _classe_et_matiere(request, id_classe)
    form = PreferencesNotesForm(request.POST, instance=request.user.colleur)
    if form.is_valid():
        form.save()
        messages.success(request, "Paramètres enregistrés (pour toutes vos classes).")
    else:
        request.user.colleur.refresh_from_db()  # instance modifiée par la validation : on revient à la base
        erreurs = [e for liste in form.errors.values() for e in liste]
        if est_htmx(request):
            return _refus_htmx(request, ValidationError(["Paramètres non enregistrés : " + e for e in erreurs]))
        messages.error(request, "Paramètres non enregistrés : " + " ".join(erreurs))
    if est_htmx(request):
        return _tableau(request, classe, matiere)
    return redirect('note_colleur', classe.pk)


def _prevue_du_colleur(request, id_prevue):
    """Colle prévue du colleur (dans l'une de ses matières et de ses classes), sinon erreur 404."""
    colleur = request.user.colleur
    return get_object_or_404(CollePrevue.objects.select_related('semaine', 'classe', 'matiere', 'groupe'),
                             pk=id_prevue, colleur=colleur, matiere__in=colleur.matieres.all(),
                             classe__in=colleur.classes.all())


def _message_saisie_rapide(request, declaration):
    """Après une saisie rapide (tableau, agenda) : la retient pour pouvoir l'annuler, et la confirme
    par une notification avec un bouton « Annuler » (extra_tags « ec-annuler »,
    partials/notifications.html) ; avertissement si des notes n'ont pas d'élève (élèves fictifs
    d'une semaine dupliquée, que le colleur a pu oublier de remplacer)."""
    memoriser_annulation(request.session, declaration)
    nombre = declaration.sans_eleve()
    if not nombre:
        messages.success(request, declaration.resume(), extra_tags='ec-annuler')
        return
    s = "s" * (nombre > 1)
    messages.warning(request, "{} Attention : {} note{} sans élève (« Élève fictif »), absente{} des résultats. Pour "
                     "choisir l'élève, cliquez sur « Élève fictif » dans le tableau des notes.".format(
                         declaration.resume(), nombre, s, s), extra_tags='ec-annuler')


def _saisie_vide(request, valeurs):
    """Saisie rapide sans aucune note (champ vidé avant tout enregistrement) : rien à faire. Seulement
    pour htmx ; sans JavaScript, le bouton « Enregistrer » note toute la colle « n.n »."""
    return est_htmx(request) and not any(valeur.strip() for valeur in valeurs.values())


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def saisieAnnuler(request):
    """Annule la dernière saisie rapide (bouton « Annuler » de sa notification) : ses notes sont
    supprimées, la colle prévue redevient une colle prévue. La page est rechargée (tableau ou agenda)."""
    try:
        nb_notes, nb_prevues = annuler_saisie(request.user.colleur, request.session)
        if nb_prevues:
            messages.success(request, "Saisie annulée : la colle est redevenue une colle prévue.")
        else:
            s = "s" * (nb_notes > 1)
            messages.success(request, "Saisie annulée : {} note{} supprimée{}.".format(nb_notes, s, s))
    except ValidationError as erreur:
        messages.error(request, " ".join(erreur.messages))
    if est_htmx(request):
        return rafraichir(request)
    suite = request.META.get('HTTP_REFERER', '')
    if url_has_allowed_host_and_scheme(suite, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(suite)
    return redirect('agenda_colleur')


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def prevueNoter(request, id_prevue):
    """Note une colle prévue depuis le tableau des notes : crée les notes, supprime la colle prévue."""
    prevue = _prevue_du_colleur(request, id_prevue)
    valeurs = {cle: request.POST.get('note-{}'.format(cle), '') for cle, _ in places_prevue(prevue)}
    if _saisie_vide(request, valeurs):
        return HttpResponse(status=204)
    try:
        declaration = noter_prevue(request.user.colleur, prevue, valeurs)
        _message_saisie_rapide(request, declaration)
    except ValidationError as erreur:
        if est_htmx(request):
            return _refus_htmx(request, erreur)
        messages.error(request, " ".join(erreur.messages))
    if est_htmx(request):
        return _tableau(request, prevue.classe, prevue.matiere, anciennes=declaration.anciennes_places)
    return redirect('note_colleur', prevue.classe.pk)


@user_passes_test(is_colleur, login_url='accueil')
def prevueGroupe(request, id_prevue):
    """Change le groupe d'une colle prévue. GET (htmx) : éditeur de la cellule ; POST : modification."""
    prevue = _prevue_du_colleur(request, id_prevue)
    if request.method == 'POST':
        try:
            changer_groupe_prevue(prevue, request.POST.get('groupe', ''))
        except ValidationError as erreur:
            messages.error(request, " ".join(erreur.messages))
        if est_htmx(request):
            return _tableau(request, prevue.classe, prevue.matiere)
        return redirect('note_colleur', prevue.classe.pk)
    if not est_htmx(request):
        return redirect('note_colleur', prevue.classe.pk)
    groupes = groupes_par_semestre(prevue.classe, prevue.matiere)[semestre(prevue.classe, prevue.semaine)]
    return render(request, 'colleur/partials/notes_editeur.html', {
        'note': prevue, 'champ': 'groupe', 'adresse': reverse('prevuegroupe_colleur', args=(prevue.pk,)),
        'choix': [(str(g['id']), g['libelle']) for g in groupes],
        'valeur': str(prevue.groupe_id or ''), 'aide': "Numéro ou nom d'un élève", 'libelle': "Groupe"})


@user_passes_test(is_colleur, login_url='accueil')
def prevueEleve(request, id_prevue, cle):
    """Choisit l'élève d'une place d'une colle prévue sans groupe. GET (htmx) : éditeur de la
    cellule ; POST : modification (les notes déjà tapées pour cette colle sont remises en place)."""
    prevue = _prevue_du_colleur(request, id_prevue)
    if request.method == 'POST':
        cles = {c: c for c, _ in places_prevue(prevue)}
        try:
            cles = changer_eleve_prevue(prevue, cle, request.POST.get('eleve', ''))
        except ValidationError as erreur:
            messages.error(request, " ".join(erreur.messages))
        if est_htmx(request):
            saisies = {(prevue.pk, nouvelle): request.POST.get('note-{}'.format(ancienne), '')
                       for ancienne, nouvelle in cles.items()}
            return _tableau(request, prevue.classe, prevue.matiere, saisies=saisies)
        return redirect('note_colleur', prevue.classe.pk)
    if not est_htmx(request):
        return redirect('note_colleur', prevue.classe.pk)
    eleve = dict(places_prevue(prevue)).get(cle)
    return render(request, 'colleur/partials/notes_editeur.html', {
        'note': prevue, 'champ': 'eleve', 'adresse': reverse('prevueeleve_colleur', args=(prevue.pk, cle)),
        'choix': choix_eleves(prevue.classe), 'valeur': str(eleve.pk) if eleve else '', 'aide': "Nom ou prénom",
        'libelle': "Élève", 'inclure': "[form='prevue-{}']".format(prevue.pk)})


@user_passes_test(is_colleur, login_url='accueil')
def prevueSuppr(request, id_prevue):
    """Supprime une colle prévue (POST seulement)."""
    prevue = _prevue_du_colleur(request, id_prevue)
    if request.method == 'POST':
        prevue.delete()
        messages.success(request, "Colle prévue supprimée.")
        if est_htmx(request):
            return _tableau(request, prevue.classe, prevue.matiere)
    return redirect('note_colleur', prevue.classe.pk)


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def noteSemaine(request, id_classe, numero):
    """Déplace les notes d'une semaine du tableau vers une autre semaine."""
    classe, matiere = _classe_et_matiere(request, id_classe)
    try:
        nouvelle = changer_semaine(request.user.colleur, classe, matiere, int(numero), request.POST.get('semaine'))
        if nouvelle.numero != int(numero):
            messages.success(request, "Notes de la semaine {} déplacées en semaine {}.".format(numero, nouvelle.numero))
    except ValidationError as erreur:
        messages.error(request, " ".join(erreur.messages))
    if est_htmx(request):
        return _tableau(request, classe, matiere)
    return redirect('note_colleur', classe.pk)


def _adresse_declaration(id_classe, **parametres):
    """Adresse de la page de déclaration d'une colle, pré-remplie par des paramètres (semaine,
    jour, heure en minutes, groupe, eleves = « pk,pk,0 »)."""
    adresse = reverse('colledeclarer_colleur', args=(id_classe,))
    parametres = {cle: valeur for cle, valeur in parametres.items() if valeur not in (None, '')}
    return adresse + ('?' + urlencode(parametres) if parametres else '')


def _initial_depuis_adresse(request):
    """Pré-remplissage demandé par les paramètres de l'adresse (venus de l'agenda, d'une planche
    ou d'une ancienne adresse). Les valeurs invalides sont ignorées."""
    initial, initial_eleves = {}, None
    entier = lambda cle: int(request.GET[cle]) if request.GET.get(cle, '').isdigit() else None
    if entier('semaine') is not None:
        initial['semaine'] = entier('semaine')
    if entier('jour') is not None and entier('jour') < 6:
        initial['jour'] = entier('jour')
    if entier('heure') is not None and entier('heure') < 24 * 60:
        initial['heures'], initial['minutes'] = entier('heure') // 60, "{:02d}".format(entier('heure') % 60)
    if entier('groupe') is not None:
        initial['groupe'] = entier('groupe')
    eleves = [x for x in request.GET.get('eleves', '').split(',') if x.isdigit()][:3]
    if eleves:
        initial_eleves = [{'eleve': x} for x in eleves]
    return (initial or None), initial_eleves


def _page_declaration(request, classe, matiere, notes=(), prevue=None):
    """Page de déclaration (nouvelle colle) ou de modification (notes : celles du créneau).
    `prevue` : colle prévue (lot 1d) que l'on note ; elle est supprimée à l'enregistrement."""
    colleur = request.user.colleur
    if request.method == 'POST':
        declaration = Declaration(colleur, classe, matiere, data=request.POST, notes=notes, prevue=prevue)
        if 'charger' in request.POST:  # sans JavaScript : élèves du groupe choisi
            declaration = declaration.recharger_groupe(request.POST)
        elif declaration.is_valid():
            declaration.save()
            messages.success(request, declaration.resume())
            if 'suivante' in request.POST:
                return rediriger(request, 'colledeclarer_colleur', classe.pk)
            return rediriger(request, 'note_colleur', classe.pk)
    else:
        initial, initial_eleves = (None, None) if notes else _initial_depuis_adresse(request)
        if prevue is not None:
            initial = {'semaine': prevue.semaine.numero, 'jour': prevue.jour, 'heures': prevue.heure // 60,
                       'minutes': "{:02d}".format(prevue.heure % 60), 'groupe': prevue.groupe_id}
            initial_eleves = [{'eleve': str(e.pk) if e else FICTIF} for _, e in places_prevue(prevue)]
        declaration = Declaration(colleur, classe, matiere, notes=notes, initial=initial,
                                  initial_eleves=initial_eleves, prevue=prevue)
    contexte = {'classe': classe, 'matiere': matiere, 'declaration': declaration, 'prevue': prevue,
                'form': declaration.form, 'formset': declaration.formset, 'modification': bool(notes),
                'action': request.get_full_path() if request.method == 'GET' else request.path}
    return rendre(request, 'colleur/declaration.html', contexte,
                  fragment='colleur/partials/declaration_formulaire.html')


@user_passes_test(is_colleur, login_url='accueil')
def colleDeclarer(request, id_classe):
    """Déclarer une colle : horaire, groupe, notes et commentaires des élèves, sur une seule page.
    Paramètre `prevue` : noter une colle prévue (lot 1d), qui donne aussi la matière courante."""
    id_prevue = request.POST.get('prevue') if request.method == 'POST' else request.GET.get('prevue')
    prevue = _prevue_du_colleur(request, id_prevue) if id_prevue and id_prevue.isdigit() else None
    if prevue is not None:
        _memoriser_matiere(request, prevue.matiere_id)
    classe, matiere = _classe_et_matiere(request, id_classe)
    if prevue is not None and (prevue.classe_id, prevue.matiere_id) != (classe.pk, matiere.pk):
        raise Http404
    return _page_declaration(request, classe, matiere, prevue=prevue)


@user_passes_test(is_colleur, login_url='accueil')
def colleModifier(request, id_note):
    """Modifier la colle (toutes les notes du créneau) à laquelle appartient la note id_note."""
    colleur = request.user.colleur
    note = get_object_or_404(Note, pk=id_note, colleur=colleur, matiere__in=colleur.matieres.all(),
                             classe__in=colleur.classes.all())
    _memoriser_matiere(request, note.matiere_id)  # depuis l'agenda, la colle peut être dans une autre matière
    notes = (Note.objects.filter(colleur=colleur, matiere=note.matiere, classe=note.classe, semaine=note.semaine,
                                 date_colle=note.date_colle, heure=note.heure)
             .select_related('semaine', 'eleve__user').order_by('eleve__user__last_name', 'eleve__user__first_name', 'pk'))
    return _page_declaration(request, note.classe, note.matiere, notes=list(notes)[:3])


# anciennes adresses de notation (favoris) : redirigées vers la page de déclaration

@user_passes_test(is_colleur, login_url='accueil')
def notation(request, id_classe, groupeeleve):
    return redirect('colledeclarer_colleur', id_classe)


@user_passes_test(is_colleur, login_url='accueil')
def noteEleves(request, id_classe, eleves_str):
    return redirect(_adresse_declaration(id_classe, eleves=",".join(eleves_str.split("-")[:3])))


@user_passes_test(is_colleur, login_url='accueil')
def noteModif(request, id_note):
    return redirect('collemodifier_colleur', id_note)

@user_passes_test(is_colleur, login_url='accueil')
def noteSuppr(request, id_note):
    """Supprime une note (POST seulement : une simple visite de l'adresse ramène au tableau)."""
    note = _note_du_colleur(request, id_note)
    if request.method != 'POST':
        return redirect('note_colleur', note.classe.pk)
    note.delete()
    messages.success(request, "Note supprimée{}.".format(" ({})".format(nom_eleve(note.eleve)) if note.eleve else ""))
    return _apres_modification(request, note)

@user_passes_test(is_colleur, login_url='accueil')
def trombinoscope(request,id_classe):
    classe = get_object_or_404(Classe, pk=id_classe)
    if classe not in request.user.colleur.classes.all():
        raise Http404
    return trombinoscopePdf(classe.pk)

# ---------- résultats de la classe (accueil/resultats.py) ----------

def _resultats_classe_matiere(request, id_classe):
    """Classe (parmi celles du colleur) et matière courante du colleur, sinon erreur 404."""
    colleur = request.user.colleur
    classe = get_object_or_404(colleur.classes.all(), pk=id_classe)
    matiere = get_object_or_404(Matiere, pk=request.session.get('matiere'), colleur=colleur)
    return classe, matiere


def _filtres_resultats(request):
    """Formulaire des filtres (période, tri) lu dans l'adresse ; un filtre invalide est ignoré."""
    filtres, premiere, derniere = periode_par_defaut(request.GET)
    if not filtres.get('tri'):
        filtres['tri'] = TRI_ALPHABETIQUE
    form = FiltreResultatsForm(filtres)
    form.is_valid()
    donnees = form.cleaned_data
    return form, donnees.get('semin') or None, donnees.get('semax') or None, donnees.get('tri') or TRI_ALPHABETIQUE, premiere, derniere


@user_passes_test(is_colleur, login_url='accueil')
def resultat(request, id_classe):
    """Résultats de la classe dans la matière courante : notes de chaque élève par semaine,
    moyennes et rangs, sur la période choisie dans la bande d'options (formulaire en GET, htmx :
    seuls les résultats sont rechargés, avec les blocs qui en dépendent « hors bande »), dans
    l'ordre choisi par les en-têtes du tableau. Professeurs de la classe : statistiques des
    colleurs et exports CSV / Excel.
    Choix d'une autre classe (paramètre `classe`) : redirection vers sa page, mêmes période et
    ordre. Dans une classe où le colleur n'a pas sa matière courante, celle-ci passe à sa matière
    dans la classe (_matiere_dans_classe), et le bouton de la matière clignote."""
    colleur = request.user.colleur
    classe = get_object_or_404(colleur.classes.all(), pk=id_classe)
    autre = request.GET.get('classe', '')
    if autre.isdigit() and int(autre) != classe.pk and colleur.classes.filter(pk=autre).exists():
        parametres = request.GET.copy()
        del parametres['classe']
        return redirect(reverse('resultat_colleur', args=[autre]) + ('?' + parametres.urlencode() if parametres else ''))
    matieres, matiere, matiere_changee = _matiere_dans_classe(request, classe)
    form, semin, semax, tri, premiere, derniere = _filtres_resultats(request)
    isprof = matiere is not None and is_prof(request.user, matiere, classe)
    periode = {'du': semin.numero if semin else '', 'au': semax.numero if semax else ''}
    contexte = {
        'classe': classe, 'matiere': matiere, 'form': form, 'semin': semin, 'semax': semax, 'tri': tri,
        'resultats': resultats_classe(matiere, classe, semin, semax, tri) if matiere else None,
        'toute_annee': semin == premiere and semax == derniere,
        'semaines': donnees_semaines(),
        'parametres': urlencode(dict(periode, tri=tri)),
        'tris': entetes_tri(tri, periode),
        'url_page': reverse('resultat_colleur', args=[classe.pk]),
        'url_csv': reverse('resultatexport_colleur', args=[classe.pk, 'csv']) if isprof else None,
        'url_xlsx': reverse('resultatexport_colleur', args=[classe.pk, 'xlsx']) if isprof else None,
        'partiel': est_htmx(request) and not request.headers.get('HX-History-Restore-Request'),
        'stats': None,
        'matieres_classe': matieres,
        'matiere_changee': matiere_changee,
        'classes_colleur': _classes_colleur(colleur),
    }
    if isprof:
        contexte['stat_global'], contexte['stats'] = statistiques_colleurs(matiere, classe, semin, semax)
    reponse = rendre(request, 'colleur/resultat.html', contexte, fragment='partials/resultats/resultats.html')
    if contexte['partiel']:  # adresse de l'historique : les options appliquées, sans le choix de la classe
        reponse['HX-Push-Url'] = "{}?{}".format(contexte['url_page'], contexte['parametres'])
    return reponse


@user_passes_test(is_colleur, login_url='accueil')
def resultatExport(request, id_classe, format_):
    """Fichier CSV ou Excel des résultats affichés (même période, même ordre), pour les
    professeurs de la classe dans la matière."""
    classe, matiere = _resultats_classe_matiere(request, id_classe)
    if not is_prof(request.user, matiere, classe):
        raise Http404
    form, semin, semax, tri, _, _ = _filtres_resultats(request)
    return exporter(format_, classe, matiere, semin, semax, tri)


def _semaines_ancienne_adresse(id_semin, id_semax):
    semin = get_object_or_404(Semaine, pk=id_semin)
    semax = get_object_or_404(Semaine, pk=id_semax)
    return urlencode({'du': semin.numero, 'au': semax.numero})


@user_passes_test(is_colleur, login_url='accueil')
def resultat2(request, id_classe, id_semin, id_semax):
    """Ancienne adresse (semaines par identifiants) : redirige vers la page des résultats."""
    return redirect(reverse('resultat_colleur', args=[id_classe]) + '?' + _semaines_ancienne_adresse(id_semin, id_semax))


@user_passes_test(is_colleur, login_url='accueil')
def resultatcsv(request, id_classe, id_semin, id_semax):
    """Ancienne adresse de l'export CSV : redirige vers le nouvel export."""
    return redirect(reverse('resultatexport_colleur', args=[id_classe, 'csv']) + '?' + _semaines_ancienne_adresse(id_semin, id_semax))

@user_passes_test(is_colleur, login_url='accueil')
def programme(request,id_classe):
    """Renvoie la vue de la page de gestion des programmes de la classe dont l'id est id_classe"""
    classe=get_object_or_404(Classe,pk=id_classe)
    colleur=request.user.colleur
    matiere=get_object_or_404(Matiere,pk=request.session['matiere'],colleur=colleur)
    if classe not in request.user.colleur.classes.all() or matiere.pk not in classe.matierespk():
        raise Http404
    programmes=Programme.objects.filter(classe=classe,matiere=matiere).prefetch_related('semaine').annotate(smax = Max('semaine__numero')).order_by('-smax')
    isprof=False
    if is_prof(request.user,matiere,classe):
        isprof=True
        programme=Programme(matiere=matiere,classe=classe)
        form = ProgrammeForm(matiere,classe,request.POST or None,request.FILES or None,instance=programme)
        if form.is_valid():
            form.save()
            return redirect('programme_colleur',classe.pk)
    else:
        form=False
    return render(request,"colleur/programme.html",{'programmes':programmes,'classe':classe,'matiere':matiere,'form':form,'isprof':isprof,'jpeg':IMAGEMAGICK})

@user_passes_test(is_colleur, login_url='accueil')
def programmeSuppr(request,id_programme):
    """Essaie de supprimer le programme dont l'id est id_classe puis redirige vers la page de gestion des programmes"""
    programme=get_object_or_404(Programme,pk=id_programme)
    if not is_prof(request.user,programme.matiere,programme.classe):
        raise Http404
    programme.delete()
    return redirect('programme_colleur', programme.classe.pk)

@user_passes_test(is_colleur, login_url='accueil')
def programmeModif(request,id_programme):
    """Renvoie la vue de la page de modification du programme dont l'id est id_programme"""
    programme=get_object_or_404(Programme,pk=id_programme)
    if not is_prof(request.user,programme.matiere,programme.classe):
        raise Http404
    form=ProgrammeForm(programme.matiere,programme.classe,request.POST or None,request.FILES or None, instance=programme)
    oldfile=os.path.join(MEDIA_ROOT,programme.fichier.name) if programme.fichier else False
    if form.is_valid():
        if request.FILES and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
            nomimage=oldfile.replace('programme','image').replace('pdf','jpg')
            if os.path.isfile(nomimage):
                os.remove(nomimage)
        form.save()
        return redirect('programme_colleur', programme.classe.pk)
    return render(request,"colleur/programmeModif.html",{'programme':programme,'form':form})

def _classe_groupes(request, id_classe):
    """Classe dont le colleur peut gérer les groupes (sinon erreur 403)."""
    classe = get_object_or_404(Classe, pk=id_classe)
    if not modifgroupe(request.user.colleur, classe):
        raise PermissionDenied
    return classe

def _groupe_groupes(request, id_groupe):
    groupe = get_object_or_404(Groupe.objects.select_related('classe'), pk=id_groupe)
    _classe_groupes(request, groupe.classe_id)
    return groupe

@user_passes_test(is_colleur, login_url='accueil')
def groupe(request, id_classe):
    """Page des groupes de colle de la classe (mixte/groupes.py)"""
    return groupes.page(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupeCreer(request, id_classe):
    """Création d'un groupe de la classe"""
    return groupes.formulaire(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupeModif(request, id_groupe):
    """Modification d'un groupe"""
    groupe = _groupe_groupes(request, id_groupe)
    return groupes.formulaire(request, groupe.classe, groupe)

@user_passes_test(is_colleur, login_url='accueil')
def groupeSuppr(request, id_groupe):
    """Suppression d'un groupe (POST)"""
    return groupes.supprimer(request, _groupe_groupes(request, id_groupe))

@user_passes_test(is_colleur, login_url='accueil')
def groupePlacer(request, id_classe):
    """Glisser-déposer d'un élève (POST)"""
    return groupes.placer(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupeSwap(request, id_classe):
    """Case « Groupes différents au second semestre » (POST)"""
    return groupes.semestres(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupeCopie(request, id_classe):
    """Recopie des groupes du premier semestre au second (POST)"""
    return groupes.recopier(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupeImport(request, id_classe):
    """Import des groupes depuis un fichier CSV ou Excel"""
    return groupes.importer(request, _classe_groupes(request, id_classe))

@user_passes_test(is_colleur, login_url='accueil')
def groupecsv(request, id_classe):
    """Export CSV des groupes de la classe"""
    return groupes.exporter(request, _classe_groupes(request, id_classe), "csv")

@user_passes_test(is_colleur, login_url='accueil')
def groupexlsx(request, id_classe):
    """Export Excel des groupes de la classe"""
    return groupes.exporter(request, _classe_groupes(request, id_classe), "xlsx")

@user_passes_test(is_colleur, login_url='accueil')
def colloscope(request,transpose,id_classe):
    """Renvoie la vue de la page de gestion du colloscope de la classe dont l'id est id_classe"""
    semaines=list(Semaine.objects.all())
    try:
        semin,semax=semaines[0],semaines[-1]
    except Exception:
        raise Http404
    if transpose == "0" and "transpose" in request.session and request.session["transpose"] is True:
        transpose = "1" 
    return colloscope2(request,transpose,id_classe,semin.pk,semax.pk)


@user_passes_test(is_colleur, login_url='accueil')
def colloscope2(request,transpose,id_classe,id_semin,id_semax):
    """Renvoie la vue de la page de gestion du colloscope de la classe dont l'id est id_classe,
    dont les semaines sont entre la semaine d'id id_semin et celle d'id id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    isprof = modifcolloscope(request.user.colleur,classe)
    if classe not in request.user.colleur.classes.all():
        raise Http404
    return mixtecolloscope(request,classe,semin,semax,isprof,int(transpose))

@user_passes_test(is_colleur, login_url='accueil')
def colloscopeModif(request,id_classe,id_semin,id_semax,creneaumodif=None):
    """Renvoie la vue de la page de modification du colloscope de la classe dont l'id est id_classe,
    dont les semaines sont entre la semaine d'id id_semin et celle d'id id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    if not modifcolloscope(request.user.colleur,classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixtecolloscopemodif(request,classe,semin,semax,creneaumodif)

@user_passes_test(is_colleur, login_url='accueil')
def colloscopeImport(request,id_classe):
    """Renvoie la vue de la page d'import' du colloscope de la classe dont l'id est id_classe"""
    classe=get_object_or_404(Classe,pk=id_classe)
    if not modifcolloscope(request.user.colleur,classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixteColloscopeImport(request,classe)
    
@user_passes_test(is_colleur, login_url='accueil')
def creneauSuppr(request,id_creneau,id_semin,id_semax):
    """Essaie de supprimer le créneau dont l'id est id_creneau puis redirige vers la page de modification du colloscope
    dont les semaines sont entre la semaine d'id id_semin et celle d'id id_semax"""
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixtecreneausuppr(request,creneau,id_semin,id_semax)

@user_passes_test(is_colleur, login_url='accueil')
def creneauModif(request,id_creneau,id_semin,id_semax):
    """Renvoie la vue de la page de modification du creneau dont l'id est id_creneau"""
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe):
        return HttpResponseForbidden("Accès non autorisé")
    return colloscopeModif(request,creneau.classe.pk,id_semin,id_semax,creneaumodif=creneau)

@user_passes_test(is_colleur, login_url='accueil')
def creneauDupli(request,id_creneau,id_semin,id_semax):
    """Renvoie la vue de la page de duplication du creneau dont l'id est id_creneau"""
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixtecreneaudupli(request.user,creneau,id_semin,id_semax)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxcompat(request,id_classe):
    """Renvoie une chaîne de caractères récapitulant les incompatibilités du colloscope de la classe dont l'id est id_classe"""
    classe=get_object_or_404(Classe,pk=id_classe)
    if classe not in request.user.colleur.classes.all():
        raise Http404
    return mixteajaxcompat(classe)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxmajcolleur(request, id_matiere, id_classe):
    """Renvoie la liste des colleurs de la classe dont l'id est id_classe et de la matière dont l'id est id_matiere, au format json"""
    classe=get_object_or_404(Classe,pk=id_classe)
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    if not modifcolloscope(request.user.colleur,classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxmajcolleur(matiere,classe)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxcolloscope(request, id_matiere, id_colleur, id_groupe, numero_semaine, id_creneau):
    """Ajoute la colle propre au quintuplet (matière,colleur,groupe,semaine,créneau) et renvoie le username du colleur
    en effaçant au préalable toute colle déjà existante sur ce couple créneau/semaine"""
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    colleur=get_object_or_404(Colleur,pk=id_colleur)
    groupe=get_object_or_404(Groupe,pk=id_groupe)
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe) or matiere not in colleur.matieres.all() or matiere not in creneau.classe.matieres.all():
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxcolloscope(matiere,colleur,groupe,semaine,creneau)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxcolloscopeeleve(request, id_matiere, id_colleur, id_eleve, numero_semaine, id_creneau, login):
    """Ajoute la colle propre au quintuplet (matière,colleur,eleve,semaine,créneau) et renvoie le login du colleur
    en effaçant au préalable toute colle déjà existante sur ce couple créneau/semaine"""
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    colleur=get_object_or_404(Colleur,pk=id_colleur)
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe) or matiere not in colleur.matieres.all() or matiere not in creneau.classe.matieres.all():
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxcolloscopeeleve(matiere,colleur, id_eleve,semaine,creneau,login)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxcolloscopeeffacer(request, numero_semaine, id_creneau):
    """Efface la colle sur le créneau dont l'id est id_creneau et la semaine dont le numéro est numero_semaine
    puis renvoie la chaine de caractères "efface" """
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe):
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxcolloscopeeffacer(semaine,creneau)

@user_passes_test(is_colleur, login_url='accueil')
def ajaxcolloscopemulti(request, id_matiere, id_colleur, id_groupe, id_eleve, numero_semaine, id_creneau, duree, frequence, permutation):
    """Compte le nombre de colles présente sur les couples créneau/semaine sur le créneau dont l'id est id_creneau
    et les semaines dont le numéro est compris entre celui de la semaine d'id id_semaine et ce dernier + duree
    et dont le numéro est congru à celui de la semaine d'id id_semaine modulo frequence
    S'il n'y en a aucune, ajoute les colles sur les couples créneau/semaine précédents, avec le colleur dont l'id est id_colleur
    le groupe démarre au groupe dont l'id est id_groupe puis va de permutation en permutation, et la matière dont l'id est id_matière"""
    if id_matiere != "-1": # si on n'efface pas des colles
        matiere=get_object_or_404(Matiere,pk=id_matiere)
        colleur=get_object_or_404(Colleur,pk=id_colleur)
    else:
        matiere = -1
        colleur = 0
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe) or matiere !=-1 and (matiere not in colleur.matieres.all() or matiere not in creneau.classe.matieres.all()):
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxcolloscopemulti(matiere,colleur,id_groupe,id_eleve,semaine,creneau,duree, frequence, permutation)
    
@user_passes_test(is_colleur, login_url='accueil')
def ajaxcolloscopemulticonfirm(request, id_matiere, id_colleur, id_groupe, id_eleve, numero_semaine, id_creneau, duree, frequence, permutation):
    """ajoute les colles sur les couples créneau/semaine sur le créneau dont l'id est id_creneau
    et les semaines dont le numéro est compris entre celui de la semaine d'id id_semaine et ce dernier + duree
    et dont le numéro est congru à celui de la semaine d'id id_semaine modulo frequence, avec le colleur dont l'id est id_colleur
    le groupe démarre au groupe dont l'id est id_groupe puis va de permutation en permutation, et la matière dont l'id est id_matière"""
    if id_matiere != "-1": # si on n'efface pas des colles
        matiere=get_object_or_404(Matiere,pk=id_matiere)
        colleur=get_object_or_404(Colleur,pk=id_colleur)
    else:
        matiere = -1
        colleur = 0
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    if not modifcolloscope(request.user.colleur,creneau.classe) or matiere != -1 and (matiere not in colleur.matieres.all() or matiere not in creneau.classe.matieres.all()):
        return HttpResponseForbidden("Accès non autorisé")
    return mixteajaxcolloscopemulticonfirm(matiere,colleur,id_groupe,id_eleve,semaine,creneau,duree, frequence, permutation)

@user_passes_test(is_colleur, login_url='accueil')
def agenda(request):
    """Agenda du colleur (colloscope et planches) avec saisie rapide des notes (colleur/agenda.py)."""
    creneaux = agenda_creneaux(request.user.colleur)
    # colonne Programme masquée si aucune ligne n'a de programme (titre, fichier ou détail)
    avec_programmes = any(c.ligne.get(cle) for c in creneaux for cle in ('titre', 'fichier', 'detail'))
    return render(request, "colleur/agenda.html", {'creneaux': creneaux, 'avec_programmes': avec_programmes})


@user_passes_test(is_colleur, login_url='accueil')
@require_POST
def agendaNoter(request):
    """Saisie rapide des notes d'une colle depuis l'agenda (htmx : renvoie la cellule des notes)."""
    colleur = request.user.colleur
    creneau = agenda_creneau(colleur, request.POST.get('creneau', ''))
    if creneau is None:
        raise Http404
    valeurs = {cle: request.POST.get('note-{}'.format(cle), '') for cle, _ in creneau.places}
    if _saisie_vide(request, valeurs):
        return HttpResponse(status=204)
    try:
        declaration = agenda_noter(colleur, creneau, valeurs)
        _message_saisie_rapide(request, declaration)
        creneau = agenda_actualiser(colleur, creneau)
        valeurs = {}
    except ValidationError as erreur:
        for message in erreur.messages:
            messages.error(request, message)
    if not est_htmx(request):
        return redirect('agenda_colleur')
    return render(request, 'colleur/partials/agenda_notes.html', {'creneau': creneau, 'valeurs': valeurs})

@user_passes_test(is_colleur, login_url='accueil')
def colleNote(request,id_colles):
    """Récupère la colle dont l'id est id_colle puis redirige vers la page de notation des groupes sur la colle concernée"""
    colles=list(Colle.objects.filter(pk__in=id_colles.split(","),colleur=request.user.colleur,matiere__in=request.user.colleur.matieres.all())) # on récupère la colle ou les colles
    if not colles:
        raise Http404
    groupes = [colle.groupe for colle in colles]
    colle = colles[0]
    _memoriser_matiere(request, colles[0].matiere.pk) # on met à jour la matière courante
    semestre2 = Config.objects.get_config().semestre2
    semaine = colle.semaine.numero
    classe = colle.creneau.classe
    if classe.semestres and semaine >= semestre2:
        eleves = Eleve.objects.filter(groupe2__in = groupes)
    else:
        eleves = Eleve.objects.filter(groupe__in = groupes)
    if classe.semestres and semaine >= semestre2 and colle.matiere in (classe.option1,classe.option2):
        eleves = eleves.filter(option = colle.matiere)
    elif colles[0].matiere.lv == 1:
        eleves = eleves.filter(lv1 = colle.matiere)
    elif colles[0].matiere.lv == 2:
        eleves = eleves.filter(lv2 = colle.matiere)
    eleves = ",".join([str(x.pk) for x in eleves[:3]])
    return redirect(_adresse_declaration(classe.pk, semaine=semaine, jour=colle.creneau.jour, heure=colle.creneau.heure,
                                         groupe=colle.groupe_id if len(groupes) == 1 else None, eleves=eleves))

@user_passes_test(is_colleur, login_url='accueil')
def plancheNote(request,id_planche):
    """Récupère la planche dont l'id est id_planche puis redirige vers la page de notation de l'élève sur la planche concernée"""
    planche=get_object_or_404(Planche,pk=id_planche,colleur=request.user.colleur,matiere__in=request.user.colleur.matieres.all())
    _memoriser_matiere(request, planche.matiere.pk) # on met à jour la matière courante
    return redirect(_adresse_declaration(planche.eleve.classe.pk, semaine=planche.semaine.numero, jour=planche.jour,
                                         heure=planche.heure, eleves=planche.eleve.pk))

@user_passes_test(is_colleur, login_url='accueil')
def colleNoteEleve(request,id_colle):
    """Récupère la colle dont l'id est id_colle puis redirige vers la page de notation de l'élève sur la colle concernée"""
    colle=get_object_or_404(Colle,pk=id_colle,colleur=request.user.colleur,matiere__in=request.user.colleur.matieres.all())
    _memoriser_matiere(request, colle.matiere.pk) # on met à jour la matière courante
    return redirect(_adresse_declaration(colle.creneau.classe.pk, semaine=colle.semaine.numero, jour=colle.creneau.jour,
                                         heure=colle.creneau.heure, eleves=colle.eleve.pk if colle.eleve else "0"))
    
@user_passes_test(is_colleur, login_url='accueil')
def decompte(request):
    """Renvoie la vue de la page du décompte des colles"""
    colleur=request.user.colleur
    matieres=colleur.matieres.annotate(inom = Lower('nom')).order_by('inom').values_list('inom',flat=True).distinct()
    classes=colleur.classes.all()
    listematieres=[]
    nom_decompte = afficheur_noms()  # regroupement sur le nom en minuscules, affiché tel que saisi
    lastpkramassage = Ramassage.objects.aggregate(pkmax = Max('pk'))['pkmax']
    if lastpkramassage is None:
        lastpkramassage = 0
    for matiere in matieres:
        listemois = Note.objects.filter(colleur=colleur,matiere__nom__iexact=matiere).dates('date_colle','month').distinct()
        listeclasses=[]
        for classe in classes:
            # classe où le colleur n'a pas cette matière : ligne masquée, sauf s'il y a des heures
            # (notes d'une matière retirée depuis de la classe)
            enseignee = classe.matieres.filter(nom__iexact=matiere).exists()
            nbcolles=[]
            for mois in listemois:
                nbcolles.append((Note.objects.filter(colleur=colleur,matiere__nom__iexact=matiere,classe=classe,date_colle__month=mois.month,date_colle__year=mois.year).aggregate(temps=Sum('matiere__temps'))['temps'],
                Decompte.objects.filter(ramassage = lastpkramassage, colleur = colleur, matiere__nom__iexact=matiere, classe = classe, mois = mois.year*12 + mois.month - 1).aggregate(temps=Sum('temps'))['temps']))
            total=Note.objects.filter(colleur=colleur,matiere__nom__iexact=matiere,classe=classe).aggregate(temps=Sum('matiere__temps'))
            totalramassage = Decompte.objects.filter(ramassage = lastpkramassage, colleur = colleur, matiere__nom__iexact = matiere, classe = classe).aggregate(temps=Sum('temps'))
            if enseignee or total['temps'] or totalramassage['temps']:
                listeclasses.append((classe,nbcolles,total,totalramassage))
        if listeclasses:
            listematieres.append((nom_decompte(matiere),listeclasses,listemois))
        listematieres.sort(key=lambda x:x[0].lower())
    ramassages = Ramassage.objects.values('pk','moisFin')
    return render(request,"colleur/decompte.html",{'listematieres':listematieres, 'ramassages':ramassages})

@user_passes_test(is_colleur, login_url='accueil')
def ramassage(request,id_ramassage):
    ramassage = get_object_or_404(Ramassage, pk=id_ramassage)
    return mixteRamassagePdfParColleur(ramassage, False, False, colleur = request.user.colleur)

@user_passes_test(is_colleur, login_url='accueil')
def colloscopePdf(request,id_classe,id_semin,id_semax):
    """Renvoie le fichier PDF du colloscope de la classe dont l'id est id_classe, entre les semaines d'id id_semin et id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    if classe not in request.user.colleur.classes.all():
        raise Http404
    return Pdf(classe,semin,semax)

@user_passes_test(is_colleur, login_url='accueil')
def colloscopeCsv(request,id_classe,id_semin,id_semax):
    """Renvoie le fichier CSV du colloscope de la classe dont l'id est id_classe, entre les semaines d'id id_semin et id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    if classe not in request.user.colleur.classes.all():
        raise Http404
    return mixteCSV(request,classe,semin,semax)

@user_passes_test(is_colleur, login_url='accueil')
def eleves(request, id_classe):
    """Page « Élèves » du professeur principal (et des collègues à qui il le permet, page « Mon
    compte » : Prof.voir_eleves) : résultats d'un élève de la classe dans toutes ses
    matières (accueil.resultats.resultats_eleve : notes par semaine, moyenne, rang dans la classe),
    sur une période. Bande d'options en GET (élève, période) ; htmx : seuls les résultats sont
    rechargés. Sans élève dans l'adresse : le dernier consulté (session), sinon le premier."""
    classe = get_object_or_404(Classe, pk=id_classe)
    if not request.user.colleur.peut_voir_eleves(classe):
        return HttpResponseForbidden("Accès non autorisé")
    filtres, premiere, derniere = periode_par_defaut(request.GET)
    form = FiltreElevesForm(classe, filtres)
    liste = form.fields['eleve'].queryset
    defaut = liste.filter(pk=request.session.get('eleve')).first() or liste.first()
    if not filtres.get('eleve') and defaut:
        filtres['eleve'] = defaut.pk
        form = FiltreElevesForm(classe, filtres)
    form.is_valid()  # un filtre invalide est ignoré (message dans les résultats), les autres s'appliquent
    donnees = form.cleaned_data
    eleve = donnees.get('eleve') or defaut
    semin, semax = donnees.get('semin') or None, donnees.get('semax') or None
    resultats = None
    if eleve:
        request.session['eleve'] = eleve.pk
        resultats = resultats_eleve(eleve, semin, semax)
        # même nom (durées différentes) : durée précisée
        for ligne, libelle in zip(resultats.lignes, libelles_matieres([l.matiere for l in resultats.lignes])):
            ligne.libelle = libelle
    periode = {'du': semin.numero if semin else '', 'au': semax.numero if semax else ''}
    contexte = {
        'classe': classe, 'form': form, 'eleve': eleve, 'resultats': resultats, 'semin': semin, 'semax': semax,
        'toute_annee': semin == premiere and semax == derniere,
        'semaines': donnees_semaines(),
        'url_page': reverse('eleves_colleur', args=[classe.pk]),
        # exports (partials/eleves_exports.html) : l'élève affiché, ou la synthèse de la classe
        'parametres_eleve': urlencode(dict(periode, eleve=eleve.pk)) if eleve else '',
        'parametres_classe': urlencode(periode),
        'partiel': est_htmx(request) and not request.headers.get('HX-History-Restore-Request'),
    }
    return rendre(request, 'colleur/eleves.html', contexte, fragment='colleur/partials/eleves_resultats.html')


@user_passes_test(is_colleur, login_url='accueil')
def elevesExport(request, id_classe, quoi, format_):
    """Fichier CSV ou Excel de la page « Élèves » (mêmes droits) sur la période de l'adresse :
    résultats de l'élève `eleve` (quoi = "eleve"), ou synthèse de la classe (quoi = "classe") :
    moyenne et rang de chaque élève dans chaque matière."""
    classe = get_object_or_404(Classe, pk=id_classe)
    if not request.user.colleur.peut_voir_eleves(classe):
        return HttpResponseForbidden("Accès non autorisé")
    filtres, _, _ = periode_par_defaut(request.GET)
    form = FiltreElevesForm(classe, filtres)
    form.is_valid()  # période invalide : ignorée, comme sur la page
    semin, semax = form.cleaned_data.get('semin') or None, form.cleaned_data.get('semax') or None
    if quoi == 'classe':
        return exporter_synthese(format_, classe, semin, semax)
    eleve = form.cleaned_data.get('eleve')
    if eleve is None:
        raise Http404
    return exporter_eleve(format_, eleve, semin, semax)

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ectsmatieres(request,id_classe):
    """Renvoie la vue de la page de gestion des matières ects de la classe"""
    classe = get_object_or_404(Classe,pk=id_classe)
    if not is_profprincipal(request.user,classe):
        return redirect('ects_notes',classe.pk)
    matieresECTS = MatiereECTS.objects.filter(classe=classe).prefetch_related('profs').order_by('nom','precision')
    newMatiere = MatiereECTS(classe=classe)
    form = MatiereECTSForm(request.POST or None,instance=newMatiere)
    form.fields['profs'].queryset=Colleur.objects.filter(classes=classe,colleurprof__classe=classe).order_by('user__last_name','user__first_name')
    if form.is_valid():
        form.save()
        return redirect('ects_matieres',classe.pk)
    return render(request,'mixte/ectsmatieres.html',{'classe':classe,'matieresECTS':matieresECTS,'form':form})

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ectsmatieremodif(request,id_matiere):
    """Renvoie la vue de la page de modification des matières ects de la classe"""
    matiere = get_object_or_404(MatiereECTS,pk=id_matiere)
    if not is_profprincipal(request.user,matiere.classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = MatiereECTSForm(request.POST or None,instance=matiere)
    form.fields['profs'].queryset=Colleur.objects.filter(classes=matiere.classe,colleurprof__classe=matiere.classe).order_by('user__last_name','user__first_name')
    if form.is_valid():
        form.save()
        return redirect('ects_matieres',matiere.classe.pk)
    return render(request,'mixte/ectsmatieremodif.html',{'matiere':matiere,'form':form})

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ectsmatieresuppr(request,id_matiere):
    """Supprime la matière ects dont l'id est id_matiere puis renvoie la page des matières ECTS"""
    matiere = get_object_or_404(MatiereECTS,pk=id_matiere)
    if not is_profprincipal(request.user,matiere.classe):
        return HttpResponseForbidden("Accès non autorisé")
    if not is_profprincipal(request.user,matiere.classe):
        return HttpResponseForbidden("Accès non autorisé")
    try:
        matiere.delete()
    except Exception:
        messages.error(request,"Impossible de l'effacer (des élèves y ont des notes)")
    return redirect('ects_matieres',matiere.classe.pk)

@user_passes_test(is_colleur_ects, login_url='accueil')
def ectsnotes(request,id_classe):
    """Renvoie la vue de la page de gestion des notes ects de la classe"""
    classe = get_object_or_404(Classe,pk=id_classe)
    pp = is_profprincipal(request.user,classe)
    matieres = MatiereECTS.objects.filter(classe=classe,profs=request.user.colleur).order_by('nom','precision')
    if not matieres.exists() and not pp:
        return HttpResponseForbidden("Vous n'êtes pas habilité à attribuer des crédits ECTS aux élèves de cette classe")
    listNotes = list("ABCDEF")
    listeNotes = NoteECTS.objects.note(classe,matieres)
    form = SelectEleveForm(classe,request.POST or None)
    if form.is_valid():
        if 'global' in request.POST:
            return redirect('ects_noteglobale_modif',classe.pk,classe.annee,"-".join([str(eleve.pk) for eleve in form.cleaned_data['eleve']]))
        if 'global2' in request.POST:
            return redirect('ects_noteglobale_modif',classe.pk,1,"-".join([str(eleve.pk) for eleve in form.cleaned_data['eleve']]))
        if 'global3' in request.POST:
            return redirect('ects_noteglobale_modif',classe.pk,3,"-".join([str(eleve.pk) for eleve in form.cleaned_data['eleve']]))
        for matiere in matieres:
            if str(matiere.pk) in request.POST:
                return redirect('ects_notes_modif',matiere.pk,"-".join([str(eleve.pk) for eleve in form.cleaned_data['eleve']]))
    nbsemestres=[]
    for matiere in matieres:
        nbsemestres.append(int(matiere.semestre1 is not None)+int(matiere.semestre2 is not None))
    return render(request,'colleur/ectsnotes.html',{'modif':is_colleur_modif_ects(request.user),'annee2': classe.annee == 2,'pp':pp,'classe':classe,'matieres':matieres,'listeNotes':listeNotes,'listNotes':listNotes,'form':form,'nbsemestres':nbsemestres})

@user_passes_test(is_colleur_ects, login_url='accueil')
def ectsnotesmodif(request,id_matiere,chaine_eleves):
    """Renvoie la vue de la page de modification des notes ECTS des élèves sélectionnés, dont l'id fait partie de chaine_eleves, dans la matiere dont l"id est id_matiere"""
    matiere = get_object_or_404(MatiereECTS,pk=id_matiere,profs=request.user.colleur)
    listeEleves = Eleve.objects.filter(pk__in=[int(i) for i in chaine_eleves.split("-")],classe=matiere.classe).order_by('user__last_name','user__first_name').select_related('user')
    NoteEleveformset = formset_factory(NoteEleveForm,extra=0,max_num=listeEleves.count(),formset=NoteEleveFormSet)
    if request.method == 'POST':
        formset = NoteEleveformset(listeEleves,matiere,request.POST)
        if formset.is_valid():
            formset.save()
            return redirect('ects_notes',matiere.classe.pk)
    else:
        initial = NoteECTS.objects.noteEleves(matiere,listeEleves)
        formset = NoteEleveformset(listeEleves,matiere,initial=initial)
    nbsemestres = 1+int(matiere.semestre1 is not None)+int(matiere.semestre2 is not None)
    return render(request,'colleur/ectsnotesmodif.html',{'modif':is_colleur_modif_ects(request.user),'formset':formset,'matiere':matiere,'nbsemestres':nbsemestres})

@user_passes_test(is_colleur_ects, login_url='accueil')
def ectsnoteglobalemodif(request,id_classe,annee,chaine_eleves):
    """Renvoie la vue de la page de modification de la note globale ECTS des élèves sélectionnés, dont l'id fait partie de chaine_eleves, dans la classe indiquée et pour l'année indiquée"""
    classe = get_object_or_404(Classe,pk=id_classe)
    annee = int(annee)
    if not is_profprincipal(request.user,classe):
        return HttpResponseForbidden("Accès non autorisé")
    listeEleves = Eleve.objects.filter(pk__in=[int(i) for i in chaine_eleves.split("-")],classe=classe)
    if annee == 3:
        listeEleves = listeEleves.filter(cube = True)
    listeEleves = listeEleves.order_by('user__last_name','user__first_name').select_related('user')
    NoteGlobaleEleveformset = formset_factory(NoteGlobaleEleveForm,extra=0,max_num=listeEleves.count(),formset=NoteGlobaleEleveFormSet)
    if request.method == 'POST':
        formset = NoteGlobaleEleveformset(annee,listeEleves,request.POST)
        if formset.is_valid():
            formset.save()
            return redirect('ects_notes',classe.pk)
    else:
        initial = NoteGlobaleECTS.objects.noteEleves(classe,annee,listeEleves)
        formset = NoteGlobaleEleveformset(annee,listeEleves,initial=initial)
    return render(request,'colleur/ectsnoteglobalemodif.html',{'modif':is_colleur_modif_ects(request.user),'formset':formset,"annee": annee, 'classe': classe})

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ectscredits(request,id_classe,form=None):
    classe =get_object_or_404(Classe,pk=id_classe)
    if not is_profprincipal(request.user,classe):
        return HttpResponseForbidden("Accès non autorisé")
    eleves = Eleve.objects.filter(classe=classe).order_by('user__last_name','user__first_name')
    if form is None:
        form=ECTSForm(classe,request.POST or None)
    credits,total = NoteECTS.objects.credits(classe)        
    return render(request,'mixte/ectscredits.html',{'classe':classe,'credits':credits,'form':form,'total':total,"nbeleves":eleves.order_by().count()})

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ficheectspdf(request,id_eleve):
    eleve = get_object_or_404(Eleve,pk=id_eleve)
    if not is_profprincipal(request.user,eleve.classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = ECTSForm(eleve.classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return creditsects(form,eleve,eleve.classe)
        else:
            return ectscredits(request,eleve.classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def attestationectspdf(request,id_eleve):
    eleve = get_object_or_404(Eleve,pk=id_eleve)
    if not is_profprincipal(request.user,eleve.classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = ECTSForm(eleve.classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return attestationects(form,eleve,eleve.classe)
        else:
            return ectscredits(request,eleve.classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def ficheectsclassepdf(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    if not is_profprincipal(request.user,classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return creditsects(form,None,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def attestationectsclassepdf(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    if not is_profprincipal(request.user,classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return attestationects(form,None,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_colleur_modif_ects, login_url='accueil')
def publipostageects(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    if not is_profprincipal(request.user,classe):
        return HttpResponseForbidden("Accès non autorisé")
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return publipostage(form,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_colleur, login_url='accueil')
def devoirs(request,id_classe):
    """renvoie la page des devoirs de la classe dont l'id est id_classe, dans la matière courante du professeur"""
    classe=get_object_or_404(Classe,pk=id_classe)
    colleur=request.user.colleur
    matiere=get_object_or_404(Matiere,pk=request.session['matiere'],colleur=colleur)
    if not is_prof(request.user,matiere,classe):
        raise Http404
    devoirs=Devoir.objects.filter(classe=classe,matiere=matiere).order_by('-a_rendre_jour','-a_rendre_heure')
    devoir = Devoir(classe=classe,matiere=matiere)
    form = DevoirForm(matiere, classe, request.POST or None,request.FILES or None,instance=devoir)
    if form.is_valid():
        form.save()
        return redirect('colleur_devoirs',classe.pk)
    return render(request,"colleur/devoirs.html", {'matiere':matiere , 'form':form, 'devoirs':devoirs})

@user_passes_test(is_colleur, login_url='accueil')
def devoir(request, id_devoir):
    """Renvoie la vue de la page du devoir dont l'id est id_devoir, pour consuler/rendre les copies"""
    devoir=get_object_or_404(Devoir,pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    copies = Devoir.objects.devoirsrendus(devoir)
    return render(request, "colleur/devoir.html", {'devoir': devoir ,'copies': copies})

@user_passes_test(is_colleur, login_url='accueil')
def devoirModif(request,id_devoir):
    """Renvoie la vue de la page de modification du devoir dont l'id est id_devoir"""
    devoir=get_object_or_404(Devoir,pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    form=DevoirForm(devoir.matiere, devoir.classe, request.POST or None,request.FILES or None, instance=devoir)
    oldfile=os.path.join(MEDIA_ROOT,devoir.fichier.name) if devoir.fichier else False
    oldfilecorrige=os.path.join(MEDIA_ROOT,devoir.corrige.name) if devoir.corrige else False
    if form.is_valid():
        if (request.FILES and 'fichier' in request.FILES or form.cleaned_data['fichier'] is False) and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
        if (request.FILES and 'corrige' in request.FILES or form.cleaned_data['corrige'] is False) and oldfilecorrige:
            if os.path.isfile(oldfilecorrige):
                os.remove(oldfilecorrige)
        form.save()
        return redirect('colleur_devoirs', devoir.classe.pk)
    return render(request,"colleur/devoirModif.html",{'devoir':devoir,'form':form})


@user_passes_test(is_colleur, login_url='accueil')
def devoirSuppr(request,id_devoir):
    """Essaie de supprimer le devoir dont l'id est id_devoir puis redirige vers la page de gestion des devoirs"""
    devoir=get_object_or_404(Devoir,pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    try:
        devoir.delete()
    except Exception:
        messages.error(request, "impossible d'effacer le devoir car certains élèves ont déposé leur copie")
    return redirect('colleur_devoirs', devoir.classe.pk)

@user_passes_test(is_colleur, login_url='accueil')
def depotCopie(request, id_devoir, id_eleve):
    """envoie vers un formulaire pour deposer la copie corrigée de l'élève dont l'id est id_eleve pour le devoir dont l'id est id_devoir"""
    devoir = get_object_or_404(Devoir, pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    eleve = get_object_or_404(Eleve, pk=id_eleve, classe=devoir.classe)
    copiecorrige = DevoirCorrige.objects.filter(eleve = eleve, devoir = devoir)
    oldfile = False
    if copiecorrige.exists():
        copie = copiecorrige.first()
        oldfile=os.path.join(MEDIA_ROOT,copie.fichier.name) 
    else:
        copie = DevoirCorrige(eleve = eleve, devoir = devoir)
    form=CopieForm(request.POST or None,request.FILES or None, instance=copie)
    if form.is_valid():
        if (request.FILES or form.cleaned_data['fichier'] is False) and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
        form.save()
        return redirect("colleur_devoir", devoir.pk)
    return render(request, "colleur/renducopie.html", {'form': form, 'devoir': devoir, 'eleve':eleve})

@user_passes_test(is_colleur, login_url='accueil')
def depotCopies(request, id_devoir):
    """envoie vers un formulaire pour deposer sous forme de zip les copies corrigés de certains élèves (voire tous)"""
    devoir = get_object_or_404(Devoir, pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    form=CopiesForm(devoir, request.POST or None,request.FILES or None)
    if form.is_valid():
        form.save()
        return redirect("colleur_devoir", devoir.pk)
    return render(request, "colleur/renducopies.html", {'form': form, 'devoir': devoir})

@user_passes_test(is_colleur, login_url='accueil')
def ramasseCopies(request, id_devoir):
    """renvoie une achive zip de toutes les copies du devoir dont l'id est id_devoir"""
    devoir = get_object_or_404(Devoir,pk=id_devoir)
    if not is_prof(request.user,devoir.matiere,devoir.classe):
        raise Http404
    copies = DevoirRendu.objects.filter(devoir=devoir)
    if copies.exists():
        temp_file = BytesIO()
        with ZipFile(temp_file, 'w') as myzip:
            for copie in copies:
                if copie.fichier:
                    nomfichier = copie.fichier.url[1:].split("/")
                    nomfichier = os.path.join(MEDIA_ROOT,*nomfichier[1:])
                    myzip.write(nomfichier,os.path.basename(nomfichier))
        temp_file.seek(0)
        return FileResponse(temp_file, content_type='application/zip', filename="copies_devoir_{}_{}_{}.zip".format(devoir.numero,devoir.matiere.nom,devoir.classe.nom))
    else:
        raise Http404


@user_passes_test(is_colleur, login_url='accueil')
def td(request,id_classe):
    """renvoie la page des tds de la classe dont l'id est id_classe, dans la matière courante du professeur"""
    classe=get_object_or_404(Classe,pk=id_classe)
    colleur=request.user.colleur
    matiere=get_object_or_404(Matiere,pk=request.session['matiere'],colleur=colleur)
    if not is_prof(request.user,matiere,classe):
        raise Http404
    tds=TD.objects.filter(classe=classe,matiere=matiere).all()
    td = TD(classe=classe,matiere=matiere)
    form = TDForm(matiere, classe, request.POST or None,request.FILES or None,instance=td)
    if form.is_valid():
        form.save()
        return redirect('colleur_td',classe.pk)
    return render(request,"colleur/tds.html", {'matiere':matiere , 'form':form, 'tds':tds})

@user_passes_test(is_colleur, login_url='accueil')
def tdModif(request,id_td):
    """Renvoie la vue de la page de modification du td dont l'id est id_td"""
    td=get_object_or_404(TD,pk=id_td)
    if not is_prof(request.user,td.matiere,td.classe):
        raise Http404
    form=TDForm(td.matiere, td.classe, request.POST or None,request.FILES or None, instance=td)
    oldfile=os.path.join(MEDIA_ROOT,td.fichier.name) if td.fichier else False
    oldfilecorrige=os.path.join(MEDIA_ROOT,td.corrige.name) if td.corrige else False
    if form.is_valid():
        if (request.FILES and 'fichier' in request.FILES or form.cleaned_data['fichier'] is False) and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
        if (request.FILES and 'corrige' in request.FILES or form.cleaned_data['corrige'] is False) and oldfilecorrige:
            if os.path.isfile(oldfilecorrige):
                os.remove(oldfilecorrige)
        form.save()
        return redirect('colleur_td', td.classe.pk)
    return render(request,"colleur/tdModif.html",{'td':td,'form':form})

@user_passes_test(is_colleur, login_url='accueil')
def tdSuppr(request,id_td):
    """Essaie de supprimer le devoir dont l'id est id_devoir puis redirige vers la page de gestion des tds"""
    td=get_object_or_404(TD,pk=id_td)
    if not is_prof(request.user,td.matiere,td.classe):
        raise Http404
    td.delete()
    return redirect('colleur_td', td.classe.pk)

@user_passes_test(is_colleur, login_url='accueil')
def cours(request,id_classe):
    """renvoie la page des cours de la classe dont l'id est id_classe, dans la matière courante du professeur"""
    classe=get_object_or_404(Classe,pk=id_classe)
    colleur=request.user.colleur
    matiere=get_object_or_404(Matiere,pk=request.session['matiere'],colleur=colleur)
    if not is_prof(request.user,matiere,classe):
        raise Http404
    cours=Cours.objects.filter(classe=classe,matiere=matiere).all()
    cour = Cours(classe=classe,matiere=matiere)
    form = CoursForm(matiere, classe, request.POST or None,request.FILES or None,instance=cour)
    if form.is_valid():
        form.save()
        return redirect('colleur_cours',classe.pk)
    return render(request,"colleur/cours.html", {'matiere':matiere , 'form':form, 'cours':cours})

@user_passes_test(is_colleur, login_url='accueil')
def coursModif(request,id_cours):
    """Renvoie la vue de la page de modification du cours dont l'id est id_cours"""
    cours=get_object_or_404(Cours,pk=id_cours)
    if not is_prof(request.user,cours.matiere,cours.classe):
        raise Http404
    form=CoursForm(cours.matiere, cours.classe, request.POST or None,request.FILES or None, instance=cours)
    oldfile=os.path.join(MEDIA_ROOT,cours.fichier.name) if cours.fichier else False
    if form.is_valid():
        if (request.FILES and 'fichier' in request.FILES or form.cleaned_data['fichier'] is False) and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
        form.save()
        return redirect('colleur_cours', cours.classe.pk)
    return render(request,"colleur/coursModif.html",{'cours':cours,'form':form})

@user_passes_test(is_colleur, login_url='accueil')
def coursSuppr(request,id_cours):
    """Essaie de supprimer le cours dont l'id est id_cours puis redirige vers la page de gestion des cours"""
    cours=get_object_or_404(Cours,pk=id_cours)
    if not is_prof(request.user,cours.matiere,cours.classe):
        raise Http404
    cours.delete()
    return redirect('colleur_cours', cours.classe.pk)

@user_passes_test(is_colleur, login_url='accueil')
def autre(request,id_classe):
    """renvoie la page des documents de la classe dont l'id est id_classe, dans la matière courante du professeur"""
    classe=get_object_or_404(Classe,pk=id_classe)
    colleur=request.user.colleur
    matiere=get_object_or_404(Matiere,pk=request.session['matiere'],colleur=colleur)
    if not is_prof(request.user,matiere,classe):
        raise Http404
    docs=Document.objects.filter(classe=classe,matiere=matiere).all()
    doc = Document(classe=classe,matiere=matiere)
    form = DocumentForm(matiere, classe, request.POST or None,request.FILES or None,instance=doc)
    if form.is_valid():
        form.save()
        return redirect('colleur_autre',classe.pk)
    return render(request,"colleur/autre.html", {'matiere':matiere , 'form':form, 'docs':docs})

@user_passes_test(is_colleur, login_url='accueil')
def autreModif(request,id_doc):
    """Renvoie la vue de la page de modification du document dont l'id est id_doc"""
    doc=get_object_or_404(Document,pk=id_doc)
    if not is_prof(request.user,doc.matiere,doc.classe):
        raise Http404
    form=DocumentForm(doc.matiere, doc.classe, request.POST or None,request.FILES or None, instance=doc)
    oldfile=os.path.join(MEDIA_ROOT,doc.fichier.name) if doc.fichier else False
    if form.is_valid():
        if (request.FILES and 'fichier' in request.FILES or form.cleaned_data['fichier'] is False) and oldfile:
            if os.path.isfile(oldfile):
                os.remove(oldfile)
        form.save()
        return redirect('colleur_autre', doc.classe.pk)
    return render(request,"colleur/autreModif.html",{'doc':doc,'form':form})

@user_passes_test(is_colleur, login_url='accueil')
def autreSuppr(request,id_doc):
    """Essaie de supprimer le document dont l'id est id_doc puis redirige vers la page de gestion des documents"""
    doc=get_object_or_404(Document,pk=id_doc)
    if not is_prof(request.user,doc.matiere,doc.classe):
        raise Http404
    doc.delete()
    return redirect('colleur_autre', doc.classe.pk)

@user_passes_test(is_colleur, login_url='accueil')
def planches(request):
    """renvoie la page récapitulative des planches dans la matière dont l'id st id_matiere"""
    matiere = get_object_or_404(Matiere,pk=request.session['matiere'],planche=True,colleur=request.user.colleur)
    planches = Planche.objects.filter(colleur=request.user.colleur,matiere=matiere)
    form = SelectPlancheForm(matiere,request.user.colleur,request.POST or None)
    if form.is_valid():
        if 'supprimer' in request.POST:
            for planche in form.cleaned_data['planche']:
                planche.delete()
            return redirect('colleur_planches')
        if 'vider' in request.POST:
            for planche in form.cleaned_data['planche']:
                planche.eleve = None
                planche.commentaire = None
                planche.save()
            return redirect('colleur_planches')
        if 'changesalle' in request.POST:
            for planche in form.cleaned_data['planche']:
                planche.salle = form.cleaned_data['salle']
                planche.save()
            return redirect('colleur_planches')
    return render(request,"colleur/planches.html",{"matiere":matiere,"jours":['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi'],'planches':planches,'form':form})

@user_passes_test(is_colleur, login_url='accueil')
def plancheAjout(request):
    """renvoie la page d'ajout de planches individuelles"""
    matiere = get_object_or_404(Matiere,pk=request.session['matiere'],planche=True,colleur=request.user.colleur)
    planche = Planche(colleur=request.user.colleur,matiere=matiere)
    form=PlancheForm(matiere,request.user.colleur,request.POST or None,instance=planche)
    if form.is_valid():
        form.save()
        return redirect('colleur_planches')
    return render(request,"colleur/plancheajout.html",{"form":form,"matiere":matiere,"modif":False})

@user_passes_test(is_colleur, login_url='accueil')
def plancheModif(request, id_planche):
    """renvoie la page de modification de planches individuelle"""
    matiere = get_object_or_404(Matiere,pk=request.session['matiere'],planche=True,colleur=request.user.colleur)
    planche = get_object_or_404(Planche,pk=id_planche,colleur=request.user.colleur)
    form=PlancheForm(matiere,request.user.colleur,request.POST or None,instance=planche)
    if form.is_valid():
        form.save()
        return redirect('colleur_planches')
    return render(request,"colleur/plancheajout.html",{"form":form,"matiere":matiere,"modif":True})

@user_passes_test(is_colleur, login_url='accueil')
def plancheSuppr(request,id_planche):
    """supprime la planche dont l'id est id_planche"""
    planche = get_object_or_404(Planche,pk=id_planche,colleur=request.user.colleur)
    planche.delete()
    return redirect('colleur_planches')

@user_passes_test(is_colleur, login_url='accueil')
def plancheVide(request,id_planche):
    """vide la planche dont l'id est id_planche (elève l'élève qui y est inscrit)"""
    planche = get_object_or_404(Planche,pk=id_planche,colleur=request.user.colleur)
    planche.eleve = None
    planche.commentaire = None
    planche.save()
    return redirect('colleur_planches')

@user_passes_test(is_colleur, login_url='accueil')
def planchesAjout(request):
    """renvoie la page d'ajout de multiples planches consécutives"""
    matiere = get_object_or_404(Matiere,pk=request.session['matiere'],planche=True,colleur=request.user.colleur)
    planches = Planche.objects.filter(colleur=request.user.colleur,matiere=matiere)
    planche = Planche(colleur=request.user.colleur,matiere=matiere)
    form=MultiPlancheForm(matiere,request.user.colleur,request.POST or None,instance=planche)
    if form.is_valid():
        form.save()
        return redirect('colleur_planches')
    return render(request,"colleur/planchesajout.html",{"form":form,"matiere":matiere})

@user_passes_test(is_colleur, login_url='accueil')
def profPlanches(request):
    """renvoie la page des planches des autres colleurs de la même matières dans la classe où le colleur courant est professeur"""
    matiere = get_object_or_404(Matiere, pk=request.session['matiere'])
    profs = Prof.objects.filter(matiere=matiere,colleur=request.user.colleur).order_by('classe__nom')
    if 'colleur' in request.session:
        colleur = get_object_or_404(Colleur,pk = request.session['colleur'],matieres=matiere)
        initial = {'colleur':colleur}
    else:
        colleur = None
        initial = {"colleur":None}
    if colleur is None:
        classes = [prof.classe for prof in profs]
    else:
        classes_colleur = set(colleur.classes.all())
        classes = [prof.classe for prof in profs if prof.classe in classes_colleur]
    planches = []
    for classe in classes:
        planchesclasses = Planche.objects.filter(classes=classe,matiere=matiere)
        if colleur is not None:
            planchesclasses = planchesclasses.filter(colleur=colleur)
        planchesclasses = planchesclasses.order_by('semaine__lundi','jour','colleur','heure')
        planches.append(planchesclasses)
    form = PlancheProfForm(matiere,classes,request.POST or None,initial=initial)
    if form.is_valid():
        if form.cleaned_data['colleur'] is None:
            if 'colleur' in request.session:
                del request.session['colleur']
        else:
            request.session['colleur'] = form.cleaned_data['colleur'].pk
        return redirect('prof_planches')
    return render(request,"colleur/profplanches.html",{'form':form, 'matiere':matiere, 'jours':['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi'], 'classesplanches':zip(classes,planches)})

@user_passes_test(is_colleur, login_url='accueil')
def majEleves(request,classes_id):
    """renvoie un fichier json des élèves des classes concernées"""
    matiere = get_object_or_404(Matiere, pk=request.session['matiere'])
    classes = classes_id.split("-")
    classes = [int(x) for x in classes]
    classes = request.user.colleur.classes.filter(matieres = matiere, pk__in = classes)
    eleves = Eleve.objects.filter(classe__in = classes).order_by("classe__nom","user__last_name","user__first_name").values("pk","classe__nom","user__first_name","user__last_name")
    return HttpResponse(json.dumps([{'pk':eleve['pk'], 'nom': "{} {} ({})".format(eleve['user__first_name'].title(), eleve['user__last_name'].upper(), eleve['classe__nom'])} for eleve in eleves]))