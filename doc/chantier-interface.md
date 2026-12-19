# Chantier « interface » : réécriture des écrans avec Bootstrap et htmx

Feuille de route pour réécrire les écrans hérités d'e-colle, **un lot par session Claude Code**.
Elle complète [CLAUDE.md](../CLAUDE.md) (règles du projet, à lire en premier) et
[modernisation.md](modernisation.md) (ce qui a déjà été fait).

## Comment utiliser ce document

1. Ouvrir une nouvelle session Claude Code dans le dossier du projet (sans worktree), sur la
   branche `modernisation-interface`.
2. Copier le **message de démarrage** de la fin du document, en indiquant le lot voulu.
3. Faire les lots **dans l'ordre** : le lot 0 pose les fondations dont tous les autres dépendent.
   Ensuite, l'ordre des lots 1 à 5 peut changer selon les priorités.
4. En fin de session, Claude met à jour le tableau d'avancement ci-dessous et
   [modernisation.md](modernisation.md), puis commite.

## Avancement

| Lot | Écran | État | Commit / remarques |
|---|---|---|---|
| 0 | Fondations (formulaires, htmx, confirmations, notifications) | fait | « Lot 0 : fondations de l'interface… » ; page témoin : jours fériés (admin). Mode d'emploi dans `CLAUDE.md`, section « Interface » |
| 1 | Saisie et suivi des notes (colleur) | fait | 1a « Lot 1a : page de déclaration d'une colle » ; 1b « Lot 1b : tableau des notes modifiable sur place » ; 1c « Lot 1c : agenda avec saisie rapide des notes » ; 1d « Lot 1d : semaines modèles (colles prévues) », migration `0036` |
| 2 | Messagerie | fait | « Lot 2 : messagerie » ; règles dans `accueil/messagerie.py`, sélecteur de destinataires `public/javascript/messagerie.js` |
| 3 | Profil et compte | fait | « Lot 3 : page Mon compte et bascule du thème » ; thème déplacé dans le menu du compte |
| — | Notes de l'élève (hors lots) | fait | « Notes de l'élève : bilan et détail sur une seule page » ; sélecteur de semaine commun (`partials/semaine.html`), menu de l'élève sans rubriques vides |
| — | Résultats d'une classe (colleur et secrétariat, hors lots) | fait | « Résultats : nouvelle page, exports CSV corrigé et Excel » ; calcul et exports communs (`accueil/resultats.py`, `accueil/exports.py`), gabarits `partials/resultats/` |
| — | Paramètres du tableau des notes (colleur, hors lots) | fait | « Tableau des notes : paramètres du colleur… » ; préférences sur `Colleur` (migration `0037`), colonne « Ramassée » déduite des ramassages (`colleur/notes.py`) |
| — | Colleurs de plusieurs matières (hors lots) | fait | « Colleurs de plusieurs matières… » ; choix de la matière par bouton (barre, notes, résultats), mémorisée (migration `0038`), colles individuelles hors 20 min (`colleur/declaration.py`) |
| — | Correctifs et retouches (hors lots) | fait | « Rester connecté, agenda de l'élève, élèves fictifs… » ; case « Rester connecté », agenda de l'élève réécrit (dates sous SQLite), duplication des élèves fictifs (migration `0039`), marge des résultats ajustée, notifications qui ne s'empilent plus |
| — | Espace du secrétariat (hors lots) | fait (sauf ECTS, colloscopes) | « Secrétariat : récapitulatif, ramassage et notes » ; calculs `secretariat/heures.py` et `secretariat/ramassages.py`. ECTS (pages `mixte/` partagées avec les professeurs) : session dédiée à prévoir |
| — | Groupes de colle (professeurs et secrétariat, hors lots) | fait | « Groupes de colle : page commune, glisser-déposer et import » ; logique commune `mixte/groupes.py`, glisser-déposer `public/javascript/groupes.js` |
| — | Affichage sur téléphone (colleur, hors lots) | fait | « Téléphone : notes, agenda et résultats du colleur » ; tableau des notes et agendas en fiches (CSS sur le même HTML), « n.n » / « Abs » au toucher (`ecolle.js` section 12), résultats réduits à Élève / Rang / Moyenne |
| — | Classes sans groupes de colle (colleur, hors lots) | fait | « Classes sans groupes de colle… » ; élèves d'une colle prévue choisis dans le tableau (`changer_eleve_prevue`), bloc groupe masqué. Colloscope laissé tel quel (décision du propriétaire : il est pensé pour les groupes) |
| — | Notes enregistrées dès la saisie (colleur, hors lots) | fait | « Colles prévues enregistrées dès la première note… » ; `ecolle.js` section 13 (places des champs, conversion unique), bouton « Annuler » (`saisieAnnuler`), pas de saisie rapide avant le jour de la colle ; correction des touches « a » / « n » |
| — | Palette « Ardoise » (hors lots) | fait | « Palette Ardoise… » ; palette par défaut, « Classique » au choix dans le menu du compte (`User.css`, migration `0040`), variables de `ecolle.css` section 1.b |
| — | Nom des matières (hors lots) | fait | « Matières : un seul nom, affiché selon sa casse » ; champ « Nom complet » retiré, `afficher_nom` / `afficheur_noms` (`accueil/models/matiere.py`), migration `0041` (nom à 30 caractères) ; puis noms presque identiques signalés et noms existants suggérés à la saisie |
| — | Retouches (hors lots) | fait | « Retouches : avatar, logo, ordre des matières, détail du récapitulatif » ; choix « Détailler par » du récapitulatif (classe détaillée par matière), voir [modernisation.md](modernisation.md), section 33 |
| — | Résultats et Élèves (colleur, hors lots) | fait | « Résultats et Élèves : bande d'options, tri par les en-têtes » ; bande horizontale comme le récapitulatif (aussi pour le secrétariat), choix de la classe, page « Élèves » du professeur principal réécrite (`resultats_eleve`), voir [modernisation.md](modernisation.md), section 34 ; puis retouches (dates des semaines cliquables pour le calendrier, aussi dans « Nouvelle colle », alignement, touche Entrée corrigée) |
| — | Petites améliorations (hors lots) | fait | « Menu du colleur, exports et droit de la page Élèves… » ; Décompte et Élèves dans la barre, Agenda / Colloscope / Documents dans « Plus », droit « Voir la page Élèves » accordé aux collègues (migration `0042`), exports élève et classe, voir [modernisation.md](modernisation.md), section 35 ; puis ordre alphabétique des matières (`cle_matiere`), lien « Élèves » direct pour une seule classe |
| — | Choix de la classe des notes (colleur, hors lots) | fait | « Configuration réécrite, choix de la classe des notes… » ; bouton de la classe sur la page Notes (`partials/choix_classe.html`, commun avec Résultats), matière changée automatiquement signalée par un clignotement au lieu d'un message (`_matiere_dans_classe`), voir [modernisation.md](modernisation.md), section 36 |
| — | Mes heures de colle (colleur, hors lots) | fait | « Mes heures de colle : page Décompte réécrite… » ; calcul `colleur/heures.py`, heures ramassées entre parenthèses, fiches sur téléphone, durées « 3h » / « 3h15 » sur tout le site, voir [modernisation.md](modernisation.md), section 37 |
| 4a | Colloscope — consultation | à faire | |
| 4b | Colloscope — modification | à faire | |
| 5 | Gestion par l'administrateur | fait | 5a « Lot 5a : pages « liste + marge »… » ; 5b « Lot 5b : listes des élèves et des colleurs » ; 5c « Lot 5c : ajout, modification et import… » ; 5d « Lot 5d : professeurs des classes et informations d'accueil » ; configuration en dernier (« Configuration réécrite, choix de la classe des notes… », voir [modernisation.md](modernisation.md), section 36) |
| 5f | Sauvegardes et restauration (administrateur) | fait | « Lot 5f : sauvegardes et restauration réparées » ; logique commune `accueil/sauvegardes.py` (page et commandes `backup` / `restore`), page `administrateur/sauvegardes.py` |
| 5g | Nouvelle année (administrateur) | fait | « Lot 5g : nouvelle année sûre et étapes de la rentrée » ; logique commune `accueil/nouvelle_annee.py` (page et commande `nouvelle_annee`), page `administrateur/nouvelle_annee.py` |
| 6 | Balayage des pages restantes et nettoyage | à faire | |

