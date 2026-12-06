"""Page « Sauvegardes » de l'administrateur (lot 5f) : liste, création, import, téléchargement,
suppression, réglage de conservation et restauration. Le travail est fait par
accueil/sauvegardes.py (commun avec `manage.py backup` / `restore`) ; les vues décorées
(`@ip_filter`) sont dans administrateur/views.py.

Gabarits : administrateur/sauvegardes.html, restaure_sauvegarde.html ; script
public/javascript/sauvegardes.js (bouton occupé pendant les opérations longues).
Accessible seulement si GESTION_ADMIN_BDD (ecolle/config.py)."""
import logging
import os

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.template.defaultfilters import filesizeformat

from accueil import sauvegardes
from accueil.sauvegardes import FICHIERS_AUCUN, FICHIERS_FUSIONNER, FICHIERS_REMPLACER, ErreurSauvegarde

logger = logging.getLogger(__name__)


def autorise():
    return getattr(settings, "GESTION_ADMIN_BDD", False)


def interdit():
    return HttpResponseForbidden("La gestion de la base depuis l'interface est désactivée "
                                 "(réglage GESTION_ADMIN_BDD de ecolle/config.py).")


# ---------- formulaires ----------

class CreationForm(forms.Form):
    fichiers = forms.BooleanField(
        required=False, label="Inclure les fichiers déposés",
        help_text="Photos des élèves, programmes, documents, pièces jointes : plus long et plus volumineux.")


class ImportForm(forms.Form):
    base = forms.FileField(
        label="Base de données", help_text="Fichier ecolle_….json.bz2 téléchargé depuis cette page.",
        widget=forms.ClearableFileInput(attrs={"accept": ".bz2,.json"}))
    fichiers = forms.FileField(
        required=False, label="Fichiers déposés (facultatif)", help_text="Archive ecolle-media_….tar.xz.",
        widget=forms.ClearableFileInput(attrs={"accept": ".xz"}))

    def clean_base(self):
        fichier = self.cleaned_data["base"]
        if not fichier.name.lower().endswith((".bz2", ".json")):
            raise ValidationError("Déposez le fichier de base d'une sauvegarde (ecolle_….json.bz2).")
        return fichier

    def clean_fichiers(self):
        fichier = self.cleaned_data.get("fichiers")
        if fichier and not fichier.name.lower().endswith(".xz"):
            raise ValidationError("Déposez l'archive des fichiers d'une sauvegarde (ecolle-media_….tar.xz).")
        return fichier


class ConservationForm(forms.Form):
    limiter = forms.BooleanField(required=False, label="Garder seulement les")
    nombre = forms.IntegerField(
        min_value=1, max_value=999, label="dernières sauvegardes",
        widget=forms.NumberInput(attrs={"class": "form-control form-control-sm ec-nombre-court"}))


class RestaurationForm(forms.Form):
    fichiers = forms.ChoiceField(
        label="Fichiers déposés", widget=forms.RadioSelect, initial=FICHIERS_AUCUN, required=False, choices=[
            (FICHIERS_AUCUN, "Ne pas toucher aux fichiers actuels"),
            (FICHIERS_REMPLACER, "Remplacer les fichiers actuels par ceux de la sauvegarde"),
            (FICHIERS_FUSIONNER, "Ajouter ceux de la sauvegarde aux fichiers actuels (en écrasant les doublons)"),
        ])


# ---------- vues ----------

def trouver_ou_404(ident):
    sauvegarde = sauvegardes.trouver(ident)
    if sauvegarde is None:
        raise Http404("Sauvegarde introuvable")
    return sauvegarde


def signaler_conservation(request, supprimees):
    if supprimees:
        messages.info(request, "{} ancienne{s} sauvegarde{s} supprimée{s} (réglage de conservation) : {}.".format(
            len(supprimees), ", ".join(s.libelle[3:] for s in supprimees), s="s" if len(supprimees) > 1 else ""))


def page(request, import_form=None, status=200):
    if not autorise():
        return interdit()
    liste = sauvegardes.liste_sauvegardes()
    connues = sauvegardes.migrations_connues()
    for sauvegarde in liste:
        sauvegarde.recente = sauvegarde.plus_recente(connues)
    regle = sauvegardes.reglages()
    a_supprimer = max(0, len(liste) + 1 - regle["nombre"]) if regle["limiter"] else 0
    return render(request, "administrateur/sauvegardes.html", {
        "sauvegardes": liste,
        "total": sum(s.taille for s in liste),
        "creation": CreationForm(),
        "import_form": import_form or ImportForm(),
        "regle": regle,
        "a_supprimer": a_supprimer,
        "version": getattr(settings, "VERSION_ECOLLE", ""),
    }, status=status)


