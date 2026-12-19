# CLAUDE.md — e-colle

Application web Django de gestion des colles en CPGE (notes, colloscope, programmes, messagerie,
ECTS, paiement des heures). Projet open source (GPL v3) cloné depuis
`github.com/stephanekirsch/e-colle` ; ce dépôt est une **version modernisée** (branche
`modernisation-interface`), dont les écarts avec l'original sont tenus à jour dans
[doc/modernisation.md](doc/modernisation.md). Interface, code et commentaires sont **en français** :
garder cette langue.

## Consignes du propriétaire

- La structure et la mise en page d'origine ne sont **pas** à préserver : on peut refondre librement
  les gabarits, le CSS, le JS et le code Python si cela améliore l'application.
- Seule contrainte forte : ne rien faire qui nuise au fonctionnement de fond, c'est-à-dire aux
  **modèles et aux données**. Une migration ne doit jamais perdre de données ; préférer les
  changements sans effet sur le schéma réel.
- Pas de CDN : toute bibliothèque front-end est copiée dans `public/vendor/` (données d'élèves,
  RGPD). Pas d'outil de compilation (pas de Node/npm).
- Téléphone : les pages du colleur (notes, agenda, résultats, nouvelle colle) sont adaptées ; pour
  les autres, les grands tableaux défilent encore (voir « Interface », « Téléphone »).

## Environnement local (Windows)

- Interpréteur : `.venv\python.exe` (environnement conda, Python 3.12). Le `python` du système est
  un Miniconda 3.8, trop ancien pour Django 5 : toujours passer par `.venv`.
- Dépendances : `requirements.txt` (Django 5.2 LTS, nh3, openpyxl, reportlab, pillow, qrcode, unidecode, pexpect).
- `ecolle/config.py` et `ecolle/debug.py` sont locaux et ignorés par git : base SQLite
  `db.sqlite3`, `DEBUG = True`. Les valeurs par défaut sont dans `ecolle/config_default.py`.
- **Lanceur** : `lancer-ecolle.bat` (double-clic) → `outils/lanceur.py` : migre la base, crée les
  données de démo si elle est vide, affiche les comptes de test, démarre le serveur et ouvre le
  navigateur. Le propriétaire s'en sert pour tester seul : le garder fonctionnel (si les comptes de
  démo changent, adapter `afficher_comptes`). Si le port 8000 est déjà pris (par exemple par un
  aperçu de Claude, invisible), il propose d'arrêter ce serveur.