## Principes communs à tous les lots

- **Ce qu'on réécrit** : les gabarits, les formulaires (côté présentation), le JavaScript et les vues
  si besoin. **Ce qu'on ne casse pas** : les modèles et les données (aucune migration qui perde de
  l'information), l'API de l'application mobile (`app_mobile/`), les exports PDF et CSV.
- **Ergonomie propre à chaque écran** : partir de ce que l'utilisateur cherche à faire (saisir vite
  une série de notes, retrouver un message, ajuster un colloscope…) et concevoir la page en
  conséquence, quitte à s'écarter complètement de l'ancienne page et de la page témoin du lot 0.
  Seuls les outils communs (formulaires, htmx, notifications, confirmation, tests) sont imposés.
- **Structure** : du HTML qui correspond au contenu, plus des tableaux pour faire de la mise en
  page. Un `<table class="table">` seulement pour de vraies données tabulaires. Les formulaires
  passent par le rendu commun du lot 0. Composants du projet : `.ec-titre`, `.ec-actions`,
  `.ec-grille`, `.ec-tuile`, `.ec-carte-classe`, `.ec-sous-nav` (voir `ecolle.css`, sections 3 et 4).
- **Interactions** : htmx plutôt que du JavaScript écrit à la main. La logique reste dans les vues
  Python, ce qui permet de la tester. Garder un petit JavaScript seulement pour ce qui est
  purement visuel.
