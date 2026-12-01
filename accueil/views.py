#-*- coding: utf-8 -*-
from django.http import HttpResponseForbidden, Http404, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F
from django.urls import reverse
from urllib.parse import urlencode
from accueil import messagerie
from accueil.models import Classe, Colleur, Message, Destinataire, Config, Prof
from accueil.htmx import est_htmx, rendre, rediriger
from accueil.texte_riche import apercu, citer
from accueil.forms import ConnexionForm, UserForm, UserProfprincipalForm, UserProfForm, EcrireForm
from django.contrib import messages as messagees
from ecolle.settings import IP_FILTRE_ADMIN, IP_FILTRE_ADRESSES
import re
import qrcode as qr
from django.db.models import Q
from io import BytesIO

def ip_admin_autorisee(request):
	"""Renvoie True si l'adresse IP de la requête peut accéder à l'espace administrateur"""
	if not IP_FILTRE_ADMIN:
		return True
	user_ip = request.META['REMOTE_ADDR']
	return any(re.compile(ip).match(user_ip) for ip in IP_FILTRE_ADRESSES)

def redirection_role(request, user):
	"""Renvoie la redirection vers l'espace correspondant au rôle de l'utilisateur, ou None"""
	if user.username == "admin":
		return redirect('action_admin')
	if user.username == "Secrétariat":
		return redirect('action_secret')
	if user.colleur:
		return redirect('action_colleur')
	if user.eleve:
		return redirect('action_eleve')
	return None

def home(request):
	"""Page de connexion unique : identifie l'utilisateur et le redirige vers l'espace de son rôle
	(élève, colleur, secrétariat ou administrateur). S'il est déjà connecté, le redirige directement."""
	user = request.user
	if user.is_authenticated:
		reponse = redirection_role(request, user)
		if reponse:
			return reponse
	error = False
	form = ConnexionForm(request.POST or None)
	if form.is_valid():
		user = authenticate(username=form.cleaned_data['username'], password=form.cleaned_data['password'])
		autorise = (user is not None and user.is_active
			and (user.username != "admin" or ip_admin_autorisee(request))
			and (not user.colleur or user.colleur.matieres.exists()))
		if autorise:
			login(request, user)
			if user.colleur:
				request.session['matiere'] = user.colleur.matieres.all()[0].pk
			reponse = redirection_role(request, user)
			if reponse:
				return reponse
			logout(request)
		error = True
	return render(request, 'accueil/home.html', {'form': form, 'error': error})

def deconnexion(request):
	"""Déconnecte l'utilisateur courant et redirige vers la page d'accueil"""
	logout(request)
	return redirect('accueil')

@login_required(login_url='accueil')
def profil(request):
	"""Renvoie la vue du profil où on peut modifier son email et/ou son mot de passe"""
	user=request.user
	if not user.is_authenticated:
		return HttpResponseForbidden("Vous devez être connecté pour accéder à cette page")
	profprincipal = bool(user.colleur and Classe.objects.filter(profprincipal=user.colleur))
	if profprincipal:
		classes = Classe.objects.filter(profprincipal=user.colleur)
		initial = {'email':user.email}
		for classe in classes:
			initial["{}_groupe".format(classe.pk)] = Colleur.objects.filter(colleurprof__classe=classe,colleurprof__modifgroupe=True)
			initial["{}_colloscope".format(classe.pk)] = Colleur.objects.filter(colleurprof__classe=classe,colleurprof__modifcolloscope=True)
		form = UserProfprincipalForm(user.colleur,classes,request.POST or None,instance = user, initial = initial)
		if form.is_valid():
			form.save()
			return redirect('accueil')
	elif Prof.objects.filter(colleur=user.colleur).exists():
		form = UserProfForm(user.colleur,request.POST or None,instance = user,initial = {'email':user.email})
		if form.is_valid():
			form.save()
			return redirect('accueil')
	else:
		form=UserForm(request.POST or None,instance = user)
		if form.is_valid():
			form.save()
			return redirect('accueil')
	return render(request,"accueil/profil.html",{'form':form})

# ---------- Messagerie (lot 2) : règles dans accueil/messagerie.py ----------

MESSAGES_PAR_PAGE = 25


def pluriel(nombre, singulier, pluriel=None):
	"""« 1 message », « 3 messages »."""
	return "{} {}".format(nombre, singulier if nombre <= 1 else (pluriel or singulier + "s"))