- **Partage à distance** : `partager-ecolle.bat` (→ `lanceur.py --partage`) ajoute un tunnel
  Cloudflare (`cloudflared`) et affiche une adresse `https://….trycloudflare.com` pour un testeur
  extérieur. Réglages propres à ce mode (variable `ECOLLE_PARTAGE` : `DEBUG = False`, hôtes du
  tunnel, `AdresseTunnelMiddleware` pour que le filtre IP de l'admin voie la vraie adresse) en tête
  de `ecolle/settings.py` ; détails dans `doc/modernisation.md`, section 4.
- Serveur seul : configuration « e-colle » dans `.claude/launch.json` (127.0.0.1:8000), ou
  `.venv\python.exe manage.py runserver`.
- Données de démonstration : `.venv\python.exe manage.py demo` sur une base vide (supprimer
  `db.sqlite3` puis `migrate` pour repartir de zéro). Mots de passe : constante
  `MOT_DE_PASSE_DEMO` dans `accueil/management/commands/demo.py` pour les comptes fictifs
  (`p.martin`, professeur principal de MPSI, colleur de maths en MPSI et MP* et d'informatique en
  MPSI, colles individuelles d'1 h ; élèves `prenom.nom`) ; ceux de `admin` et
  `Secrétariat` sont dans `ecolle/config.py`.
- Classe **sans groupes de colle** : `.venv\python.exe manage.py demo_bio1` complète une base existante
  (sans rien y modifier) avec 24 élèves sans groupe en BIO1, le colleur de maths `n.fabre` et ses
  notes. Commande séparée de `demo`, dont dépendent les tests.
- Contrôles : `manage.py check` et `manage.py makemigrations --check --dry-run`.
- **Tests automatisés** : `.venv\python.exe manage.py test` (≈ 30 s, base SQLite temporaire en
  mémoire, `db.sqlite3` n'est pas touchée). Un seul fichier : `manage.py test tests.test_messagerie`
  ; un seul test : `manage.py test tests.test_fumee.FumeeTests.test_colleur`. Les tests sont
  regroupés dans le paquet `tests/` à la racine (ils traversent plusieurs applications). Chaque
  classe recrée les données de
  démonstration (`tests/outils.py` → `call_command("demo")`) et se connecte par la page d'accueil
  (`TestAvecDonnees.connecter`, qui remet p.martin en maths par le bouton de matière : la
  connexion reprend sa dernière matière, au départ l'informatique) ; les mots de passe `admin`/`Secrétariat` y sont fixés, sans
  dépendre de `config.py`. Contenu :
  - `test_connexion` : connexion unique et redirection par rôle, refus, filtre IP de l'admin
    (les vues importent `IP_FILTRE_*` au chargement : on les remplace avec `mock.patch`) ;
  - `test_fumee` : pour chaque rôle, parcours de tous les liens internes depuis la page d'accueil
    (au plus 3 pages par vue, hors suppressions, PDF, CSV, sauvegardes, AJAX) ; échoue sur toute
    erreur 500. Rejoué avec les options ECTS / modifications par le secrétariat activées. Si une
    nouvelle page déclenche une action par simple lien (GET), l'ajouter à `EXCLUSIONS` ;
  - `test_texte_riche`, `test_messagerie`, `test_ects`, `test_migrations` (`makemigrations --check`) ;
  - `test_securite` : contrôles d'accès corrigés par la revue de sécurité, fichiers déposés,
    durée des sessions (dont « Rester connecté »), en-têtes, contrôles `check --deploy`, adresse
    des visiteurs du mode partage ;
  - `test_corrections` : bugs corrigés (planches, date limite des devoirs, API mobile, recalcul du
    ramassage) ;
  - `test_interface` : fondations de l'interface (rendu des formulaires, `accueil/htmx.py`,
    notifications, jeton CSRF des requêtes htmx) ; `test_feries` : page témoin (jours fériés) ;
  - `test_declaration` : page « Nouvelle colle » du colleur (lot 1a) ; `test_notes_tableau` :
    tableau des notes modifiable sur place (lot 1b) ; `test_agenda` : agenda et saisie rapide
    (lot 1c) ; `test_prevues` : semaines modèles et colles prévues (lot 1d), enregistrement dès
    la première note, colles à venir, annulation d'une saisie ;
    `test_messagerie_interface` : règles des destinataires, boîte, lecture, réponses (lot 2) ;
    `test_profil` : page « Mon compte » et bascule du thème et de la palette (lot 3) ; `test_notes_eleve` : page des
    notes de l'élève (bilan + détail, filtres), dates de son agenda et rubriques masquées du menu de l'élève ;
    `test_preferences_notes` : menu « Paramètres » du tableau des notes (colonnes Commentaire et
    Ramassée, confirmation, note par défaut) et calcul « colle ramassée » ;
    `test_resultats` : pages « Résultats » du colleur et du secrétariat (tri par les en-têtes,
    choix de la classe), exports CSV / Excel (noms piégés) ; `test_eleves_colleur` : page « Élèves »
    du professeur principal (résultats d'un élève, choix de l'élève, droits, dont celui accordé aux
    collègues, menu du colleur, exports élève / classe) ; `test_mobile` : balisage de l'affichage sur téléphone (fiches, champs de
    note, résultats réduits) ; `test_exports` : format des autres exports CSV, aller-retour export / import
    du colloscope ; `test_matieres` : colleur de plusieurs matières (matière mémorisée, boutons
    de choix de la matière et de la classe des notes, décompte, colles individuelles hors 20 min) ;
    `test_admin_gestion` : pages « liste + marge » de l'administrateur (classes, matières,
    établissements, semaines et leur génération, photos), professeurs des classes, informations
    d'accueil (lot 5), page « Configuration » ; `test_admin_comptes` : listes des élèves et des colleurs (filtres,
    actions sur la sélection, suppressions, RGPD) ; `test_admin_import` : ajout / modification des
    comptes, import CSV / Excel avec aperçu ; `test_secretariat` : récapitulatif des heures
    (totaux par catégorie, regroupements, exports), ramassages (fichiers, anciennes adresses,
    suppression du dernier seulement), notes par colleur ; `test_groupes` : groupes de colle
    (droits des professeurs et du secrétariat, carte, glisser-déposer, semestres, rapprochement des
    noms et import) ; `test_sauvegardes` : sauvegarde, import, conservation et restauration
    (dossiers temporaires, encodage ASCII simulé, échec sans perte, ancien format) ;
    `test_nouvelle_annee` : remise à zéro (modèles tous classés, annulation, sauvegarde, groupes,
    commande) ; `test_heures` : page « Mes heures de colle » du colleur (heures effectuées et
    ramassées, écriture des durées) ; `test_sans_groupe` : classe sans groupes de colle (commande `demo_bio1`, parcours du
    colleur et d'un élève, déclaration d'une colle, choix des élèves d'une colle prévue).
  Lancer les tests avant chaque commit ; pour une page modifiée, compléter par une visite dans le
  navigateur (le rendu et le JavaScript ne sont pas testés).

## Architecture

| Dossier | Rôle |
|---|---|
| `ecolle/` | Projet Django : `settings.py`, `urls.py` (racine), `config_default.py` |
| `accueil/` | Cœur : **tous les modèles** (`accueil/models/*.py`), connexion, messagerie, profil, commandes de gestion, `texte_riche.py`, `widgets.py`, `statique.py` |
| `colleur/`, `eleve/`, `secretariat/`, `administrateur/` | Une application par rôle (`urls.py`, `views.py`, `forms.py`) |
| `mixte/mixte.py` | Vues partagées colleur/secrétariat : groupes, colloscope, AJAX, PDF de ramassage |
| `pdf/pdf.py` | PDF avec ReportLab (colloscope, trombinoscope, ECTS, publipostage) |
| `app_mobile/` | API JSON de l'application mobile (ne pas casser ses formats de réponse) |
| `customfilter/templatetags/customfilter.py` | Filtres et balises de gabarits (`{% load customfilter %}`) |
| `templates/` | Gabarits par rôle ; `partials/` pour les éléments communs |
| `public/` | Fichiers statiques, servis directement par Apache sous `/static/` (pas de `collectstatic`) |
| `tests/` | Tests automatisés (`manage.py test`), voir « Environnement local » |

Points clés du domaine :
- `User` (modèle personnalisé `accueil.User`) est lié soit à un `Eleve`, soit à un `Colleur`. Les
  comptes administrateur et secrétariat sont reconnus **par leur nom d'utilisateur** (`"admin"`,
  `"Secrétariat"`), pas par des permissions Django.
