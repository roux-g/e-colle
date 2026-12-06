/* Page « Sauvegardes » de l'administrateur (templates/administrateur/sauvegardes.html,
   restaure_sauvegarde.html) : pendant une opération longue (formulaire data-ec-occupe), le bouton
   affiche un indicateur et les boutons d'envoi sont désactivés pour éviter un second envoi.
   La confirmation (data-ec-confirmer, ecolle.js section 6) passe avant : ce script ne voit que les
   envois confirmés. */
(function () {
	'use strict';
	document.addEventListener('submit', function (e) {
		var formulaire = e.target;
		if (!formulaire.matches || !formulaire.matches('form[data-ec-occupe]') || e.defaultPrevented) {
			return;
		}
		var bouton = e.submitter || formulaire.querySelector('button[type="submit"]');
		// après l'envoi : un bouton désactivé tout de suite ne serait pas transmis
		window.setTimeout(function () {
			if (bouton) {
				bouton.classList.add('htmx-request');
			}
			document.querySelectorAll('form[data-ec-occupe] button[type="submit"]').forEach(function (b) {
				b.disabled = true;
			});
		}, 0);
	});
}());
