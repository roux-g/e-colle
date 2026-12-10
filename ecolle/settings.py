# -*- coding: utf-8 -*-
# Django settings for e-colle project.

from os import path

try:
    from .debug import DEBUG
except ImportError:
    DEBUG = False

from .config_default import *
try:
    from .config import *
except ImportError:
    pass

import os

# Mode « partage » du lanceur de développement (partager-ecolle.bat → outils/lanceur.py --partage) :
# le serveur local est joint de l'extérieur par un tunnel Cloudflare (https://….trycloudflare.com).
# Jamais en production : ces variables d'environnement ne sont posées que par le lanceur.
PARTAGE = os.environ.get("ECOLLE_PARTAGE") == "1"
if PARTAGE:
    DEBUG = False  # pas de page d'erreur détaillée pour les visiteurs (l'erreur s'affiche dans la console)
    ALLOWED_HOSTS = list(ALLOWED_HOSTS) + ["127.0.0.1", "localhost", ".trycloudflare.com"]
    CSRF_TRUSTED_ORIGINS = ["https://*.trycloudflare.com"]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # posé par le tunnel
    if os.environ.get("ECOLLE_PARTAGE_ADMIN") == "1":
        IP_FILTRE_ADMIN = False  # espace administrateur ouvert aussi aux visiteurs du tunnel
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"console": {"class": "logging.StreamHandler"}},
        "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False}},
    }


# les couples nom/email du (des) administrateur(s) du site
ADMINS = (
    ('admin', EMAIL_ADMIN),
)

DEFAULT_CSS = "style.css"  # utilisé seulement par la migration historique 0010 ; le thème est désormais User.css (auto/clair/sombre)

DATABASES = {
    'default': {
        'ENGINE': "django.db.backends.{}".format(DB_ENGINE),  # le SGBD choisi
        'NAME': DB_NAME,  # le nom de la base de données
        # La suite est à laisser vide si vous utilisez SQlite
        'USER': DB_USER,  # le nom de l'utilisateur ayant droits
        # sur la base de données.
        'PASSWORD': DB_PASSWORD,  # le mot de passe de l'utilisateur
        'HOST': DB_HOST,  # l'adresse IP de la base de données.
        'PORT': DB_PORT,  # vide par défaut. À renseigner si la BDD se trouve
        # sur un port particulier.
    }
}

DATA_UPLOAD_MAX_NUMBER_FIELDS = 100000

FILE_UPLOAD_MAX_MEMORY_SIZE = 6000000

CHEMINVERSECOLLE = path.dirname(path.dirname(__file__))

SESSION_COOKIE_AGE = 31536000 # cookie de session valable un an, pour éviter les deconnexions intempestives de l'app mobile.
# les sessions ouvertes depuis le navigateur sont raccourcies à DUREE_SESSION_WEB (accueil/apps.py),
# ou à DUREE_SESSION_LONGUE avec la case « Rester connecté » (accueil/securite.py)

# Sécurité (voir doc/securite.md). Réglages HTTPS, SECURE_HSTS_SECONDS et DUREE_SESSION_WEB : config.py
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
SECURE_HSTS_SECONDS = SECURE_HSTS_SECONDS if HTTPS else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# on récupère le nom du SGBD: mysql ou sqlite3 ou postgresql ou oracle.
BDD = DB_ENGINE

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            path.join(CHEMINVERSECOLLE, 'templates')
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.template.context_processors.debug',
                'django.template.context_processors.i18n',
                'django.template.context_processors.media',
                'django.template.context_processors.static',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {
            'min_length': PASSWORDMIN,
        }
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

if PASSWORDSPEC is not None:
    AUTH_PASSWORD_VALIDATORS.append({'NAME': 'ecolle.validators.LowerCaseValidator', 'OPTIONS': {'min_minuscules': PASSWORDSPEC[0]}})
    AUTH_PASSWORD_VALIDATORS.append({'NAME': 'ecolle.validators.UpperCaseValidator', 'OPTIONS': {'min_majuscules': PASSWORDSPEC[1]}})
    AUTH_PASSWORD_VALIDATORS.append({'NAME': 'ecolle.validators.DigitValidator', 'OPTIONS': {'min_chiffres': PASSWORDSPEC[2]}})
    AUTH_PASSWORD_VALIDATORS.append({'NAME': 'ecolle.validators.PunctuationValidator', 'OPTIONS': {'min_ponctuation': PASSWORDSPEC[3]}})


MEDIA_ROOT = path.join(CHEMINVERSECOLLE, 'media')
BACKUP_ROOT = path.join(CHEMINVERSECOLLE, 'backup')

RESOURCES_ROOT = path.join(CHEMINVERSECOLLE, 'resources')

STATICFILES_DIRS = (
    path.join(CHEMINVERSECOLLE, 'public'),
)


MEDIA_URL = '/media/'

STATIC_URL = '/static/'

#STATIC_ROOT = path.join(CHEMINVERSECOLLE, 'public')

APPEND_SLASH = False

MANAGERS = ADMINS

# Application definition

INSTALLED_APPS = (
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.forms',  # gabarits des widgets pour FORM_RENDERER
    'accueil.apps.accueilConfig',
    'administrateur.apps.administrateurConfig',
    'eleve.apps.eleveConfig',
    'colleur.apps.colleurConfig',
    'secretariat.apps.secretariatConfig',
    'app_mobile.apps.appMobileConfig',
    'customfilter.apps.customfilterConfig',
)

MIDDLEWARE = (
    *(('accueil.securite.AdresseTunnelMiddleware',) if PARTAGE else ()),  # mode partage : vraie adresse du visiteur
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'accueil.securite.SessionLongueMiddleware',  # « Rester connecté » : expiration repoussée à chaque visite
    'django.contrib.messages.middleware.MessageMiddleware',
    'accueil.htmx.HtmxMiddleware',  # après MessageMiddleware : notifications des réponses htmx
    'django.middleware.clickjacking.XFrameOptionsMiddleware',

)

# rendu Bootstrap de {{ form }} : templates/partials/formulaire/ (form.as_table reste inchangé)
FORM_RENDERER = 'accueil.formulaires.RenduEcolle'

ROOT_URLCONF = 'ecolle.urls'

WSGI_APPLICATION = 'ecolle.wsgi.application'

LANGUAGE_CODE = 'fr'

USE_I18N = True

USE_TZ = False

AUTH_USER_MODEL = "accueil.User"

VERSION_ECOLLE = "3.0.0.dev"  # version modernisée ; voir doc/mise-a-jour.md (notes de version)