- Un colleur travaille dans une **matière courante** stockée en session (`request.session['matiere']`),
  qui conditionne ses menus et ses vues. Elle se change par les boutons
  `partials/choix_matiere.html` (POST vers `colleur.views.changerMatiere`, retour à la même page) et
  toujours par `_memoriser_matiere`, qui la retient aussi sur `Colleur.derniere_matiere` (reprise à
  la connexion). Pages Notes et Résultats : bouton de la classe (`partials/choix_classe.html`) ;
  dans une classe sans la matière courante, `_matiere_dans_classe` passe à la matière de la classe
  et fait clignoter le bouton de la matière (paramètre `clignoter`, classe `ec-clignote`), sans message. Une matière de 20 min par élève se colle par groupes de trois ; toute autre durée
  élève par élève (`colleur.declaration.individuelle`, comme le colloscope qui y place un élève).
- Les droits fins passent par des fonctions `is_*` + `@user_passes_test` dans chaque `views.py`,
  et par le modèle `Prof` (colleur × classe × matière, avec droits de modification et
  `voir_eleves`), accordés par le professeur principal sur « Mon compte » (`DroitsClasseForm`) :
  même valeur sur toutes les rangées du collègue dans la classe. Page « Élèves » :
  `Colleur.peut_voir_eleves` / `classes_eleves`, pas `is_profprincipal`.
- L'espace administrateur est filtré par adresse IP (`IP_FILTRE_ADMIN`, `IP_FILTRE_ADRESSES`).
- Beaucoup de calculs passent par du SQL brut dans les managers (`accueil/models/colle.py`,
  `note.py`, `ramassage.py`…), qui doit rester compatible PostgreSQL, MySQL et SQLite.

## Interface

- Bootstrap 5.3.3 + Bootstrap Icons + htmx 2.0.11 dans `public/vendor/` ; feuille de style du projet
  `public/css/ecolle.css` (sections numérotées en tête de fichier) ; script commun
  `public/javascript/ecolle.js`.
- `templates/base.html` contient la barre de navigation, le menu du compte et les alertes. Le menu
  de chaque rôle est dans `templates/partials/nav_<rôle>.html`, inclus automatiquement selon
  l'utilisateur. Les pages d'accueil des rôles sont `templates/<rôle>/action.html`.
- La page d'accueil (`accueil.views.home`) est une **connexion unique** qui redirige selon le rôle ;
  les anciennes pages de connexion par rôle (`/colleur/`, `/eleve/`…) restent en service.
- Thème = **palette** (« Ardoise », par défaut, ou « Classique ») + **mode** (clair / sombre /
  automatique), dans le champ `User.css` (nom historique) : `auto|clair|sombre` pour Ardoise,
  `classique-<mode>` pour l'autre (`User.theme_palette`, `theme_mode`, `valeur_theme`). Appliqué
  par les attributs `data-ec-palette` et `data-bs-theme` de `<html>` ; couleurs dans la section 1
  de `ecolle.css` (palette classique sur `:root`, Ardoise en 1.b : une nouvelle couleur se déclare
  dans les quatre blocs). Texte sur la couleur d'accent : `var(--ec-sur-accent)`, jamais `#fff`.
  Il se règle par la bascule du menu du compte (`base.html`, vue `accueil.views.theme`, `ecolle.js` section 3) ; la
  page « Mon compte » (`/profil/`) regroupe mot de passe, adresse, rangs et droits des collègues.
- **Contenu hérité** : la plupart des ~110 pages n'ont pas été réécrites. Elles utilisent
  `<table class="accueil">` (titre ou barre de boutons) et `<table class="tableausimple">`
  (tableau de données, avec lignes `.entete` et `.plusclair`), habillés par la section 5 de
  `ecolle.css`. `ecolle.js` enveloppe ces tableaux dans `.ec-table`, défilant seulement s'ils
  débordent : un conteneur défilant rogne les menus et infobulles du colloscope.
- Pour une page réécrite, utiliser directement les classes Bootstrap et les composants du projet
  (`.ec-titre`, `.ec-actions`, `.ec-grille`, `.ec-tuile`, `.ec-carte-classe`, `.ec-sous-nav`).
- **Réécriture des écrans** : feuille de route par lots, avec avancement et message de démarrage,
  dans [doc/chantier-interface.md](doc/chantier-interface.md). La suivre (et la tenir à jour)
  pour toute refonte d'écran.
