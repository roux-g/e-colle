/* e-colle — messagerie (lot 2) : comportements visuels seulement, les règles (qui peut écrire à qui,
   destinataires réels d'un groupe…) sont calculées par le serveur (accueil/messagerie.py).
   1. Boîte de réception : « tout sélectionner » et boutons d'action actifs selon la sélection
   2. Sélecteur de destinataires : <select multiple data-ec-destinataires> remplacé par des
      étiquettes, un champ de recherche et un compteur de destinataires */
(function () {
	'use strict';

	/* ---------- 1. Boîte de réception ----------
	   Écouteurs posés sur le document : la liste est remplacée par htmx (filtres, pages, actions). */
	function majSelection(formulaire) {
		var cases = formulaire.querySelectorAll('input[name="message"]');
		var cochees = 0;
		cases.forEach(function (c) {
			c.closest('.ec-ligne-message').classList.toggle('ec-selectionnee', c.checked);
			cochees += c.checked ? 1 : 0;
		});
		var tout = formulaire.querySelector('[data-ec-tout-cocher]');
		if (tout) {
			tout.checked = cochees > 0 && cochees === cases.length;
			tout.indeterminate = cochees > 0 && cochees < cases.length;
		}
		formulaire.querySelectorAll('[data-ec-selection]').forEach(function (bouton) {
			bouton.disabled = cochees === 0;
		});
		var compte = formulaire.querySelector('.ec-selection-compte');
		if (compte) {
			compte.textContent = cochees ? cochees + (cochees > 1 ? ' sélectionnés' : ' sélectionné') : '';
		}
	}

	function initBoite(racine) {
		(racine || document).querySelectorAll('form.ec-boite').forEach(majSelection);
	}

	document.addEventListener('change', function (e) {
		var formulaire = e.target.closest('form.ec-boite');
		if (!formulaire) {
			return;
		}
		if (e.target.matches('[data-ec-tout-cocher]')) {
			formulaire.querySelectorAll('input[name="message"]').forEach(function (c) { c.checked = e.target.checked; });
		}
		majSelection(formulaire);
	});

	document.addEventListener('htmx:afterSettle', function (e) {
		initBoite(e.detail.elt.parentNode || document);
	});

	/* ---------- 2. Sélecteur de destinataires ----------
	   Chaque <option> porte data-users (identifiants des comptes désignés), data-court (texte de
	   l'étiquette) et data-recherche (mots de recherche en plus du libellé). Le <select>, caché,
	   reste dans le formulaire et porte les choix envoyés. Clavier : la frappe filtre (sans tenir
	   compte des accents ni de l'ordre des mots), flèches haut / bas, Entrée pour ajouter, Échap pour
	   fermer, Retour arrière dans le champ vide pour retirer la dernière étiquette. */
	function normaliser(texte) {
		return texte.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
	}

	var LIMITE = 80;  // résultats affichés au plus dans la liste

	function initSelecteur(select) {
		var noms = {};
		var donnees = document.getElementById('ec-noms-destinataires');
		if (donnees) {
			noms = JSON.parse(donnees.textContent);
		}
		var options = Array.prototype.slice.call(select.options);
		var cadre = document.createElement('div');
		var etiquettes = document.createElement('ul');
		var champ = document.createElement('input');
		var menu = document.createElement('ul');
		var annonce = document.createElement('div');
		cadre.className = 'form-control ec-destinataires' + (select.classList.contains('is-invalid') ? ' is-invalid' : '');
		etiquettes.className = 'ec-etiquettes';
		etiquettes.setAttribute('aria-label', 'Destinataires choisis');
		champ.type = 'text';
		champ.id = select.id + '-saisie';
		champ.className = 'form-control ec-destinataires-saisie';
		champ.placeholder = select.dataset.ecVide || '';
		champ.autocomplete = 'off';
		champ.spellcheck = false;
		champ.setAttribute('role', 'combobox');
		champ.setAttribute('aria-autocomplete', 'list');
		champ.setAttribute('aria-expanded', 'false');
		menu.id = champ.id + '-liste';
		menu.className = 'dropdown-menu ec-liste-menu ec-destinataires-menu';
		menu.setAttribute('role', 'listbox');
		champ.setAttribute('aria-controls', menu.id);
		if (select.getAttribute('aria-describedby')) {
			champ.setAttribute('aria-describedby', select.getAttribute('aria-describedby'));
		}
		annonce.className = 'visually-hidden';
		annonce.setAttribute('aria-live', 'polite');
		document.querySelectorAll('label[for="' + select.id + '"]').forEach(function (label) { label.htmlFor = champ.id; });

		var conteneur = document.createElement('div');
		conteneur.className = 'ec-liste';
		select.parentNode.insertBefore(conteneur, select);
		cadre.appendChild(etiquettes);
		cadre.appendChild(champ);
		conteneur.appendChild(cadre);
		conteneur.appendChild(menu);
		conteneur.appendChild(annonce);
		conteneur.appendChild(select);
		select.hidden = true;
		select.tabIndex = -1;

		var formulaire = select.form;
		var compteur = formulaire.querySelector('.ec-compteur-destinataires');
		var liste = formulaire.querySelector('.ec-liste-destinataires');
		var visibles = [], actif = -1;
		// choix dans l'ordre où ils ont été ajoutés (ordre des étiquettes)
		var choisies = options.filter(function (o) { return o.selected; });
		var sansOuvrir = false;

		function users(option) {
			return option.dataset.users ? option.dataset.users.split(',') : [];
		}

		/* étiquettes, compteur et liste des personnes */
		function rendre() {
			etiquettes.textContent = '';
			var personnes = {};
			choisies.forEach(function (option) {
				users(option).forEach(function (pk) { personnes[pk] = true; });
				var li = document.createElement('li');
				var nb = users(option).length;
				li.className = 'ec-etiquette';
				li.title = option.text;
				li.appendChild(document.createTextNode(option.dataset.court || option.text));
				if (nb > 1) {
					var compte = document.createElement('span');
					compte.className = 'ec-etiquette-compte';
					compte.textContent = nb;
					compte.title = nb + ' personnes';
					li.appendChild(compte);
				}
				var retirer = document.createElement('button');
				retirer.type = 'button';
				retirer.className = 'btn-close';
				retirer.setAttribute('aria-label', 'Retirer ' + (option.dataset.court || option.text));
				retirer.addEventListener('click', function () {
					retirerChoix(option);
					sansOuvrir = true;  // le focus revient au champ sans ouvrir la liste
					champ.focus();
					sansOuvrir = false;
					annonce.textContent = (option.dataset.court || option.text) + ' retiré';
				});
				li.appendChild(retirer);
				etiquettes.appendChild(li);
			});
			var tous = Object.keys(personnes).map(function (pk) { return noms[pk] || ''; }).filter(Boolean);
			tous.sort(function (a, b) {
				var nomA = a.split(' ').slice(-1)[0], nomB = b.split(' ').slice(-1)[0];
				return nomA.localeCompare(nomB, 'fr') || a.localeCompare(b, 'fr');
			});
			if (compteur) {
				compteur.hidden = tous.length === 0;
				compteur.querySelector('span').textContent = tous.length + (tous.length > 1 ? ' destinataires' : ' destinataire');
				compteur.title = 'Afficher la liste des destinataires';
			}
			if (liste) {
				liste.textContent = '';
				tous.forEach(function (nom) {
					var li = document.createElement('li');
					li.textContent = nom;
					liste.appendChild(li);
				});
				if (!tous.length) {
					liste.hidden = true;
					compteur && compteur.setAttribute('aria-expanded', 'false');
				}
			}
			formulaire.querySelectorAll('[data-ec-ajouter]').forEach(function (bouton) {
				var option = options.find(function (o) { return o.value === bouton.dataset.ecAjouter; });
				bouton.hidden = !option || option.selected;
			});
			champ.placeholder = etiquettes.children.length ? 'Ajouter…' : (select.dataset.ecVide || '');
		}

		/* liste déroulante */
		function ouvert() {
			return menu.classList.contains('show');
		}
		function marquer() {
			var elements = menu.querySelectorAll('[role="option"]');
			elements.forEach(function (li, i) { li.classList.toggle('active', i === actif); });
			if (actif >= 0 && elements[actif]) {
				champ.setAttribute('aria-activedescendant', elements[actif].id);
				elements[actif].scrollIntoView({ block: 'nearest' });
			} else {
				champ.removeAttribute('aria-activedescendant');
			}
		}
		function ouvrir() {
			var mots = normaliser(champ.value).split(/\s+/).filter(Boolean);
			var trouves = options.filter(function (option) {
				if (option.selected) {
					return false;
				}
				var cible = normaliser(option.text + ' ' + (option.parentNode.label || '') + ' ' + (option.dataset.recherche || ''));
				return mots.every(function (mot) { return cible.indexOf(mot) !== -1; });
			});
			visibles = trouves.slice(0, LIMITE);
			menu.textContent = '';
			if (!visibles.length) {
				var vide = document.createElement('li');
				vide.className = 'ec-liste-vide';
				vide.textContent = mots.length ? 'Aucun résultat' : 'Tous les choix sont déjà pris';
				menu.appendChild(vide);
			}
			var rubrique = null;
			visibles.forEach(function (option, i) {
				var titre = option.parentNode.tagName === 'OPTGROUP' ? option.parentNode.label : '';
				if (titre !== rubrique) {
					rubrique = titre;
					if (titre) {
						var entete = document.createElement('li');
						entete.className = 'dropdown-header';
						entete.setAttribute('role', 'presentation');
						entete.textContent = titre;
						menu.appendChild(entete);
					}
				}
				var li = document.createElement('li');
				li.id = menu.id + '-' + i;
				li.className = 'dropdown-item';
				li.setAttribute('role', 'option');
				li.dataset.index = i;
				li.textContent = option.text;
				var nb = users(option).length;
				if (nb > 1) {
					var compte = document.createElement('span');
					compte.className = 'ec-etiquette-compte';
					compte.textContent = nb;
					li.appendChild(compte);
				}
				menu.appendChild(li);
			});
			if (trouves.length > LIMITE) {
				var suite = document.createElement('li');
				suite.className = 'ec-liste-vide';
				suite.textContent = (trouves.length - LIMITE) + ' autres résultats : précisez la recherche';
				menu.appendChild(suite);
			}
			actif = mots.length && visibles.length ? 0 : -1;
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
		function retirerChoix(option) {
			option.selected = false;
			choisies = choisies.filter(function (o) { return o !== option; });
			rendre();
		}
		function ajouter(option) {
			option.selected = true;
			choisies.push(option);
			champ.value = '';
			rendre();
			annonce.textContent = (option.dataset.court || option.text) + ' ajouté';
			select.dispatchEvent(new Event('change', { bubbles: true }));
		}

		champ.addEventListener('focus', function () {
			if (!sansOuvrir) {
				ouvrir();
			}
		});
		champ.addEventListener('click', function () { if (!ouvert()) { ouvrir(); } });
		champ.addEventListener('input', ouvrir);
		champ.addEventListener('blur', function () { setTimeout(fermer, 150); });
		champ.addEventListener('keydown', function (e) {
			if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
				e.preventDefault();
				if (!ouvert()) {
					ouvrir();
				}
				if (visibles.length) {
					actif = e.key === 'ArrowDown' ? Math.min(actif + 1, visibles.length - 1) : Math.max(actif - 1, 0);
					marquer();
				}
			} else if (e.key === 'Enter') {
				if (ouvert() && actif >= 0 && visibles[actif]) {
					e.preventDefault();
					ajouter(visibles[actif]);
					ouvrir();
				} else if (ouvert() || champ.value) {
					e.preventDefault();  // pas d'envoi du formulaire depuis la recherche
				}
			} else if (e.key === 'Escape') {
				if (ouvert()) {
					e.preventDefault();
					fermer();
				}
			} else if (e.key === 'Backspace' && champ.value === '') {
				if (choisies.length) {
					var derniere = choisies[choisies.length - 1];
					retirerChoix(derniere);
					annonce.textContent = (derniere.dataset.court || derniere.text) + ' retiré';
				}
			}
		});
		menu.addEventListener('mousedown', function (e) {
			e.preventDefault();  // le champ garde le focus
			var li = e.target.closest('[role="option"]');
			if (li) {
				ajouter(visibles[+li.dataset.index]);
				ouvrir();
			}
		});
		cadre.addEventListener('mousedown', function (e) {
			if (e.target === cadre || e.target === etiquettes) {
				e.preventDefault();
				champ.focus();
			}
		});

		/* raccourcis et liste des destinataires */
		formulaire.querySelectorAll('[data-ec-ajouter]').forEach(function (bouton) {
			bouton.addEventListener('click', function () {
				var option = options.find(function (o) { return o.value === bouton.dataset.ecAjouter; });
				if (option) {
					ajouter(option);
				}
			});
		});
		if (compteur && liste) {
			compteur.addEventListener('click', function () {
				liste.hidden = !liste.hidden;
				compteur.setAttribute('aria-expanded', String(!liste.hidden));
			});
		}
		rendre();
	}

	document.querySelectorAll('select[data-ec-destinataires]').forEach(initSelecteur);
	initBoite();
})();
