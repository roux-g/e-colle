/* e-colle — page des groupes de colle (templates/mixte/groupes.html, mixte/groupes.py)
   1. Case « Groupes différents au second semestre » : envoi immédiat, après confirmation
   2. Glisser-déposer des élèves : sur un groupe (il y est placé), sur un élève d'un autre groupe
      (échange), sur la marge « Élèves sans groupe » (retrait). Le serveur fait le déplacement et
      renvoie la zone des groupes (htmx) ; sans JavaScript, le crayon de chaque carte suffit. */
(function () {
	'use strict';

	/* ---------- 1. Case des semestres ----------
	   Cocher la case envoie son formulaire, qui demande confirmation (data-ec-confirmer, ecolle.js
	   section 6). Si l'on renonce, la case reprend son état. */
	document.querySelectorAll('[data-ec-soumettre]').forEach(function (caseACocher) {
		caseACocher.addEventListener('change', function () {
			caseACocher.form.requestSubmit();
		});
	});
	var fenetre = document.getElementById('ec-confirmation');
	if (fenetre) {
		fenetre.addEventListener('hidden.bs.modal', function () {
			document.querySelectorAll('[data-ec-soumettre]').forEach(function (caseACocher) {
				caseACocher.checked = caseACocher.defaultChecked;
			});
		});
	}

	/* ---------- 2. Glisser-déposer ---------- */
	var glisse = null;   // élément <li data-eleve> déplacé
	var cible = null;    // carte survolée ([data-ec-depot])
	var cibleEleve = null;  // élève survolé dans une autre carte (échange)

	function zone() {
		return document.getElementById('groupes-zone');
	}

	function marquer(carte, eleve) {
		if (cible && cible !== carte) {
			cible.classList.remove('ec-cible');
		}
		if (cibleEleve && cibleEleve !== eleve) {
			cibleEleve.classList.remove('ec-cible-eleve');
		}
		cible = carte;
		cibleEleve = eleve;
		if (cible) {
			cible.classList.add('ec-cible');
		}
		if (cibleEleve) {
			cibleEleve.classList.add('ec-cible-eleve');
		}
	}

	// élève de la carte survolée avec lequel échanger : seulement dans un groupe (pas la marge),
	// pas dans le groupe d'origine
	function eleveVise(evenement, carte) {
		var eleve = evenement.target.closest('[data-eleve]');
		if (!eleve || !carte.dataset.groupe || eleve === glisse || carte.contains(glisse)) {
			return null;
		}
		return eleve;
	}

	document.addEventListener('dragstart', function (e) {
		var eleve = e.target.closest && e.target.closest('#groupes-zone [data-eleve]');
		if (!eleve) {
			return;
		}
		glisse = eleve;
		e.dataTransfer.effectAllowed = 'move';
		e.dataTransfer.setData('text/plain', eleve.dataset.eleve);
		eleve.classList.add('ec-glisse');
		zone().classList.add('ec-glissement');
	});

	document.addEventListener('dragover', function (e) {
		if (!glisse) {
			return;
		}
		var carte = e.target.closest && e.target.closest('#groupes-zone [data-ec-depot]');
		if (!carte) {
			marquer(null, null);
			return;
		}
		e.preventDefault();
		e.dataTransfer.dropEffect = 'move';
		marquer(carte, eleveVise(e, carte));
	});

	function terminer() {
		if (glisse) {
			glisse.classList.remove('ec-glisse');
		}
		marquer(null, null);
		if (zone()) {
			zone().classList.remove('ec-glissement');
		}
		glisse = null;
	}

	document.addEventListener('dragend', terminer);

	document.addEventListener('drop', function (e) {
		if (!glisse) {
			return;
		}
		var carte = e.target.closest && e.target.closest('#groupes-zone [data-ec-depot]');
		if (!carte) {
			return;
		}
		e.preventDefault();
		var eleve = glisse, echange = eleveVise(e, carte);
		terminer();
		if (!echange && carte.contains(eleve)) {
			return;  // déposé là d'où il vient
		}
		var valeurs = { eleve: eleve.dataset.eleve, groupe: carte.dataset.groupe, semestre: zone().dataset.semestre };
		if (echange) {
			valeurs.echange = echange.dataset.eleve;
		}
		eleve.classList.add('ec-en-cours');
		htmx.ajax('POST', zone().dataset.urlPlacer, {
			source: carte, target: '#groupes-zone', swap: 'outerHTML', values: valeurs
		});
	});
})();