def peut_composer(user):
	"""Un élève n'écrit de nouveaux messages que si l'administrateur l'a permis."""
	return not user.eleve_id or Config.objects.get_config().message_eleves


def _filtres_boite(donnees):
	"""(boîte, recherche, page) lus dans les paramètres d'une requête (GET ou POST)."""
	filtre = donnees.get('boite', 'tous')
	if filtre not in dict(messagerie.BOITES):
		filtre = 'tous'
	return filtre, donnees.get('q', '').strip()[:100], donnees.get('page', 1)


def _contexte_boite(request, filtre, recherche, page):
	"""Contexte de la boîte de réception (page entière et fragment htmx)."""
	user = request.user
	page = Paginator(messagerie.boite(user, filtre, recherche), MESSAGES_PAR_PAGE).get_page(page)
	envoyes = [m.pk for m in page if messagerie.est_envoye(m, user)]
	lectures = {ligne['message']: ligne for ligne in Destinataire.objects.filter(message__in=envoyes)
		.values('message').annotate(total=Count('pk'), lus=Count('pk', filter=Q(lu=True)))}
	for m in page:
		m.envoye = messagerie.est_envoye(m, user)
		m.extrait = apercu(m.corps)
		m.lecture = lectures.get(m.pk)
	parametres = {'boite': filtre}
	if recherche:
		parametres['q'] = recherche
	return {
		'page': page, 'boite': filtre, 'recherche': recherche, 'boites': messagerie.BOITES,
		'nonlus': user.messagesnonlus(), 'peut_composer': peut_composer(user),
		'parametres': urlencode(parametres), 'htmx': est_htmx(request),
	}


@login_required(login_url='accueil')
def messages(request):
	"""Boîte de réception : messages reçus et envoyés, filtres, recherche et pagination (la liste
	seule pour htmx). En POST : suppression ou marquage comme lu des messages cochés."""
	user = request.user
	if request.method == 'POST':
		filtre, recherche, page = _filtres_boite(request.POST)
		coches = set(request.POST.getlist('message'))
		choisis = [m for m in messagerie.boite(user) if str(m.pk) in coches]
		if not choisis:
			messagees.warning(request, "Aucun message sélectionné.")
		elif request.POST.get('action') == 'lu':
			nb = sum(messagerie.marquer_lu(m, user) for m in choisis)
			if nb:
				messagees.success(request, "{} comme {}.".format(
					pluriel(nb, "message marqué", "messages marqués"), "lus" if nb > 1 else "lu"))
			else:
				messagees.info(request, "Les messages sélectionnés étaient déjà lus.")
		else:
			for m in choisis:
				messagerie.supprimer_pour(m, user)
			messagees.success(request, "{}.".format(
				pluriel(len(choisis), "message supprimé", "messages supprimés")))
		if not est_htmx(request):  # retour à la même liste
			parametres = {cle: valeur for cle, valeur, defaut in (('boite', filtre, 'tous'), ('q', recherche, ''),
				('page', str(page), '1')) if valeur != defaut}
			return redirect(reverse('messages') + ('?' + urlencode(parametres) if parametres else ''))
	else:
		filtre, recherche, page = _filtres_boite(request.GET)
	return rendre(request, "accueil/messages.html", _contexte_boite(request, filtre, recherche, page),
		fragment="accueil/partials/messages_liste.html")


def _piece_jointe(message):
	"""{extension, taille en octets ou None} de la pièce jointe, None s'il n'y en a pas."""
	if not message.pj:
		return None
	nom = message.pj.name
	extension = nom.rsplit('.', 1)[-1].upper() if '.' in nom else ''
	try:
		taille = message.pj.size
	except OSError:  # fichier absent du disque
		taille = None
	return {'extension': extension, 'taille': taille}


@login_required(login_url='accueil')
def message(request, id_message):
	"""Lecture d'un message (envoyé ou reçu) ; un message reçu est marqué comme lu."""
	user = request.user
	message = messagerie.message_visible(user, id_message)
	if message is None:
		raise Http404("Message non trouvé")
	messagerie.marquer_lu(message, user)
	repondre, repondre_tous = messagerie.droits_reponse(message, user)
	envoye = messagerie.est_envoye(message, user)
	# qui a lu le message : seulement pour son auteur
	lecteurs = list(Destinataire.objects.filter(message=message).select_related('user')
		.order_by('user__last_name', 'user__first_name')) if envoye else []
	return render(request, "accueil/message.html", {
		'message': message, 'envoye': envoye,
		'repondre': repondre, 'repondre_tous': repondre_tous,
		'lecteurs': lecteurs, 'nb_lus': sum(desti.lu for desti in lecteurs),
		'pj': _piece_jointe(message),
	})


