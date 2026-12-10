"""Réglages de sécurité appliqués au démarrage (voir doc/securite.md).

- Durée des sessions : `SESSION_COOKIE_AGE` vaut un an pour que l'application mobile ne soit pas
  déconnectée ; une connexion depuis le navigateur est raccourcie à `DUREE_SESSION_WEB`, sauf si
  l'utilisateur coche « Rester connecté » (`DUREE_SESSION_LONGUE`, renouvelée à chaque visite).
- Contrôles de déploiement (`python manage.py check --deploy`) propres à e-colle : clé secrète ou
  mots de passe initiaux restés à leur valeur publiée dans le dépôt, HTTPS non déclaré.
"""
from datetime import date

from django.conf import settings
from django.core import checks
from django.db import DatabaseError

from ecolle import config_default


def limiter_session_web(sender, request, user, **kwargs):
    """Signal `user_logged_in` : une session ouverte depuis le navigateur expire après
    DUREE_SESSION_WEB secondes sans enregistrement de la session (l'application mobile, qui se
    connecte par /app_mobile/, garde la durée globale SESSION_COOKIE_AGE)."""
    if request is None or not hasattr(request, "session"):
        return
    if request.path_info.startswith("/app_mobile/"):
        return
    request.session.set_expiry(settings.DUREE_SESSION_WEB)


RESTER_CONNECTE = "rester_connecte"  # clé de session : date (ISO) du dernier renouvellement


def rester_connecte(request, user):
    """Case « Rester connecté » cochée à la connexion (après `login`) : la session dure
    DUREE_SESSION_LONGUE secondes, durée renouvelée par `SessionLongueMiddleware`. Jamais pour le
    compte administrateur."""
    if not settings.DUREE_SESSION_LONGUE or user.username == "admin":
        return
    request.session[RESTER_CONNECTE] = date.today().isoformat()
    request.session.set_expiry(settings.DUREE_SESSION_LONGUE)


class SessionLongueMiddleware:
    """Session ouverte avec « Rester connecté » : à la première visite de chaque journée, la session
    est réenregistrée, ce qui repousse son expiration (et celle du cookie) de DUREE_SESSION_LONGUE.
    On n'est donc déconnecté qu'après DUREE_SESSION_LONGUE sans aucune visite."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        session = getattr(request, "session", None)
        if session is not None:
            jour = session.get(RESTER_CONNECTE)
            aujourdhui = date.today().isoformat()
            if jour and jour != aujourdhui:
                session[RESTER_CONNECTE] = aujourdhui
        return self.get_response(request)


class AdresseTunnelMiddleware:
    """Mode « partage » du lanceur seulement (`settings.PARTAGE`) : les visites qui passent par le
    tunnel Cloudflare arrivent de 127.0.0.1, comme celles du poste local. On remet dans REMOTE_ADDR
    l'adresse réelle du visiteur, transmise par Cloudflare (en-tête Cf-Connecting-Ip, que
    Cloudflare remplace toujours) : le filtre IP de l'espace administrateur les refuse alors."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        adresse = request.META.get("HTTP_CF_CONNECTING_IP")
        if adresse:
            request.META["REMOTE_ADDR"] = adresse
        return self.get_response(request)


@checks.register(checks.Tags.security, deploy=True)
def verifier_deploiement(app_configs, **kwargs):
    erreurs = []
    if settings.SECRET_KEY == config_default.SECRET_KEY:
        erreurs.append(checks.Warning(
            "SECRET_KEY est la clé publiée dans le dépôt (ecolle/config_default.py).",
            hint="Générer une clé propre au serveur dans ecolle/config.py, par exemple avec : "
                 "python -c \"import secrets; print(secrets.token_urlsafe(50))\"",
            id="ecolle.W001"))
    if not settings.HTTPS:
        erreurs.append(checks.Warning(
            "HTTPS = False : les cookies de session peuvent circuler en clair.",
            hint="Servir e-colle en HTTPS (e-collessl.conf) puis mettre HTTPS = True dans ecolle/config.py.",
            id="ecolle.W002"))
    erreurs += verifier_mots_de_passe_initiaux()
    return erreurs


def verifier_mots_de_passe_initiaux():
    """Signale les comptes admin / Secrétariat dont le mot de passe est encore celui d'origine."""
    from accueil.models import User
    erreurs = []
    comptes = (("admin", "DEFAULT_ADMIN_PASSWD"), ("Secrétariat", "DEFAULT_SECRETARIAT_PASSWD"))
    try:
        for nom, reglage in comptes:
            user = User.objects.filter(username=nom).first()
            if user is None:
                continue
            candidats = {getattr(config_default, reglage), getattr(settings, reglage)}
            if any(user.check_password(mdp) for mdp in candidats):
                erreurs.append(checks.Warning(
                    "Le compte « {} » a encore son mot de passe initial ({}).".format(nom, reglage),
                    hint="Le changer depuis le profil du compte.",
                    id="ecolle.W003"))
    except DatabaseError:  # base pas encore créée ou inaccessible : rien à vérifier
        pass
    return erreurs