- **Toute action qui modifie des données passe en POST**, avec le jeton CSRF : plus de suppression
  ni de modification par simple lien (point M6 de [securite.md](securite.md)).
- **Adresses** : on peut en créer de nouvelles. Les anciennes adresses encore utiles (favoris,
  liens dans des messages) doivent rediriger vers les nouvelles plutôt que de disparaître.
- **Téléphone** : les pages réécrites utilisent la grille Bootstrap et doivent rester utilisables
  sous 768 px. Les pages du colleur ont été adaptées (voir [modernisation.md](modernisation.md),
  section 27) : un tableau de saisie se replie en fiches par CSS, sur le même HTML ; un tableau de
  consultation garde ses colonnes essentielles ; un champ de note `input[data-ec-note]` reçoit
  tout seul les boutons « n.n » / « Abs » au toucher. Vérifier chaque page réécrite en taille
  téléphone.
- **Thèmes** : vérifier chaque page en clair et en sombre, dans les palettes « Ardoise » et
  « Classique » (les couleurs passent par les variables `--ec-*` et `--bs-*`, jamais de couleur
  codée en dur, sauf celles des matières).
- **Tests** : compléter `tests/` pour chaque vue réécrite (affichage, envoi valide, envoi refusé,
  droits d'accès, réponse htmx partielle). Le test de fumée (`tests/test_fumee.py`) doit continuer
  de passer ; y ajouter aux `EXCLUSIONS` toute nouvelle adresse d'action.
- **Vérification visuelle** : lancer `lancer-ecolle.bat` (ou le serveur de `.claude/launch.json`),
  se connecter avec les comptes de démonstration et parcourir les écrans du lot, y compris les cas
  d'erreur.

## Lot 0 — Fondations

**Fait.** Ce qui a été livré est décrit dans [modernisation.md](modernisation.md) (section 10) et
le mode d'emploi pour les lots suivants dans `CLAUDE.md` (section « Interface »). Page témoin :
jours fériés de l'administrateur (`templates/administrateur/ferie.html` et ses fragments dans
`templates/administrateur/partials/`). Elle montre comment utiliser les outils communs, pas une
mise en page à reproduire : chaque lot conçoit la structure de ses écrans selon leur usage.
Cahier des charges d'origine :

