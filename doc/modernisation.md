# Modernisation d'e-colle — journal des écarts avec la version d'origine

Ce document récapitule ce qui a changé par rapport au dépôt d'origine
(`github.com/stephanekirsch/e-colle`, branche `master`) : utile pour reprendre le travail, pour
déployer, ou pour intégrer une future mise à jour du projet d'origine. Le détail est dans
l'historique git de la branche `modernisation-interface`.

## 1. Préparation (commit « Préparation : fins de ligne, bug ECTS, données de démo »)

- `.gitattributes` : fins de ligne LF pour toutes les sources.
- Correction de `is_colleur_ects` (`colleur/views.py`) : la fonction `is_colleur` était testée sans
  être appelée, donc le test était toujours vrai.
- `config_default.py` : expression régulière en chaîne brute (avertissement de Python 3.12).
- Nouvelle commande `manage.py demo` : données fictives pour le développement.

## 2. Refonte de l'interface (commit « Refonte de l'interface avec Bootstrap 5 »)

- Bootstrap 5.3.3 et Bootstrap Icons embarqués (`public/vendor/`), sans CDN.
- Nouveau `base.html` : barre de navigation fixe repliable, menu du compte, badge des messages non
  lus, alertes de couleur selon le niveau du message.
- Menus des rôles dans `templates/partials/nav_*.html` ; pages d'accueil des rôles transformées en
  tableaux de bord (cartes par classe pour les colleurs, tuiles pour les autres rôles). Les
  informations d'accueil ne s'affichent plus en bas de chaque page, mais sur ces pages d'accueil.
- Connexion unique sur `/`, qui redirige selon le rôle ; filtrage IP de l'administrateur conservé.
- Thème clair / sombre / automatique choisi dans le profil (remplace « classique / épuré »).
- `public/css/ecolle.css` remplace `style.css` et `new_style.css` (supprimés, ainsi que
  `images/fond.jpg`) ; il habille le contenu des anciens gabarits sans les réécrire.
- Confirmations affichées avec `messages.success` / `messages.info` au lieu de `messages.error`.
- Nouvelles pages d'erreur 403, 404 et 500 (la 500 n'utilise ni la base ni l'utilisateur).

## 3. Remplacement de CKEditor

- CKEditor 4 (django-ckeditor), qui n'est plus maintenu et a des failles connues, est remplacé par
  **Quill 2.0.3** (licence BSD), embarqué dans `public/vendor/quill/`.
- Widget `accueil.widgets.EditeurRiche` et script `public/javascript/editeur.js` ; barre « simple »
  pour les messages, « complète » (titres, couleurs, exposants) pour les informations d'accueil.
- **Sécurité** : le HTML des messages était affiché avec `|safe` sans aucun nettoyage, donc
  n'importe quel utilisateur (y compris via l'application mobile) pouvait injecter du code
  JavaScript chez ses destinataires. Il est désormais nettoyé à l'affichage par nh3
  (`accueil/texte_riche.py`, filtre `|texte_riche`), ce qui couvre aussi les anciens messages sans
  modifier la base.
- Les réponses citent le message d'origine dans une citation HTML (`<blockquote>`) au lieu de
  préfixer chaque ligne par `>`.
- Les exports PDF RGPD convertissent le HTML des messages en texte (`texte_pour_pdf`).
- `public/ckeditor/` (environ 1 250 fichiers) est supprimé ; django-ckeditor est retiré de
  `INSTALLED_APPS` et de `requirements.txt` ; nh3 est ajouté.
- Les URL des CSS/JS du projet portent un paramètre de version (`{% static_v %}`) pour que les
  navigateurs rechargent les fichiers après une mise à jour.
- Correction d'une accolade parasite dans `templates/accueil/message.html`.

## 4. Outils de développement et de déploiement

- `lancer-ecolle.bat` + `outils/lanceur.py` : lanceur local (base de démo, comptes de test,
  serveur, navigateur).
- `partager-ecolle.bat` (lanceur avec `--partage`) : même chose, plus un **tunnel Cloudflare**
  gratuit (`cloudflared`, proposé à l'installation par winget s'il manque) qui rend le serveur
  local accessible à une autre personne, à distance, par une adresse `https://….trycloudflare.com`
  affichée et copiée dans le presse-papiers. Pendant le partage (variable d'environnement
  `ECOLLE_PARTAGE`, posée par le lanceur seulement ; réglages en tête de `ecolle/settings.py`) :
  `DEBUG = False` (erreurs affichées dans la console, `runserver --insecure` et `ecolle/urls.py`
  servent `/static/` et `/media/`), adresses du tunnel autorisées (`ALLOWED_HOSTS`, CSRF, en-tête
  `X-Forwarded-Proto`), et `accueil.securite.AdresseTunnelMiddleware` remet l'adresse réelle du
  visiteur (`Cf-Connecting-Ip`) dans `REMOTE_ADDR` : le filtre IP garde l'espace administrateur
  réservé au poste local, sauf si l'on accepte de l'ouvrir au démarrage (`ECOLLE_PARTAGE_ADMIN`).
  Le lanceur signale aussi un compte admin / Secrétariat resté au mot de passe publié dans
  `config_default.py`. Aucun effet en production.
- Procédure de mise à jour d'un serveur : [mise-a-jour.md](mise-a-jour.md).
- `manage.py update` désactivée : elle réinstallait la version d'origine par-dessus.
- Numéro de version `VERSION_ECOLLE` (3.0.0.dev), affiché dans le pied de page.

## 5. Corrections (commit « Correction du tableau des notes ECTS sans matière »)

- `NoteECTS.objects.note` (`accueil/models/autre.py`) renvoie désormais toujours une ligne par élève
  au même format, qu'il existe ou non des matières ECTS. Avant, pour une classe **sans matière
  ECTS** : en 1ère année, la page des notes ECTS du professeur principal plantait (erreur 500) et
  celle du secrétariat n'affichait qu'une ligne, avec la note globale d'un autre élève ; en 2ème
  année, la note de 1ère année s'affichait dans la colonne « sur les 2 ans ». Le gestionnaire ne
  renvoie plus l'indicateur « pas de matière », devenu inutile, et la branche correspondante du
  gabarit `colleur/ectsnotes.html` est supprimée. Bug présent dans la version d'origine.

## 6. Tests automatisés (commit « Première batterie de tests automatisés »)

La version d'origine n'avait aucun test. Le paquet `tests/` (à la racine, car les tests traversent
plusieurs applications) se lance par `python manage.py test` et couvre :
connexion unique et filtre IP de l'admin, parcours de tous les liens de chaque rôle à la recherche
d'erreurs 500 (c'est lui qui a révélé le bug ECTS du §5), nettoyage du texte riche, messagerie
(envoi, lecture, réponse citée, droits), notes ECTS, cohérence modèles/migrations. Les données
viennent de la commande `demo`. Aucun code de l'application n'a été modifié pour les tests.

## 7. Vrais paquets Python (commit « Paquets Python : __init.py__ renommés en __init__.py »)

- Dans la version d'origine, les dossiers `accueil`, `administrateur`, `colleur`, `eleve`,
  `secretariat`, `customfilter` (et `templatetags`), `ecolle` et `pdf` contenaient un fichier vide
  nommé `__init.py__` au lieu de `__init__.py` : Python les traitait en « paquets d'espace de
  noms ». Ils sont renommés ; `accueil/management/` et `management/commands/` reçoivent aussi
  leur `__init__.py`.
- Les `apps.py` fixaient en contournement un chemin **relatif** (`path = './accueil'`…), valable
  seulement si l'on se trouve dans le dossier du projet : lancé d'ailleurs (tâche planifiée, par
  exemple), `manage.py` ne trouvait plus les commandes d'e-colle (`backup`, `demo`…). Ces lignes
  sont supprimées : Django calcule désormais le chemin absolu de chaque application.
- Aucun effet sur la base ni sur les URL.

## 8. Revue de sécurité (commit « Revue de sécurité : contrôles d'accès, fichiers déposés, réglages »)

Rapport complet, avec les actions restant à faire sur le serveur : [securite.md](securite.md).

- Contrôles d'accès ajoutés : copies corrigées (`depotCopie`, `depotCopies`), planches d'un autre
  colleur, trombinoscope et listes d'élèves de classes étrangères, dépôt de copie d'un élève pour
  une autre classe ; API mobile : notes d'un autre colleur, élèves hors de la classe, destinataires
  des messages limités aux classes de l'expéditeur.
- Fichiers déposés : extension prise dans une liste fermée (un `.html` déposé n'est plus servi
  comme une page du site), noms aléatoires tirés avec `secrets` ; en-têtes Apache sur `media/`.
- Configurations Apache : le dossier d'e-colle est interdit à tous les autres sites (bloc
  `Require all denied` hors de `<VirtualHost>`), pour que le site par défaut ne puisse pas servir
  `config.py` ni les sauvegardes ; les variantes Windows rouvrent explicitement `media/`.
- Réglages : `SecurityMiddleware`, nouveaux réglages `HTTPS`, `SECURE_HSTS_SECONDS`,
  `DUREE_SESSION_WEB` (sessions du navigateur de 12 h, accueil/securite.py) ; contrôles
  `check --deploy` propres à e-colle ; `initdata` génère une clé secrète par défaut.
- API mobile : `strftime('%s')` (propre à Linux) remplacé par `timestamp()`, même valeur.
- Aucun effet sur la base (pas de migration) ; formats de réponse de l'API mobile inchangés.

## 9. Corrections de bugs relevés pendant la revue (commit « Corrections : planches, date limite des devoirs, API mobile, recherche de colleurs »)

Bugs présents dans la version d'origine, couverts par `tests/test_corrections.py` :

- `profPlanches` (`colleur/views.py`) : erreur 500 dès qu'un colleur était choisi
  (`colleur.matiere` au lieu de `colleur.matieres`), et le filtre par colleur n'était pas appliqué
  (résultat de `.filter()` non réaffecté).
- Dépôt de copie par un élève (`eleve/views.py` `depotCopie`) : erreur 500 pour un devoir sans
  date ou sans heure limite. Nouvelle méthode `Devoir.limite_passee` : sans date, pas de limite ;
  sans heure, rendu possible jusqu'à la fin du jour. La page des devoirs l'utilise aussi (le lien
  « Modifier votre copie » disparaissait pour un devoir sans date limite, et l'heure limite ne
  s'affichait pas sous SQLite, qui renvoie les heures en chaînes en SQL brut).
- API mobile `documentsprof` : la liste des copies corrigées contenait les copies rendues.
- `Colleur.objects.listeColleurs` (recherche de l'administrateur) : `A AND B OR C` sans
  parenthèses, donc le filtre de matière ou de classe était ignoré pour une recherche sur le nom
  de famille ; le terme cherché n'était pas mis en minuscules.

## 10. Fondations de l'interface (lot 0 de [chantier-interface.md](chantier-interface.md), commit « Lot 0 : fondations de l'interface (formulaires, htmx, notifications, confirmations) »)

Socle commun aux écrans réécrits ; les anciennes pages ne changent pas (vérifié : les ~150 pages
parcourues par le test de fumée donnent le même HTML avec l'ancien et le nouveau rendu des
formulaires).

- **Formulaires** : `FORM_RENDERER = accueil.formulaires.RenduEcolle` et gabarits
  `templates/partials/formulaire/` (`formulaire.html`, `champ.html`, `aide_erreurs.html`,
  `erreurs.html`, `en_ligne.html`). `{{ form }}` produit du Bootstrap (classe adaptée au widget,
  astérisque des champs obligatoires, aide, erreur sous le champ, résumé des erreurs en tête) ;
  variante « en ligne » pour les filtres. `form.as_table` et les champs affichés un par un sont
  inchangés. Application `django.forms` ajoutée à `INSTALLED_APPS` (gabarits des widgets).
- **htmx 2.0.11** dans `public/vendor/htmx/` (licence BSD0), chargé par `base.html` ; jeton CSRF
  envoyé par `hx-headers` sur `<body>`. Module `accueil/htmx.py` : `est_htmx`, `rendre` (page
  entière ou fragment, en-tête `Vary: HX-Request`), `rediriger` (`HX-Redirect` pour htmx),
  `rafraichir`, et `HtmxMiddleware` (redirections ordinaires converties en `HX-Redirect`, par
  exemple après expiration de la session ; messages Django ajoutés à la réponse).
- **Notifications** : pour une requête htmx, les messages Django deviennent des notifications
  flottantes (toasts Bootstrap, `templates/partials/notifications.html`, zone `#ec-toasts`) ;
  `ecolle.notifier(texte, niveau)` en JavaScript ; message clair en cas d'erreur du serveur
  (403, 404, 500), de coupure réseau ou de délai dépassé. Pages ordinaires : alertes en tête,
  comme avant.
- **Confirmation** : fenêtre Bootstrap générique dans `base.html`, déclenchée par l'attribut
  `data-ec-confirmer="…"` d'un formulaire POST (ou de son bouton, ou d'un élément `hx-post`),
  libellé du bouton par `data-ec-confirmer-bouton`. Remplacera `suppression.js` au fil des lots.
- `ecolle.js` : bouton « afficher le mot de passe » par délégation d'événement (fonctionne dans
  les fragments htmx) ; `ecolle.css` : sections 3.b à 3.d (formulaires, notifications, htmx).
- **Page témoin** : jours fériés de l'administrateur (`administrateur/views.py` `ferie`,
  `feriemodif`, `feriesuppr`) : liste et ajout sur la même page, ajout et suppression sans
  rechargement, suppression en POST avec confirmation (l'ancienne adresse en GET ne supprime plus
  rien et ramène à la liste), date saisie avec le calendrier du navigateur, message clair pour une
  date déjà présente.
- Tests : `tests/test_interface.py` (rendu des formulaires, aides htmx, CSRF, éléments de
  `base.html`), `tests/test_feries.py` (page témoin), aides `get_htmx`, `post_htmx`,
  `assertFragment`, `assertHxRedirect`, `assertNotification` dans `tests/outils.py`.
- Aucun effet sur la base ni sur l'API mobile.

