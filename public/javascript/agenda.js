/* Agenda du colleur (templates/colleur/agenda.html) : saisie rapide des notes au clavier. Les
   enregistrements partent par htmx et sont contrôlés par les vues (colleur/agenda.py).
   - « a » = Abs, « n » = n.n, un chiffre remplace « Abs » / « n.n » ;
   - colle pas encore notée : Entrée enregistre les notes de la ligne (champ vide = n.n) ;
   - note déjà saisie : Entrée enregistre la modification, Échap la retire. */
(function () {
	'use strict';

	document.addEventListener('keydown', function (e) {
		var champ = e.target;
		if (!champ.matches || !champ.matches('.ec-agenda input[data-ec-note]')) {
			return;
		}
		var touche = e.key.toLowerCase();
		if (!e.ctrlKey && !e.altKey && !e.metaKey && (touche === 'a' || touche === 'n')) {
			e.preventDefault();
			champ.value = touche === 'a' ? 'Abs' : 'n.n';
			champ.select();
		} else if (/^\d$/.test(e.key) && champ.value && !/^\d+$/.test(champ.value) && champ.selectionStart === champ.selectionEnd) {
			champ.value = '';
		} else if (champ.hasAttribute('data-ec-note-seule')) {
			// note déjà saisie : petit formulaire envoyé à sa modification (hx-trigger="change")
			if (e.key === 'Enter') {
				e.preventDefault();
				champ.blur();
			} else if (e.key === 'Escape') {
				champ.value = champ.defaultValue;
				champ.blur();
			}
		}
	});

	document.addEventListener('focusin', function (e) {
		if (e.target.matches && e.target.matches('.ec-agenda input[data-ec-note]')) {
			e.target.select();
		}
	});
})();