À faire seul, avant les autres lots. Rien ne doit changer visiblement sur les pages existantes.

1. **Rendu commun des formulaires.** Avec Django 5.2 : un `FORM_RENDERER` du projet et des
   gabarits `templates/partials/formulaire/` (formulaire, groupe de champ, erreurs). `{{ form }}`
   doit produire du Bootstrap : libellé, champ avec `form-control` / `form-select` /
   `form-check-input` selon le widget, texte d'aide, erreur sous le champ (`is-invalid` +
   `invalid-feedback`), astérisque pour les champs obligatoires, erreurs générales en alerte en
   tête. Prévoir une variante « en ligne » pour les petits formulaires de filtre. **Attention** :
   les anciens gabarits utilisent `form.as_table`, qui ne doit pas changer d'apparence. Le vérifier
   sur quelques pages, ou garder `as_table` sur le rendu d'origine.
2. **htmx** : version 2.x copiée dans `public/vendor/htmx/` (avec sa licence), chargée dans
   `base.html`. Jeton CSRF envoyé automatiquement : `hx-headers` sur `<body>`, ou un écouteur
   `htmx:configRequest` dans `ecolle.js`. Petit module d'aide (par exemple `accueil/htmx.py`) :
   - savoir si une requête vient de htmx (en-tête `HX-Request`) ;
   - rendre soit la page entière, soit seulement un fragment ;
   - renvoyer une redirection comprise par htmx (`HX-Redirect`).

   Pas de nouvelle dépendance Python obligatoire : `django-htmx` est possible, mais il faudrait
   alors l'ajouter à `requirements.txt` et aux notes de version.
3. **Notifications** : les messages Django (`messages.success`…) doivent aussi s'afficher après une
   requête htmx, par exemple par une zone d'alertes mise à jour en « out-of-band » ou par des
   notifications flottantes (toasts Bootstrap). En cas d'erreur serveur pendant une requête htmx,
   afficher un message clair au lieu de ne rien faire.
4. **Confirmation des actions dangereuses** : une fenêtre de confirmation Bootstrap générique
   (par exemple un bouton `data-ec-confirmer="Supprimer cette note ?"` dans un petit formulaire
   POST), destinée à remplacer `public/javascript/suppression.js` au fil des lots.
5. **Tests** : aides dans `tests/outils.py` pour simuler une requête htmx (`HTTP_HX_REQUEST="true"`)
   et vérifier qu'une réponse est un fragment.
6. **Documentation** : section « Interface » de `CLAUDE.md` (comment écrire une page réécrite, un
   formulaire, une interaction htmx, une confirmation).

