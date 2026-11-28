"""Aides pour les interactions htmx (https://htmx.org, copié dans public/vendor/htmx/).

Voir CLAUDE.md, section « Interface ». En bref, une vue réécrite :
- rend la page entière pour une requête normale et seulement un fragment pour htmx (`rendre`) ;
- redirige avec `rediriger`, qui fonctionne dans les deux cas ;
- signale ses résultats avec `messages.success(...)`, etc. : pour une requête htmx, le
  middleware `HtmxMiddleware` ajoute les messages à la réponse (notifications flottantes) ;
  pour une requête normale, ils s'affichent en tête de page comme avant.
"""
from django.contrib.messages import get_messages
from django.http import HttpResponse
from django.shortcuts import redirect, render, resolve_url
from django.template.loader import render_to_string
from django.utils.cache import patch_vary_headers


def est_htmx(request):
    """True si la requête a été envoyée par htmx (en-tête HX-Request)."""
    return request.headers.get("HX-Request") == "true"


def rendre(request, gabarit, contexte=None, fragment=None, status=None):
    """Rend `gabarit` (la page entière) ou, pour une requête htmx, seulement `fragment` (un gabarit
    partiel, en général inclus par la page). Le contexte est le même dans les deux cas.

    Quand htmx restaure une page de l'historique, il demande la page entière : on la lui rend."""
    if fragment and est_htmx(request) and not request.headers.get("HX-History-Restore-Request"):
        gabarit = fragment
    reponse = render(request, gabarit, contexte, status=status)
    if fragment:
        # même adresse, deux contenus : le cache du navigateur ne doit pas les confondre
        patch_vary_headers(reponse, ("HX-Request",))
    return reponse


def rediriger(request, destination, *args, **kwargs):
    """Comme `redirect()` (nom d'URL, adresse ou objet), mais pour une requête htmx, renvoie
    l'en-tête HX-Redirect : le navigateur charge alors la nouvelle page entière, au lieu
    d'insérer la page de destination dans un fragment."""
    if est_htmx(request):
        reponse = HttpResponse()
        reponse["HX-Redirect"] = resolve_url(destination, *args, **kwargs)
        return reponse
    return redirect(destination, *args, **kwargs)


def rafraichir(request):
    """Réponse htmx qui recharge la page courante (en-tête HX-Refresh)."""
    reponse = HttpResponse()
    reponse["HX-Refresh"] = "true"
    return reponse


# en-têtes htmx qui font changer de page : les messages sont alors gardés pour la page suivante
_CHANGEMENT_DE_PAGE = ("HX-Redirect", "HX-Refresh", "HX-Location")


class HtmxMiddleware:
    """Pour les requêtes htmx :
    - une redirection ordinaire (302…) devient un changement de page complet (HX-Redirect) : sinon
      le navigateur la suivrait en silence et htmx insérerait la page de destination (par exemple la
      page de connexion après expiration de la session) à la place d'un fragment ;
    - les messages Django en attente sont ajoutés à la réponse sous forme de notifications
      flottantes, insérées « hors bande » (hx-swap-oob) dans la zone #ec-toasts de base.html.

    À placer après MessageMiddleware dans MIDDLEWARE."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        reponse = self.get_response(request)
        if not est_htmx(request):
            return reponse
        if 300 <= reponse.status_code < 400 and reponse.has_header("Location"):
            redirection = HttpResponse()
            redirection["HX-Redirect"] = reponse["Location"]
            for cookie in reponse.cookies.values():  # session, CSRF…
                redirection.cookies[cookie.key] = cookie
            return redirection
        if not self._insertion_possible(reponse):
            return reponse
        stockage = get_messages(request)
        if len(stockage):  # sans lire les messages (len ne les marque pas comme lus)
            reponse.content += render_to_string(
                "partials/notifications.html", {"messages": list(stockage), "hors_bande": True}
            ).encode(reponse.charset)
            if reponse.has_header("Content-Length"):
                reponse["Content-Length"] = str(len(reponse.content))
        return reponse

    @staticmethod
    def _insertion_possible(reponse):
        # htmx n'insère rien pour une erreur, un 204 ou une redirection
        if reponse.streaming or not 200 <= reponse.status_code < 300 or reponse.status_code == 204:
            return False
        if any(reponse.has_header(entete) for entete in _CHANGEMENT_DE_PAGE):
            return False
        return reponse.get("Content-Type", "").startswith("text/html")