## 11. Déclaration d'une colle (étape 1a du lot 1 de [chantier-interface.md](chantier-interface.md), commit « Lot 1a : page de déclaration d'une colle »)

- **Une seule page** (`colleur/declaration.py`, vues `colleDeclarer` et `colleModifier`, gabarits
  `templates/colleur/declaration.html` et `partials/declaration_formulaire.html`, script
  `public/javascript/declaration.js`) remplace les deux pages « Notation groupe / élève » puis
  « notes » et la page de modification d'une note : horaire en ligne (semaine, jour, heure ;
  minutes arrondies au quart d'heure ; flèches ▲▼ dont celle du bas fait avancer le temps ;
  calendrier, « Semaine en cours », colle rattrapée), groupe de colle, puis
  nom, note et commentaire de trois élèves. Choisir un groupe remplit les élèves concernés par la
  matière (LV, options, groupes du 2e semestre) ; remplacer un élève vide le groupe.
- **Pré-remplissage** : semaine et jour de la dernière colle déclarée par le colleur dans la classe
  et la matière, une heure plus tard ; groupe prévu au colloscope à cet horaire, s'il y en a un.
  « Enregistrer et saisir la suivante » garde la page ouverte pour la colle suivante.
- **Notes** : chiffres de 0 à 20, « n.n » (champ vide ou touche `n`) et « Abs » (touche `a`).
- **Modification** : le lien « Modifier » du tableau des notes ouvre la même page sur toute la
  colle (les notes du même créneau) ; vider le nom d'un élève supprime sa note.
- Contrôles conservés : 3 élèves au plus par créneau, un élève noté une seule fois par semaine
  pour les colles de 20 min ; élèves limités à la classe ; colleur limité à sa matière courante et
  à ses classes. Sans JavaScript, la page fonctionne (bouton « Charger les élèves du groupe »).
- Anciennes adresses (`notation_colleur`, `noteeleves_colleur`, `notemodif_colleur`) redirigées ;
  « Noter » de l'agenda (`collenote_colleur`, `collenoteeleve_colleur`, `planchenote_colleur`)
  ouvre la nouvelle page pré-remplie. Supprimés : `notation.html`, `noteEleves.html`,
  `noteModif.html`, `groupeeleves.js`, `rattrapage.js` et les formulaires `SelectEleveNoteForm`,
  `NoteElevesHeadForm`, `NoteElevesTailForm`, `NoteElevesFormset`.
- Outils communs ajoutés : **liste filtrable** (`<select data-ec-liste>`, `ecolle.js` section 7,
  `ecolle.css` 3.f), **compteur** ▲▼ (`.ec-compteur`, 3.g), blocs de saisie et barre d'actions
  fixée en bas (`.ec-bloc`, `.ec-barre-actions`, 3.h), classe `ec-js` sur `<html>` avec
  `[data-ec-js]` / `[data-ec-sans-js]` (3.e).
- Tests : `tests/test_declaration.py`. Aucun effet sur la base ni sur l'API mobile.

## 12. Tableau des notes (étape 1b du lot 1, commit « Lot 1b : tableau des notes modifiable sur place »)

- Page `note_colleur` réécrite (`colleur/notes.py`, `templates/colleur/note.html` et
  `partials/notes_*.html`, script `public/javascript/notes.js`) : semaines de la plus récente à la
  plus ancienne, colles dans l'ordre chronologique de la semaine ; colonnes Semaine (numéro seul),
  Programme (masquée sans programme), Date, Heure, Groupe (groupe **actuel** de l'élève, cellule
  fusionnée par colle ; masquée si la classe n'a pas de groupe), Élève, Note, Commentaire, puis
  icônes crayon (page de modification de la colle) et poubelle.
- Modifications sur place (htmx) : la note (Entrée ou flèches pour passer à la suivante, touches
  `a` / `n`, coche de confirmation) ; l'élève d'une note et le groupe d'une colle (liste
  filtrable ; changer de groupe remplace les élèves, avec confirmation si des notes sont
  effacées) ; le numéro de semaine d'un bloc (refusé si la semaine a déjà des notes ou n'existe
  pas). Mêmes contrôles qu'à la déclaration (3 élèves par créneau, un élève par semaine pour les
  colles de 20 min).
- Suppression d'une note en POST avec confirmation ; l'adresse `notesuppr_colleur` en GET ne
  supprime plus rien (point M6 de [securite.md](securite.md) pour cette page).
