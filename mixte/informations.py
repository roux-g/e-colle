"""Informations de la page d'accueil (lot 5d), écrites par l'administrateur ou le secrétariat :
liste, ajout / modification (éditeur de texte riche), suppression en POST.

Chacun ne voit, ne modifie et ne supprime que ses propres informations (`expediteur`). Gabarits :
mixte/information.html (liste) et mixte/informationmodif.html (formulaire)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accueil.models import Information
from administrateur.forms import InformationForm

ROLES = {
    1: {'accueil': 'action_admin', 'accueil_nom': "Administration", 'liste': 'information_admin',
        'modif': 'informationmodif_admin', 'suppr': 'informationsuppr_admin'},
    2: {'accueil': 'action_secret', 'accueil_nom': "Accueil", 'liste': 'information_secret',
        'modif': 'informationmodif_secret', 'suppr': 'informationsuppr_secret'},
}


def liste(request, expediteur):
    infos = Information.objects.filter(expediteur=expediteur).order_by('destinataire', '-date')
    destinataires_libres = [(valeur, nom) for valeur, nom in Information._meta.get_field('destinataire').choices
                            if not infos.filter(destinataire=valeur).exists()]
    return render(request, 'mixte/information.html', {'infos': infos, 'r': ROLES[expediteur],
                                                      'complet': not destinataires_libres})


def modifier(request, expediteur, id_info):
    """id_info = "0" : nouvelle information."""
    r = ROLES[expediteur]
    if id_info != "0":
        info = get_object_or_404(Information, pk=id_info, expediteur=expediteur)
    else:
        info = Information(expediteur=expediteur, destinataire=3)
    form = InformationForm(request.POST or None, instance=info)
    if form.is_valid():
        form.save()
        messages.success(request, "Information {} : {}.".format(
            "modifiée" if id_info != "0" else "publiée", info.get_destinataire_display().lower()))
        return redirect(r['liste'])
    return render(request, 'mixte/informationmodif.html', {'form': form, 'r': r, 'modif': id_info != "0"})


def supprimer(request, expediteur, id_info):
    r = ROLES[expediteur]
    if request.method != "POST":
        return redirect(r['liste'])
    info = Information.objects.filter(pk=id_info, expediteur=expediteur).first()
    if info is None:
        messages.warning(request, "Cette information n'existe plus.")
    else:
        info.delete()
        messages.success(request, "Information supprimée ({}).".format(info.get_destinataire_display().lower()))
    return redirect(r['liste'])