Terminé quand : une page témoin simple (par exemple le profil, ou une petite page
d'administration) utilise ces fondations, les tests passent et les anciennes pages sont inchangées.

## Lot 1 — Saisie et suivi des notes (colleur)

L'écran le plus utilisé par les colleurs. Cahier des charges établi avec le propriétaire
(novembre 2026), réalisé en **quatre étapes** livrées et commitées séparément : 1a, 1b, 1c, 1d.

- **Fichiers** : `colleur/views.py` (`note`, `notation`, `noteEleves`, `noteModif`, `noteSuppr`,
  `agenda`, `colleNote`, `colleNoteEleve`, `plancheNote`), `colleur/forms.py`
  (`SelectEleveNoteForm`, `NoteEleves*`), `templates/colleur/note.html`, `notation.html`,
  `noteEleves.html`, `agenda.html`, `public/javascript/groupeeleves.js`. Les calculs passent par
  `Note.objects` et `Colle.objects.agenda` (`accueil/models/note.py`, `colle.py`, SQL brut).
- **Aujourd'hui** : une liste de notes par semaine ; pour noter, on choisit un groupe ou des élèves
  sur une page (« Notation groupe » / « Notation élève »), puis on remplit un formulaire sur une
  autre. L'agenda ne lit que le colloscope.
- **Rappels sur les données** : une note = une ligne `Note` (élève, semaine, jour, heure,
  `date_colle`, note, commentaire, `rattrapee`) ; une « colle » n'existe pas en base, c'est un
  ensemble de notes au même créneau (colleur, classe, matière, date, heure). Valeurs : entiers
  0 à 20, `21` = n.n (non noté), `22` = Abs ; les moyennes excluent `note > 20`. Le ramassage
  (paiement des heures) et l'application mobile comptent et lisent **toutes** les notes.

### 1a — Page de déclaration de colle (remplace « Notation groupe / élève » et « Modifier »)

Une seule page, en blocs (sur ordinateur : horaire, puis groupe, puis les trois élèves côte à
côte ; sur téléphone : blocs empilés, bouton Enregistrer toujours visible en bas).

1. **Horaire** : semaine, jour, heure : minutes. Saisie au clavier ou par flèches haut / bas
   (minutes par pas de 15 : 00, 15, 30, 45). Bouton **calendrier** (sélecteur de date du
   navigateur) qui règle d'un coup la semaine et le jour. Bouton **« Semaine en cours »** à côté de
   la semaine. Case **« Colle rattrapée »** (avec sa date de rattrapage).
   **Pré-remplissage** : même semaine et même jour que la dernière colle déclarée dans cette classe
   (par ce colleur, dans cette matière), heure = heure de cette colle + 1 h ; sans colle
   précédente, semaine en cours.
2. **Groupe de colle** : champ avec liste filtrable (« 8 : DUPONT Pierre, MARTIN Olivier, BONNIN
   Astrid ») ; la frappe filtre, flèches haut / bas pour naviguer, Entrée pour valider. Choisir un
   groupe charge ses élèves **concernés par la matière** (LV1, LV2, options, groupes du
   2e semestre) dans les blocs élèves. Remplacer ensuite un élève vide le champ groupe (groupe
   personnalisé). Si le colloscope (ou, après 1d, une colle prévue) annonce une colle à ce créneau,
   le groupe est proposé automatiquement.
3. **Trois blocs élèves** : nom (même liste filtrable, élèves de la classe par ordre alphabétique,
   plus « Élève fictif »), note (0 à 20 au clavier ou par flèches, boutons « n.n » et « Abs »,
   touches `n` et `a` ; champ vide = non noté), commentaire.

- Boutons « Enregistrer » et **« Enregistrer et saisir la suivante »** (la page reste ouverte,
  heure + 1 h, groupe et élèves vidés).
- L'icône crayon du tableau des notes rouvre cette page sur le créneau (les élèves de la colle).
- Le composant « liste filtrable » est réutilisable (tableau des notes, plus tard messagerie).
- Validations conservées : au plus 3 notes par créneau pour un colleur ; pour les matières de
  20 min, un élève n'est noté qu'une fois par semaine dans la matière ; `Note.update()` avant
  chaque enregistrement ; le colleur ne note que dans sa matière courante et ses classes.
- Les anciennes adresses (`notation_colleur`, `noteeleves_colleur`, `notemodif_colleur`,
  `collenote_colleur`…) redirigent vers la nouvelle page.

### 1b — Tableau des notes

- Bouton unique **« Nouvelle colle »** (page de 1a).
- Colonnes : **Groupe** (groupe **actuel** de l'élève, case fusionnée pour les élèves d'un même
  groupe à un même créneau ; colonne masquée si la classe n'a aucun groupe), **Semaine** (numéro
  seul), **Programme** (masquée si aucun programme n'est chargé), boutons icônes crayon (page de
  1a) et poubelle (POST + confirmation) à côté de chaque ligne.
- **Modification sur place** (htmx, coche de confirmation) :
  - la note ;
  - le numéro de semaine d'un bloc : toutes ses notes passent à cette semaine (dates
    recalculées) ; refusé si ce n'est pas un entier, si la semaine n'existe pas dans le calendrier
    de l'administrateur, ou si elle a déjà des notes dans le tableau ;
  - l'élève d'une ligne (liste filtrable) ;
  - le groupe d'une colle (liste filtrable) : remplace les élèves de la colle par ceux du nouveau
    groupe, en effaçant leurs notes après avertissement.

