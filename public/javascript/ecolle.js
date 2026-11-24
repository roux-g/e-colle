/* e-colle — comportements communs à toutes les pages */
(function () {
	'use strict';

	/* Les tableaux hérités sont enveloppés dans un conteneur (cadre arrondi). Quand un tableau est plus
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

	/* Bouton « afficher le mot de passe » */
	document.querySelectorAll('[data-ec-voir-mdp]').forEach(function (bouton) {
		bouton.addEventListener('click', function () {
			var champ = document.getElementById(bouton.dataset.ecVoirMdp);
			var visible = champ.type === 'text';
			champ.type = visible ? 'password' : 'text';
			bouton.querySelector('.bi').className = visible ? 'bi bi-eye' : 'bi bi-eye-slash';
			bouton.setAttribute('aria-label', visible ? 'Afficher le mot de passe' : 'Masquer le mot de passe');
		});
	});

	/* Thème automatique : suit les changements de réglage du système en direct */
	var racine = document.documentElement;
	if ((racine.dataset.themePref || 'auto') === 'auto' && window.matchMedia) {
		window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
			racine.setAttribute('data-bs-theme', e.matches ? 'dark' : 'light');
		});
	}
})();
