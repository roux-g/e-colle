/* Page des notes de l'élève (templates/eleve/notes.html) : bouton « Toute l'année » de la marge.
   Un clic règle la période de la première à la dernière semaine et recharge les résultats (un seul
   événement « change », pris par htmx) ; le bouton reste enfoncé tant que la période couvre toute
   l'année, et se relâche dès qu'on change la semaine de début ou de fin. Sans JavaScript, un autre
   bouton (type submit) envoie le formulaire avec annee=1 (eleve.views.note) : il n'est pas utilisé
   ici, car htmx joindrait ensuite sa valeur à toutes les requêtes du formulaire. */
(function () {
	'use strict';

	function semaines() {
		var source = document.getElementById('semaines-donnees');
		return source ? JSON.parse(source.textContent).semaines : [];
	}
	function champ(nom) {
		return document.querySelector('#notes-page [name="' + nom + '"]');
	}

	function majBouton() {
		var bouton = document.querySelector('[data-ec-toute-annee]');
		var liste = semaines();
		if (!bouton || !liste.length) {
			return;
		}
		var actif = champ('du').value.trim() === String(liste[0].numero) &&
			champ('au').value.trim() === String(liste[liste.length - 1].numero);
		bouton.classList.toggle('active', actif);
		bouton.setAttribute('aria-pressed', String(actif));
	}

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-toute-annee]');
		var liste = semaines();
		if (!bouton || !liste.length) {
			return;
		}
		var du = champ('du'), au = champ('au');
		if (bouton.classList.contains('active')) {
			return;
		}
		du.value = liste[0].numero;
		au.value = liste[liste.length - 1].numero;
		// dates affichées à côté des compteurs (ecolle.js, section 8), puis une seule requête
		du.dispatchEvent(new Event('input', { bubbles: true }));
		au.dispatchEvent(new Event('input', { bubbles: true }));
		au.dispatchEvent(new Event('change', { bubbles: true }));
	});

	document.addEventListener('input', function (e) {
		if (e.target.matches && e.target.matches('#notes-page [name="du"], #notes-page [name="au"]')) {
			majBouton();
		}
	});
	document.addEventListener('change', function (e) {
		if (e.target.matches && e.target.matches('#notes-page [name="du"], #notes-page [name="au"]')) {
			majBouton();
		}
	});
})();