### 1c — Agenda

- Corriger les colonnes Date et Noter, vides sous SQLite (la date calculée en SQL y revient en
  texte) : convertir en `date` côté Python.
- À la place de « Noter » : sur une ligne, les élèves du groupe avec un petit champ de note
  chacun (enregistrement htmx), et un bouton vers la page complète de 1a (commentaires, date…).
  Saisie active pour les colles du jour ou passées.

### 1d — Semaines modèles (colles prévues)

- Bouton **Dupliquer** à gauche de chaque bloc de semaine du tableau des notes : crée des
  **colles prévues** (mêmes jours, mêmes heures) pour la semaine qui suit la dernière semaine
  ayant des notes ou des colles prévues.
- Groupes devinés : nouveau groupe = ancien groupe + décalage × (écart en **numéros de semaines de
  colle**, pas en temps réel), en revenant au premier groupe après le dernier. Bouton
  **« Paramètres »** pour régler le décalage (entier relatif, + 1 par défaut).
- Les colles prévues sont stockées dans une **nouvelle table** (migration qui ne fait qu'ajouter
  une table) et **pas** comme des notes : elles ne doivent compter ni dans le ramassage, ni dans
  les moyennes, ni apparaître aux élèves ou dans l'application mobile. Elles s'affichent dans le
  tableau des notes avec un **fond de couleur différent** (colle « virtuelle ») tant qu'aucune
  note n'est saisie, et dans l'agenda avec la saisie rapide de 1c. Noter une colle prévue crée les
  notes et supprime la colle prévue.
- **Fait ensuite** (modernisation.md, section 30) : la première note tapée enregistre la colle
  prévue (plus de bouton ✓), comme une note ordinaire ; pas de saisie rapide avant le jour de la
  colle ; bouton « Annuler » dans la notification.
- Pensé comme complément du colloscope, rarement rempli par les professeurs.

## Lot 2 — Messagerie

**Fait** (détail dans [modernisation.md](modernisation.md), section 16). Cahier des charges
d'origine :

- **Fichiers** : `accueil/views.py` (`messages`, `message`, `ecrire`, `repondre`,
  `repondreatous`), `accueil/forms.py` (`SelectMessageForm`, `EcrireForm`, `ReponseForm`),
  `templates/accueil/messages.html`, `message.html`, `ecrire.html`, `repondre.html`,
  `public/javascript/ecrire.js`, `selection.js`, `suppression.js`.
- **Cible** :
  - boîte de réception en liste lisible (non lus en gras, filtres reçus / envoyés, recherche par
    sujet ou personne, pagination) ;
  - lecture du message avec actions Répondre, Répondre à tous, Supprimer (en POST) ;
  - écriture : un **sélecteur de destinataires** avec recherche, étiquettes supprimables,
    raccourcis (« tout le groupe 3 », « les élèves de MPSI », « les profs de MP* ») et compteur de
    destinataires, à la place des cases à cocher par classe et de `ecrire.js`.
- **Points d'attention** :
  - la liste des destinataires autorisés est calculée côté serveur dans `EcrireForm.clean()`
    selon le rôle (un élève n'écrit pas à n'importe qui) : garder ces règles, idéalement en les
    déplaçant dans une fonction testable ;
  - l'application mobile lit et écrit les mêmes `Message` / `Destinataire` : ne pas changer ce
    qu'elle stocke ;
  - le corps reste du HTML nettoyé (`|texte_riche`) ; la pièce jointe garde ses contrôles de type.

## Lot 3 — Profil et compte

