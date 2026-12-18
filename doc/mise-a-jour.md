# Mettre à jour un serveur e-colle

Ce document décrit comment passer un serveur de production de la **version d'origine** d'e-colle
(dépôt `stephanekirsch/e-colle`) à la **version modernisée**, puis comment appliquer les mises à
jour suivantes. Il complète [modernisation.md](modernisation.md), qui liste ce qui a changé.

> **À maintenir à jour** : toute modification qui change la façon de déployer (nouvelle
> dépendance, nouveau réglage, nouvelle étape) doit être reportée ici, dans la section
> « Notes de version » en fin de document.

## Principe : pas besoin de tout réinstaller

Une installation d'e-colle se compose de quatre éléments :

| Élément | Où | Que devient-il lors de la mise à jour ? |
|---|---|---|
| Le **code** | le dossier `e-colle/` (par défaut `/var/www/html/e-colle`) | remplacé par la nouvelle version |
| La **configuration** | `ecolle/config.py` (et éventuellement `ecolle/debug.py`) | recopiée telle quelle |
| Les **fichiers déposés** | `media/` (photos, programmes, devoirs, pièces jointes) et `backup/` | recopiés tels quels |
| La **base de données** | PostgreSQL, MySQL ou SQLite selon la configuration | conservée ; sa structure est mise à niveau par `manage.py migrate` |

Les changements de structure de la base passent tous par des **migrations Django** : `migrate`
applique uniquement celles qui manquent, dans l'ordre, sans toucher aux données existantes.
On remplace donc le code, on recopie configuration et fichiers, on lance `migrate`, et c'est fini.
La méthode conseillée installe la nouvelle version **à côté** de l'ancienne puis bascule de l'une à
l'autre, ce qui permet de revenir en arrière en quelques minutes.

## 1. Inventaire du serveur (à faire une fois, avant tout)

