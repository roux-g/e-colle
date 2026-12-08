/* Tableau des notes (templates/colleur/note.html) : saisie au clavier dans le tableau. Les
   modifications partent par htmx et sont contrôlées par les vues (colleur/notes.py).
   1. Notes : « a » = Abs, « n » = n.n ; Entrée ou flèche bas = note suivante, flèche haut = note
      précédente (la note quittée est enregistrée) ; Échap = valeur d'origine. Colle prévue (lot 1d) :
      Entrée enregistre les notes de toute la colle
   2. Numéro de semaine : Entrée = envoyer, Échap = annuler
   3. Éditeurs de cellule (élève, groupe) : la liste s'ouvre (sur téléphone, en haut de l'écran),
      Échap ou un clic ailleurs annulent
   4. Formules (KaTeX) après une mise à jour du tableau */
(function () {
	'use strict';

	function champsNotes() {
		return Array.prototype.slice.call(document.querySelectorAll('#notes-tableau input[data-ec-note]'));
	}

	/* ---------- 1 et 2. Saisie au clavier ---------- */

	document.addEventListener('keydown', function (e) {
		var champ = e.target;
		if (!champ.matches) {
			return;
		}
		if (champ.matches('#notes-tableau input[data-ec-note]')) {
			var touche = e.key.toLowerCase();
			if (!e.ctrlKey && !e.altKey && !e.metaKey && (touche === 'a' || touche === 'n')) {
				e.preventDefault();
				champ.value = touche === 'a' ? 'Abs' : 'n.n';
				champ.select();
			} else if (/^\d$/.test(e.key) && champ.value && !/^\d+$/.test(champ.value) && champ.selectionStart === champ.selectionEnd) {
				champ.value = '';  // « Abs » ou « n.n » remplacé par un chiffre
			} else if (e.key === 'Enter' && champ.hasAttribute('data-ec-note-prevue')) {
				// colle prévue : Entrée enregistre les notes de toute la colle (formulaire de la ligne)
				e.preventDefault();
				champ.form.requestSubmit();
			} else if (e.key === 'Enter' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {
				e.preventDefault();
				var liste = champsNotes();
				var voisin = liste[liste.indexOf(champ) + (e.key === 'ArrowUp' ? -1 : 1)];
				if (voisin) {
					voisin.focus();  // la note quittée déclenche « change » : elle est enregistrée
				} else {
					champ.blur();
				}
			} else if (e.key === 'Escape') {
				champ.value = champ.defaultValue;
				champ.blur();
			}
		} else if (champ.matches('#notes-tableau input[data-ec-semaine]')) {
			if (e.key === 'Enter') {
				e.preventDefault();
				champ.blur();
			} else if (e.key === 'Escape') {
				champ.value = champ.defaultValue;
				champ.blur();
			}
		} else if (e.key === 'Escape' && !e.defaultPrevented && champ.closest('#notes-tableau .ec-editeur')) {
			restaurer(champ.closest('td'));
		}
	});

	document.addEventListener('focusin', function (e) {
		if (e.target.matches && e.target.matches('#notes-tableau input[data-ec-note], #notes-tableau input[data-ec-semaine]')) {
			e.target.select();
		}
	});

	/* ---------- 3. Éditeurs de cellule ---------- */

	// contenu d'origine de la cellule, gardé pour pouvoir annuler
	document.addEventListener('htmx:beforeSwap', function (e) {
		var cible = e.detail.target, source = e.detail.requestConfig && e.detail.requestConfig.elt;
		if (cible && cible.tagName === 'TD' && source && source.matches('.ec-editable') && cible.ecOriginal === undefined) {
			cible.ecOriginal = cible.innerHTML;
		}
	});

	function restaurer(td) {
		if (td && td.isConnected && td.ecOriginal !== undefined) {
			td.innerHTML = td.ecOriginal;
			delete td.ecOriginal;
			htmx.process(td);
			var bouton = td.querySelector('.ec-editable');
			if (bouton) {
				bouton.focus();
			}
		}
	}

	document.addEventListener('focusout', function (e) {
		var td = e.target.closest && e.target.closest('#notes-tableau td');
		if (!td || td.ecOriginal === undefined || !e.target.closest('.ec-editeur')) {
			return;
		}
		setTimeout(function () {
			if (td.isConnected && td.querySelector('.ec-editeur') && !td.contains(document.activeElement)
				&& !td.querySelector('.htmx-request')) {
				restaurer(td);
			}
		}, 200);
	});

	document.addEventListener('click', function (e) {
		var annuler = e.target.closest('#notes-tableau [data-ec-annuler]');
		if (annuler) {
			restaurer(annuler.closest('td'));
		}
	});

	htmx.onLoad(function (racine) {
		// éditeur chargé dans une cellule : on ouvre directement sa liste
		var editeur = racine.matches && racine.matches('.ec-editeur') ? racine : racine.querySelector && racine.querySelector('.ec-editeur');
		if (editeur) {
			var select = editeur.querySelector('select[data-ec-liste]');
			if (select) {
				// téléphone : éditeur en haut de l'écran, pour que sa liste tienne au-dessus du clavier
				if (window.matchMedia('(max-width: 767.98px)').matches) {
					ecolle.listeChamp(select).focus({ preventScroll: true });
					editeur.scrollIntoView({ block: 'start' });
				} else {
					ecolle.listeChamp(select).focus();
				}
			}
		}
		var confirmer = racine.querySelector && racine.querySelector('.ec-confirmation-cellule button[type="submit"]');
		if (confirmer) {
			confirmer.focus();
		}
	});

	/* ---------- 4. Formules ---------- */

	document.addEventListener('htmx:afterSettle', function (e) {
		if (window.renderMathInElement && e.detail.target && e.detail.target.isConnected) {
			renderMathInElement(e.detail.target, {
				delimiters: [{ left: '$$', right: '$$', display: true }, { left: '\\[', right: '\\]', display: true },
					{ left: '$', right: '$', display: false }]
			});
		}
	});
})();
