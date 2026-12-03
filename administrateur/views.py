#-*- coding: utf-8 -*-
from accueil.texte_riche import texte_pour_pdf
from django.http import HttpResponseForbidden, Http404, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from administrateur.forms import ChercheUserForm, ConfigForm, EleveFormSet, EleveFormSetMdp, ColleurFormSet, ColleurFormSetMdp, MatiereClasseSelectForm, AdminConnexionForm, ClasseSelectForm, SemestreForm, lundi_de, ColleurForm, ColleurFormMdp, SelectColleurForm, EleveForm, EleveFormMdp, SelectEleveForm, ProfForm, CsvForm, CsvColleurForm, GenereSemainesForm, InformationForm, PhotoImportForm
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from accueil.models import *
from django.utils.formats import date_format
from accueil.htmx import est_htmx, rendre, rediriger
from django.forms.formsets import formset_factory
from django.db import transaction
from django.db.models import Count, Max, Q
from datetime import date, timedelta
from administrateur import gestion
from administrateur.gestion import page_gestion, suppression
from administrateur import comptes
from django.urls import reverse
from random import choice
from reportlab.platypus import Table, TableStyle, Image, SimpleDocTemplate, PageBreak, Paragraph
from reportlab.lib.styles import ParagraphStyle, TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
import csv
from os.path import join
import os
import bz2
from _io import TextIOWrapper
from ecolle.settings import IP_FILTRE_ADMIN, IP_FILTRE_ADRESSES, MEDIA_ROOT, BACKUP_ROOT, GESTION_ADMIN_BDD, PASSWORDMIN, PASSWORDSPEC
import re 
from io import BytesIO
from accueil.management.commands.nouvelle_annee import Command as NouvelleAnnee
from accueil.management.commands.restore import Command as Restore
from accueil.management.commands.backup import Command as Backup

