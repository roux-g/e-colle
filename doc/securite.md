# Revue de sécurité (novembre 2026)

Revue faite avant le premier déploiement de la version modernisée : réglages, contrôles d'accès
de toutes les vues (`colleur/`, `eleve/`, `secretariat/`, `administrateur/`, `mixte/`,
`app_mobile/`, messagerie), fichiers déposés, SQL brut, `|safe` des gabarits, configuration Apache
fournie. Les problèmes sont classés par gravité ; « **corrigé** » renvoie au code de cette version,
« **à faire** » désigne une action sur le serveur ou un chantier à part.

Les correctifs sont couverts par `tests/test_securite.py`. Une partie des points concerne
**le serveur actuel**, qui fait tourner la version d'origine : les vérifications de la section
« À vérifier sur le serveur » sont à faire dès que possible, sans attendre la mise à jour.

## À vérifier sur le serveur (avant même la mise à jour)

```bash
# 1. Le code ne doit pas être lisible par le site Apache par défaut (doit répondre 403 ou 404)
curl -sI http://<adresse-IP-du-serveur>/e-colle/ecolle/config.py | head -1
curl -sI http://<adresse-IP-du-serveur>/e-colle/backup/ | head -1
# 2. La clé secrète ne doit pas être celle publiée dans le dépôt (doit afficher 0)
grep -c "jN2jgsCV16q15YzmalsrKtO44n" /var/www/html/e-colle/ecolle/config.py
# 3. Après la mise à jour : contrôles automatiques (clé, mots de passe initiaux, HTTPS…)
python3 manage.py check --deploy
```

## Critique