@login_required(login_url='accueil')
def message_supprimer(request, id_message):
	"""Retire un message de la messagerie de l'utilisateur (POST seulement ; un GET ramène au
	message sans rien modifier)."""
	message = messagerie.message_visible(request.user, id_message)
	if message is None:
		raise Http404("Message non trouvé")
	if request.method != 'POST':
		return redirect('message', message.pk)
	titre = message.titre
	messagerie.supprimer_pour(message, request.user)
	messagees.success(request, "Message « {} » supprimé.".format(titre))
	return rediriger(request, 'messages')


def _page_ecrire(request, form, reponse_a=None):
	return render(request, "accueil/ecrire.html", {
		'form': form, 'reponse_a': reponse_a,
		'raccourcis': form.destinataires.raccourcis(), 'noms': form.noms(),
	})


@login_required(login_url='accueil')
def ecrire(request):
	"""Écriture d'un nouveau message. Paramètre GET « a » (répétable) : destinataires
	présélectionnés (clés du sélecteur, par exemple ?a=u:12 ou ?a=groupe:3)."""
	user = request.user
	if not peut_composer(user):
		return HttpResponseForbidden("Vous n'avez pas le droit d'écrire un message")
	destinataires = messagerie.destinataires_possibles(user)
	initial = {'destinataires': [cle for cle in request.GET.getlist('a') if cle in destinataires.par_cle]}
	form = EcrireForm(user, destinataires, request.POST or None, request.FILES or None,
		instance=Message(auteur=user), initial=initial)
	if form.is_valid():
		form.save()
		messagees.success(request, "Message envoyé à {}.".format(pluriel(len(form.utilisateurs), "destinataire")))
		return redirect('messages')
	return _page_ecrire(request, form)


def _repondre(request, message_id, tous):
	"""Réponse au message `message_id` : à son auteur, ou à tous ses participants."""
	user = request.user
	message = messagerie.message_visible(user, message_id)
	if message is None:
		raise Http404("Message non trouvé")
	repondre, repondre_tous = messagerie.droits_reponse(message, user)
	if not (repondre_tous if tous else repondre):
		if not tous and messagerie.est_envoye(message, user):
			raise Http404("On ne répond pas à son propre message")  # « répondre à tous » seulement
		return HttpResponseForbidden("Vous n'avez pas le droit de répondre à ce message")
	destinataires = messagerie.destinataires_reponse(message, user, tous)
	titre = message.titre if message.titre.lower().startswith("re:") else "Re: " + message.titre
	form = EcrireForm(user, destinataires, request.POST or None, request.FILES or None,
		instance=Message(auteur=user),
		initial={'destinataires': list(destinataires.par_cle), 'titre': titre[:100], 'corps': citer(message)})
	if form.is_valid():
		form.save()
		Destinataire.objects.filter(message=message, user=user).update(reponses=F('reponses') + 1)
		messagees.success(request, "Réponse envoyée à {}.".format(pluriel(len(form.utilisateurs), "destinataire")))
		return redirect('messages')
	return _page_ecrire(request, form, reponse_a=message)


@login_required(login_url='accueil')
def repondre(request, message_id):
	"""Réponse à l'auteur d'un message reçu."""
	return _repondre(request, message_id, tous=False)


@login_required(login_url='accueil')
def repondreatous(request, message_id):
	"""Réponse à l'auteur et à tous les destinataires d'un message."""
	return _repondre(request, message_id, tous=True)


@login_required(login_url='accueil')
def qrcode(request):
	return render(request,"accueil/qrcode.html")

@login_required(login_url='accueil')
def qrcodepng(request):
	url = request.build_absolute_uri('/')
	img = qr.make(url)
	buffer = BytesIO()
	img.save(buffer,format="PNG")
	response = HttpResponse(content_type='image/png')
	response.write(buffer.getvalue())
	buffer.close()
	return response