- CSS/JS du projet : utiliser `{% static_v '...' %}` (ajoute `?v=<date du fichier>` contre le
  cache des navigateurs) plutôt que `{% static %}`.

### Écrire une page réécrite (fondations du lot 0)

Ce qui suit est une **boîte à outils commune**, pas un gabarit de page. La structure et
l'ergonomie de chaque écran se conçoivent d'après son usage : une grille de saisie au clavier pour
les notes, une boîte de réception pour la messagerie, une grille interactive pour le colloscope…
Elles peuvent s'écarter librement de l'exemple ci-dessous, et un écran peut avoir son propre petit
JavaScript s'il reste visuel (navigation au clavier, mise en forme), la logique restant dans les vues.
Ce qui doit rester commun : formulaires par `{{ form }}`, aides htmx, notifications par les
messages Django, POST + confirmation pour modifier ou supprimer, aides de test, classes et variables
de couleur du projet.

Exemple d'utilisation de ces outils (simple « liste + formulaire ») : pages « liste + marge » de
l'administrateur (classes, matières, établissements, semaines, jours fériés :
`administrateur/gestion.py`, `templates/administrateur/gestion.html` et
`partials/gestion_formulaire.html`, `partials/<objet>_liste.html` ; tests dans
`tests/test_feries.py` et `tests/test_admin_gestion.py`).

- **Page** : étendre `base.html` ; titre `.ec-titre` ; grille Bootstrap ; par exemple fil d'Ariane
  (`.breadcrumb`) si la page est sous une autre, contenu en `.card` ; `<table class="table">`
  seulement pour des données. Un tableau de peu de colonnes ne doit pas s'étirer sur toute la
  largeur : cadre `.ec-notes-cadre.ec-cadre-ajuste` (largeur du tableau, centré) ; tableau à lignes alternées : ajouter `.ec-cadre-alterne` au cadre, qui l'ombre en clair. Icône seule dans un bouton : `<i class="bi … me-0">` + texte en
  `.visually-hidden`.
- **Formulaire** : `{{ form }}` suffit (rendu Bootstrap de `templates/partials/formulaire/`,
  réglage `FORM_RENDERER`, `accueil/formulaires.py`) ; les boutons restent dans la page. Petit
  filtre : `template_name = FORMULAIRE_EN_LIGNE` dans la classe du formulaire. `form.as_table`
  et `{{ form.champ }}` gardent l'ancien rendu (pages héritées). Personnaliser les widgets dans
  `Meta.widgets` (ex. `forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')`), pas les classes
  Bootstrap, ajoutées automatiquement.
