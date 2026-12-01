/* Bouton « Toute l'année » des filtres de période (pages des notes de l'élève et des résultats
   d'une classe : bouton [data-ec-toute-annee] dans un formulaire qui a des champs « du » et « au »).
   Un clic règle la période de la première à la dernière semaine (bloc JSON #semaines-donnees) et
   déclenche un seul événement « change », pris par htmx ; le bouton reste enfoncé tant que la
   période couvre toute l'année, et se relâche dès qu'on change la semaine de début ou de fin.
   Sans JavaScript, un autre bouton (type submit) envoie le formulaire avec annee=1, que la vue
   traite (accueil.semaines.periode_par_defaut) : il n'est pas utilisé ici, car htmx joindrait
   ensuite sa valeur à toutes les requêtes du formulaire. */
(function () {
	'use strict';

	function semaines() {
		var source = document.getElementById('semaines-donnees');
		return source ? JSON.parse(source.textContent).semaines : [];
	}

	function majBouton(formulaire) {
		var bouton = formulaire.querySelector('[data-ec-toute-annee]');
		var liste = semaines();
		if (!bouton || !liste.length || !formulaire.elements.du || !formulaire.elements.au) {
			return;
		}
		var actif = formulaire.elements.du.value.trim() === String(liste[0].numero) &&
			formulaire.elements.au.value.trim() === String(liste[liste.length - 1].numero);
		bouton.classList.toggle('active', actif);
		bouton.setAttribute('aria-pressed', String(actif));
	}

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-toute-annee]');
		var liste = semaines();
		var formulaire = bouton && bouton.closest('form');
		if (!formulaire || !liste.length || bouton.classList.contains('active')) {
			return;
		}
		var du = formulaire.elements.du, au = formulaire.elements.au;
		du.value = liste[0].numero;
		au.value = liste[liste.length - 1].numero;
		// dates affichées à côté des compteurs (ecolle.js, section 8), puis une seule requête
		du.dispatchEvent(new Event('input', { bubbles: true }));
		au.dispatchEvent(new Event('input', { bubbles: true }));
		au.dispatchEvent(new Event('change', { bubbles: true }));
	});

	function suivre(e) {
		var champ = e.target;
		if (champ.form && (champ.name === 'du' || champ.name === 'au')) {
			majBouton(champ.form);
		}
	}
	document.addEventListener('input', suivre);
	document.addEventListener('change', suivre);
})();
