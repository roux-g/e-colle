/* e-colle — pages de l'administrateur (lot 5) : comportements purement visuels.

   1. Champs montrés selon une case : data-ec-si-coche="<id de la case>" (montré si cochée),
      data-ec-si-decoche="<id>" (montré si décochée). Sans JavaScript, tout est visible.
   2. Options d'une classe : les listes Option 1 / Option 2 ne proposent que les matières cochées
      dans le menu « Matières » du même formulaire (le serveur vérifie de toute façon). */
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
})();