- `NoteManager.listeNotes` (SQL brut de l'ancien tableau) supprimé.
- Tests : `tests/test_notes_tableau.py`. Aucun effet sur la base ni sur l'API mobile.

## 13. Agenda du colleur (étape 1c du lot 1, commit « Lot 1c : agenda avec saisie rapide des notes »)

- **Bug SQLite corrigé** : `date_plus_jour` (`accueil/models/autre.py`) produisait
  `date(s.lundi,'+cr.jour days')`, où le nom de colonne restait dans le texte : la date valait NULL
  (colonnes Date et Noter vides dans l'agenda du colleur, ordre faux ; même défaut dans l'agenda des
  élèves et de l'application mobile sous SQLite). Désormais `date(s.lundi, '+' || cr.jour || ' days')`.
  PostgreSQL et MySQL n'étaient pas concernés.
- Page réécrite (`colleur/agenda.py`, `templates/colleur/agenda.html`, `partials/agenda_*.html`,
  `public/javascript/agenda.js`) : date (JJ/MM sur téléphone), heure, matière, classe, programme,
  groupe, salle et, sur une ligne, les élèves de la colle (concernés par la matière) :
  - colle passée sans note : un champ de note par élève et un bouton ✓ (vue `agendaNoter`, qui
    réutilise la déclaration d'une colle et ses contrôles ; champ vide = n.n) ;
  - colle notée : chaque note se modifie sur place (`noteValeur` avec `contexte=agenda`) ;
  - colle à venir : les noms seuls ;
  - bouton ↗ vers la page complète (déclaration pré-remplie, ou modification de la colle).
- `colleModifier` accepte une note de n'importe quelle matière du colleur et en fait la matière
  courante (lien depuis l'agenda, comme le faisait déjà « Noter »).
- Tests : `tests/test_agenda.py`.

## 14. Semaines modèles (étape 1d du lot 1, commit « Lot 1d : semaines modèles (colles prévues) »)

- **Nouvelles tables** (migration `0036`, ajout seulement) : `CollePrevue` (colle prévue par un
  colleur : classe, matière, semaine, jour, heure, groupe ou liste d'élèves) et `DecalageGroupes`
  (décalage des groupes par colleur, classe et matière). Modèles dans `accueil/models/prevue.py`.
  Une colle prévue n'est pas une note : ni ramassage, ni moyennes, ni élèves, ni application mobile.
- Tableau des notes : bouton **Dupliquer** sous chaque numéro de semaine (`colleur/prevues.py`,
  vue `noteDupliquer`) : colles prévues pour la semaine qui suit la dernière semaine du tableau
  (notes ou colles prévues), mêmes jours et heures, groupe décalé de décalage × écart entre numéros
  de semaine de colle, cycliquement parmi les groupes concernés par la matière ; élèves sans groupe
  recopiés. Menu **Paramètres** pour le décalage (+1 par défaut).
- Les colles prévues apparaissent sur fond distinct dans le tableau (champs de note, page
  complète, changement de groupe, suppression) et dans l'agenda (saisie rapide) ; depuis la
  section 30, la première note tapée les enregistre, sans bouton ✓. Noter une colle
  prévue passe par la déclaration d'une colle, qui supprime les colles prévues du même créneau.
  Changer le numéro de semaine d'un bloc déplace aussi ses colles prévues.
- La commande `nouvelle_annee` vide aussi les deux tables des colles prévues (sinon PostgreSQL
  refuserait de vider `accueil_semaine`). Les décalages sont conservés d'une année sur l'autre.
- Tests : `tests/test_prevues.py`.

## 15. Correction du ramassage (commit « Ramassage : correction de l'effacement du décompte »)

- `RamassageManager.createOrUpdate` (`accueil/models/ramassage.py`) effaçait l'ancien décompte par
  `Decompte.objects.filter(pk=ramassage.pk)` au lieu de `filter(ramassage=ramassage)` : la ligne
  de décompte d'un autre ramassage dont l'identifiant valait celui du ramassage était supprimée,
  et le recalcul d'un ramassage existant échouait sur la contrainte d'unicité. Corrigé ; tests
  `RamassageTests` dans `tests/test_corrections.py` (ils échouent avec l'ancien code).
- Rappel dans ce même fichier : le ramassage ne compte que les notes, jamais les colles prévues
  (test `test_ramassage_sans_colles_prevues`).

## 16. Messagerie (lot 2 de [chantier-interface.md](chantier-interface.md), commit « Lot 2 : messagerie »)

Aucun changement de modèle ni de l'API mobile : les tables `Message` et `Destinataire` sont
remplies exactement comme avant (`listedestinataires`, `luPar`, `reponses`, `hasAuteur`).

- **Règles** regroupées dans `accueil/messagerie.py` (testables sans passer par les pages) :
  `destinataires_possibles(user)` reprend les règles de l'ancien `EcrireForm` (administration :
  tout le monde ; colleur : administrateur, secrétariat et, dans ses classes, professeurs, colleurs
  des matières dont il est professeur, groupes, élèves ; élève : sa classe), sous forme de
  « choix » (une personne, un groupe, les élèves d'une classe, les professeurs d'une classe, les
  colleurs d'une matière…) qui connaissent chacun les comptes visés. Aussi : `droits_reponse`,
  `marquer_lu`, `supprimer_pour`, `boite` (liste filtrée).
- **Boîte de réception** (`templates/accueil/messages.html` + fragment
  `partials/messages_liste.html`) : liste lisible (non lus en gras avec une pastille, aperçu du
  texte sans la citation, pièce jointe, « lu par 3/5 » pour les messages envoyés), onglets Tous /
  Reçus / Non lus / Envoyés, recherche (objet, auteur, destinataires) et pages de 25 messages
  sans rechargement (htmx, adresse mise à jour). Actions groupées **Marquer comme lu** (nouveau)
  et **Supprimer** (POST + confirmation) ; les compteurs de messages non lus (onglet et barre de
  navigation, `partials/nav_messages.html`) sont mis à jour hors bande.
- **Lecture** (`message.html`) : objet, auteur, date, destinataires (repliés si la liste est
  longue), « Lu par n destinataires sur N » avec la liste détaillée, **visible par l'expéditeur seulement**
  (l'ancienne page montrait « lu par » à tous les destinataires ; de même, l'API mobile renvoie
  désormais `readBy` vide pour les messages reçus, clé conservée) ; boutons Répondre, Répondre
  à tous et **Supprimer** (POST + confirmation, nouvelle adresse `message/<id>/supprimer`) ;
  pièce jointe avec son type et sa taille.
- **Écriture** (`ecrire.html`, aussi pour les réponses ; `repondre.html` supprimé) : sélecteur de
  destinataires (`EcrireForm`, widget `SelecteurDestinataires`, script `messagerie.js`, qui
  remplace les cases à cocher par classe et `ecrire.js`) : recherche au clavier dans les rubriques
  Raccourcis / Groupes de colle / Professeurs et colleurs / Élèves, étiquettes supprimables, nombre
  de personnes par étiquette, boutons de raccourcis (« Élèves de MPSI », « Professeurs de MPSI »,
  « Tous les élèves »…) et compteur de destinataires dépliable en liste de noms. Sans
  JavaScript : liste à choix multiples. Destinataires présélectionnables par l'adresse
  (`/ecrire?a=groupe:3`). Pour répondre (à tous), les participants sont des étiquettes que l'on
  peut retirer.
- Changements de comportement, volontaires :
  - on ne s'écrit plus à soi-même (un élève qui écrit à son groupe n'en reçoit pas de copie) et
    les colleurs dont le compte est désactivé ne sont plus proposés comme professeurs ;
  - « Répondre à tous » à un message de l'administrateur ou du secrétariat est refusé, comme
    « Répondre » (le bouton était déjà masqué, mais l'adresse restait utilisable) ;
  - la réponse à « Re: X » garde l'objet « Re: X » (plus de « Re: Re: ») ;
  - la liste des destinataires enregistrée est triée par nom ;
  - correction : un message supprimé par tous ses destinataires et par son auteur n'était jamais
    effacé de la base (test `exists` sans parenthèses) ; il l'est désormais, avec sa pièce jointe.
- Filtres de gabarit : `date_message` (heure du jour, sinon « 3 déc. ») et `taille_fichier` ;
  `getLu` supprimé. `accueil.texte_riche.apercu` : début du texte d'un message, sans balises ni
  citation.
- Tests : `tests/test_messagerie_interface.py` (règles, sélecteur, boîte, lecture, réponses) ;
  `tests/test_messagerie.py` et `tests/test_securite.py` adaptés au nouveau champ.

## 17. Mon compte (lot 3 de [chantier-interface.md](chantier-interface.md), commit « Lot 3 : page Mon compte et bascule du thème »)

Aucun changement de modèle ni de l'API mobile : mêmes champs `User.email`, `User.css`,
`Prof.cacherang`, `Prof.modifgroupe`, `Prof.modifcolloscope`.

- **Page « Mon compte »** (même adresse `/profil/`, `templates/accueil/profil.html`) : carte
  d'identité (nom, rôle, identifiant, matières, dernière connexion), sommaire pour les
  professeurs, et des **sections indépendantes**, chacune avec son formulaire, sa vue POST et son
  fragment htmx (`templates/accueil/partials/profil_*.html`) :
  - **Mot de passe** (`profil/motdepasse`, `MotDePasseForm`, fondé sur `PasswordChangeForm`) : le
    **mot de passe actuel est exigé** (point M8 de [securite.md](securite.md)), le nouveau est
    saisi deux fois, bouton « afficher » ; liste des règles du site
    (`accueil.forms.regles_mot_de_passe`, d'après `PASSWORDMIN` et `PASSWORDSPEC`) cochées pendant
    la frappe, jauge de solidité et contrôle de la confirmation (`public/javascript/compte.js`,
    aide visuelle seulement : la validation reste celle du serveur). Après le changement, la
    session en cours reste ouverte (`update_session_auth_hash`) ; les autres (autres appareils,
    application mobile) sont fermées, comme avant. Auparavant, l'utilisateur était déconnecté sans
    explication, et le champ des élèves s'affichait en clair ;
  - **Adresse électronique** (`profil/adresse`, `AdresseForm`) ;
  - **Rangs des élèves** (`profil/rangs`, `RangsForm`, professeurs) : une bascule « Afficher /
    Masquer » par classe et matière ;
  - **Droits des collègues** (`profil/droits/<classe>`, `DroitsClasseForm`, professeur
    principal) : un tableau par classe, une ligne par collègue, cases à cocher « Modifier les
    groupes » et « Modifier le colloscope ». Une colonne n'apparaît que si l'administrateur
    autorise ce droit (`Config.modif_prof_groupe`, `modif_prof_col`). Corrections : l'ancien
    formulaire ne regardait que le premier professeur de chaque matière (un deuxième professeur
    de la même matière recevait les droits du premier) et remettait à zéro les droits des comptes
    inactifs ; désormais chaque collègue actif reçoit exactement ce qui est coché (sur toutes ses
    rangées `Prof` de la classe), les comptes inactifs et le professeur principal ne sont pas
    modifiés. La vue vérifie que la classe a bien pour professeur principal le colleur connecté.
  - Rangs et droits sont **enregistrés automatiquement** à chaque changement (`hx-trigger="change"`,
    `hx-swap="none"` : seule la notification de la réponse est utilisée), avec une notification
    qui dit ce qui a changé (« Rang masqué aux élèves : MPSI · Mathématiques », « Sophie BERNARD
    peut désormais modifier le colloscope de MPSI »). Sans JavaScript, un bouton Enregistrer
    apparaît. Le mot de passe et l'adresse, plus sensibles, gardent leur bouton.
- **Thème** : il ne se règle plus dans le profil mais par une **bascule à trois boutons** (clair /
  automatique / sombre) dans le menu du compte (`base.html`, vue `theme`). Le thème change
  immédiatement (`ecolle.js`, section 3) et le choix est enregistré par htmx ; sans JavaScript, le
  formulaire recharge la page. Le menu du compte reste ouvert pendant ce choix
  (`data-bs-auto-close="outside"`). L'entrée « Profil et thème » devient « Mon compte ».
- Les anciens formulaires `UserForm`, `UserProfForm` et `UserProfprincipalForm` sont supprimés.
  `public/javascript/motdepasse.js` n'était pas utilisé par le profil (c'est le générateur de mots
  de passe des pages d'ajout d'élèves et de colleurs) : il relève du lot 5.
- Tests : `tests/test_profil.py`.
- Lanceur (`outils/lanceur.py`) : quand un serveur occupe déjà le port 8000 (autre fenêtre du
  lanceur, ou aperçu d'une session Claude, sans fenêtre visible), il ne se ferme plus aussitôt :
  il propose de l'utiliser, de l'arrêter ou de le remplacer par un serveur dans sa propre fenêtre.

## 18. Notes de l'élève (hors lots, commit « Notes de l'élève : bilan et détail sur une seule page »)

Aucun changement de modèle ; l'API mobile renvoie exactement la même chose (`bilanEleve` et
`noteEleve` gardent leur résultat quand on les appelle comme avant).

- **Une seule page « Notes »** (`eleve.views.note`, `templates/eleve/notes.html`) à la place de
  « Bilan » et « Notes ». L'adresse de l'ancien bilan (`bilan_eleve`) redirige vers elle ;
  `bilan.html` et l'ancien `note.html` sont supprimés.
  - **Marge** : options d'affichage, formulaire **en GET** (`FiltreNotesForm`, `eleve/forms.py`) :
    période « Du / Au » par numéros de semaine (vide = toute l'année ; période saisie à l'envers
    remise dans l'ordre ; semaine inexistante signalée et ignorée) et liste « Matière » (Toutes +
    les matières où l'élève a des notes). Chaque changement recharge les résultats par htmx
    (`hx-trigger="change"`) et met à jour l'adresse (`hx-push-url`) : un favori garde le filtre.
    Sans JavaScript, un bouton « Afficher ». Bouton à bascule **« Toute l'année »** sous le titre
    « Période » : enfoncé tant que la période couvre toute l'année, relâché dès qu'on change la
    semaine de début ou de fin (`public/javascript/notes_eleve.js`, devenu `periode.js` en section 19 ; sans JavaScript, un bouton
    d'envoi `annee=1`).
  - **Bilan** : les colonnes d'origine sans l'écart-type. Toutes les valeurs (moyenne, moyenne de
    classe, rang, min, max, nombre de notes) sont calculées sur la période choisie. Un clic sur
    une matière filtre toute la page sur cette matière (lien qui recharge aussi la marge :
    requête htmx visant `#notes-page`, la vue renvoie alors `partials/notes_page.html`).
    Rang masqué par le professeur : « – ».
  - **Détail des notes** : date (badge « rattrapée »), matière (masquée quand une seule matière est
    affichée), colleur, programme (titre, lien vers le fichier, « Détails » dépliable ; colonne
    masquée si aucune note affichée n'a de programme), note (badges n.n et Abs), commentaire
    affiché en entier (colonne masquée si aucune note affichée n'en a). Corrigé au passage : dates
    vides sous SQLite.
  - Les deux tableaux ne prennent plus toute la largeur : la zone des résultats
    (`.ec-notes-resultats`) a la largeur de son plus grand tableau, centrée dans la colonne, et les
    deux tableaux s'alignent sur cette largeur.
  - LaTeX (option `mathjax`) : rendu aussi après un rechargement htmx.
- **Sélecteur de semaine commun** : le compteur ▲▼ de la page « Nouvelle colle » (lot 1a) devient
  un composant : gabarit `templates/partials/semaine.html`, JavaScript `ecolle.js` section 8
  (flèches, touches ↑ ↓, dates affichées, calendrier facultatif, sauts des vacances), données
  `accueil/semaines.py` (`donnees_semaines`, `semaine_courante`, `dates_semaine`, widget
  `ChampSemaine`), filtre `dates_semaine`. `declaration.js` ne garde que ce qui est propre à la
  déclaration (« Semaine en cours », calendrier qui règle aussi le jour, semestres, groupe prévu).
- **Menu de l'élève** : rubriques masquées quand elles sont vides (`Eleve.onglets`) : Programmes
  (aucun programme dans la classe), Colloscope (aucune colle au colloscope), Agenda (ni colloscope
  ni planche réservée par l'élève : l'agenda montre aussi les planches). Mêmes règles pour les
  tuiles de l'accueil. Les pages restent accessibles par leur adresse.
- Correction : l'agenda d'un élève d'une classe « à semestres » n'affichait pas ses planches.
- **Colleur, même traitement** : le tableau des notes et celui de l'agenda ne s'étirent plus sur
  toute la largeur : cadre `.ec-cadre-ajuste` (largeur de son tableau, centré, cellules plus
  aérées). La colonne Programme de l'agenda est masquée quand aucune colle affichée n'a de
  programme (vue `colleur.views.agenda`, `avec_programmes`).
- Tests : `tests/test_notes_eleve.py` ; compléments dans `test_agenda.py` et `test_notes_tableau.py`.

## 19. Résultats d'une classe (hors lots, commit « Résultats : nouvelle page, exports CSV corrigé et Excel »)

Pages « Résultats » du colleur (`colleur.views.resultat`) et du secrétariat
(`secretariat.views.resultats`), qui étaient encore les pages d'origine. Aucun changement de
modèle ; nouvelle dépendance `openpyxl` (exports Excel).

- **Calcul commun** : `accueil/resultats.py` (`resultats_classe`, `statistiques_colleurs`)
  remplace `Note.objects.classe2resultat` et `nbSemaines`, supprimés. Trois requêtes au lieu
  d'une par élève et par semaine (300 pour la classe de démonstration, plus de 1 300 pour une
  classe de 45 élèves sur 30 semaines). Mêmes règles : élèves actuels de la classe, une colonne
  par semaine ayant des notes, moyenne des notes chiffrées, rangs avec ex aequo. Différence : une
  semaine où seul un « élève fictif » a été noté n'a plus de colonne (elle était vide).
- **Page** (gabarits communs `templates/partials/resultats/`, le gabarit de chaque rôle ne porte
  que le titre) : marge comme sur la page des notes de l'élève, formulaire **en GET**
  (`FiltreResultatsForm` ; secrétariat : `FiltreResultatsSecretariatForm`, avec classe et
  matière) : période « Du / Au » (sélecteur de semaine commun, « Toute l'année »), **ordre des
  élèves** (alphabétique, sans tenir compte des majuscules ni des accents, ou par moyenne, élèves
  sans moyenne à la fin), exports. Chaque changement recharge les résultats par htmx et met à jour
  l'adresse ; les blocs de la marge qui en dépendent (liens d'export, matières de la classe pour
  le secrétariat) reviennent « hors bande ». Sans JavaScript, bouton « Afficher ».
  - Tableau centré, ajusté à son contenu, toutes les lignes visibles ; quand il y a beaucoup de
    semaines, il défile horizontalement dans son cadre, colonnes Élève (NOM Prénom), Rang et
    Moyenne fixées à gauche
    (`public/javascript/resultats.js`). Plusieurs notes d'une semaine séparées par « · », n.n. et
    Abs en couleur ; au survol ou au clavier, infobulle avec le colleur, la note et le
    commentaire (coin marqué quand il y a un commentaire).
  - Professeurs de la classe : statistiques des colleurs (moyenne, min, max, écart-type, heures,
    ligne « Ensemble ») sur la période choisie, et exports. Secrétariat : exports, pas de
    statistiques (comme avant). Le secrétariat retrouve sa dernière classe, matière et période
    (session), comme avant.
  - Anciennes adresses : `resultat2_colleur` (semaines par identifiants) et les deux anciens CSV
    (`resultatcsv_colleur`, `resultatcsv_secret`) redirigent vers les nouvelles.
- **Exports** (`accueil/exports.py`, réutilisable pour d'autres tableaux) :
  - **Excel** (`openpyxl`) : vrais nombres (moyenne au format `0.00`, note seule d'une semaine en
    nombre, plusieurs notes ou Abs en texte), en-tête en gras avec filtres, volets figés sur les
    colonnes Nom, Prénom, Rang, Moyenne, largeurs ajustées ;
  - **CSV** corrigé : il n'avait pas de BOM (Excel le lisait en Windows-1252 : accents et
    caractères non latins illisibles), utilisait la virgule comme séparateur (tout dans la
    colonne A d'un Excel en français) et le point décimal avec 16 chiffres (moyennes lues comme
    du texte, voire comme des dates : 14.8 → 14 août). Désormais : UTF-8 avec BOM, « ; », virgule
    décimale, moyennes à deux décimales, noms mis en forme (NOM, Prénom) et sans retours à la
    ligne parasites ;
  - dans les deux : colonnes Nom, Prénom, Rang, Moyenne, S1…, période et ordre affichés, texte
    commençant par `=`, `+`, `-`, `@` jamais interprété comme une formule, nom de fichier sans
    caractères interdits (`resultats_MPSI_mathematiques_S1-S30.xlsx`) ;
  - réservés aux professeurs de la classe **dans la vue** (le CSV n'était protégé que par le lien
    caché).
- **Communs aux pages de consultation** : `accueil.semaines.FormulairePeriode` (champs « du » /
  « au ») et `periode_par_defaut` (période vide = toute l'année, `annee=1`), utilisés aussi par la
  page des notes de l'élève ; `notes_eleve.js` devient `public/javascript/periode.js` (bouton
  « Toute l'année » de tout formulaire de période).
- **Tous les autres exports CSV** passent par `accueil/exports.py` (même format : BOM, « ; »,
  virgule décimale, formules neutralisées, nom de fichier sûr) : groupes (`mixtegroupecsv`, qui
  plantait pour un groupe vide d'une classe à semestres), colloscope (`mixteCSV`), notes du
  secrétariat (`compta`), ramassages par colleur et par classe (heures en nombres, reconnues par
  le tableur ; un `print` de débogage retiré), fichier de publipostage du zip ECTS
  (`pdf.publipostage`). Le fichier des identifiants créé par `motdepasse.js` (ajout d'élèves ou de
  colleurs) suit les mêmes règles et s'appelle `identifiants.csv` (au lieu de `test.csv`).
- **Import du colloscope** : accepte ses exports actuels (« ; »), les anciens (« , ») et un
  fichier réenregistré par Excel en français (« ; », Windows-1252), par `lire_csv`. L'import de
  colleurs par l'administrateur accepte un fichier avec BOM (comme celui des élèves).
- Page « Résultats » : sans sous-titre explicatif ; le tableau ne défile plus verticalement dans
  son cadre (toutes les lignes visibles), seulement horizontalement.
- Tests : `tests/test_exports.py` (format de chaque export, lecture des différents CSV,
  aller-retour export / import du colloscope) ;
  `tests/test_resultats.py` (calcul, tri, nombre de requêtes, filtres, htmx, droits,
  anciennes adresses, exports avec des noms piégés : accents, ligatures, autres alphabets,
  guillemets, virgule, point-virgule, retours à la ligne, débuts de formules).

## 20. Paramètres du tableau des notes (hors lots, commit « Tableau des notes : paramètres du colleur… »)

Le menu « Paramètres » du tableau des notes (colleur), qui ne réglait que le décalage des groupes
pour dupliquer une semaine (propre à une classe et une matière, table `DecalageGroupes`), gagne
des **préférences communes à toutes les classes et matières du colleur**, stockées sur le modèle
`Colleur` (migration `0037_colleur_preferences`, ajout de quatre colonnes avec valeur par défaut) :

- **Afficher les commentaires** (oui par défaut) : masque la colonne Commentaire.
- **Afficher si les colles ont été ramassées** (non par défaut) : colonne « Ramassée », juste
  avant les boutons d'action, avec une case cochée en lecture seule (infobulle : ramassage qui
  l'a comptée). Rien n'est enregistré note par note : `colleur.notes.ramassages_des_notes` le
  déduit des ramassages du secrétariat. Un ramassage compte, au moment où il est fait, toutes les
  notes dont la date de colle est au plus tard son « mois de fin » ; une note est donc ramassée si
  un ramassage couvrant sa date a été fait après sa saisie (`Note.date_enreg`, au jour près).
  Note saisie le jour même du ramassage : tranché par le décompte du ramassage (nombre de notes
  du mois comptées ; les premières saisies sont celles-là). Limite : une note supprimée ou
  déplacée après un ramassage peut fausser ce dernier cas.
- **Demander confirmation avant de supprimer une ligne** (oui par défaut) : sans elle, la
  poubelle supprime la note (ou la colle prévue) immédiatement.
- **Note par défaut** (10 par défaut, de 0 à 20) : note proposée par ▲▼ (boutons ou flèches du
  clavier) quand le champ est vide, page « Nouvelle colle » (`declaration.js`, donnée
  `note_par_defaut` de `Declaration.donnees_page`).

Chaque changement est enregistré aussitôt (htmx, `colleur.views.notePreferences`,
`PreferencesNotesForm`) et le tableau se met à jour, menu ouvert. Le décalage des groupes
fonctionne désormais de même (champ « Décalage : », plus de bouton « Enregistrer »). Tests :
`tests/test_preferences_notes.py`.

## 21. Colleurs de plusieurs matières (hors lots, commit « Colleurs de plusieurs matières… »)

Données de démonstration : p.martin colle aussi en **informatique en MPSI**, matière de 60 min par
élève (colles individuelles : au colloscope, un élève par case au lieu d'un groupe).

- **Matière courante mémorisée** : le dernier choix est enregistré sur la fiche du colleur
  (`Colleur.derniere_matiere`, migration `0038_colleur_derniere_matiere`) et repris à la connexion
  (`Colleur.matiere_par_defaut` ; avant : toujours la première par ordre alphabétique). Tout
  changement de matière passe par `colleur.views._memoriser_matiere`, y compris quand l'agenda ou
  une colle prévue bascule d'elle-même sur la matière de la colle.
- **Boutons de choix de la matière** (`templates/partials/choix_matiere.html`, menu déroulant,
  texte « Mathématiques (20 min) » ; une seule matière possible : simple étiquette) : dans la barre du haut à la place de la
  pastille (même taille de texte que le nom du compte ; réduit à sa puce sur téléphone), à côté
  de « Paramètres » dans le tableau des notes (à la place de la pastille sous le titre), en tête
  de la marge des résultats. Le choix part en **POST** (`colleur.views.changerMatiere`, adresse
  `matiere_colleur`) vers un formulaire placé hors des autres formulaires
  (`partials/choix_matiere_formulaire.html`, boutons rattachés par l'attribut `form`), puis on
  **revient à la même page** si elle existe pour la nouvelle matière (`_page_apres_changement` :
  page d'une classe qui a la matière ; page d'une colle → tableau des notes ; sinon accueil, avec un
  message si la classe n'a pas cette matière). L'ancien lien GET `changemat_colleur` ne change
  plus rien ; la rubrique « Matière courante » du menu du compte a disparu.
- **Résultats** : la matière et sa durée passent dans le titre (« Résultats de MPSI
  (Mathématiques – 20 min) », filtres `nom_matiere` et `matiere_duree` de `customfilter`) ; le
  résumé au-dessus du tableau ne reste que pour le secrétariat (dont le titre ne dit pas la matière).
- **Décompte** : une classe où le colleur n'a pas la matière n'a plus de ligne (sauf si elle a
  des heures, notes d'une matière retirée depuis de la classe).
- **Nouvelle colle** (`colleur/declaration.py`, `individuelle`) : une matière de 20 min se colle
  par groupes (comme avant) ; toute autre durée, **élève par élève** : pas de bloc « groupe », un
  seul bloc élève (autant que de notes déjà enregistrées quand on modifie une colle ancienne),
  élève prévu au colloscope proposé, plus de règle « une note par semaine ». Le serveur refuse
  plus d'un élève (la saisie rapide de l'agenda envoie toujours trois formulaires).
  « Enregistrer et saisir la suivante » (et le pré-remplissage) décale l'heure de la durée de la
  colle pour les matières de 15, 30 ou 45 min, d'une heure sinon (`decalage_suivante`).
- **Tableau des notes** : pas de colonne « Groupe » pour une matière qui ne se colle pas par
  groupes. Les cellules fusionnées (alignées en haut) ont leur premier élément dans un
  `.ec-premiere-ligne`, centré sur la hauteur d'une ligne : la date, l'heure et le groupe sont au
  niveau des élèves et des notes (ils étaient un peu trop hauts, ce qui se voyait surtout pour les
  colles d'un seul élève, centrées désormais comme les autres cellules).

Tests : `tests/test_matieres.py` ; l'aide de connexion des tests (`TestAvecDonnees.connecter`)
remet p.martin en maths.

## 22. Correctifs et retouches (hors lots, commit « Rester connecté, agenda de l'élève, élèves fictifs… »)

- **« Rester connecté »** (page de connexion unique et anciennes pages colleur / élève) : case
  décochée par défaut ; cochée, la session dure `DUREE_SESSION_LONGUE` (un an par défaut, réglage
  de `config_default.py`, `0` pour retirer la case) au lieu de `DUREE_SESSION_WEB` (12 h). La durée
  repart à la première visite de chaque journée : `accueil.securite.SessionLongueMiddleware`
  réenregistre la session (clé `rester_connecte` = date du jour), ce qui repousse l'expiration en
  base et celle du cookie. Sans effet pour le compte `admin`. Formulaires : `ResterConnecteMixin`
  (`accueil/forms.py`).
- **Agenda de l'élève** (`eleve/agenda.html`, réécrit) : la colonne Date était vide sous SQLite,
  où `Colle.objects.agendaEleve` renvoyait les dates en texte (la correction de `date_plus_jour`
  faite pour l'agenda du colleur ne suffisait pas : l'agenda du colleur recalcule la date en
  Python, celui de l'élève non). Les dates sont maintenant converties à la source
  (`_en_dates`, `accueil/models/colle.py`), ce qui corrige aussi le grisé des colles passées (qui
  comparait une date à un numéro de jour). Présentation de l'agenda du colleur : tableau centré,
  à la largeur de son contenu, colles passées grisées, colle du jour en évidence, colonne
  Programme masquée sans programme. L'agenda de l'application mobile (`agendaEleveApp`) est inchangé.
- **Dupliquer une semaine** (tableau des notes du colleur, `colleur/prevues.py`) : un **groupe
  complet** (tous ses élèves concernés par la matière sont notés à ce créneau) devient comme avant
  un autre groupe, décalé ; **tous les autres élèves** (groupe incomplet, colle individuelle,
  élève sans groupe, élève fictif) deviennent chacun un **élève fictif**, l'élève futur n'étant
  pas connu. Champ `CollePrevue.fictifs` (migration `0039_colleprevue_fictifs`) : une colle prévue
  = un groupe ou des élèves, plus des élèves fictifs. Saisie rapide (tableau, agenda) : champ
  « Élève fictif » nommé `note-f1`, `note-f2`… (`places_prevue`, `Creneau.places`) ; la page
  complète les propose aussi. Noter une colle prévue ne retire plus qu'elle (les élèves fictifs du
  même créneau, dans une autre colle prévue, restent à noter) ; une colle déclarée sans colle
  prévue remplace toujours celles de son créneau. Choisir un groupe pour une colle prévue
  d'élèves fictifs remplace ceux-ci.
- **Résultats** (colleur et secrétariat) : sur grand écran, la marge prend la largeur de son plus
  large contenu (bouton de la matière, bascule de l'ordre, listes du secrétariat : environ 300 px
  au lieu du quart ou du tiers de l'écran) ; la période et les exports s'y plient
  (`contain: inline-size`), les légendes ne flottent plus (le `float` de Bootstrap faussait le
  calcul). En dessous de 992 px, inchangé (marge au-dessus, pleine largeur).
- **Notifications flottantes** : une nouvelle notification remplace celles déjà affichées au lieu
  de s'empiler (`ecolle.js`, section 4) ; les messages d'une même réponse restent affichés ensemble.
- Textes explicatifs retirés sous la case « Rester connecté » et sous les boutons d'export des
  résultats.

Tests : `tests/test_securite.py` (« Rester connecté »), `tests/test_notes_eleve.py` (dates de
l'agenda), `tests/test_prevues.py` (élèves fictifs).

## 23. Gestion par l'administrateur (lot 5, commits « Lot 5a » à « Lot 5d »)

Les sauvegardes ont été reprises au lot 5f (section 26), la nouvelle année au lot 5g (section 28),
la configuration en dernier (section 36).

- **Pages « liste + marge »** (5a) : classes, matières, établissements, semaines de colle, jours
  fériés. Tableau ajusté à droite, carte d'ajout dans une marge à gauche ; le crayon d'une ligne
  charge dans la marge le formulaire de modification (htmx ; sans JavaScript, l'ancienne adresse
  de modification affiche la page avec ce formulaire) ; la poubelle supprime en POST après
  confirmation, avec la raison d'un refus (« 152 notes y font référence »). Mécanisme commun :
  `administrateur/gestion.py` (`Gestion`, `page_gestion`, `suppression`, `decompte_objets`),
  gabarits `administrateur/gestion.html`, `partials/gestion_formulaire.html`,
  `partials/actions_ligne.html`.
  - Classes : matières choisies dans un menu à cases avec pastilles (widget `MenuCases`), case
    « À partir d'un modèle de classe » (`resources/classes.xml`) qui remplace année, matières et
    options par le choix du modèle, options limitées aux matières cochées, nombre d'élèves (lien
    vers la liste filtrée), bouton d'import des photos. Formulaire unique `ClasseForm` (ajout avec
    modèle, modification).
  - Matières : palette de couleurs (widget `ChoixCouleur`), « utilisée par n classes · n
    colleurs », rappelé dans la confirmation de suppression.
  - Semaines : dans la marge, le second semestre (nouvelle adresse `semestre_admin`, qui remplace le
    deuxième formulaire de la même page) et l'ajout d'une semaine (date au calendrier, lundi
    vérifié, numéro jusqu'à 52) ; la liste montre les vacances entre deux semaines, la semaine en
    cours et le début du second semestre. Génération de l'année (quand il n'y a aucune semaine) :
    première semaine et nombre de semaines comme avant, vacances en cases à cocher dans la liste
    des lundis, numérotation recalculée à chaque changement.
  - Import des photos : fichiers qui ne sont pas des images ignorés et signalés (auparavant :
    erreur 500), noms avec plusieurs points acceptés, nombre de photos importées affiché.
- **Listes des élèves et des colleurs** (5b, `administrateur/comptes.py`) : bande de filtres en
  haut (classe, matière, recherche en direct sur nom, prénom ou identifiant, ordre, données ECTS,
  comptes actifs / inactifs) en GET avec htmx ; pagination par 100 ; classe et matière retenues
  en session comme avant (valeurs par défaut des pages d'ajout). Les actions ne sont plus dans la
  dernière ligne du tableau : cocher des lignes fait apparaître une barre fixée en bas de l'écran
  (modifier, e-mail en copie cachée, changer de classe, LV1, LV2, option, redoublant, activer /
  désactiver les colleurs, supprimer), qui signale les élèves ignorés (langue absente de leur
  classe…). Changer de classe retire maintenant l'élève de ses deux groupes (1er et 2nd
  semestre), plus seulement du premier. Pages RGPD réécrites (résumé, PDF, effacement définitif en
  POST).
- **Ajout, modification et import** (5c) : une carte par personne (`comptes_formulaire.html`,
  `partials/carte_eleve.html`, `carte_colleur.html`), ajout / retrait de cartes, génération des
  identifiants (prenom.nom, champs vides seulement) et des mots de passe, fichier des
  identifiants ; LV1, LV2, option et « redoublant » selon la classe. `comptes.js` remplace
  `motdepasse.js` et `multiajout.js`. Formulaires unifiés `EleveForm` / `ColleurForm` +
  `ComptesFormSet` : mot de passe vérifié selon les règles du site (point M10 de
  [securite.md](securite.md)), identifiant déjà pris signalé au lieu d'une erreur 500.
  Import : `administrateur/importation.py` remplace `CsvForm` / `CsvColleurForm` ; on dépose un CSV
  ou un classeur Excel (`accueil.exports.lire_tableau`), puis l'aperçu associe chaque information
  à une colonne (devinée d'après les en-têtes), montre les erreurs ligne par ligne, et propose de
  créer les comptes valides (s'il y a des mots de passe) ou d'ouvrir la page d'ajout pré-remplie.
- **Professeurs des classes et informations d'accueil** (5d) : une carte par classe, modifiable
  sur place (`profprincipal.js` supprimé) ; informations d'accueil de l'administrateur et du
  secrétariat en cartes (`mixte/informations.py`), suppression en POST, chacun limité à ses
  propres informations (point M9 de [securite.md](securite.md)).
- **Retouches** (commit « Lot 5 : retouches… ») :
  - Nom des matières : la version d'origine écrit dans `Matiere.nomcomplet` le libellé automatique
    « Mathématiques(20min) » (`__str__`, commande `resetmatiere`), alors que les pages modernisées y
    attendent un nom (« Physique-Chimie ») auquel elles ajoutent la durée : la barre du colleur
    affichait « Mathématiques(20min) (20 min) ». Propriété `Matiere.nom_affiche` (sans effet sur la
    base) qui retire ce suffixe, utilisée par les filtres `nom_matiere` / `matiere_duree` ; le
    formulaire des matières n'écrit plus ce libellé et propose un champ « Nom complet » facultatif.
    Les données existantes ne sont pas modifiées. **Abandonné ensuite** : voir la section 32 (un
    seul nom, affiché selon sa casse).
  - Classes : la case « Mêmes matières qu'une autre classe » reprend les matières et les options
    d'une classe existante (les modèles de `resources/classes.xml` ne servent plus à la création
    d'une classe ; le fichier reste utilisé par les ECTS).
  - Listes des classes, des colleurs et des professeurs : deux matières de noms proches (plus de
    90 % de ressemblance, `noms_proches`) et de durées différentes sont affichées avec leur durée
    (`etiquettes_matieres`, `administrateur/forms.py`).
  - Ajout / modification des comptes : enregistrer des mots de passe générés sans avoir téléchargé
    le fichier des identifiants demande une confirmation (ils sont enregistrés chiffrés et ne
    pourront plus être lus).
  - Sous-titres retirés (matières, classes, semaines).
- Scripts supprimés : `gabarit.js`, `matiere.js`, `mail.js`, `motdepasse.js`, `multiajout.js`,
  `profprincipal.js`, `forcesuppression.js`, `forcesuppressioncolleur.js`. Nouveaux :
  `administrateur.js`, `comptes.js`.

Tests : `tests/test_admin_gestion.py`, `tests/test_admin_comptes.py`, `tests/test_admin_import.py`
(et `tests/test_feries.py`, adapté).

## 24. Espace du secrétariat (hors lots, commit « Secrétariat : récapitulatif, ramassage et notes »)

Restent hérités, à traiter dans une session dédiée : groupes et ECTS (pages `mixte/` partagées avec
les professeurs) ; colloscopes (lots 4a et 4b). Aucune donnée ni migration modifiée.

- **Récapitulatif des heures** (`secretariat/heures.py`, `secretariat/recapitulatif.html`) : bandeau
  d'options en GET avec htmx (période en mois avec « Toute l'année », regroupement par matière,
  classe ou colleur, case « Détail par colleur » — « par matière » dans le regroupement par
  colleur —, exports Excel et CSV), options retenues en session. La case est devenue ensuite un
  choix « Détailler par » (section 33). Les heures restent réparties par
  catégorie de classe (année et effectif), payées différemment : jamais additionnées d'une
  catégorie à l'autre. Avec le détail, chaque groupe se termine par une ligne « Total … » (en
  gras) ; sans le détail, il ne reste qu'une ligne par groupe ; ligne « Total général » à la fin.
  Colonne Établissement masquée si les colleurs comptés en ont moins de deux. Par défaut, toute
  l'année (auparavant : le premier mois seulement). Exports : même tableau, heures en nombres
  décimaux (10 h 30 → 10,5) ; avec le détail, les totaux des groupes sont dans des colonnes
  « Total <catégorie> » (cases fusionnées dans Excel, première ligne du groupe seulement dans le
  CSV). `reponse_xlsx` (`accueil/exports.py`) accepte pour cela des cases fusionnées (`fusions`) et
  des lignes en gras (`gras`). `MoisForm` et l'usage de `Ramassage.objects.decompte` par la page
  disparaissent (le manager est conservé). Mois proposés : du mois de la première semaine de colle
  à celui de la dernière (`heures.bornes_mois`, élargi aux dates de colle des notes) ; la fonction
  d'origine `ramassage.mois` ajoutait un mois, qui laissait croire que le mois de fin était exclu.
- **Ramassage** (`secretariat/ramassages.py`, `secretariat/ramassage.html`) : bandeau de création
  (date au calendrier ; mêmes contrôles), liste du plus récent au plus ancien avec la période
  couverte, et quatre colonnes « Par colleur », « Par année/effectif », « Par classe », « Par
  classe avec totaux » portant chacune les fichiers PDF, CSV et Excel (icônes orange, grise et
  verte, `.ec-fichier-<format>`). Nouveaux : CSV par colleur
  et toutes les versions Excel (lignes de totaux en gras). Options « Détail par mois » et
  « Depuis le début de l'année » en interrupteurs (GET + htmx, retenues en session) : les liens
  sont calculés par le serveur (`parmois.js` supprimé). Une seule adresse de fichier
  (`ramassage/<n°>/<type>/<format>?mois=1&debut=1`) ; les anciennes redirigent. Les PDF sont
  inchangés (celui par année/effectif est déplacé dans `ramassages.pdf_effectif`). Suppression
  en POST avec confirmation, refusée pour un ramassage qui n'est pas le dernier (auparavant : lien
  GET, et la vue supprimait n'importe lequel).
- **Notes par colleur** (`secretariat/notes.html`) : mise en page des résultats (marge à gauche) ;
  colleur choisi dans une liste filtrable au clavier, matière et classe parmi celles du colleur,
  période en semaines, filtres en GET (htmx) retenus en session ; résumé (nombre de notes, heures)
  et tableau séparé par semaines. Exports CSV / Excel des notes affichées ; « Toutes les notes »
  (fichier `compta` d'origine, mêmes colonnes) en CSV et maintenant en Excel.
- **Résultats** : bouton « Toute l'année » à droite du titre « Période » (colleur et secrétariat).
- Correction : la suppression impossible d'une matière ECTS par le secrétariat provoquait une
  erreur 500 (`messages` non importé).
- `periode.js` gère aussi des listes déroulantes (mois du récapitulatif). Une ancienne règle CSS
  des cases à cocher réduisait les interrupteurs Bootstrap (`form-switch`) : corrigé.
- Marges collantes (`.ec-notes-cote`, `.ec-compte-cote` : notes, résultats, Mon compte, pages de
  l'administrateur) : plus hautes que l'écran, elles restaient accrochées en haut et leur fin
  n'apparaissait qu'au bout de la page. `ecolle.js` (section 11) leur donne alors un décalage
  négatif : elles défilent d'abord avec la page jusqu'à montrer leur bas.

Tests : `tests/test_secretariat.py` (et `tests/test_exports.py`, adapté aux nouvelles adresses).

## 25. Groupes de colle (hors lots, commit « Groupes de colle : page commune, glisser-déposer et import »)

Page partagée par les professeurs (professeur principal, ou droit « groupes » accordé par lui ;
réglage `Config.modif_prof_groupe`) et le secrétariat (seulement si l'administrateur coche
« Modification des groupes par le secrétariat », `Config.modif_secret_groupe`, décochée par
défaut : sinon le secrétariat n'a ni menu ni accès, comme avant). Toute la logique est dans
`mixte/groupes.py` ; les vues de `colleur/` et `secretariat/` ne vérifient que les droits (refus
en 403). Les fonctions `mixtegroupe*` de `mixte/mixte.py`, `GroupeForm` / `Groupe2Form`, les
quatre gabarits `mixte/groupe*.html` et `groupelangue.js` / `groupe2langue.js` disparaissent.
Aucune donnée ni migration modifiée.

- **Page** (`mixte/groupes.html`, fragments `mixte/partials/groupes_zone.html`, `groupe_carte.html`,
  `groupe_eleve.html`) : une carte par groupe (élèves, places libres = élèves fictifs, crayon et
  poubelle), trois colonnes au plus, marge « Élèves sans groupe » (auparavant invisibles, avec leur
  nombre). En-tête : menu « Exporter », boutons « Importer » et « Nouveau groupe » (renvoyés hors
  bande avec la zone, car ils dépendent du semestre affiché). Langues et option des élèves affichées seulement si elles distinguent les élèves
  (plusieurs LV1, ou des LV2 ou options).
- **Création et modification** dans la carte (htmx ; page à part sans JavaScript) : numéro parmi
  les libres, trois listes filtrables au clavier (nom, prénom ou langue). Un élève d'un autre
  groupe est proposé (« JOLY Victor (G5) ») et en est retiré à l'enregistrement : auparavant, seuls les
  élèves sans groupe étaient proposés, et déplacer un élève demandait deux modifications.
  Toujours au plus 3 élèves, sans doublon. Les filtres LV1 / LV2 de l'ancien formulaire sont
  remplacés par la recherche par langue.
- **Glisser-déposer** (`public/javascript/groupes.js`, vue `placer`) : un élève déposé sur un
  groupe y est placé (refusé avec un message si le groupe est complet), sur un élève d'un autre
  groupe les deux sont échangés, sur la marge il quitte son groupe. Le serveur fait le
  déplacement et renvoie la zone des groupes.
- **Semestres** : la case « Groupes différents au second semestre » remplace le lien « Changer »
  (GET, sans confirmation) ; elle s'envoie après confirmation. À l'activation, si aucun élève n'a
  de groupe au second semestre, ceux du premier y sont recopiés (auparavant, le second semestre
  partait vide) ; sinon la composition précédente revient. Onglets « Semestre 1 / Semestre 2 »,
  bouton « Recopier le semestre 1 » (remplace la case « recopier » de l'ancien formulaire, groupe
  par groupe). Chaque formulaire, glisser-déposer ou import porte sur le semestre affiché.
- **Suppression** en POST avec confirmation (auparavant, lien GET) ; refusée pour un groupe du
  colloscope, avec le nombre de colles concernées.
- **Exports** (menu « Exporter ») : CSV inchangé, Excel nouveau (`groupexlsx_*`).
- **Import** (`mixte/groupes_import.html`, nouveau) : fichier CSV ou Excel à deux colonnes Nom,
  Prénom (en-têtes facultatives), un bloc de lignes par groupe, séparés par des lignes vides
  (`lire_tableau(…, garder_vides=True)`). Chaque ligne est rapprochée d'un élève de la classe
  (`rapprocher`) : d'abord à l'identique (accents, casse, ponctuation ignorés ; colonnes inversées
  ou nom et prénom dans une seule case acceptés), puis avec de légères différences (ressemblance
  `difflib` ≥ 0,8 sur le nom et sur le prénom), puis par une seule partie d'un nom composé
  (« Faure » ou « L'Héritier » pour « L'Héritier-Faure », dans les deux sens). Une ligne qui
  correspond autant à deux élèves, ou au même élève qu'une ligne précédente, reste sans élève.
  L'import remplace la composition du semestre choisi : groupes 1, 2, 3… dans l'ordre du fichier
  (créés si besoin), élèves absents ou non reconnus sans groupe, groupes en surnombre gardés
  vides. Messages : bilan, lignes sans correspondance, correspondances approchées à vérifier.
  Un bloc de plus de 3 lignes fait refuser tout le fichier, sans rien modifier.

Tests : `tests/test_groupes.py` (droits des quatre profils, formulaire, glisser-déposer,
suppression, semestres, exports, rapprochement des noms, import CSV / Excel).

## 26. Sauvegardes et restauration (lot 5f, commit « Lot 5f : sauvegardes et restauration réparées »)

Analyse préalable (reproduite sur une copie de la base) : les deux fonctions étaient cassées.

- **Sauvegarde depuis la page web impossible en production** (« 'ascii' codec can't encode
  character '\xe9' ») : `dumpdata` ouvre son fichier de sortie sans préciser d'encodage, donc dans
  celui du système ; Apache démarre en `LANG=C`, c'est-à-dire en ASCII, et le premier « é » de la
  base fait échouer l'écriture. En ligne de commande (`manage.py backup`, terminal en UTF-8), ça
  marchait. Le fichier temporaire `backup/ecolle.json` restait sur place, le `.json.bz2` était
  compressé deux fois et une seconde sauvegarde du même jour écrasait la première.
- **Restauration dangereuse** : la page passait le fichier de la base au lieu de l'archive des
  fichiers ; avec « effacer et remplacer », les photos et documents étaient effacés, puis
  l'extraction échouait (message `UnboundLocalError`). Surtout, la base était vidée puis
  rechargée en deux étapes séparées : si le rechargement échouait (sauvegarde d'une autre version,
  fichier abîmé), l'erreur n'était écrite nulle part de visible et **la base restait vide**, compte
  administrateur compris. La suppression laissait l'archive des fichiers ; restaurer et supprimer
  se faisaient par simple lien.

Ce qui a été fait :

- **Logique commune** `accueil/sauvegardes.py`, utilisée par la page et par les commandes
  `manage.py backup [--media]` et `manage.py restore` (toujours interactive) :
  - sauvegarde écrite en UTF-8 explicite, directement dans le `.json.bz2` (une seule compression,
    lisible par `bunzip2` ou `loaddata`), sous un nom provisoire renommé à la fin : rien ne reste
    si elle échoue ;
  - identifiant horodaté (`ecolle_2026-12-06_14-30-05.json.bz2`, `ecolle-media_….tar.xz`) et fiche
    `ecolle_….info.json` (origine, version d'e-colle, migrations appliquées, nombre d'élèves,
    colleurs et notes) ; les sauvegardes de la version d'origine (date seule, pas de fiche, bz2
    dans bz2) restent lisibles et restaurables ;
  - **restauration** : la sauvegarde est lue et vérifiée en entier (modèles et champs connus,
    présence du compte `admin`), l'archive des fichiers est contrôlée (fichiers et dossiers
    ordinaires seulement, ni chemin absolu, ni `..`, ni lien) et extraite dans un dossier
    temporaire ; une **sauvegarde de sécurité** de l'état actuel est faite ; la base est vidée
    (`sql_flush`, en SQL : les signaux `post_delete` de l'ORM effaceraient les fichiers) et
    rechargée (`loaddata`) **dans une seule transaction** ; enfin les fichiers sont remplacés ou
    ajoutés. Les tables `auth`, `contenttypes` et `sessions` ne sont ni sauvegardées ni vidées ;
    les sessions sont supprimées, sauf celle de l'administrateur qui restaure (il voit le
    résultat) ;
  - signaux `post_save` d'`Eleve` et de `Programme` ignorés pendant un chargement (`raw`) ;
  - **conservation** : réglage « Garder seulement les N dernières sauvegardes » (activé, 10 par
    défaut), rangé dans `backup/reglages.json` (pas dans la base : une restauration ne le change
    pas), appliqué après chaque nouvelle sauvegarde (manuelle, de sécurité, importée ou en ligne
    de commande), sans jamais supprimer celle qu'on vient de restaurer ;
  - **restes supprimés** au début de chaque sauvegarde : `ecolle.json` et `e-colle.json`
    (fichiers temporaires de la version d'origine, laissés par ses échecs), fichiers `.partiel` et
    dossiers `.restauration-…` de plus d'une heure (opération interrompue).
- **Page** `administrateur/sauvegardes.py` (marge élargie, vues décorées dans `administrateur/views.py`),
  gabarits `sauvegardes.html` et `restaure_sauvegarde.html` réécrits, `sauve_bdd.js` remplacé par
  `sauvegardes.js` (bouton occupé pendant les opérations longues) :
  - marge : nouvelle sauvegarde (case « Inclure les fichiers déposés »), **import** d'une
    sauvegarde depuis l'ordinateur (base `.json.bz2` ou `.json`, archive `.tar.xz` facultative :
    vérifiée puis ajoutée à la liste, à restaurer ensuite), réglage de conservation ;
  - liste : date et heure, origine (manuelle, ligne de commande, sécurité, importée), contenu et
    tailles, version (signalée si plus récente que celle du serveur), **téléchargement** de la base
    et des fichiers, restauration, suppression (POST, confirmation ; supprime base, archive et
    fiche) ; espace occupé et effet du réglage de conservation ;
  - page de restauration : résumé de la sauvegarde, choix pour les fichiers déposés (seulement si
    l'archive existe), étapes expliquées, confirmation ; erreurs en clair (« La base n'a pas été
    modifiée ») ;
  - anciennes adresses (liens GET) redirigées vers la liste sans rien faire ; accès toujours
    réservé à l'administrateur (filtre IP) et à `GESTION_ADMIN_BDD`.

Tests : `tests/test_sauvegardes.py` (encodage ASCII simulé, format, échec sans fichier restant,
aller-retour complet, base intacte après un échec de chargement, sauvegarde incompatible refusée
avant toute modification, ancien format, archive piégée, fusion des fichiers, import, conservation,
téléchargement, suppression, anciennes adresses, commandes).

## 27. Affichage sur téléphone des pages du colleur (hors lots, commit « Téléphone : notes, agenda et résultats du colleur »)

Constat (fenêtre de 375 × 812, compte `p.martin`) : les pages s'adaptaient à la largeur, mais la
saisie des notes était presque impossible. Tableau des notes de 793 px pour 350 disponibles (la
colonne Note hors de l'écran), colonne de saisie de l'agenda entièrement hors de l'écran, « Abs »
impossible à saisir (le clavier numérique, `inputmode="numeric"`, n'a pas de lettres), crayons des
cellules modifiables visibles seulement au survol, résultats où les trois colonnes fixées à gauche
ne laissaient voir qu'une semaine, barre du haut (100 px) et barre « Enregistrer » (107 px) sur deux
lignes. Réglages faits avec le propriétaire.

Tout se joue **sous 768 px** (`max-width: 767.98px`) ou selon le pointeur (`hover: none`,
`pointer: coarse`), sans changer les vues ni les données ; au-delà, rien ne change.

- **Tableau des notes en fiches** (`ecolle.css` 3.j, `notes_tableau.html`) : le même HTML (les
  fragments htmx et les tests restent valables), replié en CSS. `<tbody>` et ses `<tr>` deviennent
  des blocs ; chaque ligne est une boîte flexible : bande de la semaine (« Semaine [12] 30/11 …
  dupliquer »), ligne de la colle (date, heure, groupe, crayon), puis une ligne par élève : nom,
  note, ramassée, poubelle, de **largeurs fixes dont la somme fait toute la ligne** (notes alignées,
  et le nom ne peut pas remonter à côté de la colle). Nouvelles classes : `ec-ligne-colle` (première
  ligne d'une colle), `ec-cellule-date`, `ec-cellule-heure`, cellule `ec-cellule-colle d-md-none`
  (crayon de la colle, réservée au téléphone) et `ec-action-modifier` (crayon de chaque ligne,
  masqué sur téléphone). Colle prévue : ses boutons ✓ / crayon / poubelle passent sur la ligne de la
  colle (`order`). **Commentaires masqués** à la demande du propriétaire : ils se lisent et se
  modifient par le crayon (page de la colle). Cellule en cours de modification (élève, groupe,
  confirmation) : toute la largeur, les autres cellules de sa ligne masquées le temps du choix.
- **« n.n » et « Abs » au toucher** (`ecolle.js` section 12) : sur un écran tactile, deux boutons
  apparaissent à gauche du champ de note qui a le focus (`input[data-ec-note]` : tableau des notes,
  agenda). Ils ne prennent pas le focus (le clavier reste ouvert), écrivent la valeur et déclenchent
  `change`, donc l'enregistrement htmx. Le champ de la cellule de note a un identifiant
  (`note-<pk>`) pour que htmx lui rende le focus après l'échange. Touche Entrée du clavier virtuel :
  `enterkeyhint="next"` (tableau : note suivante) ou `"done"` (colle prévue, agenda).
- **Agendas du colleur et de l'élève en fiches** (`ecolle.css` 3.k) : en-tête sur une ligne
  (cases vides masquées, étiquettes « Groupe » et « Salle » tirées de `data-ec-etiquette`), puis un
  élève par ligne, note à droite.
- **Résultats** (`partials/resultats/`, `ecolle.css` 3.o, `resultats.js` section 3) : colonnes des
  semaines (`ec-col-semaine`) masquées, Élève / Rang / Moyenne seulement, colonnes plus fixées,
  nom (`.ec-nom-eleve`) tronqué au-delà de 55 % de l'écran ; phrase « Le détail des notes par
  semaine s'affiche sur un écran plus large ». Options de la marge dans un `<details>` (ouvert dans
  le HTML pour la page sans JavaScript ; `resultats.js` le referme sur téléphone, le garde ouvert
  au-delà, où son titre est masqué) ; pour le colleur, résumé de la période au-dessus du tableau,
  sur téléphone seulement. Tableaux ajustés (statistiques…) un peu moins aérés sous 576 px.
- **Barres** : nom de l'établissement masqué sous 576 px (barre du haut sur une ligne : 59 px) ;
  barre d'actions de « Nouvelle colle » sur une ligne (« Annuler » réduit à une croix, « Suivante »).
- **Tactile** (fin de `ecolle.css`) : crayons des cellules modifiables toujours visibles (pas de
  survol), flèches ▲▼ (36 px) et boutons d'icône plus grands.

Retouches après un essai sur un vrai téléphone (commit « Téléphone : menus, accueil, horaire et
crayons du tableau des notes ») :
- menus du compte et de la matière **transparents** sous 1200 px : la règle qui affiche sans cadre
  les sous-menus du menu replié (☰) visait tous les menus de la barre ; elle se limite maintenant à
  `.navbar-collapse` ;
- menu replié du colleur (`nav_colleur.html`) : plus de « Plus » ; ses rubriques (Décompte des
  heures, Trombinoscope, Groupes de colle, Élèves, Crédits ECTS) suivent les autres, avec leur
  liste de classes (`d-xl-none`), « Plus » restant dans la barre complète (`d-none d-xl-block`) ;
- accueil du colleur : boutons « Mon agenda » et « Décompte » masqués sous 768 px (dans le menu) ;
- « Nouvelle colle » sous 576 px : libellés « Semaine : », « Jour : », « Heure : » masqués (gardés
  pour les lecteurs d'écran, classe `ec-libelle-horaire`), semaine et « En cours » / calendrier sur
  une ligne, jour et heure sur la suivante ;
- tableau des notes sous 768 px : la liste d'un nom d'élève était rognée par sa cellule (débordement
  masqué pour tronquer le nom) ; une cellule en cours de modification déborde maintenant, et
  l'éditeur est placé en haut de l'écran pour que sa liste tienne au-dessus du clavier
  (`notes.js`). Seul le **petit crayon** (agrandi) d'un nom ou d'un groupe ouvre sa liste : le
  texte (`.ec-editable-texte`) ne réagit plus, ce qui évite les ouvertures en faisant défiler la
  page ;
- le crayon de la **colle entière** (`.ec-crayon-colle`, qui ouvre la page de la colle, prévue ou
  non) est un bouton bleu plein, comme « Nouvelle colle », pour le distinguer des crayons d'un nom ou
  d'un groupe. Ligne d'une colle prévue resserrée (elle tient à 360 px de large), et retour à la
  ligne forcé avant le premier élève (`tr.ec-ligne-colle::after`).

Tests : `tests/test_mobile.py` (balisage des fiches, identifiant et `enterkeyhint` des champs, colle
prévue, agenda, barre d'actions, résultats du colleur et du secrétariat, agenda de l'élève). Le rendu
se vérifie dans le navigateur (taille téléphone, thèmes clair et sombre).

## 28. Nouvelle année (lot 5g, commit « Lot 5g : nouvelle année sûre et étapes de la rentrée »)

L'ancienne commande vidait bien toutes les tables nécessaires, mais : aucune sauvegarde préalable ;
effacement par simple lien GET ; « la réinitialisation a échoué » affiché alors que tout était effacé
si le `VACUUM` final échouait (reproduit) ; pas d'annulation en cas d'erreur sous MySQL ; liste des
tables tenue à la main en trois exemplaires (oublis constatés : planches en 2024, colles prévues
pendant le lot 1d).

- **Logique commune** `accueil/nouvelle_annee.py` (page et commande `manage.py nouvelle_annee`) :
  - `RUBRIQUES` (ce qui est effacé, tel qu'affiché sur la page) et `CONSERVES` : deux listes de
    **modèles**. Un test échoue si un modèle d'`accueil` n'est dans aucune des deux, ou si un modèle
    conservé dépend d'un modèle effacé ;
  - étapes : sauvegarde de sécurité (origine « Avant nouvelle année » ; si elle échoue, rien n'est
    effacé), base vidée par `sql_flush` **dans une seule transaction**, puis fichiers de `media/`
    (sauf `photos/`), puis compactage sous SQLite (un échec est seulement noté dans le journal) ;
  - `sql_flush` plutôt que l'ORM : pas d'ordre à respecter entre modèles en `PROTECT`, et pas de
    signaux `post_delete` qui effaceraient des fichiers avant la validation de la base. Les
    identifiants ne repartent plus à 1 (sans conséquence) ;
  - tout le monde est déconnecté, sauf l'administrateur qui lance l'opération.
- **Groupes de colle** : jusqu'ici toujours conservés ; case « Vider aussi les groupes de colle »,
  cochée d'avance (option `--groupes` de la commande, qui les garde par défaut).
- **Page** (`administrateur/nouvelle_annee.py`, `nouvelle_annee.html`) : à gauche, nombres réels de ce
  qui sera effacé et liste de ce qui est conservé, alerte si le calendrier des colles n'est pas
  terminé, options, mot `EFFACER` à recopier (POST) ; ensuite, lien de téléchargement de la
  sauvegarde de l'année écoulée. À droite, les étapes de la rentrée dans l'ordre (élèves partis,
  passages en 2e année, nouveaux élèves, calendrier, colleurs et professeurs, informations
  d'accueil) : seulement des liens vers les pages du lot 5, avec des repères tirés de la base.
- Ancienne adresse `nouvelle_annee_confirm` redirigée sans rien faire ; `nouvelle_annee.js` supprimé.

Tests : `tests/test_nouvelle_annee.py`. Vérifié sous SQLite seulement ; `sql_flush` est le mécanisme
de Django pour PostgreSQL et MySQL, déjà employé par la restauration des sauvegardes.

## 29. Classes sans groupes de colle (colleur)

Certaines classes ne répartissent pas leurs élèves en groupes. Rien ne plantait dans ce cas, mais
deux écrans s'y prêtaient mal :

- **Semaine dupliquée** : toutes les places devenaient des élèves fictifs, et les noter dans le tableau
  créait sans le dire des notes sans élève (absentes des résultats). L'élève d'une place se choisit
  maintenant dans le tableau, comme celui d'une note (`prevueEleve`, `changer_eleve_prevue`), pour
  toute colle prévue sans groupe, y compris dans une classe qui a des groupes ; les notes déjà tapées
  sont remises en place (`hx-include`). Refus : élève déjà dans la colle, déjà noté ou déjà prévu
  cette semaine (20 min). Noter un élève fictif reste possible, avec un avertissement (tableau et
  agenda).
- **Nouvelle colle** : bloc « groupe de colle » masqué s'il n'y a aucun groupe à proposer
  (`Declaration.avec_groupes`) ; le curseur se place sur le premier élève.
- **Paramètres du tableau** : réglage du décalage et infobulle de duplication adaptés.

Données d'essai : `manage.py demo_bio1` (classe BIO1). Tests : `tests/test_sans_groupe.py`. Le
colloscope, pensé pour les groupes, n'est pas adapté à ces classes (décision du propriétaire).

## 30. Notes enregistrées dès la saisie (colles prévues, agenda)

Une note ordinaire du tableau s'enregistrait à sa modification, mais une colle prévue (lot 1d)
attendait un clic sur ✓, et une colle pas encore notée de l'agenda un clic sur « Enregistrer » :
deux comportements pour des champs identiques, et des notes perdues sans avertissement si l'on
quittait la page (ou si le tableau était rechargé par une autre action) avant de cliquer.

- **Première note = colle enregistrée** : dans le tableau et dans l'agenda, taper une note dans une
  colle pas encore notée envoie toute la colle (`hx-post` sur chaque champ, `hx-include` des autres) ;
  les élèves sans note reçoivent « n.n », comme auparavant avec un champ vide. Un champ vidé sans
  aucune note ne fait rien (réponse 204, `_saisie_vide`). Sans JavaScript, ✓ et « Enregistrer »
  restent (`data-ec-sans-js`).
- **Saisie enchaînée** (`ecolle.js` section 13) : le serveur renvoie tout le tableau (ou la cellule de
  l'agenda) pendant que le colleur tape déjà la note suivante. Chaque champ porte sa place
  (`data-ec-place` ; `data-ec-ancienne` sur les notes créées, d'après `Declaration.notes_enregistrees`
  et `prevues.noter` → `anciennes_places`) : les valeurs tapées entre-temps sont remises et envoyées
  dans les nouveaux champs, et le focus retrouve sa place. Une colle ne se convertit qu'une fois
  (`data-ec-conversion`, `htmx:confirm`).
- **Colle à venir** : pas de champ de note dans le tableau avant le jour de la colle (une touche
  tapée par erreur en ferait une colle réelle, visible des élèves et comptée dans les heures), comme
  dans l'agenda ; refus aussi côté serveur (`prevues.a_venir`). La page complète (crayon) reste
  possible pour une colle avancée.
- **Annuler** : la notification d'une saisie rapide porte un bouton « Annuler » (15 s d'affichage,
  `partials/bouton_annuler.html`), valable 15 minutes et pour la dernière saisie seulement (session,
  `prevues.memoriser_annulation` / `annuler_saisie`, vue `saisieAnnuler`) : les notes créées sont
  supprimées et les colles prévues retirées recréées (`instantane_prevue`) ; la page est rechargée.
- **Bug corrigé : « Abs » / « n.n » au clavier** (touches `a` et `n`, tableau des notes et agenda) :
  la valeur, écrite par le script, s'affichait sans être enregistrée (le navigateur ne déclenche pas
  `change` pour une valeur écrite par programme). `ecolle.noteModifiee(champ)` l'envoie à la sortie
  du champ. Les boutons « n.n » / « Abs » du téléphone n'étaient pas touchés.
- Entrée dans un champ de colle prévue passe désormais à la note suivante (comme pour les notes
  ordinaires) ; dans l'agenda, à la note suivante de la ligne.

Aucune migration. Tests : `tests/test_prevues.py`, `tests/test_agenda.py` (saisie à chaque note,
annulation), `tests/test_sans_groupe.py`, `tests/test_mobile.py`.

## 31. Palette « Ardoise » (thème par défaut)

Une **palette** s'ajoute au mode clair / sombre / automatique : « Ardoise » (bleu ardoise, beige
sable, noisette, blanc cassé), désormais par défaut, ou « Classique » (l'ancienne palette bleue et
grise). Chacune existe en clair et en sombre.

- **Choix** : menu du compte, ligne « Palette » sous la ligne « Thème » (`base.html`). Les boutons
  envoient `mode` ou `palette` à `accueil.views.theme`, qui reprend l'autre moitié de la valeur
  enregistrée ; `ecolle.js` (section 3) applique le choix tout de suite.
- **Enregistrement** : dans le champ existant `User.css`. Ardoise s'écrit sans préfixe (`auto`,
  `clair`, `sombre`), si bien que les valeurs déjà en base désignent Ardoise ; la palette classique
  s'écrit `classique-auto`, `classique-clair`, `classique-sombre`. Lecture par
  `User.theme_palette` / `User.theme_mode`, écriture par `User.valeur_theme`. Page de connexion et
  page d'erreur 500 : Ardoise.
- **Affichage** : `base.html` pose `data-ec-palette` (ardoise | classique) et `data-bs-theme` sur
  `<html>`. Dans `ecolle.css` (section 1), la palette classique est définie sur `:root`, la
  palette Ardoise (1.b) redéfinit les mêmes variables avec `[data-ec-palette="ardoise"]
  [data-bs-theme="…"]`, plus quelques règles propres : barre de navigation bleu ardoise (texte
  blanc en clair, icônes noisette) soulignée de noisette, logo, avatar, tuiles et informations
  noisette, champs sur la surface claire.
- **Nouvelles variables communes** : `--ec-sur-accent` (texte posé sur la couleur d'accent : il
  remplace les `#fff` / `#10131a` écrits en dur), `--ec-titre-couleur` (titres de page),
  `--ec-bloc-titre` (titres `.ec-bloc-titre` des marges d'options), `--ec-compteur` (flèches ▲▼,
  marron foncé en Ardoise clair, beige clair en Ardoise sombre).
- **Changements communs aux deux palettes** : en-têtes des cartes (`.card-header`) de la couleur
  des en-têtes de tableaux (`--ec-entete-fond`) ; boutons à contour gris (`.btn-outline-secondary`)
  remplis de la couleur d'accent au survol et à l'état actif (et, en Ardoise clair, contour et
  texte bleu ardoise au repos).

- **Retouches suivantes** : palette classique claire passée du bleu vif (`#3b5bdb`) au bleu
  marine `#0f099f`, aussi pour les icônes de la barre de navigation (`--ec-nav-icone`) ; boutons à
  contour gris au repos (`--ec-contour-gris`, `--ec-contour-gris-texte`) en bleu clair en Ardoise
  sombre, d'un gris plus clair en Classique sombre ; tableaux à lignes alternées détachés du fond
  par une ombre, en clair seulement (`.ec-cadre-alterne` sur le cadre du tableau des notes et des
  résultats, `<table class="tableausimple ec-alterne">` pour les anciens tableaux du décompte et
  des élèves du colleur) ; composants que Bootstrap colore en bleu vif sans passer par
  `--bs-primary` (cases à cocher, `.btn-outline-primary`, pagination, liste active) ramenés à la
  couleur d'accent, avec une coche foncée en sombre.

Migration `0040_user_palette` : liste des choix de `User.css` seulement (aucun SQL). Tests :
`tests/test_profil.py` (`ThemeTests`).

## 32. Nom des matières : un seul nom, affiché selon sa casse

Le champ « Nom complet » ajouté au lot 5 (section 23, retouches) est retiré : il n'était lu que
par une partie des pages (les autres, le SQL brut, les PDF lisaient `nom`), et le nom de la
matière sert aussi d'identifiant (regroupement des heures du décompte, du récapitulatif et des
ramassages sur le nom en minuscules, toutes durées et langues confondues), ce qu'un second nom
propre à chaque matière ne pouvait pas suivre.

- **Formulaire des matières** (`MatiereForm`) : un seul champ « Nom », 30 caractères au lieu de 20
  (migration `0041_matiere_nom_30`). Comme dans la version d'origine, l'enregistrement écrit dans
  `nomcomplet` le libellé technique `str(matiere)` (« Physique(20min) », tronqué à 30
  caractères) : la colonne n'est plus affichée, mais reste cohérente pour l'import des comptes
  (qui la compare au texte du fichier) et la commande `resetmatiere`. `Matiere.__str__` est
  inchangé (application mobile).
- **Règle d'affichage** (`accueil.models.matiere.afficher_nom`) : un nom tapé tout en minuscules
  prend une majuscule à chaque mot (« physique » → « Physique », comme le `|title` d'origine) ; un
  nom qui contient une majuscule s'affiche tel quel (« SII », « Histoire des Arts », que `|title`
  changeait en « Sii », « Histoire Des Arts »). Accès : `Matiere.nom_affiche` (objet), filtres
  `nom_matiere` / `matiere_duree` (objet), `nom_affiche` (texte venu du SQL brut). Tous les
  `matiere.nom|title`, `.title()` et `{{ matiere }}` d'affichage des gabarits et du Python
  (pages héritées, agenda, colloscope, notes de l'élève, résultats, profil, menus déroulants,
  PDF) passent par cette règle.
- **Identifiants inchangés** : les regroupements (`Lower('matiere__nom')`, `nom__iexact`), tris,
  recherches et imports gardent le nom lui-même. Là où une requête a mis le nom en minuscules
  (décompte du colleur, récapitulatif des heures, ramassages et leurs PDF / CSV / Excel),
  `afficheur_noms()` retrouve le nom tel qu'il a été saisi (une requête par page) avant de lui
  appliquer la règle. Restent hors règle : l'application mobile (`app_mobile/`,
  `Note.objects.bilanEleve`) et l'export CSV du colloscope (relu par son import), qui gardent leur
  texte d'origine.
- **Données** : aucune modification. Les noms complets déjà saisis (seulement sur des bases de
  test) sont ignorés ; les matières de démonstration n'en ont plus.
- **Code supprimé** : `Colleur.objects.listeColleurs` (ancienne recherche de colleurs, plus
  appelée depuis le lot 5b, dernier lecteur de `nomcomplet` en SQL) et `group_concat` de
  `accueil/models/classe.py`.

Tests : `tests/test_admin_gestion.py` (`test_nom_affiche`, `test_nom_affiche_dans_les_pages`,
ajout et modification d'une matière).

**Prévenir les fautes de frappe** (page « Matières » de l'administrateur), puisque deux matières
de même nom (casse ignorée) sont regroupées dans les heures :
- **Suggestions** : le champ « Nom » propose les noms existants (`noms_existants`, sans doublon de
  casse) par un `<datalist>` du navigateur, sans JavaScript : widget `ChampSuggestions`
  (`accueil/widgets.py`, gabarit `partials/widgets/suggestions.html`), réutilisable pour d'autres
  champs de texte.
- **Avertissement** : icône triangle en bout de ligne, avec une infobulle (« Possible faute de
  frappe : le nom de cette matière est très similaire à « … ». Si les deux lignes concernent la
  même matière, éditer les noms pour les faire coïncider. »), sur les deux lignes concernées.
  Critère `faute_de_frappe_probable` (`administrateur/forms.py`) : noms différents en minuscules
  mais identiques sans accents ni ponctuation (« S.V.T. » / « SVT »), semblables à plus de 90 %
  (`noms_proches`), ou à une lettre près (ajoutée, retirée, remplacée, deux voisines
  interverties : « Physique » / « Phyisque ») dès 4 lettres, deux dès 8 lettres. Calcul dans
  `GestionMatieres.lignes` (`matieres_proches`), donc à jour après chaque ajout ou modification.
  Couleur `--bs-warning`, assombrie en mode clair (`ecolle.css`, `.ec-cellule-alerte`). Colonne
  absente quand aucun nom n'est suspect (`avec_alertes`). Infobulle instantanée : mécanisme
  `data-ec-infobulle` des résultats déplacé de `resultats.js` vers `ecolle.js` (section 14), pour
  toutes les pages.
  Tests : `test_noms_proches_signales`, `test_suggestions_du_nom`.

## 33. Retouches : barre du haut, ordre des matières, détail du récapitulatif

Aucune donnée ni migration modifiée.

- **Barre du haut** : l'icône de l'administrateur (roue) et du secrétariat (immeuble) est centrée
  dans son rond (la règle `.btn .bi` lui ajoutait une marge droite et la police d'icônes la
  décalait vers le bas : `.ec-avatar i.bi`, `ecolle.css` section 2) ; le texte « e-colle /
  établissement » à côté du logo est remonté de 0,15 rem (`.ec-brand-texte`).
- **Page « Matières » de l'administrateur** : ordre alphabétique sans tenir compte des majuscules
  ni des accents (`unidecode(nom).casefold()`), puis langue et durée (`GestionMatieres.objets`).
  L'ordre SQL d'origine plaçait les noms à majuscule (« S.V.T. ») avant ceux en minuscules
  (« anglais », affiché « Anglais ») et « Économie » après « zoologie ».
- **Récapitulatif du secrétariat** : la case « Détail par colleur / par matière » devient un choix
  « Détailler par » [Rien / Colleur / Matière], présenté comme « Regrouper par ». Le détail par le
  regroupement lui-même (matière par matière, colleur par colleur) est grisé ; en changeant de
  regroupement, un détail devenu impossible passe à l'autre (`heures.detail_valable`), et le bloc
  revient « hors bande » avec le tableau ; l'adresse mise dans l'historique est celle des options
  appliquées (`HX-Push-Url`). Nouvelle vue : **classe détaillée par matière** (une ligne par
  matière, tous colleurs confondus, matières de même nom réunies comme ailleurs). Les autres
  combinaisons sont celles d'avant (classe par colleur : une ligne par colleur et par matière).
  Paramètre `detail` : `rien`, `colleur` ou `matiere` ; les anciennes valeurs `true` / `false`
  (favoris, options gardées en session) restent comprises. Nom des fichiers exportés :
  `recapitulatif_<regroupement>_par_<détail>_…`.

Tests : `tests/test_admin_gestion.py` (`test_matieres_ordre_alphabetique`),
`tests/test_secretariat.py` (`test_anciennes_adresses`, `test_classe_detaillee_par_matiere`,
regroupement par colleur, options mémorisées).

## 34. Résultats et page « Élèves » du colleur : bande d'options, tri par les en-têtes

Aucune donnée ni migration modifiée. Mise en page demandée par le propriétaire : celle du
récapitulatif du secrétariat, une **bande d'options horizontale** au-dessus du tableau, qui prend
toute la largeur de la page (les tableaux gardent la largeur de leur contenu, centrés).

- **Résultats d'une classe** (colleur et secrétariat, gabarits communs `templates/partials/resultats/`) :
  la marge (`marge.html`, supprimé) devient `bande.html` : classe, matière, période « Du / au »
  (chaque borne garde son libellé en passant à la ligne, `.ec-periode-borne`), exports à droite.
  Sur téléphone, la bande reste repliée sous « Options d'affichage » (`resultats.js`).
  - **Ordre des élèves** : l'option « Ordre des élèves » disparaît ; les en-têtes **Élève** et
    **Moyenne** du tableau sont des liens (`partials/resultats/entete_tri.html`, recharge htmx,
    page entière sans JavaScript, `aria-sort`). Un clic, puis un second pour l'ordre inverse :
    Élève A → Z puis Z → A ; Moyenne meilleure d'abord puis plus faible d'abord, élèves sans
    moyenne toujours à la fin. Quatre valeurs du paramètre `tri` (`alpha`, `-alpha`, `moyenne`,
    `-moyenne`, `accueil/resultats.py`, `entetes_tri`) : les anciennes adresses restent valables.
    L'ordre est un champ caché de la bande (`partials/resultats/tri.html`), renvoyé « hors bande »
    avec les résultats : la période peut changer sans perdre l'ordre, et les exports le suivent.
  - **Choix de la classe** (colleur) : liste de ses classes où il a au moins une matière
    (`_classes_colleur`). En choisir une autre redirige vers sa page (mêmes période et ordre ;
    htmx : `HX-Redirect`). Dans une classe où il n'a pas sa matière courante, la page passe à sa
    matière dans la classe (la dernière utilisée si possible), la retient comme matière courante
    (`_memoriser_matiere`) et le signale (depuis la section 36 : le bouton de la matière clignote,
    sans message). L'adresse mise dans l'historique ne garde pas le
    paramètre `classe` (`HX-Push-Url`).
- **Page « Élèves »** du professeur principal (`colleur.views.eleves`, `templates/colleur/eleves.html`,
  fragment `colleur/partials/eleves_resultats.html`), qui était encore la page d'origine (deux
  formulaires POST, choix gardés en session seulement, page affichée sous l'accueil du colleur) :
  - bande d'options en GET : **élève** (liste filtrable, `FiltreElevesForm`, ordre alphabétique) entre
    deux boutons **◀ ▶** (élève précédent / suivant : `ecolle.js` section 7,
    `[data-ec-liste-navigation]`, désactivés aux deux bouts) et **période** (sélecteur de semaine
    commun, « Toute l'année ») ; chaque changement recharge le tableau par htmx et l'adresse.
    Sans élève dans l'adresse : le dernier consulté (session), sinon le premier. Un élève d'une
    autre classe est refusé (il ne l'était pas : la session pouvait garder celui d'une autre classe) ;
  - tableau présenté comme celui des résultats d'une classe : une ligne par **matière où l'élève a
    au moins une note** sur la période (avant : toutes les matières de la classe, même des langues
    qu'il ne suit pas), Rang, Moyenne, une colonne par semaine, infobulles, colonnes fixées à
    gauche ; sur téléphone, Matière, Rang et Moyenne seulement ;
  - calcul `accueil.resultats.resultats_eleve` : quatre requêtes au lieu d'une par matière et par
    semaine ; rang calculé comme sur la page des résultats de la classe (élèves actuels de la
    classe, ex aequo au même rang).

Tests : `tests/test_resultats.py` (tris inverses, liens des en-têtes, choix de la classe, classe
sans la matière courante ou sans aucune matière), `tests/test_eleves_colleur.py` (nouveau).

**Retouches demandées ensuite** :
- Sur ordinateur, la légende « Période » de la bande n'est lue que par les lecteurs d'écran et
  « Toute l'année » devient un bouton de taille normale à droite des semaines (comme « Semaine en
  cours » de « Nouvelle colle ») ; sur téléphone, rien ne change (légende et petit bouton
  au-dessus). Deux boutons `data-ec-toute-annee`, suivis ensemble par `periode.js`.
- **Dates de la semaine cliquables** (sélecteur commun `partials/semaine.html`, donc partout où il a
  un calendrier : résultats, page « Élèves », notes de l'élève, notes du secrétariat) : les dates
  (« 14/09 – 19/09 ») deviennent le bouton qui ouvre le calendrier, à la place du bouton calendrier
  séparé (`.ec-dates-bouton`). Même chose dans « Nouvelle colle » (`calendrier="declaration"` : son
  calendrier règle aussi le jour, `declaration.js` ; le calendrier commun l'ignore). Pas d'icône :
  les dates suffisent. Dans « Nouvelle colle », « Semaine en cours » est collé aux dates et le bloc
  horaire est moins haut (`.ec-bloc-horaire`).
- **Choix de la classe** (colleur) présenté comme celui de la matière : bouton à menu
  (`partials/resultats/choix_classe.html`) dont les liens mènent à la page de chaque classe avec la
  période et l'ordre affichés (bloc renvoyé « hors bande » avec les résultats). Le paramètre
  `classe` reste compris (anciennes adresses).
- **Alignement** de la bande sur ordinateur : tous les champs et boutons sur une même ligne (même
  hauteur, celle des petits boutons) ; les flèches ▲▼ des semaines débordent du bloc sans le
  grandir (`ecolle.css` 3.o), la marge du bas les gardant aussi loin de la bordure que celle du haut.
- **Correction** : la touche Entrée dans un champ de semaine envoyait le bouton « Toute l'année »
  prévu pour la page sans JavaScript (premier bouton d'envoi du formulaire, même caché) : la
  période repassait à toute l'année, et htmx joignait ensuite `annee=1` à chaque requête (période
  bloquée). Un bouton d'envoi par défaut, caché et sans nom, est désormais le premier de chaque
  formulaire de période (résultats, « Élèves », notes de l'élève, notes et récapitulatif du
  secrétariat).

## 35. Petites améliorations : menu du colleur, page « Élèves », récapitulatif, logo

Une migration (`0042_prof_voir_eleves`, ajout d'une colonne décochée par défaut), sans effet sur
les données existantes.

- **Menu du colleur** (`templates/partials/nav_colleur.html`) : barre complète Notes, Résultats,
  **Décompte**, **Élèves**, Programmes, Planches, puis « Plus » (**Agenda**, **Colloscope**,
  **Documents**, Trombinoscope, Groupes de colle, Crédits ECTS). Décompte et Élèves sortent de
  « Plus » ; Agenda, Colloscope et Documents y entrent. Le menu replié (☰, moins de 1200 px)
  répète les rubriques de « Plus » à la suite, dans le même ordre.
- **Page « Élèves »** (colleur) :
  - **droit accordé aux collègues** : sur « Mon compte », le tableau des droits du professeur
    principal a une colonne « Voir la page Élèves » (une case par collègue, enregistrée aussitôt,
    `DroitsClasseForm`), stockée dans `Prof.voir_eleves` sur toutes les rangées du collègue dans
    la classe, comme les autres droits. Ce droit ne dépend pas de la configuration de
    l'administrateur : la carte de la classe s'affiche donc même s'il n'autorise aucune
    modification des groupes ni du colloscope. `Colleur.classes_eleves` (menu, accueil) et
    `Colleur.peut_voir_eleves` (vues) remplacent le seul test « professeur principal » ; les
    autres pages du professeur principal (ECTS…) ne changent pas, ni l'application mobile ;
  - **exports** dans la bande d'options (`colleur/partials/eleves_exports.html`, vue
    `elevesExport`, adresse `action/eleves/<classe>/export/<eleve|classe>/<csv|xlsx>`) :
    « Élève » = le tableau affiché (une ligne par matière : rang, moyenne, notes par semaine,
    `exporter_eleve`) ; « Classe » = synthèse, une ligne par élève avec sa moyenne et son rang
    dans chaque matière où la classe a des notes (`synthese_classe`, `exporter_synthese`, mêmes
    calculs que la page des résultats). Les liens reprennent la période (et l'élève) et reviennent
    « hors bande » avec le tableau. Libellés des matières : `libelles_matieres` (durée précisée
    pour deux matières de même nom), aussi utilisé par la page.
- **Récapitulatif du secrétariat** : cadre ombré des tableaux à lignes alternées
  (`ec-cadre-alterne`, sensible en thème clair seulement).
- **Nom de l'établissement sous le logo** : le « y » de « Lycée » était rogné (ligne d'1 em et
  `overflow: hidden` pour les points de suspension) ; marges intérieures haut et bas compensées par
  des marges négatives, texte à la même place (`.ec-brand-etab`).
- Demandé puis écarté par le propriétaire : ouvrir les menus de la barre au survol (ils restent au
  clic).

**Retouches demandées ensuite** :
- **Ordre alphabétique des matières** sans tenir compte des majuscules ni des accents (le SQL
  plaçait « Mathématiques » avant « anglais ») : clé commune `cle_matiere` et, pour la liste d'un
  formulaire, `par_ordre_alphabetique` (`accueil/models/matiere.py`). Appliqué à la page « Élèves »
  et à ses exports (`resultats_eleve`, `synthese_classe`), à la page des notes de l'élève (bilan
  trié dans la vue, `Note.objects.bilanEleve` restant inchangé pour l'application mobile ; liste
  « Matière » du filtre) et à la page « Matières » de l'administrateur, qui avait déjà ce tri.
- **Bouton « Élèves »** de la barre : lien direct quand le colleur n'a qu'une classe, menu des
  classes sinon.
- **Exports de la page « Élèves »** : étiquettes « Exporter (élève) » et « Exporter (classe) »
  au-dessus de chaque paire de boutons, comme les autres champs de la bande.

Tests : `tests/test_eleves_colleur.py` (droit accordé, menu, exports, ordre des matières),
`tests/test_notes_eleve.py` (ordre des matières), `tests/test_profil.py`
(colonne « Voir la page Élèves », aucun droit de modification permis), `tests/test_mobile.py`
(menu replié).

## 36. Choix de la classe des notes, matière qui clignote, configuration

- **Matière changée automatiquement** (pages Notes et Résultats du colleur) : en arrivant sur la
  page d'une classe où le colleur n'a pas sa matière courante, la page passe à sa matière dans la
  classe, comme avant, mais sans le message « Vous ne collez pas en … » en haut de page : le
  bouton de la matière clignote trois fois (classe `ec-clignote`, `ecolle.css` 3.d ; un seul
  changement de teinte si le système demande moins d'animations) et son infobulle précise
  « choisie automatiquement pour cette classe ». Logique commune : `_matiere_dans_classe`
  (`colleur/views.py`), paramètre `clignoter` de `partials/choix_matiere.html`. Le message reste
  pour un changement de matière demandé depuis une classe qui n'a pas cette matière (retour à
  l'accueil).
- **Bouton de la classe** sur la page Notes, à gauche de celui de la matière : mêmes classes que
  sur la page Résultats (`_classes_colleur`), liens vers le tableau des notes de chaque classe ;
  une seule classe : simple étiquette. Gabarit commun aux deux pages : `partials/choix_classe.html`
  (`partials/resultats/choix_classe.html` l'enveloppe dans la bande d'options). Auparavant, le
  tableau d'une classe sans la matière courante répondait « page introuvable » ; il passe
  désormais à la matière de la classe.
- **Configuration** de l'administrateur (fin du lot 5) : page réécrite (`config.html`), un seul
  formulaire en cartes (Établissement ; Colloscope et groupes de colle, enseignants puis
  secrétariat ; Options ; Fiches de crédits ECTS), libellés et aides précisés dans `ConfigForm`
  (sans migration). Un réglage qui dépend d'une case (droit accordé d'office, détails des fiches
  ECTS) est décalé sous elle et masqué tant qu'elle n'est pas cochée, par CSS seul (`:has`,
  `.ec-config-option` / `.ec-config-dependant`, `ecolle.css` 3.p) : `config.js` est supprimé (il
  oubliait de masquer l'académie). Enregistrement : notification « Configuration enregistrée. »
  sur la même page ; l'ancienne page de confirmation (`configconfirm`) y redirige.

Tests : `tests/test_resultats.py` et `tests/test_matieres.py` (clignotement, bouton de la classe des
notes), `tests/test_admin_gestion.py` (`ConfigurationTests`).

## 37. Mes heures de colle (page « Décompte » du colleur), écriture des durées

- **Page réécrite** (`colleur/decompte.html`, même adresse, menu « Décompte » inchangé) : titre « Mes
  heures de colle » et sous-titre explicatif, un tableau par matière (une ligne par classe, une
  colonne par mois, total de l'année). Les mois sont nommés sans l'année et sont les mêmes dans
  tous les tableaux, de colonnes égales, pour se lire d'une matière à l'autre.
- **Heures ramassées** entre parenthèses, plus petites et grisées (« 7h30 (3h) »), rien si aucune
  heure n'a été ramassée ; case vide pour un mois sans colle.
- Pas de total entre classes (décision du propriétaire) : leurs heures peuvent être payées à des
  taux différents, comme dans le récapitulatif du secrétariat.
- **Ramassages** : un bouton PDF par ramassage (« Jusqu'au 31 octobre »).
- **Téléphone** : une fiche par classe (nom, total, puis les mois où il y a des heures). Écran moyen
  en fin d'année : le tableau défile, la colonne des classes reste visible.
- **Calcul** dans `colleur/heures.py` (nombre fixe de requêtes, au lieu de plusieurs par case). Les
  heures d'une classe ou d'une matière retirée depuis au colleur restent affichées (elles
  disparaissaient de la page). Ramassages et données inchangés.
- **Écriture des durées** sur tout le site (filtre `heurecolle`) : « 3h », « 3h15 », minutes écrites
  seulement s'il y en a ; aussi au récapitulatif et aux notes par colleur du secrétariat et dans les
  pages de résultats. L'heure d'une planche passe au filtre `heure` (« 14h00 », inchangé) ; les
  fichiers exportés ne changent pas.

Tests : `tests/test_heures.py`.

## Migrations ajoutées

| Migration | Effet | Effet sur les données |
|---|---|---|
| `0042_prof_voir_eleves` | `Prof.voir_eleves` (droit de voir la page « Élèves » de la classe, accordé par le professeur principal) | aucune (ajout d'une colonne à faux) |
| `0041_matiere_nom_30` | `Matiere.nom` : 30 caractères au lieu de 20 | aucune (colonne élargie ; SQLite recopie la table) |
| `0040_user_palette` | `User.css` : choix palette + mode (`auto`, `clair`, `sombre` = Ardoise ; `classique-…`) | aucune (liste des choix seulement, pas de SQL) |
| `0039_colleprevue_fictifs` | `CollePrevue.fictifs` (nombre d'élèves fictifs d'une colle prévue) | aucune (ajout d'une colonne à 0) |
| `0038_colleur_derniere_matiere` | `Colleur.derniere_matiere` (dernière matière choisie, reprise à la connexion) | aucune (ajout d'une colonne vide) |
| `0037_colleur_preferences` | `Colleur` : `afficher_commentaires`, `afficher_ramassage`, `confirmer_suppression`, `note_par_defaut` (préférences du tableau des notes) | aucune (ajout de colonnes avec valeur par défaut) |
| `0036_colleprevue_decalagegroupes` | tables `accueil_colleprevue` (+ `accueil_colleprevue_eleves`) et `accueil_decalagegroupes` | aucune (création de tables, rien d'existant modifié) |
| `0034_user_theme` | `User.css` : choix `auto/clair/sombre` | les anciennes valeurs (noms de feuilles de style) deviennent `auto` |
| `0035_message_corps_20000` | longueur maximale de `Message.corps` portée de 2 000 à 20 000 caractères (HTML + citations) | aucune (`TextField`, pas de limite en base) |

La migration historique `0022` a été modifiée : `ckeditor.fields.RichTextField` y est remplacé par
`models.TextField` (même colonne en base), pour pouvoir désinstaller django-ckeditor.

## Déployer cette version sur un serveur existant

Voir [mise-a-jour.md](mise-a-jour.md).

## Pistes pour la suite

La réécriture des écrans (Bootstrap + htmx), découpée en lots avec leur état d'avancement, est
décrite dans [chantier-interface.md](chantier-interface.md). Restent en dehors de ce chantier :
l'affichage sur téléphone des pages des autres rôles (celles du colleur sont faites, section 27)
et les actions serveur de [securite.md](securite.md).
