/* Agenda du colleur (templates/colleur/agenda.html) : saisie rapide des notes au clavier. Les
   enregistrements partent par htmx et sont contrôlés par les vues (colleur/agenda.py).
   - « a » = Abs, « n » = n.n, un chiffre remplace « Abs » / « n.n » ;
   - chaque note s'enregistre quand on quitte son champ (ecolle.js section 13) ; dans une colle pas
     encore notée, la première note crée toutes celles de la colle (les autres élèves : n.n) ;
   - Entrée = note suivante de la ligne (ou sortie du champ), Échap = valeur d'origine. */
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
			ecolle.noteModifiee(champ);  // envoyée en quittant le champ
			champ.select();
		} else if (/^\d$/.test(e.key) && champ.value && !/^\d+$/.test(champ.value) && champ.selectionStart === champ.selectionEnd) {
			champ.value = '';
		} else if (e.key === 'Enter') {
			e.preventDefault();
			var ligne = Array.prototype.slice.call(champ.closest('.ec-agenda-notes').querySelectorAll('input[data-ec-note]'));
			var suivant = ligne[ligne.indexOf(champ) + 1];
			if (suivant) {
				suivant.focus();  // le champ quitté déclenche « change » : sa note est enregistrée
			} else {
				champ.blur();
			}
		} else if (e.key === 'Escape') {
			champ.value = champ.defaultValue;
			champ.ecAEnvoyer = false;
			champ.blur();
		}
	});

	document.addEventListener('focusin', function (e) {
		if (e.target.matches && e.target.matches('.ec-agenda input[data-ec-note]')) {
			e.target.select();
		}
	});
})();
