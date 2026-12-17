#-*- coding: utf-8 -*-
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import user_passes_test
from administrateur.forms import AdminConnexionForm, InformationForm
from colleur.forms import ECTSForm, MatiereECTSForm
from secretariat import heures as calcul_heures, ramassages
from django.contrib import messages
from secretariat.forms import RamassageForm, FiltreNotesSecretariatForm, FiltreResultatsSecretariatForm
from mixte import informations
from accueil.htmx import rendre, est_htmx
from accueil.resultats import TRI_ALPHABETIQUE, entetes_tri, resultats_classe, exporter
from accueil.exports import nom_de_fichier, reponse_csv, reponse_xlsx
from accueil.semaines import donnees_semaines, periode_par_defaut
from django.urls import reverse
from urllib.parse import urlencode
from accueil.models import Config, Note, Semaine, Matiere, Colleur, Ramassage, Classe, Eleve, Groupe, Creneau, MatiereECTS, NoteECTS, Information
from mixte import groupes
from mixte.mixte import mixtecolloscope,mixtecolloscopemodif, mixtecreneaudupli, mixtecreneausuppr, mixteajaxcompat, mixteajaxcolloscope, mixteajaxcolloscopeeleve, mixteajaxmajcolleur, mixteajaxcolloscopeeffacer, mixteajaxcolloscopemulti, mixteajaxcolloscopemulticonfirm, mixteCSV, mixteColloscopeImport
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, HttpResponseForbidden, QueryDict
from pdf.pdf import Pdf, creditsects, attestationects, publipostage
SECRETARIAT = 2

def is_secret(user):
    """Renvoie True si l'utilisateur est le secrétariat, False sinon"""
    return user.is_authenticated and user.username=="Secrétariat"

def is_secret_ects(user):
    """Renvoie True si l'utilisateur est le secrétariat et ECTS activé, False sinon"""
    return is_secret(user) and Config.objects.get_config().ects

def is_secret_modif_ects(user):
    """Renvoie True si l'utilisateur est le secrétariat et ECTS activé avec droits  de modification des matires et des coeffs, False sinon"""
    return is_secret_ects(user) and Config.objects.get_config().ects_modif&SECRETARIAT!=0

def connec(request):
    """Renvoie la vue de la page de connexion du secrétariat. Si le secrétariat est déjà connecté, redirige vers la page d'accueil du secrétariat"""
    if is_secret(request.user):
        return redirect('action_secret')
    error = False
    form = AdminConnexionForm(request.POST or None, initial={'username':"Secrétariat"})
    if form.is_valid():
        password = form.cleaned_data['password']
        user = authenticate(username="Secrétariat",password=password)
        if user:
            login(request,user)
            return redirect('action_secret')
        else:
            error = True
    form.fields['username'].widget.attrs['readonly'] = True
    return render(request,'secretariat/home.html',{'form':form,'error':error})

@user_passes_test(is_secret, login_url='login_secret')
def action(request):
    """Renvoie la vue de la page d'accueil du secrétariat"""
    return render(request,"secretariat/action.html",{'classes':Classe.objects.all()})

def _parmi(queryset, pk):
    """Objet de `queryset` dont l'identifiant est `pk` (texte ou entier), sinon None."""
    try:
        return queryset.filter(pk=int(pk)).first()
    except (TypeError, ValueError):
        return None


def _filtres_resultats(request):
    """Filtres de la page des résultats (classe, matière, période, tri), lus dans l'adresse ; à
    défaut, les derniers choix (gardés en session), sinon la première classe, sa première matière
    et toute l'année. Une matière qui n'est pas enseignée dans la classe choisie est remplacée par
    la première de la classe. Renvoie (formulaire, classe, matière, semin, semax, tri, toute l'année)."""
    filtres, premiere, derniere = periode_par_defaut(request.GET)
    session = request.session
    if not any(request.GET.get(cle, '').strip() for cle in ('du', 'au', 'annee')):
        for cle, nom in (('du', 'semin'), ('au', 'semax')):  # période mémorisée
            semaine = _parmi(Semaine.objects.all(), session.get(nom))
            if semaine:
                filtres[cle] = semaine.numero
    classes = Classe.objects.order_by('nom')
    classe = _parmi(classes, filtres.get('classe')) or _parmi(classes, session.get('classe')) or classes.first()
    matieres = classe.matieres.order_by('nom', 'lv', 'temps') if classe else Matiere.objects.none()
    matiere = _parmi(matieres, filtres.get('matiere')) or _parmi(matieres, session.get('matiere')) or matieres.first()
    filtres['classe'] = classe.pk if classe else ''
    filtres['matiere'] = matiere.pk if matiere else ''
    if not filtres.get('tri'):
        filtres['tri'] = TRI_ALPHABETIQUE
    form = FiltreResultatsSecretariatForm(matieres, filtres)
    form.is_valid()  # un filtre invalide est ignoré (message dans les résultats), les autres s'appliquent
    donnees = form.cleaned_data
    semin, semax = donnees.get('semin') or None, donnees.get('semax') or None
    if classe and matiere:
        session['classe'], session['matiere'] = classe.pk, matiere.pk
        session['semin'], session['semax'] = (semin.pk if semin else None), (semax.pk if semax else None)
    return (form, classe, matiere, semin, semax, donnees.get('tri') or TRI_ALPHABETIQUE,
            semin == premiere and semax == derniere)


