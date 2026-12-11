/* Déclaration d'une colle (templates/colleur/declaration.html) : comportements de saisie seulement ;
   les contrôles et l'enregistrement sont faits par la vue (colleur/declaration.py).
   1. Compteurs ▲▼ et flèches du clavier (jour, heure, minutes par quarts d'heure, note) ; celui de
      la semaine est le sélecteur commun (ecolle.js, section 8 : flèches et dates affichées)
   2. Semaine : « Semaine en cours », calendrier (semaine et jour), changement de semestre
   3. Groupe -> élèves ; changer un élève vide le groupe ; groupe (ou élève, colle individuelle :
      pas de groupe, un seul élève) prévu au colloscope
   4. Notes : touches « n » (non noté) et « a » (absent), boutons n.n / Abs
   5. Colle rattrapée, Ctrl+Entrée, initialisation */
(function () {
	'use strict';

	var donnees = JSON.parse(document.getElementById('declaration-donnees').textContent);
	var NB_ELEVES = 3;  // blocs élèves affichés : recomptés à l'initialisation (1 pour une colle individuelle)
	var suggestionAppliquee = false;  // élèves remplis d'après le colloscope, pas encore retouchés
	var semestreAffiche = null;

	function formulaire() {
		return document.getElementById('declaration');
	}
	function champ(nom) {
		return formulaire().elements[nom];
	}
	function selectEleve(i) {
		return champ('eleves-' + i + '-eleve');
	}
	function entier(valeur) {
		return /^\s*\d+\s*$/.test(valeur || '') ? parseInt(valeur, 10) : null;
	}
	function noteParDefaut() {
		var n = donnees.note_par_defaut;
		return typeof n === 'number' && n >= 0 && n <= 20 ? n : 10;
	}
	function deuxChiffres(n) {
		return (n < 10 ? '0' : '') + n;
	}

	/* ---------- 1. Compteurs ---------- */

	function semaineDe(numero) {
		return donnees.semaines.find(function (s) { return s.numero === numero; }) || null;
	}

	function avancer(compteur, sens) {
		var type = compteur.dataset.ecCompteur;
		var entree = compteur.querySelector('input, select');
		var n = entier(entree.value);
		if (type === 'jour') {
			entree.selectedIndex = (entree.selectedIndex + sens + entree.options.length) % entree.options.length;
		} else if (type === 'heures') {
			entree.value = Math.min(23, Math.max(0, (n === null ? 14 : n + sens)));
		} else if (type === 'minutes') {
			var heures = champ('heures');
			var m = n === null ? 0 : n;
			m = sens > 0 ? (Math.floor(m / 15) + 1) * 15 : (Math.ceil(m / 15) - 1) * 15;
			var h = entier(heures.value);
			if (m >= 60 || m < 0) {  // retenue sur l'heure
				if (h !== null) {
					h = Math.min(23, Math.max(0, h + (m >= 60 ? 1 : -1)));
					heures.value = h;
				}
				m = (m + 60) % 60;
			}
			entree.value = deuxChiffres(m);
		} else if (type === 'note') {
			// champ vide : note par défaut, réglée dans les paramètres du tableau des notes
			entree.value = n === null ? noteParDefaut() : Math.min(20, Math.max(0, n + sens));
		}
		entree.dispatchEvent(new Event('change', { bubbles: true }));
	}

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('#declaration .ec-compteur-bouton');
		if (bouton && !bouton.closest('.ec-semaine')) {
			avancer(bouton.closest('[data-ec-compteur]'), Number(bouton.dataset.pas));
		}
	});
	document.addEventListener('keydown', function (e) {
		var entree = e.target;
		if (!entree.closest || !entree.closest('#declaration')) {
			return;
		}
		var compteur = entree.closest('[data-ec-compteur]');
		if (compteur && entree.tagName === 'INPUT' && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
			if (compteur.closest('.ec-semaine')) {
				return;  // sélecteur de semaine commun (ecolle.js)
			}
			// comme les boutons : pour l'horaire, la flèche du bas fait avancer le temps ;
			// pour une note, la flèche du haut augmente la note
			e.preventDefault();
			var bas = e.key === 'ArrowDown' ? 1 : -1;
			avancer(compteur, compteur.dataset.ecCompteur === 'note' ? -bas : bas);
		} else if (compteur && compteur.dataset.ecCompteur === 'note' && !e.ctrlKey && !e.altKey && !e.metaKey) {
			saisieNote(e, entree);
		} else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
			e.preventDefault();
			formulaire().requestSubmit(formulaire().querySelector('[data-ec-enregistrer]'));
		}
	});

	/* ---------- 2. Semaine ---------- */

	function semestre(semaine) {
		return donnees.semestre2 !== null && semaine && semaine.numero >= donnees.semestre2 ? '2' : '1';
	}

	function majSemaine() {
		var semaine = semaineDe(entier(champ('semaine').value));
		var nouveau = semestre(semaine);
		if (semestreAffiche !== null && nouveau !== semestreAffiche) {
			changerSemestre(nouveau);
		}
		semestreAffiche = nouveau;
	}

	function groupes() {
		return donnees.groupes[semestreAffiche || '1'] || [];
	}

	function changerSemestre(numero) {
		// libellés et élèves des groupes du nouveau semestre (classes qui changent de groupes)
		var select = champ('groupe');
		if (!select) {
			return;  // colle individuelle ou classe sans groupes de colle
		}
		var valeur = select.value;
		var liste = donnees.groupes[numero] || [];
		select.textContent = '';
		select.appendChild(new Option('', ''));
		liste.forEach(function (g) {
			select.appendChild(new Option(g.libelle, String(g.id)));
		});
		select.value = liste.some(function (g) { return String(g.id) === valeur; }) ? valeur : '';
		ecolle.listeMaj(select);
	}

	document.addEventListener('click', function (e) {
		if (e.target.closest('#declaration [data-ec-semaine-courante]')) {
			if (donnees.semaineCourante) {
				ecolle.changerSemaine(champ('semaine'), donnees.semaineCourante);  // « change » -> horaireChange
			}
		}
		var calendrier = e.target.closest('#declaration [data-ec-calendrier]');
		if (calendrier) {
			var champDate = calendrier.parentNode.querySelector('.ec-calendrier-champ');
			var semaine = semaineDe(entier(champ('semaine').value));
			if (semaine) {
				var d = new Date(semaine.lundi + 'T12:00:00');
				d.setDate(d.getDate() + Number(champ('jour').value || 0));
				champDate.value = d.toISOString().slice(0, 10);
			}
			try {
				champDate.showPicker();
			} catch (erreur) {
				champDate.focus();
				champDate.click();
			}
		}
	});

	document.addEventListener('change', function (e) {
		if (e.target.matches('#declaration .ec-calendrier-champ') && e.target.value) {
			dateChoisie(e.target.value);
		}
	});

	function dateChoisie(iso) {
		var d = new Date(iso + 'T12:00:00');
		var jour = (d.getDay() + 6) % 7;  // lundi = 0
		var texte = d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
		if (jour === 6) {
			ecolle.notifier('Pas de colle le dimanche (' + texte + ').', 'alerte');
			return;
		}
		var semaine = donnees.semaines.find(function (s) {
			var ecart = (d - new Date(s.lundi + 'T12:00:00')) / 86400000;
			return ecart >= 0 && ecart < 7;
		});
		if (!semaine) {
			ecolle.notifier("Aucune semaine de colle ne contient le " + texte + '.', 'alerte');
			return;
		}
		champ('jour').value = String(jour);
		ecolle.changerSemaine(champ('semaine'), semaine.numero);  // « change » -> horaireChange
	}

	/* ---------- 3. Groupe et élèves ---------- */

	function elevesDuGroupe(id) {
		var groupe = groupes().find(function (g) { return String(g.id) === String(id); });
		return groupe ? groupe.eleves : [];
	}

	function remplirEleves(ids) {
		for (var i = 0; i < NB_ELEVES; i++) {
			var select = selectEleve(i);
			select.value = i < ids.length ? String(ids[i]) : '';
			ecolle.listeMaj(select);
		}
	}

	function afficherSuggestion(visible) {
		var aide = document.getElementById('colloscope-suggestion');
		if (aide) {  // absente si la classe n'a pas de groupes de colle
			aide.hidden = !visible;
		}
	}

	function eleveConnu(id) {
		return Array.prototype.some.call(selectEleve(0).options, function (o) { return o.value === String(id); });
	}

	// colle individuelle : l'élève prévu au colloscope, s'il n'a pas été remplacé à la main
	function suggererEleve(id) {
		if (!suggestionAppliquee && !elevesVides()) {
			return;
		}
		if (id && eleveConnu(id)) {
			remplirEleves([id]);
			suggestionAppliquee = true;
			afficherSuggestion(true);
		} else if (suggestionAppliquee) {
			remplirEleves([]);
			suggestionAppliquee = false;
			afficherSuggestion(false);
		}
	}

	function elevesVides() {
		for (var i = 0; i < NB_ELEVES; i++) {
			if (selectEleve(i).value) {
				return false;
			}
		}
		return true;
	}

	// groupe prévu au colloscope pour l'horaire affiché, s'il n'a pas été remplacé à la main
	function suggerer() {
		var h = entier(champ('heures').value), m = entier(champ('minutes').value) || 0;
		var cle = [entier(champ('semaine').value), champ('jour').value, h === null ? '' : h * 60 + m].join('-');
		var id = h === null ? null : donnees.colloscope[cle];
		if (donnees.individuelle) {
			suggererEleve(id);
			return;
		}
		if (!champ('groupe')) {
			return;  // classe sans groupes de colle
		}
		var libre = suggestionAppliquee || (!champ('groupe').value && elevesVides());
		if (!libre) {
			return;
		}
		if (id && elevesDuGroupe(id).length) {
			champ('groupe').value = String(id);
			ecolle.listeMaj(champ('groupe'));
			remplirEleves(elevesDuGroupe(id));
			suggestionAppliquee = true;
			afficherSuggestion(true);
		} else if (suggestionAppliquee) {
			champ('groupe').value = '';
			ecolle.listeMaj(champ('groupe'));
			remplirEleves([]);
			suggestionAppliquee = false;
			afficherSuggestion(false);
		}
	}

	// minutes : seulement 00, 15, 30 ou 45 (arrondi au quart d'heure le plus proche, comme le
	// fait aussi le serveur ; 53 devient 00 de l'heure suivante)
	function arrondirMinutes() {
		var minutes = champ('minutes'), heures = champ('heures');
		var m = entier(minutes.value);
		if (m === null) {
			minutes.value = minutes.value.trim() === '' ? '00' : minutes.value;
			return;
		}
		var q = Math.round(Math.min(m, 59) / 15) * 15;
		var h = entier(heures.value);
		if (q === 60) {
			if (h !== null && h < 23) {
				heures.value = h + 1;
				q = 0;
			} else {
				q = 45;
			}
		}
		minutes.value = deuxChiffres(q);
	}

	function horaireChange() {
		majSemaine();
		suggerer();
	}

	document.addEventListener('change', function (e) {
		var cible = e.target;
		if (!cible.closest('#declaration')) {
			return;
		}
		if (cible.name === 'semaine' || cible.name === 'jour' || cible.name === 'heures' || cible.name === 'minutes') {
			if (cible.name === 'minutes') {
				arrondirMinutes();
			}
			horaireChange();
		} else if (cible.name === 'groupe') {
			suggestionAppliquee = false;
			afficherSuggestion(false);
			if (cible.value) {
				remplirEleves(elevesDuGroupe(cible.value));
			}
		} else if (/^eleves-\d-eleve$/.test(cible.name)) {
			// un élève remplacé à la main : ce n'est plus le groupe choisi
			suggestionAppliquee = false;
			afficherSuggestion(false);
			var groupe = champ('groupe');
			if (groupe && groupe.value) {
				var attendus = elevesDuGroupe(groupe.value).map(String);
				var choisis = [];
				for (var i = 0; i < NB_ELEVES; i++) {
					if (selectEleve(i).value) {
						choisis.push(selectEleve(i).value);
					}
				}
				var identiques = attendus.length === choisis.length && attendus.every(function (x) { return choisis.indexOf(x) !== -1; });
				if (!identiques) {
					groupe.value = '';
					ecolle.listeMaj(groupe);
				}
			}
		} else if (cible.name === 'rattrapee') {
			document.getElementById('bloc-rattrapage').classList.toggle('ec-replie', !cible.checked);
		}
	});

	/* ---------- 4. Notes ---------- */

	function saisieNote(e, entree) {
		var touche = e.key.toLowerCase();
		if (touche === 'a' || touche === 'n') {
			e.preventDefault();
			entree.value = touche === 'a' ? 'Abs' : 'n.n';
			entree.select();
		} else if (/^\d$/.test(e.key) && entier(entree.value) === null && entree.value !== '') {
			entree.value = '';  // « Abs » ou « n.n » remplacé par un chiffre
		}
	}

	document.addEventListener('click', function (e) {
		var bouton = e.target.closest('#declaration [data-ec-note]');
		if (bouton) {
			var entree = bouton.closest('.ec-note').querySelector('input');
			entree.value = bouton.dataset.ecNote;
			entree.focus();
		}
	});
	document.addEventListener('focusin', function (e) {
		if (e.target.matches('#declaration [data-ec-compteur] input')) {
			e.target.select();
		}
	});

	/* ---------- 5. Initialisation (page, puis formulaire renvoyé par htmx avec ses erreurs) ---------- */

	function initialiser() {
		NB_ELEVES = formulaire().querySelectorAll('[data-ec-eleve]').length;
		semestreAffiche = null;
		majSemaine();
		suggestionAppliquee = formulaire().dataset.suggestion === '1';
		var premiere = formulaire().querySelector('.is-invalid');
		var alerte = formulaire().querySelector('.alert-danger');
		if (alerte) {  // erreur d'ensemble (créneau complet, élève déjà noté…) : en tête du formulaire
			alerte.tabIndex = -1;
			alerte.focus();
			alerte.scrollIntoView({ block: 'center' });
		} else if (premiere) {
			var cible = premiere.matches('select[data-ec-liste]') ? ecolle.listeChamp(premiere) : premiere;
			if (cible !== premiere) {
				cible.dataset.ecSansOuvrir = '1';
			}
			cible.focus();
		} else if (!formulaire().querySelector('input[name="eleves-0-id"]').value) {
			// nouvelle colle : on commence par le groupe (colle individuelle : l'élève), ou par la
			// première note si les élèves sont là
			if (elevesVides()) {
				var groupe = ecolle.listeChamp(champ('groupe') || selectEleve(0));
				groupe.dataset.ecSansOuvrir = '1';  // sans dérouler la liste tout de suite
				groupe.focus();
			} else {
				champ('eleves-0-note').focus();
			}
		}
	}

	htmx.onLoad(function (racine) {
		if (racine.id === 'declaration' || racine.querySelector('#declaration')) {
			initialiser();
		}
	});
})();