**Fait** (détail dans [modernisation.md](modernisation.md), section 17). À la demande du
propriétaire, le thème se règle par une bascule dans le menu du compte plutôt que dans la page
(pas d'aperçus). `motdepasse.js` n'était pas utilisé par le profil : il passe au lot 5. Cahier des
charges d'origine :

- **Fichiers** : `accueil/views.py` (`profil`), `accueil/forms.py` (`UserForm`,
  `UserProfprincipalForm`, `UserProfForm`), `templates/accueil/profil.html`,
  `public/javascript/motdepasse.js`.
- **Cible** : des sections séparées (adresse électronique, mot de passe, thème, droits accordés aux
  collègues pour les professeurs), un choix de thème visuel (aperçus clair / sombre /
  automatique), un indicateur de solidité du mot de passe.
- **Sécurité** : demander le **mot de passe actuel** pour en changer (point M8 de
  [securite.md](securite.md)).

## Lot 4a — Colloscope : consultation

- **Fichiers** : `mixte/mixte.py` (`mixtecolloscope`, `mixteCSV`), vues `colloscope` /
  `colloscope2` de `colleur/`, `eleve/` et `secretariat/`, `templates/mixte/colloscope.html`,
  `colloscopetranspose.html`, `templates/eleve/colloscope.html`. Données :
  `Colle.objects` (`accueil/models/colle.py`, SQL brut).
- **Cible** : grille lisible avec en-têtes fixes (créneaux en haut, semaines à gauche), légende des
  matières, mise en évidence de la semaine en cours, filtres (groupe, colleur, matière), choix de la
  période sans rechargement complet, vue transposée conservée. Exports PDF et CSV inchangés.

## Lot 4b — Colloscope : modification

Le lot le plus délicat : `public/javascript/colloscope.js` (420 lignes) fait tout dans le
navigateur (menus à plusieurs niveaux, adresses construites par remplacement de texte, appels
AJAX en GET).

- **Fichiers** : en plus du lot 4a, `templates/mixte/colloscopeModif.html`, `colloscopeimport.html`,
  les vues `colloscopeModif`, `creneauModif`, `creneauSuppr`, `creneauDupli`, `ajax*` de
  `colleur/views.py` et `secretariat/views.py`, et les fonctions `mixteajax*` de `mixte/mixte.py`.
- **Cible** :
  - un clic sur une case ouvre un menu (ou une petite fenêtre) rendu par le serveur : matière,
    colleur, puis groupe ou élève ;
  - le choix envoie un POST et le serveur renvoie la case mise à jour ;
  - « créneaux multiples » dans une fenêtre Bootstrap ;
  - vérification de compatibilité affichée dans la page ;
  - gestion des créneaux (ajout, modification, duplication, suppression) en POST.
- **Points d'attention** :
  - les mêmes vues servent au colleur et au secrétariat (`mixte.py`), avec des droits différents
    (`modifcolloscope`, `Config.modif_secret_col`) ;
  - le cas des semestres (`semestre2`, groupes différents au 2e semestre) ;
  - les élèves notés individuellement (informatique) ;
  - les classes sans groupes de colle ne sont **pas** à prévoir ici (décision du propriétaire) : le
    colloscope est pensé pour les groupes ;
  - quand tout fonctionne, supprimer `colloscope.js` et l'exigence `id="body"` de `base.html`.

## Lot 5 — Gestion par l'administrateur

**Fait** (décembre 2026, détail dans [modernisation.md](modernisation.md), section 23), en quatre
étapes : 5a pages « liste + marge » (classes, matières, établissements, semaines et leur
génération, jours fériés, photos), 5b listes des élèves et des colleurs (bande de filtres,
sélection et barre d'actions, RGPD), 5c ajout / modification des comptes et import CSV ou Excel
avec aperçu, 5d professeurs des classes et informations d'accueil (aussi pour le secrétariat),
puis retouches demandées par le propriétaire (nom affiché des matières, classe créée sur le modèle
d'une classe existante, durée précisée pour les matières homonymes, avertissement avant
d'enregistrer des mots de passe générés non téléchargés).

Mis de côté d'abord à la demande du propriétaire, puis faits :
- ~~Configuration~~ : réécrite en décembre 2026 (cartes par thème, réglages dépendants masqués par
  CSS, `config.js` supprimé ; détail dans [modernisation.md](modernisation.md), section 36).
- ~~Sauvegardes~~ : fait au lot **5f** (décembre 2026, détail dans
  [modernisation.md](modernisation.md), section 26).
- ~~Nouvelle année~~ : fait au lot **5g** (décembre 2026, détail dans
  [modernisation.md](modernisation.md), section 28).

Cahier des charges d'origine :

- **Fichiers** : `administrateur/views.py`, `administrateur/forms.py`, `templates/administrateur/`
  (élèves, colleurs, classes, matières, professeurs, semaines, jours fériés, établissements,
  configuration, sauvegardes, nouvelle année), `public/javascript/motdepasse.js` (génération des
  mots de passe et identifiants des pages d'ajout et de modification d'élèves et de colleurs,
  fichier CSV ; il lit `PASSWORDSPEC` avec `eval`).
- **Cible** : listes avec recherche, tri, filtres (classe, matière) et pagination ; ajout et
  modification dans une fenêtre ou un panneau ; actions groupées ; import CSV avec **aperçu avant
  validation** ; suppressions en POST avec confirmation et message clair quand c'est impossible
  (élève qui a des notes…).
- **Points d'attention** : l'espace est filtré par adresse IP ; les opérations de maintenance
  (sauvegarde, restauration, nouvelle année) sont irréversibles et doivent le rester visiblement.

## Lot 6 — Balayage et nettoyage

- Lister les pages encore héritées : `grep -rl 'class="accueil"\|class="tableausimple"' templates`.
- Les réécrire (programmes, documents et devoirs, planches, ECTS (pages `mixte/`, aussi
  utilisées par le secrétariat ; le reste de son espace est fait, groupes compris),
  pages élève : la page des notes est faite, voir [modernisation.md](modernisation.md) section 18 ;
  les pages de résultats aussi, section 19).
- Quand il n'en reste plus : supprimer la section 5 de `ecolle.css` (contenu hérité), l'enveloppe
  des tableaux dans `ecolle.js`, les anciens scripts de `public/javascript/` devenus inutiles, et
  mettre à jour `CLAUDE.md` (sections « Interface » et « Pièges connus »).
- Ajouter un `favicon.ico`.

## Définition de « terminé » pour un lot

- [ ] Les écrans du lot n'utilisent plus `table.accueil` / `table.tableausimple` pour la mise en page
      ni d'ancien script.
- [ ] Toutes les actions qui modifient des données sont en POST avec confirmation si elles sont
      destructrices.
- [ ] Tests ajoutés ; `manage.py test`, `manage.py check` et `makemigrations --check` passent.
- [ ] Vérification dans le navigateur avec chaque rôle concerné, en thème clair et sombre.
- [ ] Aucune donnée ni format de l'API mobile modifié (ou, si c'est indispensable, migration sans
      perte et note dans [mise-a-jour.md](mise-a-jour.md)).
- [ ] Tableau d'avancement ci-dessus, [modernisation.md](modernisation.md) et, si besoin,
      `CLAUDE.md` mis à jour.
- [ ] Commit (en français) sur `modernisation-interface`.

## Message de démarrage à copier-coller

```text
Nous continuons la modernisation d'e-colle. Lis d'abord CLAUDE.md, puis doc/chantier-interface.md.

Je voudrais réaliser le lot <NUMÉRO> (<NOM DU LOT>) décrit dans doc/chantier-interface.md.

Avant de modifier quoi que ce soit :
1. vérifie l'état du dépôt (branche modernisation-interface, rien en attente) et que les tests passent ;
2. étudie les fichiers du lot et décris-moi brièvement comment l'écran fonctionne aujourd'hui ;
3. propose-moi la nouvelle ergonomie (ce que je verrai et comment je m'en servirai) et les
   grandes étapes techniques, puis attends mon accord.

Ensuite, réalise le lot en respectant les principes et la « définition de terminé » du document,
vérifie le résultat dans le navigateur, mets à jour l'avancement et commite.
```
