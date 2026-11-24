from django.apps import AppConfig

class accueilConfig(AppConfig):
    name = 'accueil'

    def ready(self):
        from django.contrib.auth.signals import user_logged_in
        from . import securite  # enregistre aussi les contrôles de déploiement
        user_logged_in.connect(securite.limiter_session_web, dispatch_uid="ecolle_limiter_session_web")