Se connecter au serveur en SSH (accès fourni par l'hébergeur ou le service informatique du lycée)
et noter le résultat de chacune de ces commandes :

```bash
cat /etc/os-release | head -3              # système (Debian, Ubuntu…) et version
python3 --version                           # version de Python : il faut au moins 3.10
python3 -m pip show django | head -2        # version de Django installée
ls -ld /var/www/html/e-colle                # emplacement d'e-colle (à adapter si différent)
cd /var/www/html/e-colle
grep -E "^DB_ENGINE|^DB_NAME|^GESTION_ADMIN_BDD|^IMAGEMAGICK" ecolle/config.py
python3 manage.py showmigrations accueil | tail -3   # dernière migration appliquée = version installée
df -h /var/www                              # place disponible (prévoir 2 × la taille du dossier)
du -sh /var/www/html/e-colle/media
command -v git                              # git est-il installé ?
```

Points bloquants possibles :

- **Python < 3.10** : Django 5.2 ne fonctionne pas. Il faudra soit mettre à jour le système du
  serveur, soit installer un Python plus récent dans un environnement virtuel (voir l'annexe A).
  C'est le point à vérifier en premier.
- **Pas d'accès SSH / administrateur** : la procédure devra alors être faite par l'hébergeur ;
  ce document peut lui être transmis tel quel.
- Si la dernière migration appliquée est plus ancienne que `0033_planche_commentaire_colleur`, le
  serveur a une version d'origine plus ancienne que celle sur laquelle repose la version
  modernisée. Ce n'est pas un problème : `migrate` appliquera aussi les migrations d'origine
  manquantes.

## 2. Répétition générale sur un poste de développement (fortement conseillé)

Avant de toucher au serveur, on rejoue la mise à jour sur une copie de la base réelle :

1. Sur le serveur, créer une sauvegarde depuis l'interface (administrateur → Maintenance →
   Sauvegardes) ou avec `python3 manage.py backup`, puis récupérer le fichier
   `backup/ecolle_AAAA-MM-JJ.json.bz2`.
2. Sur le poste de développement, partir d'une base vide **au niveau de la version du serveur** :
   extraire le code d'origine (`git worktree add ../e-colle-origine master`), y créer un
   `ecolle/config.py` SQLite, lancer `migrate`, copier la sauvegarde dans son dossier `backup/`, puis
   `manage.py restore`.
3. Revenir sur la branche modernisée, pointer `ecolle/config.py` vers cette base, lancer
   `manage.py migrate`, puis vérifier l'application avec les vrais comptes (le lanceur de
   développement ne crée pas de données de démonstration si la base n'est pas vide).
4. **Supprimer ensuite la copie de la base** : elle contient des données personnelles d'élèves
   (RGPD). Ne jamais la commiter ni la laisser traîner.

Si la répétition se passe bien, la mise à jour réelle se passera de la même façon.

## 3. Première mise à jour : version d'origine → version modernisée

On suppose e-colle installé dans `/var/www/html/e-colle` et Apache configuré comme par
`install.py` (adapter les chemins si besoin). La nouvelle version doit être disponible quelque
part : dépôt Git publié (voir l'annexe B) ou archive copiée sur le serveur.

```bash
cd /var/www/html

# 1. Prévenir les utilisateurs et choisir un moment creux (vacances, soirée).

# 2. Sauvegarde de la base ET des fichiers, depuis l'ancienne version
cd e-colle
python3 manage.py backup --media        # crée backup/ecolle_<date>.json.bz2 et ecolle-media_<date>.tar.xz
# sauvegarde native de la base en plus (exemple PostgreSQL ; pour MySQL : mysqldump)
sudo -u postgres pg_dump e-colle > ~/e-colle-avant-maj.sql
cd ..

# 3. Nouvelle version à côté de l'ancienne
git clone -b modernisation-interface <adresse-du-dépôt> e-colle-new
#   (ou décompresser l'archive de la nouvelle version dans e-colle-new)

# 4. Recopier la configuration, les fichiers déposés et les sauvegardes
cp e-colle/ecolle/config.py e-colle-new/ecolle/
[ -f e-colle/ecolle/debug.py ] && cp e-colle/ecolle/debug.py e-colle-new/ecolle/
cp -a e-colle/media/. e-colle-new/media/
cp -a e-colle/backup/. e-colle-new/backup/

# 5. Dépendances (même Python que celui utilisé par Apache)
cd e-colle-new
sudo -H python3 -m pip install -r requirements.txt
#   Sur Debian 12 / Ubuntu 23.04 et plus récents, pip refuse d'installer au niveau du système :
#   utiliser alors un environnement virtuel (annexe A).

# 6. Mise à niveau de la base
python3 manage.py migrate
python3 manage.py check
python3 manage.py check --deploy          # avertissements de sécurité : voir doc/securite.md
#   si le site est en HTTPS, ajouter HTTPS = True dans ecolle/config.py

# 7. Bascule : l'ancien dossier est conservé sous le nom e-colle-ancien
cd ..
sudo mv e-colle e-colle-ancien
sudo mv e-colle-new e-colle
sudo chown -R "$(whoami)":web e-colle     # mêmes droits que ceux posés par install.py
sudo service apache2 reload

# 8. Vérifier : connexion avec chaque rôle, consultation des notes, colloscope, messagerie.
```

Après quelques semaines sans problème, on peut supprimer `e-colle-ancien` et désinstaller
`django-ckeditor`, qui ne sert plus (`sudo -H python3 -m pip uninstall django-ckeditor`).

### Revenir en arrière

Si quelque chose ne va pas après la bascule :

```bash
cd /var/www/html
sudo mv e-colle e-colle-echec && sudo mv e-colle-ancien e-colle
# la base a été migrée : on remet celle d'avant (exemple PostgreSQL)
sudo -u postgres dropdb e-colle && sudo -u postgres createdb -O e-colle e-colle
sudo -u postgres psql e-colle < ~/e-colle-avant-maj.sql
sudo service apache2 reload
```

Ne pas utiliser pour cela une sauvegarde faite par la nouvelle version : l'ancienne ne sait pas
la lire et viderait la base avant d'échouer.

Attention : si le retour a lieu après plusieurs jours d'utilisation, les notes saisies entre-temps
sont perdues. Il faut donc vérifier soigneusement juste après la bascule.

## 4. Mises à jour suivantes

Une fois le serveur sur la version modernisée, les mises à jour suivantes reprennent les mêmes
étapes, en plus simple si le dossier est un clone Git :

```bash
cd /var/www/html/e-colle
python3 manage.py backup --media
git pull                                    # récupère la nouvelle version
sudo -H python3 -m pip install -r requirements.txt
python3 manage.py migrate
sudo service apache2 reload
```

Lire auparavant les **notes de version** ci-dessous : une version peut demander une étape en plus.

**Ne pas utiliser `manage.py update`** : dans la version d'origine, cette commande télécharge le
code officiel et écrase la version modernisée. Dans la version modernisée, elle refuse de
s'exécuter et renvoie vers ce document.

## 5. Règles de développement pour garder des mises à jour simples

Ces règles n'empêchent pas une refonte profonde : elles disent seulement *comment* la livrer.

1. **Toute modification de la base passe par une migration Django** (`makemigrations`), jamais par
   du SQL à la main. Une transformation de données se fait par une migration `RunPython` qui
   conserve les informations.
2. **Ne jamais modifier ni supprimer une migration déjà déployée.** (La modification de `0022`,
   faite avant le premier déploiement, ne change pas la base et reste sans danger.) Si le dépôt
   d'origine ajoute ses propres migrations, les intégrer avec une migration de fusion.
3. **Tout nouveau réglage a une valeur par défaut dans `ecolle/config_default.py`**, pour qu'un
   ancien `config.py` continue de fonctionner sans modification.
4. **Toute nouvelle dépendance va dans `requirements.txt`**, avec une plage de versions.
5. **Chaque changement qui touche au déploiement est noté ci-dessous**, avec la date et la version.
6. **Tester la mise à jour, pas seulement la nouvelle version** : `python manage.py test` doit
   passer, puis rejouer la section 2 avant chaque déploiement important.
7. Si une refonte rend vraiment impossible une mise à jour en place (changement complet de
   modèle de données, par exemple), prévoir une commande d'export/import dédiée et la documenter
   ici. La réinstallation reste possible en dernier recours, avec les commandes `backup` et
   `restore` pour les données.

## Notes de version

### 3.0.0 (en cours) — première version modernisée

- **Python 3.10 minimum** (Django 5.2).
- Nouvelles dépendances : `nh3`, `openpyxl` (exports Excel) : installées par `pip install -r requirements.txt`. Dépendance supprimée : `django-ckeditor` (peut rester installée,
  elle n'est plus utilisée).
- Migrations ajoutées : `0034_user_theme`, `0035_message_corps_20000`,
  `0036_colleprevue_decalagegroupes` (création de tables pour les colles prévues des colleurs),
  `0037_colleur_preferences` (préférences des colleurs pour le tableau des notes : ajout de
  colonnes avec valeur par défaut), `0038_colleur_derniere_matiere` (dernière matière choisie par
  un colleur : ajout d'une colonne vide), `0039_colleprevue_fictifs` (nombre d'élèves fictifs d'une
  colle prévue : ajout d'une colonne à 0), `0040_user_palette` (choix de la palette : liste des
  valeurs permises seulement, aucun changement en base), `0041_matiere_nom_30` (nom des matières
  porté à 30 caractères : colonne élargie), `0042_prof_voir_eleves` (droit de voir la page
  « Élèves » accordé par le professeur principal : ajout d'une colonne à faux) : aucune perte de données, appliquées par
  `python3 manage.py migrate`.
- Nom des matières (rien à faire sur le serveur) : un nom saisi avec des majuscules s'affiche
  désormais tel quel (« Histoire des Arts », « SII ») au lieu d'une majuscule à chaque mot
  (« Histoire Des Arts », « Sii ») ; un nom tout en minuscules s'affiche comme avant. La page
  « Matières » de l'administrateur propose les noms existants à la saisie et signale par une icône
  deux noms presque identiques (probable faute de frappe). Elle les classe par ordre
  alphabétique sans tenir compte des majuscules ni des accents.
- Fichiers statiques : tout est dans `public/` (servi directement par Apache), pas de
  `collectstatic`. Le dossier `public/ckeditor/` a disparu.
- **Sécurité** (rapport complet : [securite.md](securite.md)) :
  - nouveaux réglages facultatifs, avec valeur par défaut dans `config_default.py` : `HTTPS`
    (mettre `True` si le site est en HTTPS : cookies réservés au HTTPS), `SECURE_HSTS_SECONDS`
    (HSTS, seulement avec `HTTPS = True`), `DUREE_SESSION_WEB` (12 h par défaut : les sessions
    ouvertes dans le navigateur ne durent plus un an ; l'application mobile n'est pas concernée),
    `DUREE_SESSION_LONGUE` (un an par défaut : durée d'une session ouverte avec la case « Rester
    connecté » de la page de connexion, repoussée à chaque visite ; `0` retire la case) ;
  - `python3 manage.py check --deploy` signale en plus une clé secrète restée celle du dépôt
    (`ecolle.W001`), `HTTPS = False` (`ecolle.W002`) et un mot de passe initial jamais changé pour
    `admin` ou `Secrétariat` (`ecolle.W003`) : traiter ces avertissements ;
  - configuration Apache (`e-colle.conf`, `e-collessl.conf`) : en-têtes de sécurité sur `media/`,
    actifs si le module `headers` est chargé (`sudo a2enmod headers`). Reporter ces lignes dans
    `/etc/apache2/sites-available/e-colle.conf`, qui n'est pas mis à jour automatiquement ;
  - vérifier que le site Apache par défaut ne sert pas le dossier d'e-colle (point C1 de
    `securite.md`). Les configurations fournies l'interdisent désormais par un bloc
    `<Directory …> Require all denied` placé en tête de fichier : le reporter aussi dans
    `/etc/apache2/sites-available/e-colle.conf`, puis `sudo apache2ctl configtest` ;
  - changer la clé secrète déconnecte tous les utilisateurs (application mobile comprise), sans
    autre conséquence.
- Correction : `manage.py initdata` écrivait `PASSWORDMIN` et `PASSWORDSPEC` en commentaire, et
  conservait par défaut la clé secrète publiée dans le dépôt.
- Correction : page des notes ECTS en erreur ou fausse pour une classe sans matière ECTS.
- Corrections (rien à faire sur le serveur) : page « planches » du professeur en erreur dès qu'un
  colleur est choisi ; dépôt de copie en erreur pour un devoir sans date limite ; copies corrigées
  absentes de l'application mobile côté colleur.
- Tests automatisés (`python manage.py test`, dossier `tests/`) : rien à faire sur le serveur.
- Fondations de la nouvelle interface (rien à faire sur le serveur) : bibliothèque **htmx 2.0.11**
  copiée dans `public/vendor/htmx/` (servie par Apache avec les autres fichiers statiques, pas de
  CDN) ; rendu Bootstrap des formulaires (`FORM_RENDERER`) et `accueil.htmx.HtmxMiddleware`
  déclarés dans `settings.py`, sans nouveau réglage dans `config.py` ni nouvelle dépendance Python.
  Page « Jours fériés » de l'administrateur réécrite (ajout et suppression sans rechargement,
  suppression en POST avec confirmation).
- Colleurs (rien à faire sur le serveur) : nouvelle page **« Nouvelle colle »** qui remplace
  « Notation groupe » / « Notation élève » et la modification d'une note : horaire, groupe et
  notes des élèves sur une seule page, pré-remplie. Les heures de colle peuvent être saisies au
  quart d'heure, quel que soit le réglage `INTERVALLE`. Les anciennes adresses redirigent vers la
  nouvelle page. Tableau des notes modifiable sur place (note, élève, groupe, semaine) ; la
  suppression d'une note demande une confirmation. Agenda : notes saisies directement sur la
  ligne de chaque colle passée. Semaines modèles : un colleur peut dupliquer une semaine en
  « colles prévues » (groupes décalés), qui ne comptent pas dans le ramassage tant qu'elles ne
  sont pas notées ; la commande « nouvelle année » les efface avec les semaines.
- Messagerie réécrite (rien à faire sur le serveur, données inchangées) : boîte de réception
  avec onglets, recherche, pages et « marquer comme lu » ; suppression depuis un message ;
  choix des destinataires par recherche (personnes, groupes, classes, matières) avec compteur.
  Un message supprimé par tous ses lecteurs est maintenant effacé de la base avec sa pièce
  jointe (auparavant il restait indéfiniment).
  Seul l'expéditeur d'un message voit qui l'a lu, sur le site comme dans l'application mobile
  (champ `readBy` vide pour les messages reçus ; l'application n'a pas besoin d'être mise à jour).
- Page **« Mon compte »** (rien à faire sur le serveur, données inchangées), qui remplace
  « Profil et thème » : sections séparées pour le mot de passe, l'adresse électronique, les rangs
  des élèves et les droits accordés aux collègues par le professeur principal. Changer de mot de
  passe demande désormais le **mot de passe actuel** et une confirmation ; on reste connecté
  après le changement. Le thème se choisit directement dans le menu du compte. Correction : les
  droits accordés à un deuxième professeur d'une même matière étaient remplacés par ceux du
  premier, et ceux des comptes désactivés étaient effacés à chaque enregistrement.
- **Nouvelle palette « Ardoise »** (bleu ardoise et beige), affichée par défaut à tous, en clair
  comme en sombre (rien à faire sur le serveur, données inchangées). Chacun peut revenir à la
  palette « Classique » dans le menu du compte, ligne « Palette ».
- Élèves (rien à faire sur le serveur, données inchangées) : les pages « Bilan » et « Notes »
  sont fusionnées en une page **« Notes »** : choix de la période (semaines) et de la matière dans
  la marge, bilan calculé sur la période choisie (sans l'écart-type), puis détail des notes ; un
  clic sur une matière du bilan filtre la page. L'ancienne adresse du bilan redirige vers elle.
  Les rubriques Programmes, Colloscope et Agenda n'apparaissent plus quand elles sont vides.
  Correction : l'agenda d'un élève d'une classe « à semestres » oubliait ses planches.
  Colleurs : tableaux des notes et de l'agenda resserrés et centrés ; colonne Programme de
  l'agenda masquée quand aucun programme n'est saisi.
- Pages **« Résultats »** du colleur et du secrétariat réécrites (rien à faire sur le serveur en
  dehors de l'installation d'`openpyxl`, données inchangées) : classe et matière (secrétariat),
  période et ordre des élèves (alphabétique ou par moyenne) dans la marge, tableau centré avec
  colonnes fixes, infobulle (colleur, commentaire) sur chaque note. **Nouvel export Excel**
  (.xlsx, vrais nombres). **Export CSV corrigé** : il s'ouvre maintenant correctement dans Excel
  en français (accents, une colonne par donnée, moyennes reconnues comme des nombres) ; il utilise
  désormais le point-virgule et la virgule décimale. Les anciennes adresses redirigent. Le CSV
  n'est plus téléchargeable par un colleur qui n'est pas professeur de la classe (le lien ne lui
  était déjà pas proposé).
  Options présentées ensuite dans une bande au-dessus du tableau ; l'ordre se choisit en cliquant
  sur les en-têtes « Élève » et « Moyenne » ; le colleur peut changer de classe depuis la page.
  Partout où une période se choisit par semaines (et dans « Nouvelle colle »), un clic sur les
  dates de la semaine ouvre le calendrier. La touche Entrée dans un champ de semaine ne remet plus
  la période à toute l'année.
- Page **« Élèves »** du professeur principal réécrite (rien à faire sur le serveur, données
  inchangées) : choix de l'élève par une liste filtrable avec boutons précédent / suivant, période
  par le sélecteur de semaines, tableau des notes de l'élève par matière et par semaine (rang,
  moyenne), seulement pour les matières où il a des notes.
- **Tous les exports CSV** suivent ce même format, lisible directement par Excel en français
  (point-virgule, virgule décimale, accents corrects) : groupes, colloscope, notes du secrétariat,
  ramassages (heures reconnues comme des nombres), fichier de publipostage ECTS, fichier des
  identifiants des nouveaux comptes (`identifiants.csv`). L'**import du colloscope** accepte aussi
  bien ce nouveau format que l'ancien (virgule) et un fichier réenregistré par Excel. Un outil
  externe qui lirait ces fichiers en attendant la virgule comme séparateur serait à adapter.
- Correction (bases SQLite seulement) : dates vides ou fausses dans les agendas (colleur, élève,
  application mobile).
- **Correction du ramassage** (paiement des heures, bug de la version d'origine) : enregistrer un
  ramassage effaçait, dans le décompte d'un ramassage **précédent**, la ligne (heures d'un
  colleur pour une classe, une matière et un mois) dont le numéro interne était égal à celui du
  nouveau ramassage ; et refaire le ramassage d'un mois déjà ramassé échouait (erreur
  d'unicité). Rien à faire sur le serveur, mais les décomptes des ramassages déjà enregistrés en
  production ont pu perdre une ligne chacun : en cas de doute sur un ancien décompte, comparer
  avec les notes (le décompte de chaque colleur reste calculable à partir des notes, qui, elles,
  n'ont pas été touchées).
- **Administration** réécrite (rien à faire sur le serveur, données inchangées) : classes,
  matières, semaines, établissements et jours fériés en « liste + marge » (modification sur
  place) ; listes des élèves et des colleurs avec filtres, recherche, pages et actions sur la
  sélection ; ajout et modification par cartes ; **import d'élèves ou de colleurs depuis un
  fichier CSV ou un classeur Excel, avec aperçu** avant création ; professeurs des classes et
  informations d'accueil modifiables sur place. Toutes les suppressions passent en POST avec
  confirmation. Changements de comportement : les mots de passe saisis par l'administrateur
  doivent maintenant respecter `PASSWORDMIN` / `PASSWORDSPEC` (ils n'étaient pas vérifiés) ;
  changer un élève de classe le retire aussi de son groupe du second semestre ; le secrétariat ne
  peut plus modifier ni supprimer les informations d'accueil de l'administrateur (ni l'inverse).
- **Secrétariat** (rien à faire sur le serveur, données inchangées) : récapitulatif des heures
  regroupable par matière, classe ou colleur et détaillable par colleur ou par matière (dont le
  détail des heures d'une classe par matière), avec lignes de total par catégorie et exports
  Excel / CSV ; page des ramassages réorganisée (fichiers PDF, CSV et Excel pour chaque présentation, CSV
  et Excel par colleur nouveaux), suppression limitée au dernier ramassage ; notes par colleur
  filtrables par période, avec exports. Les anciennes adresses des fichiers de ramassage
  redirigent vers les nouvelles.
- **Groupes de colle** (rien à faire sur le serveur, données inchangées) : une carte par groupe,
  élèves sans groupe affichés, modification dans la carte (un élève d'un autre groupe peut y être
  choisi directement), glisser-déposer des élèves, export Excel, **import des groupes depuis un
  fichier CSV ou Excel** (noms rapprochés de ceux des élèves). Changement de comportement : en
  cochant « Groupes différents au second semestre », les groupes du premier semestre sont recopiés
  au second s'il est vide. Le secrétariat n'y a toujours accès que si l'administrateur l'autorise
  dans la configuration (« Modification des groupes par le secrétariat »).
- **Sauvegardes** (rien d'obligatoire sur le serveur, données inchangées) : la sauvegarde depuis
  la page de l'administrateur fonctionne de nouveau (elle échouait avec une erreur d'encodage
  ASCII) et la restauration est sûre (vérification complète, sauvegarde de sécurité automatique,
  base rechargée en une seule opération qui s'annule en cas d'erreur ; l'ancienne pouvait effacer
  les fichiers déposés ou laisser la base vide). Nouveautés : téléchargement des sauvegardes,
  import d'une sauvegarde depuis l'ordinateur, réglage « Garder seulement les N dernières
  sauvegardes ». Points d'attention :
  - ce réglage est **activé par défaut (10)** : à la première sauvegarde faite avec la nouvelle
    version, les sauvegardes au-delà des 10 plus récentes du dossier `backup/` sont supprimées.
    Télécharger d'abord celles à garder, ou décocher le réglage sur la page ;
  - les anciennes sauvegardes (`ecolle_<date>.json.bz2`) restent lisibles et restaurables ; en
    revanche, une sauvegarde faite par la nouvelle version **ne doit pas être restaurée par
    l'ancienne** (format et colonnes différents) : pour revenir en arrière, utiliser la sauvegarde
    native de la base (section 3) ;
  - le fichier `backup/ecolle.json`, reste des sauvegardes échouées de l'ancienne version (il
    contient une partie des données), est supprimé automatiquement à la première sauvegarde ;
  - recommandé (sans effet obligatoire) : ajouter `lang='fr_FR.UTF-8' locale='fr_FR.UTF-8'` à la
    ligne `WSGIDaemonProcess` de `/etc/apache2/sites-available/e-colle.conf` (locale à générer au
    besoin : `sudo dpkg-reconfigure locales`), pour que Python n'utilise plus l'ASCII sous Apache.
    Ce réglage concerne le processus Python, pas le serveur placé devant : avec un nginx en
    mandataire devant Apache, il reste dans Apache ; avec nginx et gunicorn ou uWSGI à la place
    d'Apache, il se met dans l'environnement du service (`Environment=LANG=fr_FR.UTF-8` dans
    l'unité systemd, ou `env = LANG=fr_FR.UTF-8` pour uWSGI) ;
  - avec nginx devant e-colle : sa limite d'envoi par défaut (`client_max_body_size 1m`) refuse
    l'import d'une sauvegarde (et des documents de plus d'1 Mo) ; la relever (par exemple
    `client_max_body_size 500m;`), et allonger `proxy_read_timeout` si une sauvegarde ou une
    restauration dépasse une minute.
- **Nouvelle année** (rien à faire sur le serveur) : la page de l'administrateur fait maintenant une
  sauvegarde complète avant d'effacer, demande de recopier un mot, s'annule entièrement en cas
  d'erreur et propose ensuite les étapes de la rentrée. Points d'attention :
  - les **groupes de colle** sont vidés aussi, sauf si l'on décoche la case (ils étaient toujours
    gardés) ; en ligne de commande, `manage.py nouvelle_annee` les garde, sauf avec `--groupes` ;
  - la sauvegarde de l'année écoulée suit le réglage de conservation (10 par défaut) : la
    **télécharger** pour la garder ;
  - inclure les fichiers déposés peut être long après une année de devoirs : prévoir la place dans
    `backup/` et, derrière nginx, un `proxy_read_timeout` suffisant, ou lancer la commande, qui n'a
    pas cette limite.
- **Affichage sur téléphone des pages du colleur** (rien à faire sur le serveur, données
  inchangées) : sur un écran de moins de 768 px, le tableau des notes et l'agenda s'affichent en
  fiches (une par colle, notes alignées à droite, commentaires du tableau des notes masqués : ils se
  consultent et se modifient par le crayon de la colle) ; sur un écran tactile, des boutons
  « n.n » et « Abs » accompagnent le champ de note (le clavier numérique n'a pas de lettres) ; la
  page des résultats n'affiche que l'élève, son rang et sa moyenne, options repliées. Barre du haut
  et barre « Enregistrer » sur une seule ligne, flèches et boutons plus grands au doigt. L'agenda de
  l'élève et les résultats du secrétariat en profitent aussi. Retouches après essai sur téléphone :
  menus du compte et de la matière de nouveau opaques, menu (☰) du colleur sans « Plus » (ses
  rubriques à la suite des autres), horaire de « Nouvelle colle » plus compact, et seul le crayon
  d'un nom ou d'un groupe du tableau des notes ouvre sa liste (celui de la colle entière est un
  bouton bleu).
- Les fichiers `__init.py__` mal nommés deviennent `__init__.py` : rien à faire (avec une
  installation dans un nouveau dossier, comme décrit section 3, les anciens n'existent plus).
  Les commandes `manage.py` fonctionnent maintenant depuis n'importe quel dossier.

## Annexe A — Environnement virtuel Python

Si le Python du système est trop ancien, ou si pip refuse d'installer au niveau du système :

```bash
cd /var/www/html/e-colle
python3.12 -m venv .venv                    # ou la version de Python disponible (≥ 3.10)
.venv/bin/pip install -r requirements.txt psycopg2-binary   # ou mysqlclient pour MySQL
.venv/bin/python manage.py migrate
```

Puis, dans la configuration Apache du site (`/etc/apache2/sites-available/e-colle.conf`), indiquer
à mod_wsgi d'utiliser cet environnement, par exemple :

```apache
WSGIDaemonProcess e-colle python-home=/var/www/html/e-colle/.venv python-path=/var/www/html/e-colle
WSGIProcessGroup e-colle
```

mod_wsgi doit avoir été compilé pour la même version de Python que l'environnement virtuel (paquet
`libapache2-mod-wsgi-py3` du système, ou `mod_wsgi` installé par pip). C'est l'étape la plus
délicate : la préparer avec l'hébergeur si nécessaire.

## Annexe B — Publier la version modernisée

Pour installer la nouvelle version sur le serveur avec `git clone`, puis la mettre à jour avec
`git pull`, le dépôt doit être accessible depuis le serveur, par exemple sous la forme d'une
*fork* GitHub (publique, puisque le projet est sous licence GPL, ou privée avec une clé de
déploiement). Sans dépôt en ligne, on peut aussi copier une archive :
`git archive -o e-colle.tar.gz modernisation-interface`, envoyée sur le serveur par `scp`.