- **htmx** (`accueil/htmx.py`) : un fragment = un gabarit partiel (dossier `partials/` de
  l'application) inclus par la page ; la vue répond `rendre(request, page, contexte,
  fragment=partiel)`. Le jeton CSRF part tout seul (`hx-headers` de `<body>`). Garder `method`
  et `action` sur le formulaire en plus de `hx-post` : la page doit marcher sans JavaScript (la
  vue redirige alors, comme avant). Mettre à jour une autre zone : l'inclure dans la réponse
  avec `hx-swap-oob="true"` (même `id`). Changer de page : `rediriger(request, 'nom_url')`
  (une redirection ordinaire est aussi convertie en `HX-Redirect` par `HtmxMiddleware`). Bouton
  occupé : `hx-disabled-elt="find button[type='submit']"` et un `.ec-indicateur` (spinner) dans
  le bouton.
- **Notifications** : `messages.success / info / warning / error` comme d'habitude ; après une
  requête htmx, ils deviennent des notifications flottantes (erreurs et alertes restent
  affichées jusqu'à leur fermeture ; une nouvelle notification remplace les précédentes). En JavaScript : `ecolle.notifier(texte, 'succes' | 'info' |
  'alerte' | 'erreur')`. Les erreurs 403 / 404 / 500 et les coupures réseau pendant une requête
  htmx sont signalées automatiquement (`ecolle.js`, section 5).
- **Action dangereuse** : petit formulaire POST (avec `{% csrf_token %}`) portant
  `data-ec-confirmer="Supprimer … ?"` et, si besoin, `data-ec-confirmer-bouton="Supprimer"` :
  fenêtre de confirmation de `base.html`, avec ou sans htmx. La vue refuse le GET (redirection
  vers la liste, sans rien modifier). Ne plus utiliser `suppression.js` ni `confirm()`.
- **Saisie rapide** (lot 1a, exemple : `templates/colleur/partials/declaration_formulaire.html`) :
  liste filtrable = `<select data-ec-liste data-ec-liste-vide="aide">` (remplacé par un champ de
  recherche au clavier ; le `<select>` caché porte la valeur ; après une modification par
  programme, `ecolle.listeMaj(select)` ; boutons précédent / suivant : conteneur
  `data-ec-liste-navigation` et boutons `data-ec-liste-pas="-1"` / `"1"`, page « Élèves ») ; compteur ▲▼ = `.ec-compteur` ; blocs `.ec-bloc` et
  barre `.ec-barre-actions` fixée en bas. Élément réservé à JavaScript : `data-ec-js` ; réservé
  à son absence : `data-ec-sans-js` (classe `ec-js` posée sur `<html>` par `base.html`).
- **Choix d'une semaine** : `{% include "partials/semaine.html" with champ=form.x donnees="id"
  calendrier=True %}` (compteur ▲▼, dates qui ouvrent le calendrier ; `ecolle.js` section 8 ;
  `calendrier="declaration"` : calendrier propre à « Nouvelle colle »), avec un champ
  `forms.IntegerField(widget=ChampSemaine())` et le bloc JSON `{{ donnees|json_script:"id" }}`,
  `donnees = donnees_semaines()` (`accueil/semaines.py`). Changer la semaine par programme :
  `ecolle.changerSemaine(champ, numero)` (déclenche `change`). Exemples : « Nouvelle colle »
  (colleur), page des notes de l'élève (période « Du / Au »).
- **Période « Du / Au »** d'une page de consultation : formulaire qui hérite de
  `accueil.semaines.FormulairePeriode` (`semin` / `semax` dans `cleaned_data`), paramètres
  passés par `periode_par_defaut(request.GET)` (vide = toute l'année, `annee=1`), bouton
  « Toute l'année » géré par `public/javascript/periode.js`. Exemples : notes de l'élève,
  résultats d'une classe (`templates/partials/resultats/`). Dans une bande d'options horizontale
  (résultats, page « Élèves » du colleur) : `.ec-periode-ligne` et une `.ec-periode-borne` par
  borne. Tableau trié par ses en-têtes (résultats) : liens `partials/resultats/entete_tri.html`
  avec `aria-sort`, ordre gardé dans un champ caché renvoyé « hors bande »
  (`accueil.resultats.entetes_tri`).
- **Exports CSV / Excel** : `accueil/exports.py` (`reponse_csv`, `reponse_xlsx`,
  `nom_de_fichier`), à utiliser pour tout nouvel export de tableau : CSV lisible par Excel en
  français (BOM, « ; », virgule décimale), Excel avec de vrais nombres, formules neutralisées. Tous
  les exports CSV du site l'utilisent (résultats, groupes, colloscope, compta, ramassages, fichier
  de publipostage ECTS ; `comptes.js` suit les mêmes règles en JavaScript). `reponse_xlsx` sait
  fusionner des cases verticalement (`fusions`) et mettre des lignes en gras (`gras`), comme le
  récapitulatif des heures du secrétariat (`secretariat/heures.py`). Pour lire un CSV
  déposé : `lire_csv` (« ; » ou « , », UTF-8 ou Windows-1252), comme l'import du colloscope ;
  pour accepter aussi un classeur Excel : `lire_tableau` (comme l'import des élèves et des
  colleurs, `administrateur/importation.py` : dépôt, puis aperçu avant création) ;
  `lire_tableau(…, garder_vides=True)` garde les lignes vides qui séparent des blocs (import des
  groupes, `mixte/groupes.py`).
- **Filtres d'une page de consultation** (exemple : `eleve/notes.html`) : formulaire en GET avec
  `hx-get`, `hx-trigger="change"` et `hx-push-url="true"` ; la vue renvoie les résultats seuls,
  ou aussi la marge des filtres quand la requête vise une zone plus large (en-tête `HX-Target`).
  Recherche en direct : `hx-trigger="change, input changed delay:300ms from:#champ, submit"`.
- **Page « liste + marge »** (lot 5, `administrateur/gestion.py`) : une sous-classe de `Gestion`
  décrit la page (modèle, formulaire, gabarit de la liste, textes) ; `page_gestion` (ajout, ou
  modification de l'objet `pk` dans la marge) et `suppression` (POST, raison du refus tirée de
  `ProtectedError` par `decompte_objets`) font le reste. Boutons crayon / poubelle d'une ligne :
  `partials/actions_ligne.html`.
- **Glisser-déposer** (exemple : groupes de colle, `public/javascript/groupes.js`) : le script ne
  fait que repérer l'élément déposé et la cible (`data-*`), puis envoie un POST par `htmx.ajax` ;
  la vue fait la modification et renvoie la zone mise à jour. Toujours une autre façon de faire
  la même chose sans souris (formulaire dans la carte).
- **Liste avec sélection et actions groupées** (lot 5b, `administrateur/comptes.py`, exemple :
  `partials/eleves_zone.html`) : bande de filtres en GET (`.ec-bande-filtres`) ; la liste est un
  formulaire POST (`data-ec-selection`) qui recopie les filtres en champs cachés, avec des cases
  `name="eleve"`, une case `data-ec-tout`, une barre `.ec-barre-actions` `data-ec-barre-selection`
  (boutons `name="action"`) et, pour la poubelle d'une ligne, un bouton `formaction` + `hx-post`
  (pas de formulaire imbriqué). JavaScript : `administrateur.js`, section 3.
- **Widgets du projet** (`accueil/widgets.py`, `ecolle.js` section 10, gabarits
  `templates/partials/widgets/`) : `ChoixCouleur` (palette de couleurs dans un menu),
  `MenuCases(vide="Aucune matière")` (choix multiple dans un menu à cases, pastille de couleur
  pour les matières) et `ChampSuggestions(suggestions=[…])` (champ de texte avec suggestions du
  navigateur, `<datalist>`, sans JavaScript).
- **Infobulle** : `data-ec-infobulle="texte"` (et `tabindex="0"` sur un élément non focalisable)
  montre une infobulle Bootstrap dès le survol, sans le délai de `title` (`ecolle.js` section 14 ;
  habillage facultatif `data-ec-infobulle-classe`, par défaut `.ec-infobulle`). Un widget qui a son propre gabarit porte `ec_personnalise = True` (rendu
  « personnalise » de `accueil/formulaires.py`).
- **Modification dans un tableau** (lot 1b, exemple : `templates/colleur/partials/notes_*.html`) :
  petit formulaire par cellule avec `hx-trigger="change"` ; éditeur chargé dans la cellule par
  `hx-get` sur un bouton `.ec-editable`. Filtre d'événement htmx : l'expression doit valoir
  exactement `true` (`change[target.value.length > 0]`, pas `change[target.value]`).
  Une valeur écrite **par programme** dans un champ (touches « a » / « n ») ne déclenche pas
  `change` quand on le quitte : appeler `ecolle.noteModifiee(champ)` (`ecolle.js` section 13).
- **Notes enregistrées à la saisie** (tableau des notes, agenda ; `ecolle.js` section 13) : une colle
  pas encore notée (colle prévue, colle du colloscope dans l'agenda) devient réelle dès la première
  note tapée ; le serveur renvoie toute la zone. Chaque champ de note porte sa place
  (`data-ec-place`, et `data-ec-ancienne` sur une note qui vient d'être créée) : les notes tapées
  pendant l'enregistrement et le focus y sont remis. `data-ec-conversion` : une seule conversion à
  la fois par colle. Une saisie rapide se retient pour être annulée (`memoriser_annulation`, bouton
  « Annuler » de la notification : message avec `extra_tags="ec-annuler"`, lire le niveau par
  `message.level_tag`).
- **Messagerie** (lot 2) : qui peut écrire à qui est calculé par `accueil/messagerie.py`
  (`destinataires_possibles`, sous forme de « choix » : personne `u:<pk>`, `groupe:<pk>`,
  `classe:<pk>`…), jamais dans le gabarit ni le JavaScript. Le sélecteur
  (`<select multiple data-ec-destinataires>`, `messagerie.js`) n'est que l'affichage de ces choix.
  Pour proposer « écrire à » depuis une autre page : lien `{% url 'ecrire' %}?a=u:<pk>`.
- **Téléphone** (moins de 768 px, exemples : tableau des notes `ecolle.css` 3.j, agendas 3.k,
  résultats 3.o) : un tableau de saisie se replie en **fiches par CSS, sur le même HTML** (lignes en
  boîtes flexibles, largeurs fixes pour aligner les champs, cellule réservée au téléphone en
  `d-md-none`, cellule masquée sur téléphone par une classe dédiée, étiquettes par
  `data-ec-etiquette`) ; un tableau de consultation ne garde que ses colonnes essentielles ; des
  options de marge peuvent se replier dans un `<details>` (`resultats.js`). Un champ de note
  `input[data-ec-note]` reçoit tout seul, au toucher, les boutons « n.n » / « Abs »
  (`ecolle.js` section 12) : lui donner un `id` s'il est remplacé par htmx, et un `enterkeyhint`.
  Les règles des fiches doivent l'emporter sur celles du tableau (sélecteurs plus précis ; une
  règle placée avant une autre de même poids perd). Menu replié (☰, moins de 1200 px) du
  colleur : les rubriques de « Plus » y sont répétées à part (`d-xl-none`, `nav_colleur.html`) ;
  une page ajoutée à « Plus » doit l'être aux deux endroits. Vérifier en taille téléphone (`resize_window`
  « mobile » de l'aperçu, qui simule aussi le tactile).
- **Tests** (`tests/outils.py`) : `self.get_htmx(url)`, `self.post_htmx(url, donnees)`,
  `assertFragment(reponse, *textes)`, `assertPageEntiere`, `assertHxRedirect(reponse, url)`,
  `assertNotification(reponse, texte)`. Pour un POST qui redirige, `assertRedirects(…,
  fetch_redirect_response=False)` si l'on veut ensuite lire le message sur la page suivante.

## Texte riche (messages, informations d'accueil)

- Éditeur **Quill 2** (`public/vendor/quill/`), branché par le widget `accueil.widgets.EditeurRiche`
  (`barre="simple"` ou `"complete"`) et `public/javascript/editeur.js`. Les gabarits doivent
  inclure `{{ form.media }}`.
- Les champs sont des `TextField` contenant du HTML (`Message.corps`, `Information.message`).
- **Ne jamais afficher du contenu saisi par un utilisateur avec `|safe`** : utiliser le filtre
  `|texte_riche`, qui nettoie avec nh3 (`accueil/texte_riche.py`, liste fermée de balises et de
  styles) et gère le texte brut envoyé par l'application mobile. Pour les PDF ReportLab, utiliser
  `texte_pour_pdf` ; pour un aperçu en texte brut (liste des messages), `apercu`. Ajouter `class="ec-texte-riche"` au conteneur pour retrouver les styles de
  listes et de paragraphes.

## Déploiement et mises à jour

- La production (serveur loué par le lycée) tourne encore sur la version d'origine. La procédure de
  passage à la version modernisée et des mises à jour suivantes est dans
  [doc/mise-a-jour.md](doc/mise-a-jour.md) : **la tenir à jour** à chaque changement qui touche au
  déploiement (nouvelle dépendance, nouveau réglage, nouvelle étape), dans ses « Notes de version ».
- Respecter les règles de sa section 5 : migrations Django uniquement (jamais modifier une migration
  déployée), valeur par défaut dans `config_default.py` pour tout nouveau réglage, dépendances dans
  `requirements.txt`. Une refonte profonde reste permise ; elle doit simplement être livrée ainsi.
- Numéro de version : `VERSION_ECOLLE` dans `ecolle/settings.py`, affiché dans le pied de page. Le
  faire évoluer à chaque livraison, avec une entrée dans les notes de version.
- `manage.py update` (mise à jour automatique d'origine) est volontairement désactivée.

## Sécurité

- Rapport de revue et actions restantes : [doc/securite.md](doc/securite.md).
- Toute vue qui reçoit un identifiant (classe, élève, devoir, note, planche…) doit vérifier qu'il
  appartient à l'utilisateur ou à ses classes (filtrer dans `get_object_or_404`), y compris dans
  `app_mobile/`.
- Un nom de fichier déposé ne doit jamais reprendre l'extension fournie par l'utilisateur sans la
  filtrer (`extension_sure`, `accueil/models/contenttype.py`) : `media/` est servi par Apache.
- Les réglages de sécurité (`HTTPS`, `DUREE_SESSION_WEB`…) et les contrôles `check --deploy`
  propres à e-colle sont dans `ecolle/settings.py` et `accueil/securite.py`.

## Pièges connus

- `colloscope.js` utilise `document.getElementById('body')` : garder `id="body"` sur `<body>`.
- Les anciens scripts (`public/javascript/*.js`) parcourent le DOM des tableaux
  (`parentNode.parentNode…`) : modifier la structure interne d'un tableau peut les casser.
- Historiquement, toutes les notifications passaient par `messages.error`. Utiliser
  `messages.success` ou `messages.info` pour les confirmations (`base.html` choisit la couleur
  d'après le niveau).
- La migration historique `0010` lit `settings.DEFAULT_CSS` : ne pas supprimer ce réglage.
- La migration historique `0022` a été modifiée (`ckeditor.fields.RichTextField` →
  `models.TextField`, même schéma en base) pour pouvoir désinstaller django-ckeditor.
- Les migrations ajoutées ici (`0034_user_theme`, `0035_message_corps_20000`,
  `0036_colleprevue_decalagegroupes`, `0037_colleur_preferences`, `0038_colleur_derniere_matiere`,
  `0039_colleprevue_fictifs`, `0040_user_palette`, `0041_matiere_nom_30`, `0042_prof_voir_eleves`) n'existent pas dans le dépôt d'origine. Si celui-ci ajoute
  un jour ses propres `0034_…`, il faudra une migration de fusion.
- Sauvegardes (lot 5f) : tout passe par `accueil/sauvegardes.py` (page de l'administrateur et
  commandes `backup` / `restore`). La base est sauvegardée par `dumpdata` (toutes les applications
  sauf `auth`, `contenttypes`, `sessions` : une nouvelle table est donc incluse d'office) et
  restaurée dans **une seule transaction**, vidée par `sql_flush` et jamais par l'ORM (les
  signaux `post_delete` effaceraient les fichiers de `media/`). Un signal `post_save` qui touche à
  des fichiers doit ignorer `raw` (chargement d'une sauvegarde). Le réglage de conservation est
  dans `backup/reglages.json`, pas dans la base.
- Nouvelle année (lot 5g) : tout passe par `accueil/nouvelle_annee.py` (page de l'administrateur et
  commande `nouvelle_annee`). **Tout nouveau modèle d'`accueil` doit être rangé** dans `RUBRIQUES`
  (effacé chaque année) ou `CONSERVES`, sinon `tests/test_nouvelle_annee.py` échoue ; un modèle
  conservé ne doit pas avoir de clé étrangère vers un modèle effacé.
- Formulaire htmx : htmx joint à **toutes** les requêtes suivantes du formulaire la valeur du
  dernier bouton d'envoi cliqué (`name`/`value`). Pour un bouton qui ne doit agir qu'une fois
  (« Toute l'année » de `eleve/notes.html`), utiliser un `type="button"` géré en JavaScript et
  réserver le bouton d'envoi au cas sans JavaScript (`data-ec-sans-js`). Et la touche Entrée
  dans un champ « clique » le premier bouton d'envoi du formulaire, même caché : placer en tête
  un `<button type="submit" class="d-none" tabindex="-1" aria-hidden="true">` sans nom (exemple :
  `partials/resultats/bande.html`).
- `app_mobile/` renvoie tel quel le résultat de `Note.objects.bilanEleve` (en JSON) : pour un besoin
  du site, ajouter un paramètre facultatif (comme `avec_pk`) plutôt que changer ce résultat.
- Groupes de colle : un `Groupe` ne contient pas ses élèves, c'est l'élève qui pointe vers son
  groupe du premier semestre (`Eleve.groupe`) et du second (`Eleve.groupe2`, utilisé seulement si
  `Classe.semestres`). Page commune professeurs / secrétariat : `mixte/groupes.py` (le secrétariat
  n'y a accès que si `Config.modif_secret_groupe`). Au plus 3 élèves par groupe.
- Heures de colle du secrétariat (récapitulatif `secretariat/heures.py`, ramassages
  `secretariat/ramassages.py`) : elles sont réparties par catégorie de classe (année et effectif),
  payées différemment ; ne jamais les additionner d'une catégorie à l'autre.
- Durées et heures de rendez-vous : `|heurecolle` écrit une **durée** (« 3h », « 3h15 », minutes
  seulement s'il y en a), `|heure` l'heure d'une colle ou d'une planche (« 14h00 »). Page « Mes heures
  de colle » du colleur (menu « Décompte ») : `colleur/heures.py`, sans total entre classes.
- « Colle ramassée » n'est stocké nulle part : `colleur.notes.ramassages_des_notes` le déduit des
  `Ramassage` / `Decompte` et de `Note.date_enreg`. Les préférences du colleur valables pour toutes
  ses classes sont des champs de `Colleur` (menu « Paramètres » du tableau des notes) ; celles
  propres à une classe et une matière, une table à part (`DecalageGroupes`).
- `CollePrevue` (lot 1d) n'est pas une note : ne jamais la compter dans le ramassage, les
  moyennes ou l'API mobile. Ses élèves : le groupe ou la liste `eleves`, plus `fictifs` élèves
  fictifs ; les parcourir par `colleur.prevues.places_prevue` (clé de champ `note-<pk>` ou
  `note-f1`…), pas par `eleves_prevue` seul. Une classe peut n'avoir **aucun groupe** : ne rien
  proposer sur les groupes dans ce cas (`avec_groupes`), et tester avec BIO1 (`demo_bio1`).
  Pas de saisie rapide avant le jour de la colle (`a_venir`) ; les tests qui notent une colle
  prévue doivent donc la placer dans une semaine passée (les semaines de démonstration commencent
  le 14 septembre 2026).
- Dates renvoyées par du SQL brut : texte sous SQLite, `date` ailleurs. Les convertir côté Python
  (`_en_dates` dans `accueil/models/colle.py`, `parse_date`) avant un filtre `|date` ou une
  comparaison.
- Durée des sessions : `DUREE_SESSION_WEB` (12 h) à la connexion par le navigateur
  (`accueil/securite.py`), `DUREE_SESSION_LONGUE` avec la case « Rester connecté »
  (`rester_connecte`, `SessionLongueMiddleware`), un an pour l'application mobile.
- Les fichiers sont en LF (`.gitattributes`), sauf les configurations Apache Windows
  (`e-collewin*.conf`) et les bibliothèques de `public/vendor/` et `public/katex/`.
- Nom d'une matière : un seul champ, `Matiere.nom`, qui sert aussi d'**identifiant** (regroupement
  des heures sur le nom en minuscules, toutes durées et langues confondues : décompte,
  récapitulatif, ramassages). Pour l'**afficher**, jamais `|title` ni `.title()` : `matiere.nom_affiche`,
  les filtres `nom_matiere` / `matiere_duree` (objet) ou `nom_affiche` (texte du SQL brut), qui
  appliquent `afficher_nom` (majuscule à chaque mot seulement si le nom est tout en minuscules) ;
  pour un nom mis en minuscules par une requête, `afficheur_noms()` (`accueil/models/matiere.py`).
  Pour **trier** des matières : `cle_matiere` / `par_ordre_alphabetique` (`accueil/models/matiere.py`,
  sans tenir compte des majuscules ni des accents), pas `order_by('nom')`.
  Ne pas appliquer la règle d'affichage aux comparaisons, tris, recherches, imports, à l'export CSV du
  colloscope ni à `app_mobile/`. `Matiere.nomcomplet` ne garde que le libellé technique d'origine
  (« Physique(20min) », écrit par le formulaire) : ne pas l'afficher. Dans une liste de matières,
  `etiquettes_matieres` (`administrateur/forms.py`) ajoute la durée aux homonymes ; la page
  « Matières » signale les noms presque identiques (`faute_de_frappe_probable`) et propose les
  noms existants à la saisie (widget `ChampSuggestions`, `<datalist>`).
- Les classes d'affichage de Bootstrap (`d-flex`, `d-block`…, en `!important`) l'emportent sur
  l'attribut `hidden` : pour masquer un tel élément en JavaScript, basculer `d-none`.
- L'indentation varie selon les fichiers (tabulations dans certaines vues, espaces ailleurs) :
  respecter celle du fichier modifié.

## Git

- Travailler sur `modernisation-interface` (ou des branches qui en partent) ; `master` reflète le
  dépôt d'origine.
- Ne pas commiter `ecolle/config.py`, `ecolle/debug.py`, `db.sqlite3`, `.venv/`, ni le reste de
  `.claude/`. Exception : `.claude/launch.json` est versionné (serveur de prévisualisation, chemin
  relatif `.venv\python.exe` valable sur tous les postes).
- Messages de commit en français, avec un résumé des changements.