def creer(request):
    if not autorise():
        return interdit()
    if request.method != "POST":
        return redirect("gestion_sauvebdd")
    form = CreationForm(request.POST)
    form.is_valid()
    try:
        sauvegarde = sauvegardes.creer_sauvegarde(fichiers=form.cleaned_data.get("fichiers", False))
    except Exception as e:
        logger.exception("Sauvegarde impossible")
        messages.error(request, "La sauvegarde a échoué : {}".format(e))
        return redirect("gestion_sauvebdd")
    texte = "Sauvegarde effectuée : base ({})".format(filesizeformat(sauvegarde.taille_base))
    if sauvegarde.a_fichiers:
        texte += " et fichiers déposés ({})".format(filesizeformat(sauvegarde.taille_fichiers))
    messages.success(request, texte + ".")
    if sauvegarde.restes:
        messages.info(request, "Restes d'anciennes sauvegardes interrompues supprimés : {}.".format(
            ", ".join(sauvegarde.restes)))
    signaler_conservation(request, sauvegardes.appliquer_conservation(proteger={sauvegarde.ident}))
    return redirect("gestion_sauvebdd")


def importer(request):
    if not autorise():
        return interdit()
    if request.method != "POST":
        return redirect("gestion_sauvebdd")
    form = ImportForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            sauvegarde = sauvegardes.importer(form.cleaned_data["base"], form.cleaned_data.get("fichiers"))
        except ErreurSauvegarde as e:
            form.add_error("base", str(e))
        except Exception as e:
            logger.exception("Import d'une sauvegarde impossible")
            form.add_error(None, "L'import a échoué : {}".format(e))
        else:
            messages.success(request, "Sauvegarde importée et vérifiée : elle est en tête de la liste. "
                                      "Utilisez son bouton « Restaurer » pour la charger.")
            signaler_conservation(request, sauvegardes.appliquer_conservation(proteger={sauvegarde.ident}))
            return redirect("gestion_sauvebdd")
    messages.error(request, "La sauvegarde n'a pas été importée : voir le formulaire « Importer ».")
    return page(request, import_form=form, status=400)


def conservation(request):
    if not autorise():
        return interdit()
    if request.method != "POST":
        return redirect("gestion_sauvebdd")
    form = ConservationForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Nombre de sauvegardes à garder invalide (entre 1 et 999).")
        return redirect("gestion_sauvebdd")
    limiter, nombre = form.cleaned_data["limiter"], form.cleaned_data["nombre"]
    sauvegardes.enregistrer_reglages(limiter, nombre)
    if limiter:
        messages.success(request, "Réglage enregistré : après chaque nouvelle sauvegarde, seules les {} dernières "
                                  "sont gardées.".format(nombre))
    else:
        messages.success(request, "Réglage enregistré : toutes les sauvegardes sont gardées.")
    return redirect("gestion_sauvebdd")


def telecharger(request, ident, quoi):
    if not autorise():
        return interdit()
    sauvegarde = trouver_ou_404(ident)
    if quoi == "fichiers":
        if not sauvegarde.a_fichiers:
            raise Http404("Cette sauvegarde ne contient pas les fichiers déposés")
        chemin = sauvegarde.chemin_fichiers
    else:
        chemin = sauvegarde.chemin_base
    return FileResponse(open(chemin, "rb"), as_attachment=True, filename=os.path.basename(chemin))


def supprimer(request, ident):
    if not autorise():
        return interdit()
    if request.method != "POST":
        return redirect("gestion_sauvebdd")
    sauvegarde = trouver_ou_404(ident)
    try:
        sauvegardes.supprimer(ident)
    except OSError as e:
        messages.error(request, "Impossible de supprimer la sauvegarde {} : {}".format(sauvegarde.libelle, e))
    else:
        messages.success(request, "Sauvegarde {} supprimée.".format(sauvegarde.libelle))
    return redirect("gestion_sauvebdd")


def restaurer(request, ident):
    if not autorise():
        return interdit()
    sauvegarde = trouver_ou_404(ident)
    form = RestaurationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        fichiers = (form.cleaned_data["fichiers"] or FICHIERS_AUCUN) if sauvegarde.a_fichiers else FICHIERS_AUCUN
        try:
            resultat = sauvegardes.restaurer(sauvegarde, fichiers=fichiers,
                                             session_a_garder=request.session.session_key)
        except ErreurSauvegarde as e:
            messages.error(request, str(e))
            return redirect("restaurer_sauvegarde", ident)
        except Exception as e:
            logger.exception("Restauration impossible")
            messages.error(request, "La restauration a échoué : {}".format(e))
            return redirect("restaurer_sauvegarde", ident)
        messages.success(request, (
            "Sauvegarde {} restaurée : {eleves} élèves, {colleurs} colleurs, {notes} notes. L'état précédent a été "
            "gardé dans une sauvegarde de sécurité, en tête de la liste. Les autres utilisateurs ont été déconnectés ; "
            "si le mot de passe de l'administrateur était différent dans la sauvegarde, c'est désormais "
            "celui-là.").format(sauvegarde.libelle, **resultat["resume"]))
        if resultat["erreur_fichiers"]:
            messages.error(request, "Les fichiers déposés n'ont pas pu être restaurés : {}".format(
                resultat["erreur_fichiers"]))
        elif fichiers != FICHIERS_AUCUN:
            messages.success(request, "Fichiers déposés restaurés.")
        signaler_conservation(request, resultat["supprimees"])
        return redirect("gestion_sauvebdd")
    return render(request, "administrateur/restaure_sauvegarde.html", {
        "s": sauvegarde, "form": form, "recente": sauvegarde.plus_recente(),
        "version": getattr(settings, "VERSION_ECOLLE", ""),
    })
