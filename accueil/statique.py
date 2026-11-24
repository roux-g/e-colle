import os
from functools import lru_cache

from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static


@lru_cache(maxsize=None)
def _version(chemin):
    fichier = finders.find(chemin)
    return int(os.path.getmtime(fichier)) if fichier else 0


def url_statique_versionnee(chemin):
    """URL d'un fichier statique suivie de ?v=<date de modification>, pour contourner le cache des
    navigateurs après une mise à jour. La date est mémorisée (sauf en DEBUG) pour éviter de lire
    le disque à chaque page."""
    version = _version.__wrapped__(chemin) if settings.DEBUG else _version(chemin)
    return "{}?v={}".format(static(chemin), version)