def random_string():
    """renvoie une chaine de caractères aléatoires contenant des lettres ou des chiffres ou un des symboles _+-.@"""
    return "".join([choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_+-.@0123456789") for i in range (30)])

def is_admin(user):
    """Renvoie True si l'utilisateur courant est l'administateur, False sinon"""
    return user.is_authenticated and user.username=="admin"

def ip_filter(func):
    """Décorateur qui combine deux vérifications: l'utilisateur courant est l'administrateur
     et l'IP de l'utilisateur est parmi les IP autorisées si le filtrage IP est actif"""
    def wrapped_view(request,*args,**kwargs):
        if IP_FILTRE_ADMIN:
            user_ip = request.META['REMOTE_ADDR']
            for ip in IP_FILTRE_ADRESSES:
                authenticated_by_ip = re.compile(ip).match(user_ip)
                if authenticated_by_ip:
                    return func(request, *args, **kwargs)
            return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
        return func(request, *args, **kwargs)
    return user_passes_test(is_admin, login_url="login_admin")(wrapped_view)

def ip_filter_connec(func):
    """Décorateur qui vérifie si l'IP de l'utilisateur est parmi les IP autorisées si le filtrage IP est actif"""
    def wrapped_view(request,*args,**kwargs):
        if IP_FILTRE_ADMIN:
            user_ip = request.META['REMOTE_ADDR']
            for ip in IP_FILTRE_ADRESSES:
                authenticated_by_ip = re.compile(ip).match(user_ip)
                if authenticated_by_ip:
                    return func(request, *args, **kwargs)
            return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
        return func(request, *args, **kwargs)
    return wrapped_view

@ip_filter_connec
def connec(request):
    """Renvoie la vue de la page de connexion de l'admin. Si l'administrateur est déjà connecté, redirige vers la page d'accueil de l'administrateur"""
    if is_admin(request.user):
        return redirect('action_admin')
    error = False
    form = AdminConnexionForm(request.POST or None, initial={'username':'admin'})
    if form.is_valid():
        username = 'admin'
        password = form.cleaned_data['password']
        user = authenticate(username=username,password=password)
        if user:
            login(request,user)
            return redirect('action_admin')
        else:
            error = True
    form.fields['username'].widget.attrs['readonly'] = True
    return render(request,'administrateur/home.html',{'form':form,'error':error})

@ip_filter
def action(request):
    """Renvoie la vue la page d'accueil de l'administrateur"""
    return render(request,'administrateur/action.html')

@ip_filter
def config(request):
    """Renvoie la vue de la page de configuration de l'administrateur"""
    form = ConfigForm(request.POST or None,instance=Config.objects.get_config())
    if form.is_valid():
        form.save()
        return redirect('configconfirm')
    return render(request,'administrateur/config.html',{'form':form})

@ip_filter
def configconfirm(request):
    """Renvoie la vue de la page de confirmation de modification de la configuration"""
    return render(request,'administrateur/configconfirm.html')

@ip_filter
def information(request):
    """Renvoie la vue de la page où l'on déterminer l'éventuel message d'Accueil des colleurs et/ou élèves"""
    infos = Information.objects.filter(expediteur = 1)
    form = InformationForm(request.POST or None, instance = Information(expediteur=1))
    if form.is_valid():
        form.save()
        return redirect('information_admin')
    return render(request,'mixte/information.html', {'form':form, 'infos': infos, 'expe':{1:"Colleurs", 2:"Élèves", 3:"Tout le monde"} , 'isadmin':True})

@ip_filter
def informationSuppr(request, id_info):
    """Supprime l'info dont l"id est id_info"""
    info = get_object_or_404(Information, pk=id_info)
    info.delete()
    return redirect('information_admin')

@ip_filter
def informationModif(request, id_info):
    """Modifie l'info dont l"id est id_info"""
    if id_info != "0":
        info = get_object_or_404(Information, pk=id_info)
    else:
        info = Information(expediteur = 1, destinataire = 3)
    form = InformationForm(request.POST or None, instance = info)
    if form.is_valid():
        form.save()
        return redirect('information_admin')
    return render(request, 'mixte/informationmodif.html', {'form':form, 'isadmin': True, "modif": id_info != "0"})

@ip_filter
def photoimport(request, id_classe):
    """Import des photos des élèves d'une classe (archive zip)"""
    classe = get_object_or_404(Classe,pk=id_classe)
    form = PhotoImportForm(classe,request.POST or None, request.FILES or None)
    if form.is_valid():
        nombre = form.save()
        if nombre:
            messages.success(request, "{} photo{} importée{} pour la classe {}.".format(nombre, *(("s", "s") if nombre > 1 else ("", "")), classe.nom))
        else:
            messages.warning(request, "Aucune photo n'a été importée pour la classe {}.".format(classe.nom))
        if form.eleves_non_reconnus:
            messages.warning(request, "Fichiers non reconnus (aucun élève de {} ne porte ce nom) : {}.".format(
                classe.nom, ", ".join(form.eleves_non_reconnus)))
        return redirect('gestion_classe')
    return render(request,"administrateur/photoimport.html", {'classe':classe, 'form':form})


# ---------- Pages « liste + marge » (administrateur/gestion.py) ----------

@ip_filter
def classe(request):
    """Gestion des classes : liste, ajout (éventuellement à partir d'un modèle)"""
    return page_gestion(request, gestion.CLASSES)

@ip_filter
def classemodif(request, id_classe):
    """Modification de la classe dont l'id est id_classe (formulaire de la marge)"""
    return page_gestion(request, gestion.CLASSES, id_classe)

@ip_filter
def classesuppr(request, id_classe):
    """Suppression (POST) de la classe dont l'id est id_classe, si elle n'a pas d'élèves"""
    return suppression(request, gestion.CLASSES, id_classe)

@ip_filter
def ferie(request):
    """Gestion des jours fériés"""
    return page_gestion(request, gestion.FERIES)

@ip_filter
def feriemodif(request, id_ferie):
    return page_gestion(request, gestion.FERIES, id_ferie)

@ip_filter
def feriesuppr(request, id_ferie):
    return suppression(request, gestion.FERIES, id_ferie)

@ip_filter
def matiere(request):
    """Gestion des matières"""
    return page_gestion(request, gestion.MATIERES)

@ip_filter
def matieremodif(request, id_matiere):
    return page_gestion(request, gestion.MATIERES, id_matiere)

@ip_filter
def matieresuppr(request, id_matiere):
    return suppression(request, gestion.MATIERES, id_matiere)

@ip_filter
def etab(request):
    """Gestion des établissements"""
    return page_gestion(request, gestion.ETABLISSEMENTS)

@ip_filter
def etabmodif(request, id_etab):
    return page_gestion(request, gestion.ETABLISSEMENTS, id_etab)

@ip_filter
def etabsuppr(request, id_etab):
    return suppression(request, gestion.ETABLISSEMENTS, id_etab)

@ip_filter
def semaine(request):
    """Gestion des semaines de colle (et du début du second semestre, dans la marge)"""
    return page_gestion(request, gestion.SEMAINES)

@ip_filter
def semainemodif(request, id_semaine):
    return page_gestion(request, gestion.SEMAINES, id_semaine)

@ip_filter
def semainesuppr(request, id_semaine):
    return suppression(request, gestion.SEMAINES, id_semaine)

@ip_filter
def semestre(request):
    """Enregistre (POST) la première semaine du second semestre. Pour htmx, renvoie la carte de la
    marge et la liste des semaines (badge « début du 2nd semestre ») hors bande."""
    if request.method != "POST":
        return redirect('gestion_semaine')
    form = SemestreForm(request.POST)
    if form.is_valid():
        form.save()
        numero = form.cleaned_data['semestre']
        messages.success(request, "Second semestre : à partir de la semaine S{}.".format(numero) if numero
                         else "Pas de second semestre.")
    else:
        messages.error(request, "Choix du second semestre impossible : cette semaine n'existe pas.")
    if not est_htmx(request):
        return redirect('gestion_semaine')
    return rendre(request, gestion.PAGE, gestion.SEMAINES.contexte_page(hors_bande=True),
                  fragment='administrateur/partials/semestre.html')

@ip_filter
def genere_semaines(request):
    """Génération de toutes les semaines de colle de l'année (quand il n'y en a encore aucune) :
    première semaine, nombre de semaines, vacances cochées dans la liste des lundis. L'aperçu
    (numéros des semaines) est recalculé par le serveur à chaque changement (htmx, GET)."""
    if Semaine.objects.exists():
        messages.warning(request, "Il existe déjà des semaines de colle : on ne peut plus les générer d'un coup.")
        return redirect('gestion_semaine')
    if request.method == "POST":
        form = GenereSemainesForm(request.POST)
        if form.is_valid():
            semaines = form.save()
            messages.success(request, "{} semaines de colle créées, du {} au {}.".format(
                len(semaines), date_format(semaines[0].lundi, "j F Y"),
                date_format(semaines[-1].lundi + timedelta(days=5), "j F Y")))
            return rediriger(request, 'gestion_semaine')
    elif request.GET:
        form = GenereSemainesForm(request.GET)
    else:
        aujourdhui = date.today()
        rentree = date(aujourdhui.year if aujourdhui.month >= 6 else aujourdhui.year - 1, 9, 15)
        form = GenereSemainesForm(initial={'premiere_semaine': lundi_de(rentree), 'nb_semaines': 30})
    return rendre(request, 'administrateur/genere_semaine.html', {'form': form},
                  fragment='administrateur/partials/genere_semaine_apercu.html')


@ip_filter
def colleur(request):
    """Liste des colleurs : bande de filtres (matière, classe, recherche, actifs / inactifs),
    sélection et actions groupées (administrateur/comptes.py)"""
    return comptes.page_colleurs(request, request.GET)

@ip_filter
def colleur_actions(request):
    """Actions sur les colleurs cochés : modifier, activer, désactiver, supprimer (POST)"""
    if request.method != "POST":
        return redirect('gestion_colleur')
    return comptes.actions_colleurs(request)

@ip_filter
def colleurmodif(request, chaine_colleurs):
    """Renvoie la vue de la page de modification des colleurs dont l'id fait partie de chaine_colleurs"""
    listeColleurs = Colleur.objects.filter(pk__in=[int(i) for i in chaine_colleurs.split("-")]).order_by('user__last_name','user__first_name').select_related('user')
    Colleurformset = formset_factory(ColleurForm,extra=0,max_num=listeColleurs.count(),formset=ColleurFormSet)
    if request.method == 'POST':
        formset = Colleurformset(listeColleurs,request.POST)
        if formset.is_valid():
            formset.save()
            return redirect('gestion_colleur')
    else:
        formset = Colleurformset(listeColleurs,initial=[{'last_name':colleur.user.last_name,'first_name':colleur.user.first_name,'username':colleur.user.username,'email':colleur.user.email,'is_active':colleur.user.is_active,'grade':colleur.grade,'etablissement':colleur.etablissement,'matiere':colleur.matieres.all(),'classe':colleur.classes.all()} for colleur in listeColleurs]) 
    return render(request,'administrateur/colleurmodif.html',{'pwdmin':PASSWORDMIN, 'pwdspec':PASSWORDSPEC,'formset':formset})

@ip_filter
def colleurajout(request, initial = None):
    """Renvoie la vue de la page d'ajout de colleurs"""
    if request.method=="POST":
        Colleurformset = formset_factory(ColleurFormMdp,extra = 0,formset=ColleurFormSetMdp)
        if "csv" in request.POST:
            formset = Colleurformset(initial=initial)
        else:
            formset=Colleurformset(request.POST)
            if formset.is_valid():
                formset.save()
                return redirect('gestion_colleur')
    else:
        try:
            matiere = Matiere.objects.get(pk=request.session['matiere'])
        except Exception:
            matiere = None
        Colleurformset = formset_factory(ColleurFormMdp,extra=0)
        formset=Colleurformset( initial = [{ 'matiere' : matiere}])
    return render(request,'administrateur/colleurajout.html',{'pwdmin':PASSWORDMIN, 'pwdspec':PASSWORDSPEC,'formset':formset})

@ip_filter
def colleursuppr(request, id_colleur):
    """Supprime (POST) le colleur dont l'id est id_colleur s'il n'a ni notes ni colles"""
    if request.method != "POST":
        return redirect('gestion_colleur')
    comptes.supprimer_un(request, Colleur, id_colleur, "Colleur")
    if est_htmx(request):
        return comptes.page_colleurs(request, request.POST)
    return redirect('gestion_colleur')

@ip_filter
def eleveTri(request, tri):
    """change la façon de trier les élèves puis redirige vers la page de gestion des élèves"""
    request.session['tri'] = "c" if tri == "1" else "e"
    return redirect('gestion_eleve')

@ip_filter
def eleve(request):
    """Liste des élèves : bande de filtres (classe, recherche, ordre, données ECTS), sélection et
    actions groupées (administrateur/comptes.py)"""
    return comptes.page_eleves(request, request.GET)

@ip_filter
def eleve_actions(request):
    """Actions sur les élèves cochés : modifier, changer de classe, LV1, LV2, option, redoublant,
    supprimer (POST)"""
    if request.method != "POST":
        return redirect('gestion_eleve')
    return comptes.actions_eleves(request)

@ip_filter
def elevecsv(request):
    """Renvoie la vue de la page d'ajout d'élèves via un fichier CSV"""
    form = CsvForm(request.POST or None, request.FILES or None,initial = {'nom':'Nom','prenom':'Prénom', 'nomclasse': 'Classe', 'email': 'Adresse mail', 'identifiant': 'Identifiant', 'motdepasse': 'Mot de passe', 'lv1': 'lv1', 'lv2': 'lv2', 'ddn': 'Date de naissance', 'ldn': 'Commune', 'ine': 'Numéro INE'})
    if form.is_valid():
        if form.cleaned_data["importdirect"]:
            try:
                form.save()
                return redirect("gestion_eleve")
            except Exception as e:
                messages.error(request,str(e))
                return redirect('csv_eleve')
        else:
            initial = [{"last_name": user.last_name or "", "first_name": user.first_name or "", "username": user.username or "", "password": mdp ,
            "email": user.email or "", "classe": eleve.classe if hasattr(eleve,'classe') else None, "ldn": eleve.ldn, "ddn": "" if not eleve.ddn else eleve.ddn.strftime('%d/%m/%Y'), "ine": eleve.ine, "lv1": eleve.lv1, "lv2": eleve.lv2 } for user, eleve, mdp in zip(form.users,form.eleves,form.mdp)]
            return eleveajout(request, initial = initial)
    return render(request,'administrateur/elevecsv.html',{'form':form})

@ip_filter
def colleurcsv(request):
    """Renvoie la vue de la page d'ajout de colleurs via un fichier CSV"""
    form = CsvColleurForm(request.POST or None, request.FILES or None, initial = {'nom':'Nom','prenom':'Prénom','email':'Adresse mail', 'identifiant': 'Identifiant', 'motdepasse': 'Mot de passe', 'nommatieres': 'Matières', 'nomclasses': 'Classes'})
    if form.is_valid():
        if form.cleaned_data["importdirect"]:
            try:
                form.save()
                return redirect("gestion_colleur")
            except Exception as e:
                messages.error(request,str(e))
                return redirect('csv_colleur')
        else:
            initial = [{"last_name": user.last_name or "", "first_name": user.first_name or "", "username": user.username or "", "password": mdp ,
            "email": user.email or "", "classe": classes, "matiere": matieres} for user, classes, matieres, mdp in zip(form.users,form.classes,form.matieres,form.mdp)]
            return colleurajout(request, initial = initial)
    return render(request,'administrateur/colleurcsv.html',{'form':form})

@ip_filter
def elevemodif(request, chaine_eleves):
    """Renvoie la vue de la page de modification des élèves dont l'id fait partie de chaine_eleves"""
    listeEleves = Eleve.objects.filter(pk__in=[int(i) for i in chaine_eleves.split("-")]).order_by('user__last_name','user__first_name')
    EleveFormset = formset_factory(EleveForm,extra=0,max_num=listeEleves.count(),formset=EleveFormSet)
    if request.method == 'POST':
        formset = EleveFormset(listeEleves, request.POST, request.FILES)
        if formset.is_valid():
            formset.save()
            return redirect('gestion_eleve')
    else:
        formset = EleveFormset(chaine_eleves=listeEleves,initial=[{'last_name':eleve.user.last_name,'first_name':eleve.user.first_name,'ine':eleve.ine,\
            'ldn': eleve.ldn,'ddn': None if not eleve.ddn else eleve.ddn.strftime('%d/%m/%Y'),'username':eleve.user.username,'email':eleve.user.email,\
            'classe':eleve.classe,'photo':eleve.photo,'lv1':eleve.lv1,'lv2':eleve.lv2, 'option': eleve.option, 'cube':eleve.cube} for eleve in listeEleves])
    return render(request,'administrateur/elevemodif.html',{'pwdmin':PASSWORDMIN, 'pwdspec':PASSWORDSPEC,'formset':formset})

@ip_filter
def elevesuppr(request, id_eleve):
    """Supprime (POST) l'élève dont l'id est id_eleve s'il n'a ni notes ni colles"""
    if request.method != "POST":
        return redirect('gestion_eleve')
    comptes.supprimer_un(request, Eleve, id_eleve, "Élève")
    if est_htmx(request):
        return comptes.page_eleves(request, request.POST)
    return redirect('gestion_eleve')

@ip_filter
def eleveajout(request,initial=None):
    """Renvoie la vue de la page d'ajout d'élèves"""
    if request.method=="POST":
        EleveFormset = formset_factory(EleveFormMdp,extra=0,formset=EleveFormSetMdp)
        if "csv" in request.POST:
            formset = EleveFormset(initial=initial)
        else:
            formset=EleveFormset(request.POST,request.FILES)
            if formset.is_valid():
                formset.save()
                return redirect('gestion_eleve')
    else:
        try:
            classe = Classe.objects.get(pk=request.session['classe'])
        except Exception:
            classe = None
        EleveFormset = formset_factory(EleveFormMdp,extra=0)
        formset=EleveFormset( initial = [{ 'classe' : classe}])
    return render(request,'administrateur/eleveajout.html',{'pwdmin':PASSWORDMIN, 'pwdspec':PASSWORDSPEC,'formset':formset})

@ip_filter
def prof(request):
    """Renvoie la vue de la page de gestion des profs"""
    return render(request,"administrateur/prof.html",{'profs':Prof.objects.listeprofs()})

@ip_filter
def profmodif(request, id_classe):
    """Renvoie la vue de la page de modification des profs de la classe dont l'id est id_classe"""
    classe=get_object_or_404(Classe,pk=id_classe)
    matieres = classe.matieres.all()
    initial=dict()
    initial['profprincipal'] = classe.profprincipal
    for matiere in matieres:
        colleur=Prof.objects.filter(matiere=matiere,classe=classe)
        if colleur.exists():
            initial[str(matiere.pk)]=[prof.colleur for prof in colleur]
    form=ProfForm(classe,request.POST or None,initial=initial)
    if form.is_valid():
        form.save()
        return redirect('gestion_prof')
    return render(request,"administrateur/profmodif.html",{'classe':classe,'matieres':matieres,'form':form})

@ip_filter
def rgpd_eleve(request, eleve_id):
    """Page RGPD d'un élève : données conservées, export PDF, effacement définitif"""
    eleve = get_object_or_404(Eleve.objects.select_related('user', 'classe'), pk=eleve_id)
    donnees = [("note de colle", "notes de colle", Note.objects.filter(eleve=eleve).count()),
               ("message envoyé", "messages envoyés", Message.objects.filter(auteur=eleve.user).count()),
               ("crédit ECTS", "crédits ECTS", NoteECTS.objects.filter(eleve=eleve).count())]
    return render(request, "administrateur/rgpd.html", {'personne': eleve, 'eleve': eleve, 'donnees': donnees,
        'url_pdf': reverse('rgpd_eleve_pdf', args=(eleve.pk,)), 'url_effacer': reverse('eleve_force_efface', args=(eleve.pk,)),
        'url_liste': reverse('gestion_eleve'), 'liste': "Élèves"})

@ip_filter
def rgpd_colleur(request, colleur_id):
    """Page RGPD d'un colleur : données conservées, export PDF, effacement définitif"""
    colleur = get_object_or_404(Colleur.objects.select_related('user'), pk=colleur_id)
    donnees = [("note de colle", "notes de colle", Note.objects.filter(colleur=colleur).count()),
               ("colle du colloscope", "colles du colloscope", Colle.objects.filter(colleur=colleur).count()),
               ("message envoyé", "messages envoyés", Message.objects.filter(auteur=colleur.user).count())]
    return render(request, "administrateur/rgpd.html", {'personne': colleur, 'colleur': colleur, 'donnees': donnees,
        'url_pdf': reverse('rgpd_colleur_pdf', args=(colleur.pk,)), 'url_effacer': reverse('colleur_force_efface', args=(colleur.pk,)),
        'url_liste': reverse('gestion_colleur'), 'liste': "Colleurs"})

@ip_filter
def rgpd_eleve_pdf(request, eleve_id):
    try:
        eleve = Eleve.objects.filter(pk=eleve_id).select_related('user','classe','groupe','lv1','lv2')[0]
    except Exception:
        raise Http404
    nomfichier="RGPD_eleve-{}.pdf".format(eleve.pk)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = "attachment; filename={}".format(nomfichier)
    marge_y = 40
    pdfformat = A4
    titre = "Données personnelles de l'étudiant {}".format(eleve)

    def myFirstPage(canvas, doc):
        canvas.saveState()
        x=pdfformat[0]/2
        y=pdfformat[1]-marge_y
        canvas.setFont("Helvetica-Bold",12)
        canvas.drawCentredString(x,y,titre)
        y-=20
        canvas.drawCentredString(x,y,Config.objects.get_config().nom_etablissement)
        x=pdfformat[0]/2
        y=marge_y
        canvas.setFont("Helvetica-Oblique",8)
        canvas.drawCentredString(x,y,"page n°{}".format(canvas.getPageNumber()))
        canvas.restoreState()

    pdfbuffer = BytesIO()
    doc = SimpleDocTemplate(pdfbuffer)
    doc.leftMargin = doc.rightMargin = 20
    style = ParagraphStyle(name='soustitre',
        fontSize=12,
        alignment = TA_CENTER,
        fontName="Helvetica-Bold",
        borderColor='black',
        borderPadding=(2,0,6,0),
        borderWidth=0,
        backColor='#DDDDDD',
        spaceBefore=0,
        spaceAfter=20)
    stylebis = ParagraphStyle(name='commentaire',
        fontSize=9,
        alignment = TA_LEFT,
        borderColor='black',
        borderPadding=(0,2,0,2),
        borderWidth = 1,
        fontName="Helvetica-Bold")
    par1 = Paragraph("Données utilisateur", style)
    LIST_STYLE = TableStyle([('GRID',(0,0),(-1,-1),1,(0,0,0))
                                        ,('VALIGN',(0,0),(-1,-1),'MIDDLE')
                                        ,('ALIGN',(0,0),(-1,-1),'CENTRE')
                                        ,('FACE',(0,0),(-1,-1),"Helvetica-Bold")
                                        ,('SIZE',(0,0),(-1,-1),9)])
    data = [("Nom:", eleve.user.last_name.upper()),
    ("Prénom:", eleve.user.first_name.title()),
    ("Identifiant:", eleve.user.username)]
    if eleve.user.email:
        data.append(('Email:', eleve.user.email))
    if eleve.user.date_joined:
        data.append(('ajouté le:', eleve.user.date_joined.strftime("%d/%m/%Y à %Hh%M")))
    if eleve.user.last_login:
        data.append(('Dernière connexion le:', eleve.user.last_login.strftime("%d/%m/%Y à %Hh%M")))
    if eleve.ine:
        data.append(('Numéro INE:', eleve.ine))
    if eleve.ddn:
        data.append(('Date de naissance:', eleve.ddn.strftime("%d/%m/%Y")))
    if eleve.ldn:
        data.append(('Lieu de naissance:', eleve.ldn))
    if eleve.classe:
        data.append(('Classe:', eleve.classe.nom))
    if eleve.groupe:
        data.append(('Groupe:', eleve.groupe.nom))
    if eleve.lv1:
        data.append(('LV1:', eleve.lv1.nom.title()))
    if eleve.lv2:
        data.append(('LV2', eleve.lv2.nom.title()))
    if eleve.photo:
        image = Image(join(MEDIA_ROOT, str(eleve.photo)))
        image.drawHeight = 80
        image.drawWidth = 60
        data.append(('Photo', image))
    t=Table(data, colWidths=200, repeatRows = 1)
    t.setStyle(LIST_STYLE)
    story = [par1, t, PageBreak()]
    if Note.objects.filter(eleve = eleve).exists(): # si l'élève a des notes:
        par2 = Paragraph("Notes de colle", style)
        story.append(par2)
        notes = Note.objects.filter(eleve = eleve).select_related('eleve__user','matiere','colleur__user').order_by('-date_colle', '-heure')
        LISTE_NOTES = list(range(21)) + ["n.n", "abs."]
        for note in notes:
            data = [(note.date_colle.strftime('%d/%m/%Y'), "{}h{:02d}".format(note.heure//60, note.heure%60), str(note.colleur), str(note.matiere), str(LISTE_NOTES[note.note]))]
            t=Table(data, colWidths=(80, 60, 170, 170, 60))
            t.setStyle(LIST_STYLE)
            story.append(t)
            if note.commentaire:
                par = Paragraph("<u>commentaire:</u> " + note.commentaire.replace("\n", "<br/>"), stylebis)
                story.append(par)
        story.append(PageBreak())
    if NoteECTS.objects.filter(eleve = eleve).exists(): # si l'élève a des notes ECTS
        par2 = Paragraph("Notes ECTS", style)
        story.append(par2)
        LISTE_NOTES_ECTS = "ABCDEF"
        notesECTS = NoteECTS.objects.filter(eleve = eleve).select_related('matiereECTS').order_by('semestre','matiereECTS__nom')
        data = [("semestre", "matière", "note")]
        data += [(note.semestre, note.matiere.nom, LISTE_NOTES_ECTS[note.note]) for note in notesECTS]
        t=Table(data, colWidths=(50, 200, 50), repeatRows = 1)
        t.setStyle(LIST_STYLE)
        story.append(t)
        story.append(PageBreak())
    if Message.objects.filter(auteur = eleve.user).exists(): # si l'élève a envoyé des messages
        par2 = Paragraph("Messages envoyés", style)
        story.append(par2)
        messages = Message.objects.filter(auteur = eleve.user)
        for message in messages:
            texte = "<u>Envoyé le</u> {} <br/> <u>à</u>: {} <br/> <u>sujet</u>: {} <br/> {}".format(message.date.strftime("%d/%m/%Y à %Hh%M"),
                message.listedestinataires, message.titre, texte_pour_pdf(message.corps))
            par = Paragraph(texte, stylebis)
            story.append(par)
    doc.build(story, onFirstPage=myFirstPage, onLaterPages=myFirstPage)
    fichier = pdfbuffer.getvalue()
    pdfbuffer.close()
    response.write(fichier)
    return response

@ip_filter
def eleve_force_efface(request, eleve_id):
    """Efface définitivement un élève (POST) : ses notes sont gardées sans nom ni commentaire
    (moyennes de classe, heures des colleurs), le reste de ses données est supprimé."""
    eleve = get_object_or_404(Eleve, pk=eleve_id)
    if request.method != "POST":
        return redirect('rgpd_eleve', eleve.pk)
    nom = str(eleve)
    with transaction.atomic():# on fait tout ou rien
        # on met l'élève à None pour toutes ses notes et on efface les commentaires, l'élève devient élève fictif sur ces notes
        # il ne faut pas effacer les notes sinon le décompte des heures pour les colleurs va être faussé.
        Note.objects.filter(eleve=eleve).update(eleve=None, commentaire="")
        Colle.objects.filter(eleve=eleve).delete()
        # on efface tous ses messages envoyés
        Message.objects.filter(auteur=eleve.user).delete()
        Destinataire.objects.filter(user=eleve.user).delete()
        # on efface les éventuels crédits ECTS
        NoteECTS.objects.filter(eleve=eleve).delete()
        # on efface l'élève
        eleve.delete()
    messages.success(request, "L'élève {} a été définitivement effacé.".format(nom))
    return redirect('gestion_eleve')

@ip_filter
def rgpd_colleur_pdf(request, colleur_id):
    try:
        colleur = Colleur.objects.filter(pk=colleur_id).select_related('user').prefetch_related('classes','matieres')[0]
    except Exception:
        raise Http404
    nomfichier="RGPD_colleur-{}.pdf".format(colleur.pk)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = "attachment; filename={}".format(nomfichier)
    marge_y = 40
    pdfformat = A4
    titre = "Données personnelles du colleur {}".format(colleur)

    def myFirstPage(canvas, doc):
        canvas.saveState()
        x=pdfformat[0]/2
        y=pdfformat[1]-marge_y
        canvas.setFont("Helvetica-Bold",12)
        canvas.drawCentredString(x,y,titre)
        y-=20
        canvas.drawCentredString(x,y,Config.objects.get_config().nom_etablissement)
        x=pdfformat[0]/2
        y=marge_y
        canvas.setFont("Helvetica-Oblique",8)
        canvas.drawCentredString(x,y,"page n°{}".format(canvas.getPageNumber()))
        canvas.restoreState()

    pdfbuffer = BytesIO()
    doc = SimpleDocTemplate(pdfbuffer)
    doc.leftMargin = doc.rightMargin = 20
    style = ParagraphStyle(name='soustitre',
        fontSize=12,
        alignment = TA_CENTER,
        fontName="Helvetica-Bold",
        borderColor='black',
        borderPadding=(2,0,6,0),
        borderWidth=0,
        backColor='#DDDDDD',
        spaceBefore=0,
        spaceAfter=20)
    stylebis = ParagraphStyle(name='commentaire',
        fontSize=9,
        alignment = TA_LEFT,
        borderColor='black',
        borderPadding=(0,2,0,2),
        borderWidth = 1,
        fontName="Helvetica-Bold")
    par1 = Paragraph("Données utilisateur", style)
    LIST_STYLE = TableStyle([('GRID',(0,0),(-1,-1),1,(0,0,0))
                                        ,('VALIGN',(0,0),(-1,-1),'MIDDLE')
                                        ,('ALIGN',(0,0),(-1,-1),'CENTRE')
                                        ,('FACE',(0,0),(-1,-1),"Helvetica-Bold")
                                        ,('SIZE',(0,0),(-1,-1),9)])
    data = [("Nom:", colleur.user.last_name.upper()),
    ("Prénom:", colleur.user.first_name.title()),
    ("Identifiant:", colleur.user.username)]
    if colleur.user.email:
        data.append(('Email:', colleur.user.email))
    if colleur.user.date_joined:
        data.append(('ajouté le:', colleur.user.date_joined.strftime("%d/%m/%Y à %Hh%M")))
    if colleur.user.last_login:
        data.append(('Dernière connexion le:', colleur.user.last_login.strftime("%d/%m/%Y à %Hh%M")))
    if colleur.classes:
        data.append(('Classes:', ";".join([classe.nom for classe in colleur.classes.all()])))
    if colleur.matieres:
        data.append(('Matières:', ";".join([str(matiere) for matiere in colleur.matieres.all()])))
    if Prof.objects.filter(colleur = colleur).exists():
        data.append(('Professeur:', ";".join([str(prof.matiere) + "/" + prof.classe.nom for prof in Prof.objects.filter(colleur = colleur).all()])))
    t=Table(data, colWidths=200, repeatRows = 1)
    t.setStyle(LIST_STYLE)
    story = [par1, t, PageBreak()]
    if Note.objects.filter(colleur = colleur).exists(): # si le colleur a des notes:
        par2 = Paragraph("Notes de colle", style)
        story.append(par2)
        notes = Note.objects.filter(colleur = colleur).select_related('eleve__user','matiere','colleur__user').order_by('-date_colle', '-heure')
        LISTE_NOTES = list(range(21)) + ["n.n", "abs."]
        for note in notes:
            data = [(note.date_colle.strftime('%d/%m/%Y'), "{}h{:02d}".format(note.heure//60, note.heure%60), str(note.eleve), str(note.matiere), str(LISTE_NOTES[note.note]))]
            t=Table(data, colWidths=(80, 60, 170, 170, 60))
            t.setStyle(LIST_STYLE)
            story.append(t)
            if note.commentaire:
                par = Paragraph("<u>commentaire:</u> " + note.commentaire.replace("\n", "<br/>"), stylebis)
                story.append(par)
        story.append(PageBreak())
    if Message.objects.filter(auteur = colleur.user).exists(): # si le colleur a envoyé des messages
        par2 = Paragraph("Messages envoyés", style)
        story.append(par2)
        messages = Message.objects.filter(auteur = colleur.user)
        for message in messages:
            texte = "<u>Envoyé le</u> {} <br/> <u>à</u>: {} <br/> <u>sujet</u>: {} <br/> {}".format(message.date.strftime("%d/%m/%Y à %Hh%M"),
                message.listedestinataires, message.titre, texte_pour_pdf(message.corps))
            par = Paragraph(texte, stylebis)
            story.append(par)
    doc.build(story, onFirstPage=myFirstPage, onLaterPages=myFirstPage)
    fichier = pdfbuffer.getvalue()
    pdfbuffer.close()
    response.write(fichier)
    return response

@ip_filter
def colleur_force_efface(request, colleur_id):
    """Efface définitivement un colleur (POST) : ses notes sont gardées sans colleur, ses colles du
    colloscope et ses messages sont supprimés."""
    colleur = get_object_or_404(Colleur, pk=colleur_id)
    if request.method != "POST":
        return redirect('rgpd_colleur', colleur.pk)
    nom = str(colleur)
    with transaction.atomic():
        Note.objects.filter(colleur = colleur).update(colleur = None)
        Colle.objects.filter(colleur = colleur).delete()
        Message.objects.filter(auteur = colleur.user).delete()
        Destinataire.objects.filter(user = colleur.user).delete()
        colleur.delete()
    messages.success(request, "Le colleur {} a été définitivement effacé.".format(nom))
    return redirect('gestion_colleur')

@ip_filter
def nouvelle_annee(request):
    """Renvoie la vue de la page de reinitialisation de la bdd entre 2 années"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    return render(request,"administrateur/nouvelle_annee.html")

@ip_filter
def nouvelle_annee_confirm(request):
    """nettoie la base de données pour la nouvelle année scolaire et affiche un message de confirmation"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    command = NouvelleAnnee()
    messages.info(request, "\n".join(command.reinit()))
    return redirect('action_admin')

@ip_filter
def sauvebdd(request):
    """Renvoie la vue de la page de gestion des sauvegardes de la base de donnée et des fichiers média"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    fichiers_bz2 = sorted([f.split("_")[1].split(".")[0] for f in os.listdir(BACKUP_ROOT) if f[-4:] == ".bz2"], reverse=True)
    fichiers_xz = [os.path.isfile(os.path.join(BACKUP_ROOT,"ecolle-media_{}.tar.xz".format(f)))
    for f in fichiers_bz2] # on regarde s'il y a des fichiers média associés
    return render(request,"administrateur/sauvegardes.html", {'sauvegardes': zip(fichiers_bz2,fichiers_xz)})

@ip_filter
def sauvegarde_bdd(request, media):
    """Effectue une sauvegarde de la base de données et renvoie sur les pages des sauvegardes
    le paramètre media indique si l'on doit inclure (1) ou pas (0) les fichiers media"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    command = Backup()
    try:
        taille, comp = command.json_backup()
        messages.success(request, "sauvegarde de la base de données effectuée avec succès, taille:{} octets, taux de compression: {:.02f}".format(taille, comp))
    except Exception as e:
        messages.error(request, str(e))
    if media == "1":
        try:
            taille, comp = command.media_backup()
            messages.success(request, "sauvegarde des fichiers média effectuée avec succès, taille:{} octets, taux de compression: {}".format(taille, comp))
        except Exception as e:
            messages.error(request, str(e))
    return redirect('gestion_sauvebdd')

@ip_filter
def suppr_sauvegarde(request, date):
    """supprime la sauvegarde de date indiquée et renvoie la page sur les différentes sauvegardes"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    try:
        fichier_bz2 = os.path.join(BACKUP_ROOT,"ecolle_{}.json.bz2".format(date))
        os.remove(fichier_bz2)
    except Exception as e:
        messages.error(request, "Erreur dans la suppression de la sauvegarde de la Base de données: {}".format(e))
    try:
        fichier_xz = os.path.join(BACKUP_ROOT,"ecolle_{}.json.bz2".format(date))
        if os.path.isfile(fichier_xz):
            os.remove(fichier_xz)
    except Exception as e:
        messages.error(request, "Erreur dans la suppression de la sauvegarde des fichiers : {}".format(e))
    return redirect('gestion_sauvebdd')

@ip_filter
def restaure_sauvegarde(request, date):
    """renvoie la page de restauration de la sauvegarde de la date indiquée"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    return render(request, "administrateur/restaure_sauvegarde.html", {'date': date})

@ip_filter
def restaure_sauvegarde_confirm(request, date, choix):
    """restaure le système à la sauvegarde en question, selon le choix fait concernant les fichiers média"""
    if not GESTION_ADMIN_BDD:
        return HttpResponseForbidden("Vous n'avez pas les droits suffisants pour accéder à cette page")
    command = Restore()
    fichier_bz2 = os.path.join(BACKUP_ROOT,"ecolle_{}.json.bz2".format(date))
    fichier_xz = os.path.join(BACKUP_ROOT,"ecolle_{}.json.bz2".format(date))
    try:
        command.gere_media(fichier_xz, choix)
    except Exception as e:
        messages.error(request, str(e))
    try:
        command.gere_json(fichier_bz2)
    except Exception as e:
        messages.error(request, str(e))
    return redirect("gestion_sauvebdd")
