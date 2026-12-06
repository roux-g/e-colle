/* Page des résultats d'une classe (templates/partials/resultats/) : purement visuel.
   1. Colonnes Élève, Rang et Moyenne (.ec-fixe) fixées à gauche quand le tableau défile
      horizontalement : chaque colonne est décalée de la largeur des précédentes.
   2. Infobulles des cases de notes ([data-ec-infobulle] : colleur, note, commentaire), créées au
      premier survol ou à la première prise de focus (infobulles Bootstrap, placées hors du
      tableau défilant pour ne pas être rognées).
   3. Options de la marge (<details data-ec-options>) : repliées sur téléphone (moins de 768 px),
      toujours ouvertes au-delà (leur titre y est masqué). */
(function () {
	'use strict';

	// ---------- 1. Colonnes fixes ----------
	function placerColonnes() {
		document.querySelectorAll('.ec-tableau-resultats').forEach(function (tableau) {
			var entete = tableau.tHead && tableau.tHead.rows[0];
			if (!entete) {
				return;
			}
			var decalages = [], gauche = 0;
			entete.querySelectorAll('.ec-fixe').forEach(function (cellule) {
				decalages.push(gauche);
				gauche += cellule.getBoundingClientRect().width;
			});
			tableau.querySelectorAll('tr').forEach(function (ligne) {
				ligne.querySelectorAll('.ec-fixe').forEach(function (cellule, i) {
					cellule.style.left = decalages[i] + 'px';
				});
			});
		});
	}
	document.addEventListener('DOMContentLoaded', placerColonnes);
	document.addEventListener('htmx:afterSettle', placerColonnes);
	window.addEventListener('resize', placerColonnes);

	// ---------- 2. Infobulles ----------
	function ouvrir(e) {
		var cellule = e.target.closest && e.target.closest('[data-ec-infobulle]');
		if (!cellule || !window.bootstrap || bootstrap.Tooltip.getInstance(cellule)) {
			return;
		}
		bootstrap.Tooltip.getOrCreateInstance(cellule, {
			title: cellule.getAttribute('data-ec-infobulle'),
			customClass: 'ec-infobulle-notes',
			placement: 'top',
			trigger: 'hover focus',
			animation: false  // fermeture immédiate : une infobulle supprimée pendant son fondu provoque une erreur de Bootstrap

		}).show();
	}
	document.addEventListener('mouseover', ouvrir);
	document.addEventListener('focusin', ouvrir);
	// avant le remplacement du tableau par htmx : fermer les infobulles ouvertes
	document.addEventListener('htmx:beforeSwap', function () {
		document.querySelectorAll('[data-ec-infobulle]').forEach(function (cellule) {
			var infobulle = window.bootstrap && bootstrap.Tooltip.getInstance(cellule);
			if (infobulle) {
				infobulle.dispose();
			}
		});
	});

	// ---------- 3. Options repliables ----------
	var large = window.matchMedia('(min-width: 768px)');
	function ouvrirOptions() {
		document.querySelectorAll('details[data-ec-options]').forEach(function (options) {
			options.open = large.matches;
		});
	}
	ouvrirOptions();
	large.addEventListener('change', ouvrirOptions);
})();
