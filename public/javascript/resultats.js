/* Page des résultats d'une classe (templates/partials/resultats/) : purement visuel.
   1. Colonnes Élève, Rang et Moyenne (.ec-fixe) fixées à gauche quand le tableau défile
      horizontalement : chaque colonne est décalée de la largeur des précédentes.
   2. (Infobulles des cases de notes : désormais communes, ecolle.js section 14.)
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
