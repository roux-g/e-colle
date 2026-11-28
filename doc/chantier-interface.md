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
| 1 | Saisie et suivi des notes (colleur) | à faire | |
| 2 | Messagerie | à faire | |
| 3 | Profil et compte | à faire | |
| 4a | Colloscope — consultation | à faire | |
| 4b | Colloscope — modification | à faire | |
| 5 | Gestion par l'administrateur | à faire | |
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
- **Mobile** : toujours reporté, mais les pages réécrites utilisent la grille Bootstrap et ne
  doivent pas être moins lisibles sur téléphone qu'avant.
- **Thèmes** : vérifier chaque page en clair et en sombre (les couleurs passent par les variables
  `--ec-*` et `--bs-*`, jamais de couleur codée en dur, sauf celles des matières).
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

L'écran le plus utilisé par les colleurs.

- **Fichiers** : `colleur/views.py` (`note`, `notation`, `noteEleves`, `noteModif`, `noteSuppr`,
  `colleNote`, `colleNoteEleve`), `colleur/forms.py` (`SelectEleveNoteForm`, `NoteEleves*`,
  `NoteEleveFormSet`), `templates/colleur/note.html`, `notation.html`, `noteEleves.html`,
  `noteModif.html`, `public/javascript/groupeeleves.js`. Les calculs passent par
  `Note.objects` (`accueil/models/note.py`, avec du SQL brut).
- **Aujourd'hui** : une liste de notes par semaine ; pour noter, on choisit un groupe ou des élèves
  sur une page, puis on remplit un formulaire sur une autre, et la page se recharge.
- **Cible** :
  - depuis la liste, noter directement un groupe de la semaine (ou des élèves choisis) dans un
    panneau ou une fenêtre, sans changer de page ;
  - modifier une note sur place (htmx), avec un retour visible : coche, ligne mise à jour ;
  - suppression en POST avec confirmation ;
  - « n.n » (non noté) et « Abs » restent faciles à saisir ;
  - les colles rattrapées gardent leur date de rattrapage.
- **Points d'attention** :
  - `Note.update()` calcule la date de la colle, à appeler avant chaque enregistrement ;
  - droits : le colleur ne note que dans sa matière courante (`request.session['matiere']`) et
    ses classes ;
  - les formsets existants contiennent des validations à conserver.

## Lot 2 — Messagerie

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
  - quand tout fonctionne, supprimer `colloscope.js` et l'exigence `id="body"` de `base.html`.

## Lot 5 — Gestion par l'administrateur

- **Fichiers** : `administrateur/views.py`, `administrateur/forms.py`, `templates/administrateur/`
  (élèves, colleurs, classes, matières, professeurs, semaines, jours fériés, établissements,
  configuration, sauvegardes, nouvelle année).
- **Cible** : listes avec recherche, tri, filtres (classe, matière) et pagination ; ajout et
  modification dans une fenêtre ou un panneau ; actions groupées ; import CSV avec **aperçu avant
  validation** ; suppressions en POST avec confirmation et message clair quand c'est impossible
  (élève qui a des notes…).
- **Points d'attention** : l'espace est filtré par adresse IP ; les opérations de maintenance
  (sauvegarde, restauration, nouvelle année) sont irréversibles et doivent le rester visiblement.

## Lot 6 — Balayage et nettoyage

- Lister les pages encore héritées : `grep -rl 'class="accueil"\|class="tableausimple"' templates`.
- Les réécrire (pages de résultats, programmes, documents et devoirs, planches, ECTS, secrétariat,
  pages élève).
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