@user_passes_test(is_secret, login_url='login_secret')
def resultats(request):
    """Résultats d'une classe dans une matière (accueil/resultats.py) : bande d'options (classe,
    matière, période, exports) et tableau des notes par semaine, dans l'ordre choisi par ses
    en-têtes. Formulaire en GET ; htmx : seuls les résultats sont rechargés, avec la liste des
    matières de la classe, les exports et l'ordre (champ caché) « hors bande »."""
    form, classe, matiere, semin, semax, tri, toute_annee = _filtres_resultats(request)
    choix = {'classe': classe.pk if classe else '', 'matiere': matiere.pk if matiere else '',
             'du': semin.numero if semin else '', 'au': semax.numero if semax else ''}
    contexte = {
        'classe': classe, 'matiere': matiere, 'form': form, 'semin': semin, 'semax': semax, 'tri': tri,
        'resultats': resultats_classe(matiere, classe, semin, semax, tri) if matiere else None,
        'toute_annee': toute_annee, 'semaines': donnees_semaines(), 'parametres': urlencode(dict(choix, tri=tri)),
        'tris': entetes_tri(tri, choix),
        'url_page': reverse('resultats_secret'),
        'url_csv': reverse('resultatexport_secret', args=['csv']) if matiere else None,
        'url_xlsx': reverse('resultatexport_secret', args=['xlsx']) if matiere else None,
        'partiel': est_htmx(request) and not request.headers.get('HX-History-Restore-Request'),
        'stats': None,
    }
    return rendre(request, 'secretariat/resultats.html', contexte, fragment='partials/resultats/resultats.html')


@user_passes_test(is_secret, login_url='login_secret')
def resultatExport(request, format_):
    """Fichier CSV ou Excel des résultats affichés (mêmes classe, matière, période et ordre)."""
    form, classe, matiere, semin, semax, tri, _ = _filtres_resultats(request)
    if not matiere:
        raise Http404
    return exporter(format_, classe, matiere, semin, semax, tri)


@user_passes_test(is_secret, login_url='login_secret')
def resultatcsv(request, id_classe, id_matiere, id_semin, id_semax):
    """Ancienne adresse de l'export CSV : redirige vers le nouvel export."""
    semin = get_object_or_404(Semaine, pk=id_semin)
    semax = get_object_or_404(Semaine, pk=id_semax)
    return redirect(reverse('resultatexport_secret', args=['csv']) + '?' + urlencode(
        {'classe': id_classe, 'matiere': id_matiere, 'du': semin.numero, 'au': semax.numero}))

@user_passes_test(is_secret, login_url='login_secret')
def information(request):
    """Informations de la page d'accueil écrites par le secrétariat (mixte/informations.py)"""
    return informations.liste(request, 2)

@user_passes_test(is_secret, login_url='login_secret')
def informationSuppr(request, id_info):
    """Supprime (POST) une information de le secrétariat"""
    return informations.supprimer(request, 2, id_info)

@user_passes_test(is_secret, login_url='login_secret')
def informationModif(request, id_info):
    """Ajoute (id_info = 0) ou modifie une information de le secrétariat"""
    return informations.modifier(request, 2, id_info)

def _filtres_notes(request):
    """Filtres de la page des notes (colleur, matière, classe, période), lus dans l'adresse ; à
    défaut, les derniers choix (session), sinon aucun colleur et toute l'année. Une matière ou une
    classe qui n'est pas celle du colleur est ignorée (toutes). Renvoie (formulaire, colleur,
    matière, classe, semin, semax, toute l'année)."""
    memoire = request.session.get('notes_secret', {})
    donnees = request.GET
    if not any(cle in donnees for cle in ('colleur', 'matiere', 'classe', 'du', 'au', 'annee')):
        donnees = QueryDict(mutable=True)
        donnees.update(memoire)
    filtres, premiere, derniere = periode_par_defaut(donnees)
    colleur = _parmi(Colleur.objects.all(), filtres.get('colleur'))
    form = FiltreNotesSecretariatForm(colleur, filtres)
    if colleur:
        for nom in ('matiere', 'classe'):  # choix d'un autre colleur : ignoré
            if not _parmi(form.fields[nom].queryset, filtres.get(nom)):
                filtres[nom] = ''
        form = FiltreNotesSecretariatForm(colleur, filtres)
    form.is_valid()  # un filtre invalide est ignoré (message dans la page), les autres s'appliquent
    donnees = form.cleaned_data
    semin, semax = donnees.get('semin') or None, donnees.get('semax') or None
    matiere, classe = donnees.get('matiere'), donnees.get('classe')
    request.session['notes_secret'] = {cle: str(valeur) for cle, valeur in (
        ('colleur', colleur.pk if colleur else ''), ('matiere', matiere.pk if matiere else ''),
        ('classe', classe.pk if classe else ''), ('du', semin.numero if semin else ''), ('au', semax.numero if semax else ''))}
    return form, colleur, matiere, classe, semin, semax, semin == premiere and semax == derniere