**C1. Code, configuration et sauvegardes potentiellement servis par le site Apache par défaut — corrigé (configuration Apache fournie), à faire (serveur).**
`apacheconf.py` installe e-colle par un lien `/var/www/html/e-colle`, c'est-à-dire dans la racine du
site Apache par défaut de Debian/Ubuntu (`000-default`), que `install.py` ne désactive pas. Si ce
site est actif, toute requête qui ne porte pas le nom de domaine d'e-colle (accès par adresse IP,
robots) peut lire `http://<IP>/e-colle/ecolle/config.py` (clé secrète, mot de passe de la base,
mots de passe initiaux), `backup/` (sauvegardes complètes de la base : notes, données d'élèves) et
`.git/`. À vérifier avec la commande 1 ci-dessus. Correctif : `sudo a2dissite 000-default && sudo
service apache2 reload`, ou bien ajouter dans la configuration globale d'Apache
`<Directory /var/www/html/e-colle> Require all denied </Directory>` (les accès légitimes passent par
le site e-colle, qui n'est pas concerné). Si l'exposition est avérée : changer la clé secrète, le
mot de passe de la base et ceux des comptes `admin` et `Secrétariat`.

Les configurations Apache fournies (`e-colle.conf`, `e-collessl.conf` et leurs variantes Windows)
contiennent désormais ce bloc `Require all denied`, placé hors de `<VirtualHost>` pour valoir pour
tous les sites ; le site e-colle rouvre seulement `wsgi.py`, `public/` et `media/`. Une nouvelle
installation est donc protégée même si le site par défaut reste actif. Sur un serveur existant, la
configuration en service (`/etc/apache2/sites-available/e-colle.conf`) n'est pas mise à jour
automatiquement : y recopier ce bloc, ou désactiver le site par défaut. Le bloc n'a pas été essayé
sur un vrai Apache : après l'avoir recopié, lancer `sudo apache2ctl configtest`, puis vérifier
que le site e-colle, une image de `/static/` et une pièce jointe s'ouvrent toujours.

## Élevé

**E1. Clé secrète publique conservée à l'installation — corrigé (installations futures), à faire (serveur).**
`config_default.py` contient une `SECRET_KEY` publiée sur GitHub, et `manage.py initdata`
(appelé par `install.py`) la gardait si l'on validait la question par Entrée. Avec cette clé, on
peut fabriquer des données signées par Django (cookies signés, jetons). `initdata` génère désormais
une nouvelle clé par défaut si la clé actuelle est celle du dépôt, avec le module `secrets` ; le
contrôle `ecolle.W001` de `check --deploy` la signale. Sur le serveur : commande 2 ; si elle
affiche 1, remplacer la clé dans `config.py` (`python3 -c "import secrets;
print(secrets.token_urlsafe(50))"`). Changer la clé déconnecte tous les utilisateurs, sans autre
effet.

**E2. Contrôles d'accès manquants (accès par identifiant direct) — corrigé.**
- `colleur/views.py` `depotCopie`, `depotCopies` : tout colleur pouvait déposer, remplacer ou
  effacer la copie corrigée de n'importe quel élève, pour n'importe quel devoir. Réservé maintenant
  au professeur de la classe et de la matière du devoir, pour un élève de cette classe.
- `app_mobile/views.py` `addsinglegrade`, `adddraftgrades` : tout colleur pouvait écraser
  n'importe quelle note de n'importe quel colleur (paramètres `pk` / `draft_id`). Limité à ses
  propres notes ; l'élève noté doit appartenir à la classe indiquée (aussi pour `addgroupgrades`).
- `colleur/views.py` `plancheModif` : décorateur `@user_passes_test` oublié (simple appel sans
  `@`) et planche non vérifiée ; `plancheSuppr`, `plancheVide` : tout colleur pouvait supprimer ou
  vider la planche d'un autre. Limité aux planches du colleur connecté.

**E3. XSS par fichier déposé — corrigé.**
L'extension des pièces jointes des messages (et des photos) était reprise du nom de fichier envoyé,
et le contrôle de type portait sur le type MIME *annoncé par le navigateur*, donc falsifiable. Un
fichier `piege.html` annoncé comme `text/plain` était enregistré `pj/pjXXXX.html` et servi par
Apache comme une page du site : son JavaScript s'exécutait avec la session de la personne qui
l'ouvrait (un élève pouvait ainsi viser un professeur). Les extensions sont maintenant prises dans
une liste fermée (`extension_sure`, `accueil/models/contenttype.py`), sinon `.bin` (pièces jointes)
ou `.jpg` (photos). Les gabarits Apache ajoutent `X-Content-Type-Options: nosniff` sur `media/` et
forcent le téléchargement des pièces jointes (module `headers`). **À faire** sur le serveur :
vérifier qu'aucun fichier dangereux n'a déjà été déposé :
`find /var/www/html/e-colle/media -iname "*.htm*" -o -iname "*.svg" -o -iname "*.xml" -o -iname "*.js"`.

**E4. Mots de passe initiaux des comptes `admin` et `Secrétariat` — à vérifier.**
Ils valent `admin` / `secret` si `config.py` n'a pas été personnalisé (migration `0002`). Le compte
`Secrétariat` voit toutes les notes et n'est pas filtré par adresse IP. Le contrôle `ecolle.W003`
de `check --deploy` signale un mot de passe initial jamais changé.

## Moyen

**M1. Fichiers déposés accessibles sans être connecté — à faire (chantier à part).**
Apache sert `media/` à tout le monde (`require all granted`) : photos d'élèves, copies rendues et
corrigées, pièces jointes. Les noms contiennent 20 caractères aléatoires (désormais tirés avec
`secrets`), donc ne se devinent pas ; mais un lien qui fuit (historique, transfert, journal) donne
un accès permanent, même après le départ de l'élève ou du colleur. Correctif recommandé : servir
`media/` par une vue Django qui vérifie les droits puis délègue l'envoi à Apache (`mod_xsendfile`,
en-tête `X-Sendfile`), et retirer l'`Alias /media/`. Cela touche toutes les pages qui affichent un
lien de fichier et le déploiement : à traiter dans une livraison dédiée.

**M2. Cookies et en-têtes HTTP — corrigé (à activer).**
Le `SecurityMiddleware` de Django n'était pas installé et les cookies de session et CSRF n'étaient
pas réservés au HTTPS. Le middleware est ajouté (`nosniff`, `Referrer-Policy: same-origin`,
`X-Frame-Options: DENY`) ; le nouveau réglage `HTTPS = True` (dans `config.py`) rend les cookies
`Secure` ; `SECURE_HSTS_SECONDS` peut ensuite activer HSTS. Le contrôle `ecolle.W002` signale
`HTTPS = False`. Prérequis : servir e-colle en HTTPS (`e-collessl.conf`).

**M3. Sessions d'un an — corrigé.**
`SESSION_COOKIE_AGE` vaut un an pour l'application mobile, ce qui s'appliquait aussi au navigateur
(ordinateurs partagés du lycée). Une connexion depuis le navigateur expire maintenant après
`DUREE_SESSION_WEB` (12 h par défaut, comptées depuis le dernier enregistrement de la session) ;
l'application mobile n'est pas touchée (`accueil/securite.py`).
Depuis, la page de connexion propose une case **« Rester connecté »**, décochée par défaut : la
session dure alors `DUREE_SESSION_LONGUE` (un an par défaut), durée repoussée à la première visite
de chaque journée (`SessionLongueMiddleware`). Elle n'a aucun effet pour le compte `admin` ; un
établissement qui n'en veut pas met `DUREE_SESSION_LONGUE = 0` dans `config.py` (la case disparaît).

**M4. Photos et noms des élèves de classes étrangères — corrigé.**
`trombinoscope` (PDF avec photos), `ajaxcompat` et `majEleves` ne vérifiaient pas que la classe
demandée était une classe du colleur.

**M5. Élèves : dépôt et messagerie hors de leur classe — corrigé.**
Un élève pouvait déposer une copie pour le devoir d'une autre classe (`eleve/views.py`
`depotCopie`) et, par l'API mobile (`addmessage`), écrire à n'importe quel utilisateur ou à toute
une classe. Les destinataires de l'API sont maintenant limités, comme dans le formulaire web, aux
élèves et colleurs des classes de l'expéditeur.

