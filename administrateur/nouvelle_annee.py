"""Page « Nouvelle année » de l'administrateur : remise à zéro entre deux années scolaires (à gauche :
ce qui sera effacé, ce qui est conservé, confirmation par un mot à recopier) et étapes de préparation
de la rentrée (à droite : liens vers les pages existantes, avec quelques repères tirés de la base).

Le travail est fait par accueil/nouvelle_annee.py (commun avec `manage.py nouvelle_annee`) ; les vues
décorées (`@ip_filter`) sont dans administrateur/views.py. Gabarit : administrateur/nouvelle_annee.html.
Accessible seulement si GESTION_ADMIN_BDD (ecolle/config.py)."""
import logging

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Max, Min
from django.shortcuts import redirect, render
from django.template.defaultfilters import filesizeformat

from accueil import nouvelle_annee, sauvegardes
from accueil.models import Classe, Colleur, Config, Groupe, Information, JourFerie, NoteECTS, Semaine
from administrateur.sauvegardes import autorise, interdit, signaler_conservation

logger = logging.getLogger(__name__)

MOT = "EFFACER"  # à recopier pour confirmer


class NouvelleAnneeForm(forms.Form):
    groupes = forms.BooleanField(
        required=False, initial=True, label="Vider aussi les groupes de colle",
        help_text="Sinon, les élèves qui restent gardent leur groupe de cette année.")
    fichiers = forms.BooleanField(
        required=False, initial=True, label="Inclure les fichiers déposés dans la sauvegarde")
    confirmation = forms.CharField(
        label="Pour confirmer, recopiez le mot {}".format(MOT), max_length=20,
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters", "spellcheck": "false"}),
        error_messages={"required": "Recopiez le mot {} pour confirmer.".format(MOT)})

    def __init__(self, *args, etat, **kwargs):
        super().__init__(*args, **kwargs)
        if etat["fichiers"]:
            self.fields["fichiers"].help_text = (
                "{} fichier{} ({}), en plus des photos. Si vous décochez, la sauvegarde est plus rapide, mais ces "
                "fichiers seront définitivement perdus.".format(
                    etat["fichiers"], "s" if etat["fichiers"] > 1 else "", filesizeformat(etat["taille"])))
        else:
            self.fields["fichiers"].help_text = "Seulement les photos pour l'instant : aucun autre fichier déposé."

    def clean_confirmation(self):
        if self.cleaned_data["confirmation"].strip().upper() != MOT:
            raise ValidationError("Ce n'est pas le bon mot : recopiez {}.".format(MOT))
        return MOT


def _reperes():
    """Repères affichés à côté des étapes de la rentrée."""
    classes = list(Classe.objects.annotate(nb=Count("classeeleve")).order_by("annee", "nom"))
    return {
        "premieres": [c for c in classes if c.annee == 1], "secondes": [c for c in classes if c.annee == 2],
        "eleves": sum(c.nb for c in classes),
        "semaines": Semaine.objects.aggregate(nb=Count("pk"), debut=Min("lundi"), fin=Max("lundi")),
        "semestre2": Config.objects.get_config().semestre2, "feries": JourFerie.objects.count(),
        "colleurs": Colleur.objects.filter(user__is_active=True).count(),
        "informations": Information.objects.count(),
    }


def page(request):
    if not autorise():
        return interdit()
    etat = nouvelle_annee.resume()
    form = NouvelleAnneeForm(request.POST if request.method == "POST" else None, etat=etat)
    if request.method == "POST":
        if form.is_valid():
            return _reinitialiser(request, form.cleaned_data)
        messages.error(request, "Rien n'a été effacé : voir le formulaire de confirmation.")
    groupes = Groupe.objects.count()
    derniere = next((s for s in sauvegardes.liste_sauvegardes() if s.info.get("origine") == nouvelle_annee.ORIGINE), None)
    return render(request, "administrateur/nouvelle_annee.html", {
        "etat": etat, "form": form, "groupes": groupes, "rien": etat["vide"] and not groupes,
        "fin_annee": nouvelle_annee.fin_annee(), "reperes": _reperes(), "derniere": derniere,
        "credits": NoteECTS.objects.values("eleve").distinct().count(), "regle": sauvegardes.reglages(),
    }, status=400 if form.errors else 200)


def _reinitialiser(request, choix):
    try:
        resultat = nouvelle_annee.reinitialiser(groupes=choix["groupes"], fichiers=choix["fichiers"],
                                                session_a_garder=request.session.session_key)
    except nouvelle_annee.ErreurNouvelleAnnee as e:
        messages.error(request, str(e))
        return redirect("gestion_nouvelle_annee")
    messages.success(request, "Remise à zéro terminée : les données de l'année écoulée sont effacées{}. Elles restent "
                              "dans la sauvegarde faite juste avant. Les autres utilisateurs ont été "
                              "déconnectés.".format(", groupes de colle compris" if choix["groupes"] else ""))
    restants = resultat["restants"]
    if restants:
        messages.warning(request, "{} fichier{s} n'{} pas pu être supprimé{s}, à effacer à la main dans le dossier "
                                  "media/ du serveur : {}{}.".format(
                                      len(restants), "ont" if len(restants) > 1 else "a", ", ".join(restants[:5]),
                                      "…" if len(restants) > 5 else "", s="s" if len(restants) > 1 else ""))
    signaler_conservation(request, resultat["supprimees"])
    return redirect("gestion_nouvelle_annee")
