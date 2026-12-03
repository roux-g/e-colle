/* e-colle — pages de l'administrateur (lot 5) : comportements purement visuels.

   1. Champs montrés selon une case : data-ec-si-coche="<id de la case>" (montré si cochée),
      data-ec-si-decoche="<id>" (montré si décochée). Sans JavaScript, tout est visible.
   2. Options d'une classe : les listes Option 1 / Option 2 ne proposent que les matières cochées
      dans le menu « Matières » du même formulaire (le serveur vérifie de toute façon).
   3. Listes des élèves et des colleurs ([data-ec-selection], administrateur/comptes.py) : case
      « tout cocher » ([data-ec-tout]), nombre de cases cochées ([data-ec-compte]), barre d'actions
      ([data-ec-barre-selection]) visible seulement s'il y a une sélection, lignes cochées mises en
      évidence ; bouton E-mail ([data-ec-courriel]) : message aux adresses des personnes cochées
      (en copie cachée), dans le logiciel de messagerie.
   4. Professeurs d'une classe ([data-ec-profs]) : la liste « Professeur principal » ne propose que
      les professeurs cochés (remplace profprincipal.js). */
(function () {
	'use strict';

	function majVisibilite(racine) {
		racine.querySelectorAll('[data-ec-si-coche], [data-ec-si-decoche]').forEach(function (bloc) {
			var idCase = bloc.dataset.ecSiCoche || bloc.dataset.ecSiDecoche;
			var caseACocher = document.getElementById(idCase);
			if (!caseACocher) {
				return;
			}
			bloc.hidden = bloc.hasAttribute('data-ec-si-coche') ? !caseACocher.checked : caseACocher.checked;
		});
	}

	function majOptions(formulaire) {
		var cases = formulaire.querySelectorAll('input[type="checkbox"][name="matieres"]');
		if (!cases.length) {
			return;
		}
		var cochees = new Set(Array.prototype.filter.call(cases, function (c) { return c.checked; })
			.map(function (c) { return c.value; }));
		formulaire.querySelectorAll('select[name="option1"], select[name="option2"]').forEach(function (liste) {
			Array.prototype.forEach.call(liste.options, function (option) {
				var permise = !option.value || cochees.has(option.value);
				option.hidden = !permise;
				option.disabled = !permise;
			});
			if (liste.selectedOptions.length && liste.selectedOptions[0].disabled) {
				liste.value = '';
			}
		});
	}

	function init(racine) {
		if (!racine.querySelectorAll) {
			return;
		}
		majVisibilite(racine);
		racine.querySelectorAll('form').forEach(majOptions);
		if (racine.matches && racine.matches('form')) {
			majOptions(racine);
		}
	}

	init(document);
	document.addEventListener('htmx:load', function (e) { init(e.target); });
	document.addEventListener('change', function (e) {
		if (e.target.type === 'checkbox') {
			majVisibilite(document);
		}
		var formulaire = e.target.form;
		if (formulaire && e.target.name === 'matieres') {
			majOptions(formulaire);
		}
	});

	/* ---------- 3. Sélection dans les listes de comptes ---------- */
	function casesDe(zone) {
		return Array.prototype.slice.call(zone.querySelectorAll('tbody input[type="checkbox"][name]'));
	}

	function majSelection(zone) {
		var cases = casesDe(zone);
		var nombre = cases.filter(function (c) { return c.checked; }).length;
		cases.forEach(function (c) {
			var ligne = c.closest('tr');
			if (ligne) {
				ligne.classList.toggle('ec-selectionnee', c.checked);
			}
		});
		zone.querySelectorAll('[data-ec-compte]').forEach(function (el) { el.textContent = nombre; });
		zone.querySelectorAll('[data-ec-pluriel]').forEach(function (el) { el.hidden = nombre < 2; });
		zone.querySelectorAll('[data-ec-barre-selection]').forEach(function (barre) { barre.hidden = nombre === 0; });
		zone.querySelectorAll('[data-ec-tout]').forEach(function (tout) {
			tout.checked = nombre > 0 && nombre === cases.length;
			tout.indeterminate = nombre > 0 && nombre < cases.length;
		});
	}

	function initSelection(racine) {
		if (!racine.querySelectorAll) {
			return;
		}
		var zones = Array.prototype.slice.call(racine.querySelectorAll('[data-ec-selection]'));
		if (racine.matches && racine.matches('[data-ec-selection]')) {
			zones.push(racine);
		}
		zones.forEach(majSelection);
	}

	initSelection(document);
	document.addEventListener('htmx:load', function (e) { initSelection(e.target); });
	document.addEventListener('change', function (e) {
		var zone = e.target.closest && e.target.closest('[data-ec-selection]');
		if (!zone || e.target.type !== 'checkbox') {
			return;
		}
		if (e.target.matches('[data-ec-tout]')) {
			casesDe(zone).forEach(function (c) { c.checked = e.target.checked; });
		}
		majSelection(zone);
	});
	document.addEventListener('click', function (e) {
		var bouton = e.target.closest && e.target.closest('[data-ec-courriel]');
		if (!bouton) {
			return;
		}
		var zone = bouton.closest('[data-ec-selection]');
		var adresses = casesDe(zone).filter(function (c) { return c.checked && c.dataset.email; })
			.map(function (c) { return c.dataset.email; });
		if (!adresses.length) {
			window.ecolle.notifier('Aucune adresse électronique parmi les personnes cochées.', 'alerte');
			return;
		}
		window.location.href = 'mailto:?bcc=' + adresses.map(encodeURIComponent).join(',');
	});

	/* ---------- 4. Professeur principal parmi les professeurs cochés ---------- */
	function majProfPrincipal(formulaire) {
		var liste = formulaire.querySelector('select[name="profprincipal"]');
		if (!liste) {
			return;
		}
		var coches = new Set(Array.prototype.filter.call(formulaire.querySelectorAll('input[type="checkbox"]'), function (c) { return c.checked; })
			.map(function (c) { return c.value; }));
		Array.prototype.forEach.call(liste.options, function (option) {
			var permise = !option.value || coches.has(option.value);
			option.hidden = !permise;
			option.disabled = !permise;
		});
		if (liste.selectedOptions.length && liste.selectedOptions[0].disabled) {
			liste.value = '';
		}
	}
	function initProfs(racine) {
		if (!racine.querySelectorAll) {
			return;
		}
		racine.querySelectorAll('[data-ec-profs]').forEach(majProfPrincipal);
	}
	initProfs(document);
	document.addEventListener('htmx:load', function (e) { initProfs(e.target); });
	document.addEventListener('change', function (e) {
		var formulaire = e.target.closest && e.target.closest('[data-ec-profs]');
		if (formulaire && e.target.type === 'checkbox') {
			majProfPrincipal(formulaire);
		}
	});
})();
