/* e-colle — comportements communs à toutes les pages
   1. Tableaux hérités (enveloppe défilante)
   2. Bouton « afficher le mot de passe »
   3. Thème automatique
   4. Notifications flottantes (toasts) : ecolle.notifier(texte, niveau)
   5. htmx : notifications des réponses, erreurs du serveur
   6. Confirmation des actions dangereuses : attribut data-ec-confirmer */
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

	/* ---------- 3. Thème automatique : suit les changements de réglage du système en direct ---------- */
	var racine = document.documentElement;
	if ((racine.dataset.themePref || 'auto') === 'auto' && window.matchMedia) {
		window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
			racine.setAttribute('data-bs-theme', e.matches ? 'dark' : 'light');
		});
	}

	/* ---------- 4. Notifications flottantes ----------
	   Les messages Django d'une réponse htmx arrivent déjà mis en forme dans #ec-toasts
	   (templates/partials/notifications.html) ; ecolle.notifier() crée la même chose en JavaScript.
	   Les erreurs et alertes restent affichées jusqu'à leur fermeture, les autres disparaissent seules. */
	var zoneToasts = document.getElementById('ec-toasts');
	var ICONES = { succes: 'bi-check-circle', info: 'bi-info-circle', alerte: 'bi-exclamation-triangle', erreur: 'bi-exclamation-triangle' };

	function afficherToasts() {
		if (!zoneToasts || !window.bootstrap) {
			return;
		}
		zoneToasts.querySelectorAll('.toast:not(.ec-affiche)').forEach(function (toast) {
			toast.classList.add('ec-affiche');
			toast.addEventListener('hidden.bs.toast', function () { toast.remove(); });
			bootstrap.Toast.getOrCreateInstance(toast, { delay: 6000 }).show();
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
})();