**M6. Modifications par simple lien (GET) — à faire.**
Les suppressions (notes, programmes, devoirs, planches, informations…) et les modifications AJAX
du colloscope passent par des liens, sans jeton CSRF. Risque atténué : le cookie de session est
`SameSite=Lax` (pas envoyé par un autre site sur une image ou un formulaire), et le texte riche
n'accepte pas d'images. Recommandé : passer ces actions en POST lors de la réécriture des pages.
Avancement : notes du colleur (lot 1), messagerie (lot 2), administration (lot 5 : classes,
matières, semaines, établissements, jours fériés, élèves, colleurs, RGPD, informations d'accueil)
et sauvegardes (lot 5f) sont en POST ; restent notamment la nouvelle année de l'administrateur, les
programmes, devoirs, planches et le colloscope.

**M7. Pas de limitation des tentatives de connexion — à faire.**
Ni la page de connexion, ni `/app_mobile/connect` ne limitent les essais. Recommandé : fail2ban
sur les journaux Apache, ou une bibliothèque comme `django-axes` (nouvelle dépendance).

**M8. Changement de mot de passe sans l'ancien — corrigé** (lot 3, page « Mon compte »).
Le profil permettait de changer de mot de passe sans saisir l'actuel : une session volée suffisait
à prendre le compte. Le mot de passe actuel est désormais exigé (`MotDePasseForm`, fondé sur
`PasswordChangeForm`), le nouveau est saisi deux fois et n'est plus affiché en clair.

**M9. Informations d'accueil d'un autre rôle — corrigé** (lot 5d).
Les vues de modification et de suppression des informations d'accueil ne filtraient pas sur
l'expéditeur : le secrétariat pouvait modifier ou supprimer (par un simple lien) une information
de l'administrateur, et inversement. Elles filtrent maintenant sur l'expéditeur
(`mixte/informations.py`) et la suppression passe en POST.

**M10. Mots de passe des comptes créés par l'administrateur — corrigé** (lot 5c).
À l'ajout d'élèves et à la modification d'élèves ou de colleurs, le mot de passe choisi par
l'administrateur n'était pas vérifié (méthode `clean_motdepasse` jamais appelée) : `PASSWORDMIN` et
`PASSWORDSPEC` n'étaient pas appliqués. Les formulaires `EleveForm` / `ColleurForm`
(`administrateur/forms.py`) appliquent maintenant les mêmes règles que la page « Mon compte ».
Les mots de passe générés par la page d'ajout utilisent `crypto.getRandomValues` (et non plus
`Math.random`), et la page ne lit plus `PASSWORDSPEC` avec `eval`.

## Faible

- **F1.** `initdata` oubliait un retour à la ligne après `INTERVALLE` : `PASSWORDMIN` et
  `PASSWORDSPEC` se retrouvaient en commentaire, la politique choisie à l'installation était
  ignorée (valeurs par défaut appliquées) — **corrigé**. Sur le serveur, vérifier que
  `PASSWORDMIN` est sur sa propre ligne dans `config.py`.
- **F2.** `|safe` sur les listes de matières et de classes (`templates/administrateur/colleur.html`)
  — **corrigé** (inutile, noms saisis par l'administrateur).
- **F3.** Noms de fichiers et mots de passe de base générés avec `random` — **corrigé** (`secrets`).
- **F4.** AJAX du colloscope (`mixte/mixte.py`) : le groupe ou l'élève placé n'est pas vérifié comme
  appartenant à la classe du créneau (réservé à ceux qui ont le droit de modifier le colloscope)
  — à faire.
- **F5.** Plusieurs scripts (`colloscope.js`, `update_eleve.js`) insèrent des noms par `innerHTML` ;
  ces noms sont saisis par l'administrateur — à remplacer par `textContent` lors d'une réécriture.
- **F6.** Le champ « Mot de passe » du profil élève n'est pas masqué (`UserForm`) — à faire.

## Vérifié, sans problème

- **SQL brut** (`accueil/models/*.py`) : toutes les valeurs passent en paramètres de
  `cursor.execute` ; les `.format()` n'insèrent que des fragments SQL constants (`group_concat`,
  `date_plus_jour`, jointures conditionnelles).
- **`|safe`** restants : chaînes constantes de `pluralize` ; le contenu saisi passe par
  `|texte_riche` (nh3, sans images ni scripts).
- **Messagerie web** : chaque message est filtré par auteur ou destinataire.
- **Administrateur** (décorateur `ip_filter` sur toutes les vues) et **secrétariat** (`is_secret`
  sur toutes les vues) ; les autres vues colleur, élève et `mixte` vérifient classe, matière ou
  droits `Prof`.
- **Archives zip** (photos, copies corrigées) : les noms des fichiers de l'archive ne servent pas de
  chemin (pas de « zip slip »).
- Le site e-colle lui-même ne sert que `/static/`, `/media/` et Django : `backup/` et `ecolle/` n'y
  sont pas accessibles (voir toutefois C1).
