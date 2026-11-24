/* e-colle — éditeur de texte riche (Quill) pour les zones <textarea data-editeur="simple|complete">.
   La zone de texte d'origine est masquée et reçoit le HTML produit par l'éditeur à chaque
   modification et à l'envoi du formulaire. Sans JavaScript, la zone de texte reste utilisable. */
(function () {
	'use strict';
	if (typeof Quill === 'undefined') {
		return;
	}

	var BARRES = {
		simple: [
			['bold', 'italic', 'underline', 'strike'],
			[{ list: 'ordered' }, { list: 'bullet' }, { indent: '-1' }, { indent: '+1' }],
			[{ align: [] }],
			['link', 'blockquote'],
			['clean']
		],
		complete: [
			[{ header: [2, 3, false] }],
			['bold', 'italic', 'underline', 'strike'],
			[{ script: 'sub' }, { script: 'super' }],
			[{ color: [] }, { background: [] }],
			[{ list: 'ordered' }, { list: 'bullet' }, { indent: '-1' }, { indent: '+1' }],
			[{ align: [] }],
			['link', 'blockquote'],
			['clean']
		]
	};

	/* alignement en style (text-align) plutôt qu'en classes propres à Quill,
	   pour que le HTML enregistré s'affiche correctement en dehors de l'éditeur */
	Quill.register(Quill.import('attributors/style/align'), true);

	/* infobulles des boutons, en français */
	var TITRES = {
		bold: 'Gras', italic: 'Italique', underline: 'Souligné', strike: 'Barré',
		link: 'Lien', blockquote: 'Citation', clean: 'Effacer la mise en forme',
		'list:ordered': 'Liste numérotée', 'list:bullet': 'Liste à puces',
		'indent:-1': 'Diminuer le retrait', 'indent:+1': 'Augmenter le retrait',
		'script:sub': 'Indice', 'script:super': 'Exposant',
		align: 'Alignement', color: 'Couleur du texte', background: 'Couleur de fond', header: 'Titre'
	};

	function html(quill) {
		if (quill.getText().trim() === '' && !quill.root.querySelector('img, hr')) {
			return '';
		}
		/* getSemanticHTML produit de vraies listes <ul>/<ol> ; on remplace les espaces
		   insécables qu'il insère partout par des espaces ordinaires */
		return quill.getSemanticHTML().replace(/&nbsp;/g, ' ');
	}

	function initialiser() {
	document.querySelectorAll('textarea[data-editeur]').forEach(function (zoneTexte) {
		var conteneur = document.createElement('div');
		conteneur.className = 'ec-editeur';
		var zone = document.createElement('div');
		conteneur.appendChild(zone);
		zoneTexte.insertAdjacentElement('afterend', conteneur);
		zoneTexte.hidden = true;
		zoneTexte.removeAttribute('required');

		var quill = new Quill(zone, {
			theme: 'snow',
			placeholder: zoneTexte.getAttribute('placeholder') || 'Votre texte…',
			modules: { toolbar: BARRES[zoneTexte.dataset.editeur] || BARRES.simple }
		});
		if (zoneTexte.value.trim() !== '') {
			/* le HTML initial a déjà été nettoyé côté serveur (EditeurRiche.format_value) */
			quill.clipboard.dangerouslyPasteHTML(zoneTexte.value, 'silent');
			quill.setSelection(null);
		}

		var barre = conteneur.querySelector('.ql-toolbar');
		barre.querySelectorAll('button, .ql-picker').forEach(function (bouton) {
			var format = (bouton.className.match(/ql-([a-z]+)/) || [])[1];
			var cle = bouton.value ? format + ':' + bouton.value : format;
			var titre = TITRES[cle] || TITRES[format];
			if (titre) {
				bouton.setAttribute('title', titre);
				if (bouton.tagName === 'BUTTON') {
					bouton.setAttribute('aria-label', titre);
				}
			}
		});

		function synchroniser() {
			zoneTexte.value = html(quill);
		}
		quill.on('text-change', synchroniser);
		if (zoneTexte.form) {
			zoneTexte.form.addEventListener('submit', synchroniser);
		}
		synchroniser();
	});
	}

	/* les gabarits incluent souvent {{ form.media }} avant le formulaire : on attend la page complète */
	if (document.readyState === 'loading') {
		document.addEventListener('DOMContentLoaded', initialiser);
	} else {
		initialiser();
	}
})();
