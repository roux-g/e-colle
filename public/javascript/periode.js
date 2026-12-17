/* Bouton « Toute l'année » des filtres de période (pages des notes de l'élève, des résultats
   d'une classe, des notes et du récapitulatif du secrétariat : bouton [data-ec-toute-annee] dans
   un formulaire qui a des champs « du » et « au »). Champs de semaine : un clic règle la période
   de la première à la dernière semaine (bloc JSON #semaines-donnees) ; listes déroulantes (mois du
   récapitulatif) : de la première à la dernière option. Il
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

	// [première valeur, dernière valeur] possibles pour les champs « du » et « au »
	function bornes(formulaire) {
		var du = formulaire.elements.du;
		if (du && du.tagName === 'SELECT') {
			return du.options.length ? [du.options[0].value, du.options[du.options.length - 1].value] : null;
		}
		var liste = semaines();
		return liste.length ? [String(liste[0].numero), String(liste[liste.length - 1].numero)] : null;
	}

	function majBouton(formulaire) {
		// un ou deux boutons (résultats, page « Élèves » : un au-dessus des semaines sur téléphone,
		// un à leur droite sur ordinateur)
		var boutons = formulaire.querySelectorAll('[data-ec-toute-annee]');
		var valeurs = bornes(formulaire);
		if (!boutons.length || !valeurs || !formulaire.elements.du || !formulaire.elements.au) {
			return;
		}
		var actif = formulaire.elements.du.value.trim() === valeurs[0] &&
			formulaire.elements.au.value.trim() === valeurs[1];
		boutons.forEach(function (bouton) {
			bouton.classList.toggle('active', actif);
			bouton.setAttribute('aria-pressed', String(actif));
		});
	}

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-toute-annee]');
		var formulaire = bouton && bouton.closest('form');
		var valeurs = formulaire && bornes(formulaire);
		if (!valeurs || bouton.classList.contains('active')) {
			return;
		}
		var du = formulaire.elements.du, au = formulaire.elements.au;
		du.value = valeurs[0];
		au.value = valeurs[1];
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
