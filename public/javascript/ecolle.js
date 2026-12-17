/* e-colle — comportements communs à toutes les pages
   1. Tableaux hérités (enveloppe défilante)
   2. Bouton « afficher le mot de passe »
   3. Thème automatique
   4. Notifications flottantes (toasts) : ecolle.notifier(texte, niveau)
   5. htmx : notifications des réponses, erreurs du serveur
   6. Confirmation des actions dangereuses : attribut data-ec-confirmer
   7. Listes filtrables : <select data-ec-liste>
   8. Sélecteur de semaine : .ec-semaine (partials/semaine.html)
   9. Choix de la matière courante d'un colleur (partials/choix_matiere.html)
   10. Widgets : palette de couleurs, menu de cases (accueil/widgets.py)
   11. Marges collantes plus hautes que l'écran (.ec-notes-cote, .ec-compte-cote)
   12. Notes au toucher : boutons « n.n » et « Abs » sous le champ de note (input[data-ec-note])
   13. Notes enregistrées à la saisie : valeur écrite par programme (ecolle.noteModifiee), saisies
       gardées quand htmx remplace la zone, colle convertie une seule fois
   14. Infobulles instantanées : [data-ec-infobulle] */
(function () {
	'use strict';

	/* ---------- 1. Tableaux hérités ----------
	   Les tableaux hérités sont enveloppés dans un conteneur (cadre arrondi). Quand un tableau est plus
	   large que la page (téléphone, colloscope chargé), le conteneur devient défilant horizontalement.
	   On ne le rend défilant que dans ce cas, car un conteneur défilant rogne les menus et infobulles
	   qui débordent du tableau (menus de modification du colloscope, programmes...). */
	var conteneurs = [];
	document.querySelectorAll('#contenu table.tableausimple').forEach(function (table) {
		if (table.parentElement.closest('table') || table.parentElement.classList.contains('ec-table')) {
			return;
		}
		var conteneur = document.createElement('div');
		conteneur.className = 'ec-table';
		table.parentNode.insertBefore(conteneur, table);
		conteneur.appendChild(table);
		conteneurs.push(conteneur);
	});
	function majDefilement() {
		conteneurs.forEach(function (conteneur) {
			var parent = conteneur.parentElement.getBoundingClientRect();
			conteneur.classList.toggle('ec-defile', conteneur.firstElementChild.offsetWidth > parent.width + 1);
		});
	}
	majDefilement();
	window.addEventListener('resize', majDefilement);

	/* ---------- 2. Bouton « afficher le mot de passe » ----------
	   (délégation d'événement : fonctionne aussi dans un fragment chargé par htmx) */
	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-voir-mdp]');
		if (!bouton) {
			return;
		}
		var champ = document.getElementById(bouton.dataset.ecVoirMdp);
		var visible = champ.type === 'text';
		champ.type = visible ? 'password' : 'text';
		bouton.querySelector('.bi').className = visible ? 'bi bi-eye' : 'bi bi-eye-slash';
		bouton.setAttribute('aria-label', visible ? 'Afficher le mot de passe' : 'Masquer le mot de passe');
	});

	/* ---------- 3. Thème ----------
	   Préférence de mode (auto | clair | sombre) dans data-theme-pref de <html> et palette (ardoise |
	   classique) dans data-ec-palette, posées par base.html. En mode automatique, le thème suit les
	   changements de réglage du système en direct. La bascule du menu du compte (boutons
	   [data-ec-theme] de form.ec-theme, nommés « mode » ou « palette ») applique le choix tout de
	   suite ; htmx envoie ensuite le choix au serveur (accueil.views.theme). */
	var racine = document.documentElement;
	var modeSombre = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
	function appliquerTheme(pref) {
		racine.dataset.themePref = pref;
		var sombre = pref === 'sombre' || (pref === 'auto' && modeSombre && modeSombre.matches);
		racine.setAttribute('data-bs-theme', sombre ? 'dark' : 'light');
	}
	if (modeSombre) {
		modeSombre.addEventListener('change', function () {
			if ((racine.dataset.themePref || 'auto') === 'auto') {
				appliquerTheme('auto');
			}
		});
	}
	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('.ec-theme [data-ec-theme]');
		if (!bouton || !window.htmx) {
			return;  // sans htmx, le formulaire part normalement et la page se recharge
		}
		if (bouton.name === 'palette') {
			racine.setAttribute('data-ec-palette', bouton.value);
		} else {
			appliquerTheme(bouton.value);
		}
		bouton.parentElement.querySelectorAll('[data-ec-theme]').forEach(function (autre) {
			autre.classList.toggle('active', autre === bouton);
			autre.setAttribute('aria-pressed', autre === bouton ? 'true' : 'false');
		});
	});

	/* ---------- 4. Notifications flottantes ----------
	   Les messages Django d'une réponse htmx arrivent déjà mis en forme dans #ec-toasts
	   (templates/partials/notifications.html) ; ecolle.notifier() crée la même chose en JavaScript.
	   Les erreurs et alertes restent affichées jusqu'à leur fermeture, les autres disparaissent seules
	   (au bout de 6 s, ou de data-ec-delai millisecondes : notification avec un bouton « Annuler »).
	   Une nouvelle notification remplace celles déjà affichées (elles ne s'empilent pas) ; les messages
	   d'une même réponse s'affichent ensemble. */
	var zoneToasts = document.getElementById('ec-toasts');
	var ICONES = { succes: 'bi-check-circle', info: 'bi-info-circle', alerte: 'bi-exclamation-triangle', erreur: 'bi-exclamation-triangle' };

	function afficherToasts() {
		if (!zoneToasts || !window.bootstrap) {
			return;
		}
		var nouveaux = zoneToasts.querySelectorAll('.toast:not(.ec-affiche)');
		if (!nouveaux.length) {
			return;
		}
		zoneToasts.querySelectorAll('.toast.ec-affiche').forEach(function (ancien) {
			var instance = bootstrap.Toast.getInstance(ancien);
			if (instance) {
				instance.dispose();
			}
			ancien.remove();
		});
		nouveaux.forEach(function (toast) {
			toast.classList.add('ec-affiche');
			toast.addEventListener('hidden.bs.toast', function () { toast.remove(); });
			bootstrap.Toast.getOrCreateInstance(toast, { delay: parseInt(toast.dataset.ecDelai, 10) || 6000 }).show();
		});
	}

	function notifier(texte, niveau) {
		niveau = ICONES[niveau] ? niveau : 'info';
		if (!zoneToasts) {
			window.alert(texte);
			return;
		}
		var grave = niveau === 'erreur' || niveau === 'alerte';
		var toast = document.createElement('div');
		toast.className = 'toast ec-toast ec-toast-' + niveau;
		toast.setAttribute('role', grave ? 'alert' : 'status');
		toast.setAttribute('aria-live', grave ? 'assertive' : 'polite');
		toast.setAttribute('aria-atomic', 'true');
		if (grave) {
			toast.setAttribute('data-bs-autohide', 'false');
		}
		toast.innerHTML = '<div class="d-flex align-items-start gap-2"><i class="bi flex-shrink-0"></i>'
			+ '<div class="toast-body p-0 flex-grow-1"></div>'
			+ '<button type="button" class="btn-close" data-bs-dismiss="toast" aria-label="Fermer"></button></div>';
		toast.querySelector('.bi').classList.add(ICONES[niveau]);
		toast.querySelector('.toast-body').textContent = texte;
		zoneToasts.appendChild(toast);
		afficherToasts();
	}

	window.ecolle = window.ecolle || {};
	window.ecolle.notifier = notifier;

	/* ---------- 5. htmx ----------
	   Le jeton CSRF est envoyé par l'attribut hx-headers de <body> (base.html). */
	document.addEventListener('htmx:afterSettle', afficherToasts);
	document.addEventListener('htmx:oobAfterSwap', afficherToasts);

	document.addEventListener('htmx:responseError', function (e) {
		var statut = e.detail.xhr.status, texte;
		if (statut === 403) {
			texte = "Action refusée : vous n'avez pas les droits nécessaires, ou votre session a expiré (rechargez la page).";
		} else if (statut === 404) {
			texte = "Élément introuvable : il a peut-être été supprimé entre-temps. Rechargez la page.";
		} else if (statut >= 500) {
			texte = "Le serveur a rencontré une erreur (code " + statut + ") : l'action n'a sans doute pas été enregistrée. Rechargez la page et réessayez.";
		} else {
			texte = "La demande n'a pas abouti (code " + statut + ").";
		}
		notifier(texte, 'erreur');
	});
	document.addEventListener('htmx:sendError', function () {
		notifier("Impossible de joindre le serveur : vérifiez la connexion, puis réessayez.", 'erreur');
	});
	document.addEventListener('htmx:timeout', function () {
		notifier("Le serveur met trop de temps à répondre : réessayez dans un instant.", 'erreur');
	});

	/* ---------- 6. Confirmation des actions dangereuses ----------
	   <form method="post" data-ec-confirmer="Supprimer ce jour férié ?"> (ou l'attribut sur le bouton
	   d'envoi) : la fenêtre de confirmation de base.html s'ouvre avant l'envoi, que le formulaire soit
	   envoyé normalement ou par htmx. data-ec-confirmer-bouton change le libellé du bouton
	   (« Confirmer » par défaut). Fonctionne aussi sur un élément htmx hors formulaire (hx-post). */
	var fenetre = document.getElementById('ec-confirmation');
	var actionConfirmee = null;

	function demanderConfirmation(question, libelle, action) {
		if (!fenetre || !window.bootstrap) {
			if (window.confirm(question)) {
				action();
			}
			return;
		}
		document.getElementById('ec-confirmation-texte').textContent = question;
		document.getElementById('ec-confirmation-ok').textContent = libelle || 'Confirmer';
		actionConfirmee = action;
		bootstrap.Modal.getOrCreateInstance(fenetre).show();
	}

	if (fenetre) {
		document.getElementById('ec-confirmation-ok').addEventListener('click', function () {
			var action = actionConfirmee;
			actionConfirmee = null;
			bootstrap.Modal.getOrCreateInstance(fenetre).hide();
			if (action) {
				action();
			}
		});
		fenetre.addEventListener('hidden.bs.modal', function () { actionConfirmee = null; });
	}

	function attribut(nom, bouton, element) {
		return (bouton && bouton.getAttribute(nom)) || element.getAttribute(nom);
	}

	// phase de capture : on passe avant htmx, qui écoute l'envoi sur le formulaire lui-même
	document.addEventListener('submit', function (e) {
		var formulaire = e.target, bouton = e.submitter;
		var question = attribut('data-ec-confirmer', bouton, formulaire);
		if (!question) {
			return;
		}
		if (formulaire.dataset.ecConfirme === '1') {  // second envoi, après confirmation
			delete formulaire.dataset.ecConfirme;
			return;
		}
		e.preventDefault();
		e.stopImmediatePropagation();
		demanderConfirmation(question, attribut('data-ec-confirmer-bouton', bouton, formulaire), function () {
			formulaire.dataset.ecConfirme = '1';
			if (bouton) {
				formulaire.requestSubmit(bouton);
			} else {
				formulaire.requestSubmit();
			}
		});
	}, true);

	document.addEventListener('htmx:confirm', function (e) {
		var element = e.detail.elt;
		if (element.tagName === 'FORM') {
			return;  // déjà traité à l'envoi du formulaire
		}
		var question = element.getAttribute('data-ec-confirmer');
		if (!question) {
			return;
		}
		e.preventDefault();
		demanderConfirmation(question, element.getAttribute('data-ec-confirmer-bouton'), function () {
			e.detail.issueRequest(true);
		});
	});

	/* ---------- 7. Listes filtrables ----------
	   <select data-ec-liste data-ec-liste-vide="texte d'aide"> : le menu est remplacé par un champ de
	   saisie avec une liste déroulante. La frappe filtre (sans tenir compte des accents ni de l'ordre
	   des mots), les flèches haut / bas naviguent, Entrée ou Tab valident, Échap annule ; vider le
	   champ efface le choix. Le <select>, caché, reste dans le formulaire et porte la valeur envoyée
	   (sans JavaScript, c'est lui qui s'affiche). Un choix déclenche l'événement « change » du
	   <select>. Après avoir modifié la valeur ou les options du <select> par programme, appeler
	   ecolle.listeMaj(select). Attribut data-recherche d'une <option> : mots de recherche en plus. */
	var numeroListe = 0;

	function normaliser(texte) {
		return texte.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
	}

	function initListe(select) {
		if (select.dataset.ecListePrete) {
			return;
		}
		select.dataset.ecListePrete = '1';
		numeroListe += 1;
		var conteneur = document.createElement('div');
		var champ = document.createElement('input');
		var menu = document.createElement('ul');
		conteneur.className = 'ec-liste';
		champ.type = 'text';
		champ.id = (select.id || 'ec-liste-' + numeroListe) + '-saisie';
		champ.className = 'form-control' + (select.classList.contains('is-invalid') ? ' is-invalid' : '');
		champ.placeholder = select.dataset.ecListeVide || '';
		champ.autocomplete = 'off';
		champ.spellcheck = false;
		champ.setAttribute('role', 'combobox');
		champ.setAttribute('aria-autocomplete', 'list');
		champ.setAttribute('aria-expanded', 'false');
		menu.id = champ.id + '-liste';
		menu.className = 'dropdown-menu ec-liste-menu';
		menu.setAttribute('role', 'listbox');
		champ.setAttribute('aria-controls', menu.id);
		if (select.id) {  // le libellé désigne désormais le champ de saisie
			document.querySelectorAll('label[for="' + select.id + '"]').forEach(function (label) { label.htmlFor = champ.id; });
		}
		select.parentNode.insertBefore(conteneur, select);
		conteneur.appendChild(champ);
		conteneur.appendChild(menu);
		conteneur.appendChild(select);
		select.hidden = true;
		select.tabIndex = -1;

		var visibles = [], actif = -1;

		function texteChoisi() {
			var option = select.options[select.selectedIndex];
			return option && option.value !== '' ? option.text : '';
		}
		function afficherChoix() {
			champ.value = texteChoisi();
		}
		function ouvert() {
			return menu.classList.contains('show');
		}
		function marquer() {
			var elements = menu.querySelectorAll('[role="option"]');
			elements.forEach(function (li, i) {
				li.classList.toggle('active', i === actif);
			});
			if (actif >= 0 && elements[actif]) {
				champ.setAttribute('aria-activedescendant', elements[actif].id);
				elements[actif].scrollIntoView({ block: 'nearest' });
			} else {
				champ.removeAttribute('aria-activedescendant');
			}
		}
		function ouvrir(filtre) {
			var mots = normaliser(filtre || '').split(/\s+/).filter(Boolean);
			visibles = Array.prototype.filter.call(select.options, function (option) {
				if (option.value === '') {
					return false;
				}
				var cible = normaliser(option.text + ' ' + (option.dataset.recherche || ''));
				return mots.every(function (mot) { return cible.indexOf(mot) !== -1; });
			});
			menu.textContent = '';
			if (!visibles.length) {
				var vide = document.createElement('li');
				vide.className = 'ec-liste-vide';
				vide.textContent = 'Aucun résultat';
				menu.appendChild(vide);
			}
			visibles.forEach(function (option, i) {
				var li = document.createElement('li');
				li.id = menu.id + '-' + i;
				li.className = 'dropdown-item';
				li.setAttribute('role', 'option');
				li.dataset.index = i;
				li.textContent = option.text;
				if (option.selected) {
					li.classList.add('ec-choisi');
					li.setAttribute('aria-selected', 'true');
				}
				menu.appendChild(li);
			});
			actif = visibles.findIndex(function (option) { return option.selected; });
			if (actif < 0 && mots.length && visibles.length) {
				actif = 0;
			}
			menu.classList.add('show');
			champ.setAttribute('aria-expanded', 'true');
			marquer();
		}
		function fermer() {
			menu.classList.remove('show');
			champ.setAttribute('aria-expanded', 'false');
			champ.removeAttribute('aria-activedescendant');
			actif = -1;
		}
		function choisir(option) {
			var avant = select.value;
			select.value = option ? option.value : '';
			afficherChoix();
			fermer();
			if (select.value !== avant) {
				select.dispatchEvent(new Event('change', { bubbles: true }));
			}
		}

		champ.addEventListener('focus', function () {
			champ.select();
			if (champ.dataset.ecSansOuvrir) {
				delete champ.dataset.ecSansOuvrir;
			} else {
				ouvrir('');
			}
		});
		champ.addEventListener('click', function () {
			if (!ouvert()) {
				ouvrir('');
			}
		});
		champ.addEventListener('input', function () {
			ouvrir(champ.value);
		});
		champ.addEventListener('keydown', function (e) {
			if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
				e.preventDefault();
				if (!ouvert()) {
					ouvrir('');
				} else if (visibles.length) {
					actif = e.key === 'ArrowDown' ? Math.min(actif + 1, visibles.length - 1) : Math.max(actif - 1, 0);
					marquer();
				}
			} else if (e.key === 'Enter' && ouvert()) {
				e.preventDefault();
				if (actif >= 0) {
					choisir(visibles[actif]);
				} else if (champ.value.trim() === '') {
					choisir(null);
				} else {
					fermer();
				}
			} else if (e.key === 'Escape' && ouvert()) {
				e.preventDefault();
				fermer();
				afficherChoix();
			} else if (e.key === 'Tab' && ouvert()) {
				if (actif >= 0 && champ.value !== texteChoisi()) {
					choisir(visibles[actif]);
				} else {
					fermer();
				}
			}
		});
		champ.addEventListener('blur', function () {
			fermer();
			if (champ.value.trim() === '' && select.value !== '') {
				choisir(null);
			} else {
				afficherChoix();
			}
		});
		menu.addEventListener('mousedown', function (e) {
			e.preventDefault();  // garde le focus dans le champ
		});
		menu.addEventListener('click', function (e) {
			var li = e.target.closest('[role="option"]');
			if (li) {
				choisir(visibles[Number(li.dataset.index)]);
			}
		});

		select.ecListe = { maj: afficherChoix, champ: champ };
		afficherChoix();
	}

	window.ecolle.listeMaj = function (select) {
		if (select.ecListe) {
			select.ecListe.maj();
		}
	};
	window.ecolle.listeChamp = function (select) {
		return select.ecListe ? select.ecListe.champ : select;
	};

	/* Boutons précédent / suivant d'une liste (page « Élèves » du colleur) : dans un conteneur
	   [data-ec-liste-navigation], des boutons data-ec-liste-pas="-1" / "1" choisissent l'option
	   voisine du <select data-ec-liste> (dans l'ordre de ses options) et déclenchent « change » ;
	   ils sont désactivés aux deux bouts de la liste. */
	function optionsListe(select) {
		return Array.prototype.filter.call(select.options, function (option) { return option.value !== ''; });
	}
	function majNavigation(conteneur) {
		var select = conteneur.querySelector('select[data-ec-liste]');
		if (!select) {
			return;
		}
		var options = optionsListe(select), position = options.findIndex(function (o) { return o.selected; });
		conteneur.querySelectorAll('[data-ec-liste-pas]').forEach(function (bouton) {
			var cible = position + Number(bouton.dataset.ecListePas);
			bouton.disabled = position < 0 || cible < 0 || cible >= options.length;
		});
	}
	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-liste-pas]');
		var conteneur = bouton && bouton.closest('[data-ec-liste-navigation]');
		var select = conteneur && conteneur.querySelector('select[data-ec-liste]');
		if (!select) {
			return;
		}
		var options = optionsListe(select), position = options.findIndex(function (o) { return o.selected; });
		var option = options[position + Number(bouton.dataset.ecListePas)];
		if (position >= 0 && option) {
			select.value = option.value;
			window.ecolle.listeMaj(select);
			select.dispatchEvent(new Event('change', { bubbles: true }));
		}
	});
	document.addEventListener('change', function (e) {
		var conteneur = e.target.closest && e.target.closest('[data-ec-liste-navigation]');
		if (conteneur) {
			majNavigation(conteneur);
		}
	});

	function initListes(racine) {
		if (racine.matches && racine.matches('select[data-ec-liste]')) {
			initListe(racine);
		}
		racine.querySelectorAll('select[data-ec-liste]').forEach(initListe);
		racine.querySelectorAll('[data-ec-liste-navigation]').forEach(majNavigation);
	}
	if (window.htmx) {
		htmx.onLoad(initListes);  // page entière, puis chaque fragment inséré par htmx
	} else {
		initListes(document);
	}

	/* ---------- 8. Sélecteur de semaine ----------
	   <span class="ec-semaine" data-ec-semaines="id du bloc JSON"> (gabarit partials/semaine.html,
	   données accueil/semaines.py) : numéro de semaine entouré de flèches ▲▼ (la flèche du bas, comme
	   la touche ↓, avance dans le temps, en sautant les vacances), dates de la semaine affichées à côté,
	   qui peuvent être un bouton ouvrant un calendrier (.ec-dates-bouton). Chaque changement déclenche
	   l'événement « change » du champ. */
	function donneesSemaines(bloc) {
		var source = document.getElementById(bloc.dataset.ecSemaines);
		return source ? JSON.parse(source.textContent) : { semaines: [] };
	}
	function champSemaine(bloc) {
		return bloc.querySelector('[data-ec-compteur] input');
	}
	function numeroSaisi(bloc) {
		var valeur = champSemaine(bloc).value;
		return /^\s*\d+\s*$/.test(valeur) ? parseInt(valeur, 10) : null;
	}
	function majDatesSemaine(bloc) {
		var semaines = donneesSemaines(bloc).semaines;
		var n = numeroSaisi(bloc);
		var semaine = semaines.find(function (s) { return s.numero === n; });
		var saisi = champSemaine(bloc).value.trim() !== '';
		var dates = bloc.querySelector('.ec-semaine-dates');
		dates.textContent = semaine ? semaine.dates : (saisi ? 'semaine inconnue' : '');
		dates.classList.toggle('text-danger', !semaine && saisi);
	}
	function changerSemaine(bloc, numero) {
		var champ = champSemaine(bloc);
		champ.value = numero;
		majDatesSemaine(bloc);
		champ.dispatchEvent(new Event('change', { bubbles: true }));
	}
	function avancerSemaine(bloc, sens) {
		var donnees = donneesSemaines(bloc);
		var numeros = donnees.semaines.map(function (s) { return s.numero; }).sort(function (a, b) { return a - b; });
		if (!numeros.length) {
			return;
		}
		var n = numeroSaisi(bloc);
		if (n === null) {
			n = donnees.semaineCourante || numeros[0];
		} else {
			var suivantes = numeros.filter(function (x) { return sens > 0 ? x > n : x < n; });
			if (!suivantes.length) {
				return;
			}
			n = sens > 0 ? suivantes[0] : suivantes[suivantes.length - 1];
		}
		changerSemaine(bloc, n);
	}
	window.ecolle.changerSemaine = function (champ, numero) {
		changerSemaine(champ.closest('.ec-semaine'), numero);
	};

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('.ec-semaine .ec-compteur-bouton');
		if (bouton) {
			avancerSemaine(bouton.closest('.ec-semaine'), Number(bouton.dataset.pas));
			return;
		}
		var calendrier = e.target.closest('.ec-semaine [data-ec-semaine-calendrier]');
		if (calendrier) {
			var bloc = calendrier.closest('.ec-semaine');
			var champDate = calendrier.parentNode.querySelector('.ec-calendrier-champ');
			var n = numeroSaisi(bloc);
			var semaine = donneesSemaines(bloc).semaines.find(function (s) { return s.numero === n; });
			champDate.value = semaine ? semaine.lundi : '';
			try {
				champDate.showPicker();
			} catch (erreur) {
				champDate.focus();
				champDate.click();
			}
		}
	});
	document.addEventListener('keydown', function (e) {
		var bloc = e.target.closest && e.target.closest('.ec-semaine');
		if (bloc && e.target.matches('[data-ec-compteur] input') && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
			e.preventDefault();
			avancerSemaine(bloc, e.key === 'ArrowDown' ? 1 : -1);
		}
	});
	document.addEventListener('input', function (e) {
		var bloc = e.target.closest && e.target.closest('.ec-semaine');
		if (bloc && e.target.matches('[data-ec-compteur] input')) {
			majDatesSemaine(bloc);
		}
	});
	document.addEventListener('focusin', function (e) {
		if (e.target.matches && e.target.matches('.ec-semaine [data-ec-compteur] input')) {
			e.target.select();
		}
	});
	document.addEventListener('change', function (e) {
		// calendrier du sélecteur (pas celui de « Nouvelle colle », qui règle aussi le jour : declaration.js)
		if (!e.target.matches || !e.target.matches('.ec-semaine .ec-calendrier-champ') || !e.target.value ||
				!e.target.parentNode.querySelector('[data-ec-semaine-calendrier]')) {
			return;
		}
		var bloc = e.target.closest('.ec-semaine');
		var d = new Date(e.target.value + 'T12:00:00');
		var semaine = donneesSemaines(bloc).semaines.find(function (s) {
			var ecart = (d - new Date(s.lundi + 'T12:00:00')) / 86400000;
			return ecart >= 0 && ecart < 7;
		});
		if (semaine) {
			changerSemaine(bloc, semaine.numero);
		} else {
			notifier('Aucune semaine de colle ne contient le ' + d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }) + '.', 'alerte');
		}
	});

	/* ---------- 9. Choix de la matière courante ---------- */

	// revenir à l'adresse affichée au moment du choix : les filtres htmx (hx-push-url) ont pu la
	// changer depuis le chargement de la page
	document.addEventListener('submit', function (e) {
		if (e.target.matches && e.target.matches('form[data-ec-choix-matiere]')) {
			e.target.elements.suivant.value = window.location.pathname + window.location.search;
		}
	});

	/* ---------- 10. Widgets du projet (accueil/widgets.py) ----------
	   Palette de couleurs ([data-ec-couleurs]) : le bouton montre la couleur cochée, le menu se ferme
	   au choix. Menu de cases ([data-ec-menu-cases]) : le bouton résume les cases cochées. */
	function majCouleurs(bloc) {
		var bouton = bloc.querySelector('.ec-couleurs-bouton');
		var choisi = bloc.querySelector('input:checked');
		if (!bouton) {
			return;
		}
		bouton.textContent = '';
		if (choisi) {
			var puce = document.createElement('span');
			puce.className = 'ec-puce';
			puce.style.background = choisi.value;
			var nom = document.createElement('span');
			nom.className = 'ec-couleurs-nom';
			nom.textContent = choisi.dataset.nom;
			bouton.append(puce, nom);
		} else {
			bouton.textContent = 'Choisir une couleur';
		}
	}
	function majMenuCases(bloc) {
		var resume = bloc.querySelector('.ec-menu-cases-resume');
		if (!resume) {
			return;
		}
		var noms = Array.prototype.map.call(bloc.querySelectorAll('input:checked'), function (caseCochee) {
			return caseCochee.closest('label').textContent.replace(/\s+/g, ' ').trim();
		});
		resume.classList.toggle('ec-menu-cases-vide', !noms.length);
		if (!noms.length) {
			resume.textContent = bloc.dataset.vide || '';
		} else if (noms.length > 3) {
			resume.textContent = noms.length + ' choix : ' + noms.slice(0, 2).join(', ') + '…';
		} else {
			resume.textContent = noms.join(', ');
		}
		resume.title = noms.join(', ');
	}
	function initWidgets(racine) {
		if (!racine.querySelectorAll) {
			return;
		}
		racine.querySelectorAll('[data-ec-couleurs]').forEach(majCouleurs);
		racine.querySelectorAll('[data-ec-menu-cases]').forEach(majMenuCases);
	}
	initWidgets(document);
	document.addEventListener('htmx:load', function (e) { initWidgets(e.target); });
	document.addEventListener('change', function (e) {
		if (!e.target.closest) {
			return;
		}
		var couleurs = e.target.closest('[data-ec-couleurs]');
		if (couleurs) {
			majCouleurs(couleurs);
			var bouton = couleurs.querySelector('[data-bs-toggle="dropdown"]');
			if (bouton && window.bootstrap) {
				bootstrap.Dropdown.getOrCreateInstance(bouton).hide();
				bouton.focus();
			}
		}
		var menu = e.target.closest('[data-ec-menu-cases]');
		if (menu) {
			majMenuCases(menu);
		}
	});

	/* ---------- 11. Marges collantes ----------
	   Une marge collante (position: sticky, sous la barre de navigation) plus haute que l'écran
	   resterait accrochée en haut : sa fin ne serait visible qu'au bout de la page. On lui donne
	   alors un décalage négatif (variable --ec-cote-haut) : elle défile d'abord avec la page,
	   jusqu'à ce que son bas apparaisse, puis reste en place pendant que le contenu continue. */
	var observateur = window.ResizeObserver ? new ResizeObserver(placerMarges) : null;
	var marges = [];
	function placerMarges() {
		var haut = 5 * parseFloat(getComputedStyle(document.documentElement).fontSize);
		marges.forEach(function (marge) {
			var decalage = Math.min(haut, window.innerHeight - marge.offsetHeight - 16);
			marge.style.setProperty('--ec-cote-haut', decalage + 'px');
		});
	}
	function chercherMarges() {  // aussi après htmx, qui peut remplacer la marge entière
		marges = Array.prototype.slice.call(document.querySelectorAll('.ec-notes-cote, .ec-compte-cote'));
		if (observateur) {
			observateur.disconnect();
			marges.forEach(function (marge) { observateur.observe(marge); });
		}
		placerMarges();
	}
	chercherMarges();
	window.addEventListener('resize', placerMarges);
	document.addEventListener('htmx:afterSettle', chercherMarges);

	/* ---------- 12. Notes au toucher ----------
	   Le clavier numérique d'un téléphone (inputmode="numeric") n'a pas de lettres : les touches
	   « a » (Abs) et « n » (n.n) du tableau des notes et de l'agenda y sont inaccessibles. Sur un écran
	   tactile, deux boutons « n.n » et « Abs » s'affichent donc sous le champ de note qui a le focus
	   (input[data-ec-note]). Ils ne prennent pas le focus (le clavier reste ouvert) : la valeur est
	   écrite, puis l'événement change déclenche l'enregistrement s'il y en a un (hx-trigger="change"),
	   comme après une saisie. Après un échange htmx, le champ garde le focus s'il a un identifiant. */
	var tactile = window.matchMedia('(hover: none) and (pointer: coarse)');
	var choixNote = null, champNote = null;

	function creerChoixNote() {
		choixNote = document.createElement('div');
		choixNote.className = 'ec-choix-note btn-group';
		choixNote.setAttribute('role', 'group');
		choixNote.setAttribute('aria-label', 'Note particulière');
		choixNote.hidden = true;
		[['n.n', 'Non noté'], ['Abs', 'Absent']].forEach(function (choix) {
			var bouton = document.createElement('button');
			bouton.type = 'button';
			bouton.className = 'btn btn-outline-secondary';
			bouton.textContent = choix[0];
			bouton.title = choix[1];
			bouton.tabIndex = -1;
			bouton.dataset.valeur = choix[0];
			choixNote.appendChild(bouton);
		});
		// un appui ne doit pas retirer le focus du champ (le clavier se refermerait)
		choixNote.addEventListener('pointerdown', function (e) { e.preventDefault(); });
		choixNote.addEventListener('mousedown', function (e) { e.preventDefault(); });
		choixNote.addEventListener('click', function (e) {
			var bouton = e.target.closest('button');
			var champ = champNote;
			if (!bouton || !champ || !champ.isConnected) {
				return;
			}
			champ.value = bouton.dataset.valeur;
			champ.dispatchEvent(new Event('input', { bubbles: true }));
			champ.dispatchEvent(new Event('change', { bubbles: true }));
			if (champ.isConnected && document.activeElement === champ) {
				champ.select();
			}
		});
		document.body.appendChild(choixNote);
	}

	function placerChoixNote() {
		if (!champNote || !champNote.isConnected) {
			fermerChoixNote();
			return;
		}
		// à gauche du champ, à sa hauteur (sur le nom de l'élève : les notes voisines restent
		// accessibles) ; sous le champ s'il n'y a pas la place
		var r = champNote.getBoundingClientRect();
		choixNote.hidden = false;
		var largeur = choixNote.offsetWidth, hauteur = choixNote.offsetHeight;
		var gauche = r.left - largeur - 6, haut = r.top + r.height / 2 - hauteur / 2;
		if (gauche < 8) {
			gauche = Math.min(Math.max(8, r.left + r.width / 2 - largeur / 2), document.documentElement.clientWidth - largeur - 8);
			haut = r.bottom + 4;
		}
		choixNote.style.top = (haut + window.scrollY) + 'px';
		choixNote.style.left = (gauche + window.scrollX) + 'px';
	}

	function fermerChoixNote() {
		if (choixNote) {
			choixNote.hidden = true;
		}
		champNote = null;
	}

	document.addEventListener('focusin', function (e) {
		if (tactile.matches && e.target.matches && e.target.matches('input[data-ec-note]')) {
			if (!choixNote) {
				creerChoixNote();
			}
			champNote = e.target;
			placerChoixNote();
		} else if (champNote) {
			fermerChoixNote();
		}
	});
	document.addEventListener('focusout', function (e) {
		if (champNote && e.target === champNote) {
			setTimeout(function () {
				if (champNote && document.activeElement !== champNote) {
					fermerChoixNote();
				}
			}, 0);
		}
	});
	// champ remplacé par htmx (cellule de note) : suivre le nouveau, ou fermer
	document.addEventListener('htmx:afterSettle', function () {
		if (!choixNote || choixNote.hidden) {
			return;
		}
		var actif = document.activeElement;
		if (actif && actif.matches && actif.matches('input[data-ec-note]')) {
			champNote = actif;
		}
		placerChoixNote();
	});
	window.addEventListener('resize', function () {
		if (champNote) {
			placerChoixNote();
		}
	});

	/* ---------- 13. Notes enregistrées à la saisie ----------
	   Tableau des notes et agenda du colleur : chaque champ de note s'enregistre à sa modification
	   (événement change, hx-trigger="change"). Trois difficultés, réglées ici pour les deux pages :
	   a. Une valeur écrite par programme (touches « a » / « n ») ne déclenche pas change quand on
	      quitte le champ : ecolle.noteModifiee(champ) l'envoie à la sortie du champ (ou tout de suite
	      s'il n'a pas le focus), sauf si un vrai change est parti entre-temps.
	   b. La saisie d'une note dans une colle pas encore notée (colle prévue, colle du colloscope) la
	      convertit en colle réelle, et le serveur renvoie toute la zone (tableau, cellule de l'agenda) :
	      les notes tapées entre-temps et le focus seraient perdus. Chaque champ porte sa place
	      (data-ec-place) ; un champ créé par la conversion porte aussi l'ancienne place
	      (data-ec-ancienne). Les valeurs tapées et pas encore envoyées sont relevées avant le
	      remplacement, puis remises (et envoyées) dans les nouveaux champs, et le focus retrouve sa place.
	   c. Une colle se convertit une seule fois : tant que la requête de conversion d'une colle
	      (data-ec-conversion, même valeur pour tous ses champs) est en cours, les autres champs de la
	      colle n'envoient rien ; leurs valeurs sont reprises par b. */
	function envoyerChange(champ) {
		champ.dispatchEvent(new Event('change', { bubbles: true }));
	}

	function noteModifiee(champ) {
		if (document.activeElement === champ) {
			champ.ecAEnvoyer = true;
		} else {
			envoyerChange(champ);
		}
	}
	window.ecolle.noteModifiee = noteModifiee;

	document.addEventListener('change', function (e) {
		e.target.ecAEnvoyer = false;  // un vrai change part : rien à renvoyer
	}, true);
	document.addEventListener('focusout', function (e) {
		var champ = e.target;
		if (champ.ecAEnvoyer) {
			setTimeout(function () {  // après un éventuel change du navigateur
				if (champ.ecAEnvoyer && champ.isConnected) {
					champ.ecAEnvoyer = false;
					envoyerChange(champ);
				}
			}, 0);
		}
	});

	function champsDe(elt) {
		if (!elt || !elt.matches) {
			return [];
		}
		var champs = elt.matches('input[data-ec-note]') ? [elt] : Array.prototype.slice.call(elt.querySelectorAll('input[data-ec-note]'));
		var colle = elt.getAttribute('data-ec-conversion');
		if (colle) {
			champs = champs.concat(Array.prototype.slice.call(
				document.querySelectorAll('input[data-ec-conversion="' + CSS.escape(colle) + '"]')));
		}
		return champs;
	}

	var conversions = {};  // colles dont la conversion est en cours
	document.addEventListener('htmx:confirm', function (e) {
		var colle = e.target.getAttribute && e.target.getAttribute('data-ec-conversion');
		if (colle && conversions[colle]) {
			e.preventDefault();  // valeur gardée dans le champ, reprise après la conversion
		}
	});
	document.addEventListener('htmx:beforeRequest', function (e) {
		var elt = e.detail.elt;
		champsDe(elt).forEach(function (champ) { champ.ecEnvoye = champ.value; });
		var colle = elt.getAttribute && elt.getAttribute('data-ec-conversion');
		if (colle) {
			conversions[colle] = true;
		}
	});
	document.addEventListener('htmx:afterRequest', function (e) {
		var colle = e.detail.elt.getAttribute && e.detail.elt.getAttribute('data-ec-conversion');
		if (colle) {
			delete conversions[colle];
		}
	});

	var aReprendre = null;  // {saisies: {place: valeur}, focus: {place, debut, fin}, zone}
	document.addEventListener('htmx:beforeSwap', function (e) {
		var zone = e.detail.target;
		if (!zone || !zone.querySelector || !zone.querySelector('input[data-ec-place]')) {
			return;
		}
		var saisies = {}, focus = null, actif = document.activeElement;
		zone.querySelectorAll('input[data-ec-place]').forEach(function (champ) {
			if (champ.value !== champ.defaultValue && champ.value !== champ.ecEnvoye) {
				saisies[champ.dataset.ecPlace] = champ.value;
			}
		});
		if (actif && zone.contains(actif) && actif.matches('input[data-ec-place]')) {
			focus = { place: actif.dataset.ecPlace, debut: actif.selectionStart, fin: actif.selectionEnd };
		}
		aReprendre = { saisies: saisies, focus: focus, zone: zone };
	});
	document.addEventListener('htmx:afterSettle', function () {
		var reprise = aReprendre;
		if (!reprise || (reprise.zone.isConnected && !Object.keys(reprise.saisies).length && !reprise.focus)) {
			aReprendre = null;
			return;
		}
		aReprendre = null;
		var places = {};
		document.querySelectorAll('input[data-ec-place]').forEach(function (champ) {
			places[champ.dataset.ecPlace] = champ;
			if (champ.dataset.ecAncienne) {
				places[champ.dataset.ecAncienne] = champ;
			}
		});
		var focus = reprise.focus && places[reprise.focus.place];
		if (focus && document.activeElement !== focus) {
			focus.focus({ preventScroll: true });
			try {
				focus.setSelectionRange(reprise.focus.debut, reprise.focus.fin);
			} catch (erreur) { /* champ sans sélection */ }
		}
		Object.keys(reprise.saisies).forEach(function (place) {
			var champ = places[place];
			if (champ && champ.value !== reprise.saisies[place]) {
				champ.value = reprise.saisies[place];
				noteModifiee(champ);
			}
		});
	});

	/* ---------- 14. Infobulles instantanées ----------
	   Un élément portant data-ec-infobulle="texte" (et, s'il le faut, data-ec-infobulle-classe pour
	   l'habiller) montre une infobulle Bootstrap dès le survol ou la prise de focus, sans le délai de
	   l'attribut title. Créée au premier survol (aussi pour les éléments ajoutés par htmx), placée
	   dans <body> pour ne pas être rognée par un tableau défilant. Exemples : cases de notes des
	   résultats, avertissement des noms de matières proches (administrateur). */
	function ouvrirInfobulle(e) {
		var element = e.target.closest && e.target.closest('[data-ec-infobulle]');
		if (!element || !window.bootstrap || bootstrap.Tooltip.getInstance(element)) {
			return;
		}
		bootstrap.Tooltip.getOrCreateInstance(element, {
			title: element.getAttribute('data-ec-infobulle'),
			customClass: element.getAttribute('data-ec-infobulle-classe') || 'ec-infobulle',
			placement: 'top',
			trigger: 'hover focus',
			animation: false  // fermeture immédiate : une infobulle supprimée pendant son fondu provoque une erreur de Bootstrap
		}).show();
	}
	document.addEventListener('mouseover', ouvrirInfobulle);
	document.addEventListener('focusin', ouvrirInfobulle);
	// avant un remplacement par htmx : fermer les infobulles ouvertes
	document.addEventListener('htmx:beforeSwap', function () {
		document.querySelectorAll('[data-ec-infobulle]').forEach(function (element) {
			var infobulle = window.bootstrap && bootstrap.Tooltip.getInstance(element);
			if (infobulle) {
				infobulle.dispose();
			}
		});
	});
})();