def _notes_filtrees(colleur, matiere, classe, semin, semax):
    notes = Note.objects.filter(colleur=colleur)
    if matiere:
        notes = notes.filter(matiere=matiere)
    if classe:
        notes = notes.filter(classe=classe)
    if semin:
        notes = notes.filter(semaine__lundi__gte=semin.lundi)
    if semax:
        notes = notes.filter(semaine__lundi__lte=semax.lundi)
    return notes.select_related("eleve__user", "matiere", "classe", "semaine", "colleur__user")


@user_passes_test(is_secret, login_url='login_secret')
def notes(request):
    """Notes de colle d'un colleur : marge des filtres (colleur, matière, classe, période,
    exports) et liste des notes, de la plus récente à la plus ancienne. Formulaire en GET ; htmx :
    seule la liste est rechargée, avec les listes de matières et de classes du colleur et les
    exports « hors bande »."""
    form, colleur, matiere, classe, semin, semax, toute_annee = _filtres_notes(request)
    liste = list(_notes_filtrees(colleur, matiere, classe, semin, semax).order_by('-date_colle', '-heure', 'eleve__user__last_name')) if colleur else []
    semaine = None
    for note in liste:  # première note de chaque semaine : séparation dans le tableau
        note.debut_semaine = note.semaine_id != semaine
        semaine = note.semaine_id
    parametres = urlencode({'colleur': colleur.pk if colleur else '', 'matiere': matiere.pk if matiere else '',
                            'classe': classe.pk if classe else '', 'du': semin.numero if semin else '',
                            'au': semax.numero if semax else ''})
    contexte = {
        'form': form, 'colleur': colleur, 'matiere': matiere, 'classe': classe, 'semin': semin, 'semax': semax,
        'notes': liste, 'minutes': sum(note.matiere.temps for note in liste), 'toute_annee': toute_annee,
        'semaines': donnees_semaines(), 'parametres': parametres,
        'partiel': est_htmx(request) and not request.headers.get('HX-History-Restore-Request'),
    }
    return rendre(request, 'secretariat/notes.html', contexte, fragment='secretariat/partials/notes_liste.html')


LISTE_NOTES = list(range(21)) + ["n.n", "Abs"]
ENTETES_NOTES = ["Nom", "prénom", "Matière", "classe", "étudiant", "semaine", "date", "heure", "note", "temps (min)"]


