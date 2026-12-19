#-*- coding: utf-8 -*-
from django import template
from datetime import timedelta, date
from accueil.models import Classe, Config, Matiere, Information
from accueil.models.matiere import afficher_nom
from django.utils.safestring import mark_safe
from accueil.texte_riche import nettoyer_html
from accueil.statique import url_statique_versionnee
from ecolle.settings import GESTION_ADMIN_BDD, MEDIA_URL

register = template.Library()

@register.simple_tag
def version_ecolle():
    from django.conf import settings
    return settings.VERSION_ECOLLE

@register.simple_tag
def static_v(chemin):
    """Comme {% static %}, avec la date de modification du fichier en paramètre (?v=...) pour que
    les navigateurs rechargent les CSS/JS du projet après une mise à jour."""
    return url_statique_versionnee(chemin)

@register.filter
def texte_riche(texte):
    """Affiche le HTML d'un message ou d'une information après nettoyage (voir accueil/texte_riche.py)"""
    return mark_safe(nettoyer_html(texte))

@register.filter
def media(url):
    return MEDIA_URL + url

@register.filter
def nometab(d):
	return Config.objects.get_config().nom_etablissement

@register.filter
def fromiso(d):
    return date.fromisoformat(d).strftime("%d/%m/%Y")

@register.filter
def lookup(d,key):
    try:
        return d[key]
    except Exception:
        return ""

@register.filter
def integer(n):
    return int(n)

@register.filter
def addtime(temps, ajout):
    return temps+timedelta(days=ajout)

@register.filter
def heurecolle(temps):
	"""Durée en minutes : « 3h », « 3h15 » (minutes écrites seulement s'il y en a). Pour l'heure d'un
	rendez-vous (« 14h00 »), utiliser le filtre `heure`."""
	temps = temps or 0 # car une somme sur un ensemble vide peut renvoyer None
	return "{}h{:02d}".format(temps//60,temps%60) if temps%60 else "{}h".format(temps//60)

@register.filter
def heure(heure):
	return "{}h{:02d}".format(heure//60,(heure%60))

@register.filter
def get_matiere(matiere_id):
    if Matiere.objects.filter(pk=matiere_id).exists():
        return Matiere.objects.get(pk=matiere_id)

@register.filter
def nom_matiere(matiere):
    """Nom affiché d'une matière (`Matiere.nom_affiche`), avec sa langue vivante
    (« Mathématiques », « SII », « Anglais LV1 »)."""
    nom = matiere.nom_affiche
    return "{} LV{}".format(nom, matiere.lv) if matiere.lv else nom

@register.filter
def nom_affiche(nom):
    """Nom de matière venu d'une requête (texte, pas un objet `Matiere`), mis en forme pour
    l'affichage (`accueil.models.matiere.afficher_nom`) : « physique » → « Physique », « SII » → « SII »."""
    return afficher_nom(nom)

@register.filter
def matiere_duree(matiere):
    """Nom affiché d'une matière avec la durée de colle par élève (« Mathématiques – 20 min »)."""
    return "{} – {} min".format(nom_matiere(matiere), matiere.temps)

@register.filter
def image(fichier):
    return fichier.replace('programme','image').replace('pdf','jpg')

@register.filter
def tzip(l1, l2):
    return zip(l1,l2)

@register.simple_tag
def get_admin_bdd():
    return GESTION_ADMIN_BDD

@register.simple_tag
def get_mathjax():
    return Config.objects.get_config().mathjax

@register.simple_tag
def get_app_mobile():
    return Config.objects.get_config().app_mobile

@register.simple_tag
def get_ects():
    return Config.objects.get_config().ects

@register.simple_tag
def get_modifgroupe():
    return Config.objects.get_config().modif_secret_groupe

@register.simple_tag
def get_classes():
    return Classe.objects.all()


@register.simple_tag
def get_informations(user):
    """Informations de page d'accueil visibles par l'utilisateur : celles destinées à son rôle
    et celles destinées à tout le monde (l'administrateur et le secrétariat les voient toutes)."""
    infos = Information.objects.order_by('-date')
    if getattr(user, 'colleur', None):
        return infos.filter(destinataire__in=(1, 3))
    if getattr(user, 'eleve', None):
        return infos.filter(destinataire__in=(2, 3))
    if user.is_authenticated:
        return infos
    return infos.filter(destinataire=3)

@register.filter
def titer(obj):
    return iter(obj)

@register.filter
def tnext(iterable):
    try:
        return next(iterable)
    except Exception:
        return None

@register.filter
def hasMatiere(l,matiere_pk):
    try:
        return any(x == matiere_pk for x,y in l)
    except Exception:
        return False

MOIS_ABREGES = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")

@register.filter(expects_localtime=True)
def date_message(valeur):
    """Date courte d'un message (liste des messages) : l'heure s'il date du jour, sinon le jour et
    le mois, avec l'année s'il ne date pas de l'année en cours."""
    if not valeur:
        return ""
    from django.template.defaultfilters import date as formater
    from django.utils import timezone
    aujourdhui = timezone.localdate() if timezone.is_aware(valeur) else date.today()
    if valeur.date() == aujourdhui:
        return formater(valeur, "H:i")
    texte = "{} {}".format(valeur.day, MOIS_ABREGES[valeur.month - 1])
    return texte if valeur.year == aujourdhui.year else "{} {}".format(texte, valeur.year)

@register.filter
def taille_fichier(octets):
    """Taille lisible d'un fichier : « 820 o », « 12 Ko », « 3,4 Mo »."""
    if octets is None:
        return ""
    if octets < 1024:
        return "{} o".format(octets)
    if octets < 1024 * 1024:
        return "{} Ko".format(round(octets / 1024))
    return "{:.1f} Mo".format(octets / 1024 / 1024).replace(".", ",")

@register.filter
def option(matiere,classe):
    if matiere.lv == 0 and (classe.option1 == matiere or classe.option2 == matiere):
        return "{} ({}min/opt))".format(matiere.nom_affiche, matiere.temps)
    return "{}({})".format(matiere.nom_affiche, "/".join((["LV{}".format(matiere.lv)] if matiere.lv else []) + ["{}min".format(matiere.temps)]))

# ---------- Rendu Bootstrap des formulaires (accueil/formulaires.py, templates/partials/formulaire/) ----------

@register.filter
def type_champ(champ):
    from accueil.formulaires import type_champ as _type_champ
    return _type_champ(champ)

@register.filter
def widget_bootstrap(champ, taille=""):
    from accueil.formulaires import widget_bootstrap as _widget_bootstrap
    return _widget_bootstrap(champ, taille)

@register.filter
def options_bootstrap(champ):
    from accueil.formulaires import options_bootstrap as _options_bootstrap
    return _options_bootstrap(champ)
@register.filter
def dates_semaine(numero):
    """Dates (« 02/09 – 07/09 ») de la semaine de colle de ce numéro, '' si elle n'existe pas :
    premier affichage du sélecteur de semaine (partials/semaine.html)."""
    from accueil.models import Semaine
    from accueil.semaines import dates_semaine as _dates_semaine
    if not str(numero or "").strip().isdigit():
        return ""
    return _dates_semaine(Semaine.objects.filter(numero=int(str(numero).strip())).first())