def _lignes_notes(notes):
    """Lignes des fichiers de notes (colonnes ENTETES_NOTES, celles du fichier « compta » d'origine)."""
    return ([note.colleur.user.last_name.upper(), note.colleur.user.first_name.title(), note.matiere.nom_affiche, note.classe.nom,
             "élève fictif" if note.eleve is None else "{} {}".format(note.eleve.user.last_name.upper(), note.eleve.user.first_name.title()),
             note.semaine.numero, note.date_colle.strftime("%d/%m/%Y"), "{}h{:02d}".format(note.heure // 60, note.heure % 60),
             LISTE_NOTES[note.note], note.matiere.temps]
            for note in notes)


def _fichier_notes(format_, nom, notes):
    if format_ == 'xlsx':
        return reponse_xlsx(nom, ENTETES_NOTES, list(_lignes_notes(notes)), feuille="Notes", colonnes_fixes=2)
    return reponse_csv(nom, ENTETES_NOTES, _lignes_notes(notes))


@user_passes_test(is_secret, login_url='login_secret')
def notesExport(request, format_):
    """Fichier CSV ou Excel des notes affichées (mêmes filtres)."""
    form, colleur, matiere, classe, semin, semax, _ = _filtres_notes(request)
    if not colleur:
        raise Http404
    notes = _notes_filtrees(colleur, matiere, classe, semin, semax).order_by('date_colle', 'heure')
    nom = nom_de_fichier("notes", colleur.user.last_name, colleur.user.first_name, matiere.nom if matiere else "",
                         classe.nom if classe else "", "S{}-S{}".format(semin.numero, semax.numero) if semin and semax else "",
                         extension=format_)
    return _fichier_notes(format_, nom, notes)

@user_passes_test(is_secret, login_url='login_secret')
def colloscope(request,transpose,id_classe):
    """Renvoie la vue de la page du colloscope de la classe dont l'id est id_classe"""
    semaines=list(Semaine.objects.all())
    try:
        semin,semax=semaines[0],semaines[-1]
    except Exception:
        raise Http404
    if transpose == "0" and "transpose" in request.session and request.session["transpose"] is True:
        transpose = "1" 
    return colloscope2(request,transpose,id_classe,semin.pk,semax.pk)

@user_passes_test(is_secret, login_url='login_secret')
def colloscope2(request,transpose,id_classe,id_semin,id_semax):
    """Renvoie la vue de la page du colloscope de la classe dont l'id est id_classe entre les semaines dont l'id est id_semin et id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    isprof = Config.objects.get_config().modif_secret_col
    return mixtecolloscope(request,classe,semin,semax,isprof,int(transpose))

@user_passes_test(is_secret, login_url='login_secret')
def colloscopePdf(request,id_classe,id_semin,id_semax):
    """Renvoie le fichier PDF du colloscope de la classe dont l'id est id_classe, entre les semaines d'id id_semin et id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    return Pdf(classe,semin,semax)

@user_passes_test(is_secret, login_url='login_secret')
def colloscopeCsv(request,id_classe,id_semin,id_semax):
    """Renvoie le fichier PDF du colloscope de la classe dont l'id est id_classe, entre les semaines d'id id_semin et id_semax"""
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    return mixteCSV(request,classe,semin,semax)

@user_passes_test(is_secret, login_url='accueil')
def colloscopeModif(request,id_classe,id_semin,id_semax,creneaumodif=None):
    """Renvoie la vue de la page de modification du colloscope de la classe dont l'id est id_classe,
    dont les semaines sont entre la semaine d'id id_semin et celle d'id id_semax"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    classe=get_object_or_404(Classe,pk=id_classe)
    semin=get_object_or_404(Semaine,pk=id_semin)
    semax=get_object_or_404(Semaine,pk=id_semax)
    return mixtecolloscopemodif(request,classe,semin,semax,creneaumodif)

@user_passes_test(is_secret, login_url='accueil')
def colloscopeImport(request,id_classe):
    """Renvoie la vue de la page d'import' du colloscope de la classe dont l'id est id_classe"""
    classe=get_object_or_404(Classe,pk=id_classe)
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    return mixteColloscopeImport(request,classe)
    
@user_passes_test(is_secret, login_url='accueil')
def creneauSuppr(request,id_creneau,id_semin,id_semax):
    """Essaie de supprimer le créneau dont l'id est id_creneau puis redirige vers la page de modification du colloscope
    dont les semaines sont entre la semaine d'id id_semin et celle d'id id_semax"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixtecreneausuppr(request,creneau,id_semin,id_semax)

@user_passes_test(is_secret, login_url='accueil')
def creneauModif(request,id_creneau,id_semin,id_semax):
    """Renvoie la vue de la page de modification du creneau dont l'id est id_creneau"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return colloscopeModif(request,creneau.classe.pk,id_semin,id_semax,creneaumodif=creneau)

@user_passes_test(is_secret, login_url='accueil')
def creneauDupli(request,id_creneau,id_semin,id_semax):
    """Renvoie la vue de la page de duplication du creneau dont l'id est id_creneau"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixtecreneaudupli(request.user,creneau,id_semin,id_semax)

@user_passes_test(is_secret, login_url='accueil')
def ajaxcompat(request,id_classe):
    """Renvoie une chaîne de caractères récapitulant les incompatibilités du colloscope de la classe dont l'id est id_classe"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    classe=get_object_or_404(Classe,pk=id_classe)
    return mixteajaxcompat(classe)

@user_passes_test(is_secret, login_url='accueil')
def ajaxmajcolleur(request, id_matiere, id_classe):
    """Renvoie la liste des colleurs de la classe dont l'id est id_classe et de la matière dont l'id est id_matiere, au format json"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    classe=get_object_or_404(Classe,pk=id_classe)
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    return mixteajaxmajcolleur(matiere,classe)
    

@user_passes_test(is_secret, login_url='accueil')
def ajaxcolloscope(request, id_matiere, id_colleur, id_groupe, numero_semaine, id_creneau):
    """Ajoute la colle propre au quintuplet (matière,colleur,groupe,semaine,créneau) et renvoie le username du colleur
    en effaçant au préalable toute colle déjà existante sur ce couple créneau/semaine"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    colleur=get_object_or_404(Colleur,pk=id_colleur)
    groupe=get_object_or_404(Groupe,pk=id_groupe)
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixteajaxcolloscope(matiere,colleur,groupe,semaine,creneau)
    

@user_passes_test(is_secret, login_url='accueil')
def ajaxcolloscopeeleve(request, id_matiere, id_colleur, id_eleve, numero_semaine, id_creneau, login):
    """Ajoute la colle propre au quintuplet (matière,colleur,eleve,semaine,créneau) et renvoie le username du colleur
    en effaçant au préalable toute colle déjà existante sur ce couple créneau/semaine"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    colleur=get_object_or_404(Colleur,pk=id_colleur)
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixteajaxcolloscopeeleve(matiere,colleur, id_eleve,semaine,creneau,login)

@user_passes_test(is_secret, login_url='accueil')
def ajaxcolloscopeeffacer(request, numero_semaine, id_creneau):
    """Efface la colle sur le créneau dont l'id est id_creneau et la semaine dont le numéro est numero_semaine
    puis renvoie la chaine de caractères "efface" """
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixteajaxcolloscopeeffacer(semaine,creneau)

@user_passes_test(is_secret, login_url='accueil')
def ajaxcolloscopemulti(request, id_matiere, id_colleur, id_groupe, id_eleve, numero_semaine, id_creneau, duree, frequence, permutation):
    """Compte le nombre de colles présente sur les couples créneau/semaine sur le créneau dont l'id est id_creneau
    et les semaines dont le numéro est compris entre celui de la semaine d'id id_semaine et ce dernier + duree
    et dont le numéro est congru à celui de la semaine d'id id_semaine modulo frequence
    S'il n'y en a aucune, ajoute les colles sur les couples créneau/semaine précédents, avec le colleur dont l'id est id_colleur
    le groupe démarre au groupe dont l'id est id_groupe puis va de permutation en permutation, et la matière dont l'id est id_matière"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    if id_matiere != "-1": # si on n'efface pas des colles
        matiere=get_object_or_404(Matiere,pk=id_matiere)
        colleur=get_object_or_404(Colleur,pk=id_colleur)
    else:
        matiere = -1
        colleur = 0
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixteajaxcolloscopemulti(matiere,colleur,id_groupe,id_eleve,semaine,creneau,duree, frequence, permutation)
    
@user_passes_test(is_secret, login_url='accueil')
def ajaxcolloscopemulticonfirm(request, id_matiere, id_colleur, id_groupe, id_eleve, numero_semaine, id_creneau, duree, frequence, permutation):
    """ajoute les colles sur les couples créneau/semaine sur le créneau dont l'id est id_creneau
    et les semaines dont le numéro est compris entre celui de la semaine d'id id_semaine et ce dernier + duree
    et dont le numéro est congru à celui de la semaine d'id id_semaine modulo frequence, avec le colleur dont l'id est id_colleur
    le groupe démarre au groupe dont l'id est id_groupe puis va de permutation en permutation, et la matière dont l'id est id_matière"""
    if not Config.objects.get_config().modif_secret_col:
        return HttpResponseForbidden("Accès non autorisé")
    matiere=get_object_or_404(Matiere,pk=id_matiere)
    colleur=get_object_or_404(Colleur,pk=id_colleur)
    semaine=get_object_or_404(Semaine,numero=numero_semaine)
    creneau=get_object_or_404(Creneau,pk=id_creneau)
    return mixteajaxcolloscopemulticonfirm(matiere,colleur,id_groupe,id_eleve,semaine,creneau,duree, frequence, permutation)

def _options_recapitulatif(request):
    """Options du récapitulatif (période, regroupement, détail) lues dans l'adresse ; à défaut, les
    derniers choix (gardés en session), sinon toute l'année, par matière, détaillé par colleur. Une
    option invalide (adresse modifiée à la main) est remplacée par sa valeur par défaut.
    Renvoie (formulaire, récapitulatif, début, fin, paramètres pour les liens d'export)."""
    donnees = request.GET
    if not any(cle in donnees for cle in ('du', 'au', 'regroupement', 'detail', 'annee')):
        donnees = QueryDict(mutable=True)
        donnees.update(request.session.get('recapitulatif', {}))
    filtres, _ = calcul_heures.options_par_defaut(donnees)
    form = calcul_heures.FormulaireRecapitulatif(filtres)
    if not form.is_valid():
        defaut, _ = calcul_heures.options_par_defaut(QueryDict())
        for nom in form.errors:
            if nom in defaut:
                filtres[nom] = defaut[nom]
        form = calcul_heures.FormulaireRecapitulatif(filtres)
        form.is_valid()
    donnees = form.cleaned_data
    options = {'du': donnees['du'], 'au': donnees['au'], 'regroupement': donnees['regroupement'],
               'detail': donnees['detail']}
    request.session['recapitulatif'] = options
    recap = calcul_heures.recapitulatif(donnees['debut'], donnees['fin'], donnees['regroupement'], donnees['detail'])
    return form, recap, donnees['debut'], donnees['fin'], urlencode(options)


@user_passes_test(is_secret, login_url='login_secret')
def recapitulatif(request):
    """Récapitulatif des heures de colle (secretariat/heures.py) : bandeau des options (période,
    regroupement, détail, exports) et tableau. Formulaire en GET ; htmx : seul le tableau est
    rechargé, avec les liens d'export et le choix « Détailler par » (qui dépend du regroupement)
    « hors bande »."""
    form, recap, debut, fin, parametres = _options_recapitulatif(request)
    premier, dernier = form.mois[0][0], form.mois[-1][0]
    contexte = {
        'form': form, 'recap': recap, 'debut': debut, 'fin': fin, 'parametres': parametres,
        'toute_annee': form.cleaned_data['du'] == premier and form.cleaned_data['au'] == dernier,
        'partiel': est_htmx(request) and not request.headers.get('HX-History-Restore-Request'),
    }
    reponse = rendre(request, 'secretariat/recapitulatif.html', contexte,
                     fragment='secretariat/partials/recapitulatif_tableau.html')
    if contexte['partiel']:  # adresse de l'historique : les options appliquées (détail corrigé…)
        reponse['HX-Push-Url'] = "{}?{}".format(reverse('recapitulatif'), parametres)
    return reponse


@user_passes_test(is_secret, login_url='login_secret')
def recapitulatifExport(request, format_):
    """Fichier CSV ou Excel du récapitulatif affiché (mêmes options)."""
    form, recap, debut, fin, _ = _options_recapitulatif(request)
    return calcul_heures.exporter(format_, recap, debut, fin)

@user_passes_test(is_secret, login_url='login_secret')
def compta(request, format_='csv'):
    """Fichier CSV ou Excel de toutes les notes, par colleur (accueil/exports.py : lisible par Excel en français)."""
    notes = Note.objects.select_related("colleur__user", "eleve__user", "semaine", "classe", "matiere").order_by(
        'colleur__user__last_name', 'colleur__user__first_name', 'date_colle')
    return _fichier_notes(format_, "compta." + format_, notes)


def _options_ramassage(request):
    """Options des fichiers de ramassage (détail par mois, depuis le début de l'année) : lues dans
    l'adresse, sinon les derniers choix (session). Renvoie (par_mois, depuis_debut)."""
    if 'options' in request.GET:  # formulaire des options envoyé (cases décochées : absentes)
        options = {'mois': request.GET.get('mois') == '1', 'debut': request.GET.get('debut') == '1'}
        request.session['ramassage'] = options
    else:
        options = request.session.get('ramassage', {})
    return bool(options.get('mois')), bool(options.get('debut'))


def _ligne_ramassage(ramassage, depuis_debut, dernier):
    debut, fin = ramassages.periode(ramassage, depuis_debut)
    return {'ramassage': ramassage, 'debut': debut, 'fin': fin, 'dernier': dernier}


@user_passes_test(is_secret, login_url='login_secret')
def ramassage(request):
    """Page des ramassages : bandeau de création (date de fin), options des fichiers et liste des
    ramassages effectués avec leurs fichiers (secretariat/ramassages.py). htmx : les options ne
    rechargent que la liste (#ramassages-zone)."""
    form = RamassageForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Ramassage effectué : colles jusqu'au {}.".format(form.cleaned_data['moisFin'].strftime("%d/%m/%Y")))
            return redirect('ramassage')
    par_mois, depuis_debut = _options_ramassage(request)
    liste = list(Ramassage.objects.order_by('-moisFin'))
    contexte = {
        'form': form, 'par_mois': par_mois, 'depuis_debut': depuis_debut,
        'lignes': [_ligne_ramassage(r, depuis_debut, i == 0) for i, r in enumerate(liste)],
        'types': ramassages.TYPES, 'formats': ramassages.FORMATS,
        'parametres': urlencode({'mois': int(par_mois), 'debut': int(depuis_debut)}),
    }
    return rendre(request, "secretariat/ramassage.html", contexte, fragment="secretariat/partials/ramassages_liste.html")


@user_passes_test(is_secret, login_url='login_secret')
def ramassageSuppr(request, id_ramassage):
    """Supprime (POST) le dernier ramassage ; les précédents ne peuvent pas l'être (les suivants
    se calculent par différence avec eux). Un GET ne supprime rien."""
    ramassage = get_object_or_404(Ramassage, pk=id_ramassage)
    if request.method == "POST":
        if Ramassage.objects.filter(moisFin__gt=ramassage.moisFin).exists():
            messages.error(request, "Seul le dernier ramassage peut être supprimé.")
        else:
            ramassage.delete()
            messages.success(request, "Ramassage jusqu'au {} supprimé.".format(ramassage.moisFin.strftime("%d/%m/%Y")))
    return redirect('ramassage')


@user_passes_test(is_secret, login_url='login_secret')
def ramassageFichier(request, id_ramassage, type_, format_):
    """Fichier PDF, CSV ou Excel d'un ramassage (secretariat/ramassages.py) ; paramètres mois=1
    (détail par mois) et debut=1 (depuis le début de l'année)."""
    ramassage = get_object_or_404(Ramassage, pk=id_ramassage)
    return ramassages.fichier(ramassage, type_, format_, request.GET.get('mois') == '1', request.GET.get('debut') == '1')


def _ancien_fichier(id_ramassage, type_, format_, par_mois, depuis_debut):
    """Redirection d'une ancienne adresse de fichier de ramassage vers la nouvelle."""
    return redirect(reverse('ramassage_fichier', args=[id_ramassage, type_, format_]) + '?' + urlencode(
        {'mois': int(bool(par_mois)), 'debut': int(bool(int(depuis_debut)))}))


@user_passes_test(is_secret, login_url='login_secret')
def ramassageCSV(request, id_ramassage, parMois=0, full=0):
    """Ancienne adresse du CSV par année/effectif (parMois non nul : par mois)."""
    return _ancien_fichier(id_ramassage, ramassages.PAR_EFFECTIF, 'csv', int(parMois), full)


@user_passes_test(is_secret, login_url='login_secret')
def ramassagePdf(request, id_ramassage, parMois=0, full=0):
    """Ancienne adresse du PDF par année/effectif (parMois ≥ 2 : par mois)."""
    return _ancien_fichier(id_ramassage, ramassages.PAR_EFFECTIF, 'pdf', int(parMois) // 2, full)


@user_passes_test(is_secret, login_url='login_secret')
def ramassageCSVParClasse(request, id_ramassage, totalParmois, full=0):
    """Ancienne adresse du CSV par classe (totalParmois = 2 × par mois + avec totaux)."""
    parmois, total = divmod(int(totalParmois), 2)
    return _ancien_fichier(id_ramassage, ramassages.PAR_CLASSE_TOTAUX if total else ramassages.PAR_CLASSE, 'csv', parmois, full)


@user_passes_test(is_secret, login_url='login_secret')
def ramassagePdfParClasse(request, id_ramassage, totalParmois, full=0):
    """Ancienne adresse du PDF par classe (totalParmois = 2 × par mois + avec totaux)."""
    parmois, total = divmod(int(totalParmois), 2)
    return _ancien_fichier(id_ramassage, ramassages.PAR_CLASSE_TOTAUX if total else ramassages.PAR_CLASSE, 'pdf', parmois, full)


@user_passes_test(is_secret, login_url='login_secret')
def ramassagePdfParColleur(request, id_ramassage, parmois, full=0):
    """Ancienne adresse du PDF par colleur (parmois ≥ 2 : par mois)."""
    return _ancien_fichier(id_ramassage, ramassages.PAR_COLLEUR, 'pdf', int(parmois) // 2, full)

def _droit_groupes():
    """Le secrétariat ne gère les groupes que si l'administrateur l'y autorise (configuration)."""
    if not Config.objects.get_config().modif_secret_groupe:
        raise PermissionDenied

def _classe_groupes(id_classe):
    _droit_groupes()
    return get_object_or_404(Classe, pk=id_classe)

def _groupe_groupes(id_groupe):
    _droit_groupes()
    return get_object_or_404(Groupe.objects.select_related('classe'), pk=id_groupe)

@user_passes_test(is_secret, login_url='accueil')
def groupe(request, id_classe):
    """Page des groupes de colle de la classe (mixte/groupes.py)"""
    return groupes.page(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupeCreer(request, id_classe):
    """Création d'un groupe de la classe"""
    return groupes.formulaire(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupeModif(request, id_groupe):
    """Modification d'un groupe"""
    groupe = _groupe_groupes(id_groupe)
    return groupes.formulaire(request, groupe.classe, groupe)

@user_passes_test(is_secret, login_url='accueil')
def groupeSuppr(request, id_groupe):
    """Suppression d'un groupe (POST)"""
    return groupes.supprimer(request, _groupe_groupes(id_groupe))

@user_passes_test(is_secret, login_url='accueil')
def groupePlacer(request, id_classe):
    """Glisser-déposer d'un élève (POST)"""
    return groupes.placer(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupeSwap(request, id_classe):
    """Case « Groupes différents au second semestre » (POST)"""
    return groupes.semestres(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupeCopie(request, id_classe):
    """Recopie des groupes du premier semestre au second (POST)"""
    return groupes.recopier(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupeImport(request, id_classe):
    """Import des groupes depuis un fichier CSV ou Excel"""
    return groupes.importer(request, _classe_groupes(id_classe))

@user_passes_test(is_secret, login_url='accueil')
def groupecsv(request, id_classe):
    """Export CSV des groupes de la classe"""
    return groupes.exporter(request, _classe_groupes(id_classe), "csv")

@user_passes_test(is_secret, login_url='accueil')
def groupexlsx(request, id_classe):
    """Export Excel des groupes de la classe"""
    return groupes.exporter(request, _classe_groupes(id_classe), "xlsx")

@user_passes_test(is_secret_modif_ects, login_url='login_secret')
def ectsmatieres(request,id_classe):
    """Renvoie la vue de la page de gestion des matières ects de la classe"""
    classe = get_object_or_404(Classe,pk=id_classe)
    matieresECTS = MatiereECTS.objects.filter(classe=classe).prefetch_related('profs').order_by('nom','precision')
    newMatiere = MatiereECTS(classe=classe)
    form = MatiereECTSForm(request.POST or None,instance=newMatiere)
    form.fields['profs'].queryset=Colleur.objects.filter(classes=classe,colleurprof__classe=classe).order_by('user__last_name','user__first_name')
    if form.is_valid():
        form.save()
        return redirect('secret_ects_matieres',classe.pk)
    return render(request,'mixte/ectsmatieres.html',{'classe':classe,'matieresECTS':matieresECTS,'form':form})

@user_passes_test(is_secret_modif_ects, login_url='login_secret')
def ectsmatieremodif(request,id_matiere):
    """Renvoie la vue de la page de modification des matières ects de la classe"""
    matiere = get_object_or_404(MatiereECTS,pk=id_matiere)
    form = MatiereECTSForm(request.POST or None,instance=matiere)
    form.fields['profs'].queryset=Colleur.objects.filter(classes=matiere.classe,colleurprof__classe=matiere.classe).order_by('user__last_name','user__first_name')
    if form.is_valid():
        form.save()
        return redirect('secret_ects_matieres',matiere.classe.pk)
    return render(request,'mixte/ectsmatieremodif.html',{'matiere':matiere, 'classe':matiere.classe, 'form':form})

@user_passes_test(is_secret_modif_ects, login_url='login_secret')
def ectsmatieresuppr(request,id_matiere):
    """Supprime la matière ects dont l'id est id_matiere puis renvoie la page des matières ECTS"""
    matiere = get_object_or_404(MatiereECTS,pk=id_matiere)
    try:
        matiere.delete()
    except Exception:
        messages.error(request,"Impossible de l'effacer (des élèves y ont des notes)")
    return redirect('secret_ects_matieres',matiere.classe.pk)

@user_passes_test(is_secret_ects, login_url='login_secret')
def ectsnotes(request,id_classe):
    """Renvoie la vue de la page des notes ECTS ects de la classe"""
    classe = get_object_or_404(Classe,pk=id_classe)
    matieres = MatiereECTS.objects.filter(classe=classe).order_by('nom','precision')
    listNotes = list("ABCDEF")
    listeNotes = NoteECTS.objects.note(classe,matieres)
    nbsemestres=[]
    for matiere in matieres:
        nbsemestres.append(int(matiere.semestre1 is not None)+int(matiere.semestre2 is not None))
    return render(request,'secretariat/ectsnotes.html',{'eleves':Eleve.objects.filter(classe=classe),'classe':classe, 'annee2':classe.annee == 2,'matieres':matieres,'listeNotes':listeNotes,'listNotes':listNotes,'nbsemestres':nbsemestres})

@user_passes_test(is_secret_ects, login_url='login_secret')
def ectscredits(request,id_classe,form=None):
    classe =get_object_or_404(Classe,pk=id_classe)
    eleves = Eleve.objects.filter(classe=classe).order_by('user__last_name','user__first_name')
    if not form:
        form=ECTSForm(classe,request.POST or None)
    credits,total = NoteECTS.objects.credits(classe)
    return render(request,'mixte/ectscredits.html',{'modif':is_secret_modif_ects(request.user),'classe':classe,'credits':credits,'form':form,'total':total,"nbeleves":eleves.order_by().count()})

@user_passes_test(is_secret_ects, login_url='login_secret')
def ficheectspdf(request,id_eleve):
    eleve = get_object_or_404(Eleve,pk=id_eleve)
    form = ECTSForm(eleve.classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return creditsects(form,eleve,eleve.classe)
        else:
            return ectscredits(request,eleve.classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_secret_ects, login_url='login_secret')
def attestationectspdf(request,id_eleve):
    eleve = get_object_or_404(Eleve,pk=id_eleve)
    form = ECTSForm(eleve.classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return attestationects(form,eleve,eleve.classe)
        else:
            return ectscredits(request,eleve.classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_secret_ects, login_url='login_secret')
def ficheectsclassepdf(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return creditsects(form,None,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_secret_ects, login_url='login_secret')
def attestationectsclassepdf(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return attestationects(form,None,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404

@user_passes_test(is_secret_ects, login_url='login_secret')
def publipostageects(request,id_classe):
    classe = get_object_or_404(Classe,pk=id_classe)
    form = ECTSForm(classe, request.POST)
    if request.method=="POST":
        if form.is_valid():
            return publipostage(form,classe)
        else:
            return ectscredits(request,classe.pk,form)
    else:
        raise Http404
