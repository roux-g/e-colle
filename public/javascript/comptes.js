/* e-colle — pages d'ajout et de modification des élèves et des colleurs (administrateur,
   gabarit comptes_formulaire.html). Remplace multiajout.js et motdepasse.js.

   1. Cartes : « Ajouter un élève » copie le modèle vide (<template id="comptes-modele">), la croix
      retire une carte ; les champs sont renumérotés (form-0-…, form-1-…) et TOTAL_FORMS mis à jour.
   2. Identifiants : « prenom.nom » sans accents, dans les champs vides.
   3. Mots de passe : tirés au hasard (crypto.getRandomValues), assez longs et respectant les
      règles du site (réglages PASSWORDMIN et PASSWORDSPEC, transmis par le bloc #regles-mdp).
   4. Fichier des identifiants : CSV lisible par Excel en français (comme accueil/exports.py).
      Les mots de passe ne sont enregistrés que chiffrés : après l'enregistrement, personne ne peut
      plus les lire. Tant que des mots de passe générés n'ont pas été téléchargés, l'envoi du
      formulaire demande donc une confirmation (data-ec-confirmer, ecolle.js section 6).
   5. Élèves : LV1, LV2 et option ne proposent que ce qu'offre la classe choisie, et la case
      « Redoublant » n'apparaît qu'en 2e année (le serveur vérifie de toute façon). */
(function () {
	'use strict';

	var formulaire = document.getElementById('comptes-formulaire');
	if (!formulaire) {
		return;
	}
	var cartes = document.getElementById('comptes-cartes');
	var modele = document.getElementById('comptes-modele');
	var total = formulaire.querySelector('input[name$="-TOTAL_FORMS"]');
	var eleves = formulaire.dataset.ecComptes === 'eleve';

	function lireJson(id) {
		var bloc = document.getElementById(id);
		return bloc ? JSON.parse(bloc.textContent) : null;
	}

	function champ(carte, nom) {
		return carte.querySelector('[name$="-' + nom + '"]');
	}

	function listeCartes() {
		return Array.prototype.slice.call(cartes.querySelectorAll('[data-ec-carte]'));
	}

	/* ---------- 1. Cartes ---------- */
	function renumeroter() {
		listeCartes().forEach(function (carte, i) {
			carte.querySelectorAll('[name], [id], [for], [aria-describedby]').forEach(function (el) {
				['name', 'id', 'for', 'aria-describedby'].forEach(function (attr) {
					var valeur = el.getAttribute(attr);
					if (valeur) {
						el.setAttribute(attr, valeur.replace(/form-(\d+|__prefix__)-/g, 'form-' + i + '-'));
					}
				});
			});
			var numero = carte.querySelector('[data-ec-numero]');
			if (numero) {
				numero.textContent = i + 1;
			}
		});
		total.value = listeCartes().length;
		var seule = listeCartes().length < 2;
		cartes.querySelectorAll('[data-ec-retirer-compte]').forEach(function (bouton) { bouton.hidden = seule; });
	}

	var ajouter = formulaire.querySelector('[data-ec-ajouter-compte]');
	if (ajouter && modele) {
		ajouter.addEventListener('click', function () {
			var copie = modele.content.firstElementChild.cloneNode(true);
			// la nouvelle carte reprend la classe (élèves) de la précédente
			var precedente = listeCartes().pop();
			cartes.appendChild(copie);
			renumeroter();
			if (precedente) {
				['classe', 'etablissement', 'grade'].forEach(function (nom) {
					var source = champ(precedente, nom), cible = champ(copie, nom);
					if (source && cible) {
						cible.value = source.value;
					}
				});
			}
			if (window.htmx) {
				htmx.process(copie);
			}
			copie.dispatchEvent(new CustomEvent('htmx:load', { bubbles: true }));  // widgets (ecolle.js)
			majClasse(copie);
			champ(copie, 'last_name').focus();
			copie.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
		});
	}
	cartes.addEventListener('click', function (e) {
		var bouton = e.target.closest('[data-ec-retirer-compte]');
		if (bouton && listeCartes().length > 1) {
			bouton.closest('[data-ec-carte]').remove();
			renumeroter();
		}
	});
	if (modele) {
		renumeroter();
	}

	/* ---------- 2. Identifiants ---------- */
	function sansAccents(texte) {
		return texte.normalize('NFD').replace(/[̀-ͯ]/g, '');
	}
	function identifiant(prenom, nom) {
		return sansAccents((prenom.trim() + '.' + nom.trim()).toLowerCase())
			.replace(/\s+/g, '-').replace(/[^a-z0-9.@+_-]/g, '');
	}
	var boutonIdentifiants = document.querySelector('[data-ec-generer-identifiants]');
	if (boutonIdentifiants) {
		boutonIdentifiants.addEventListener('click', function () {
			var remplis = 0, incomplets = 0;
			listeCartes().forEach(function (carte) {
				var champId = champ(carte, 'username');
				if (champId.value.trim()) {
					return;
				}
				var prenom = champ(carte, 'first_name').value, nom = champ(carte, 'last_name').value;
				if (!prenom.trim() || !nom.trim()) {
					incomplets++;
					return;
				}
				champId.value = identifiant(prenom, nom);
				remplis++;
			});
			window.ecolle.notifier(remplis ? remplis + ' identifiant' + (remplis > 1 ? 's' : '') + ' créé' + (remplis > 1 ? 's' : '') + '.'
				: 'Aucun identifiant vide à remplir.', remplis ? 'succes' : 'info');
			if (incomplets) {
				window.ecolle.notifier(incomplets + ' carte' + (incomplets > 1 ? 's' : '') + ' sans nom ou prénom : identifiant non créé.', 'alerte');
			}
		});
	}

	/* ---------- 3. Mots de passe ---------- */
	var regles = lireJson('regles-mdp') || { longueur: 10, spec: null };
	function tirage(alphabet) {
		var nombre = new Uint32Array(1);
		window.crypto.getRandomValues(nombre);
		return alphabet.charAt(nombre[0] % alphabet.length);
	}
	function motDePasse() {
		var minuscules = 'abcdefghijkmnopqrstuvwxyz', majuscules = 'ABCDEFGHJKLMNPQRSTUVWXYZ', chiffres = '23456789';
		var ponctuation = '!#$%&*+-.:=?@_';
		var spec = regles.spec || [0, 0, 0, 0];
		var lettres = [];
		[[minuscules, spec[0]], [majuscules, spec[1]], [chiffres, spec[2]], [ponctuation, spec[3]]].forEach(function (paire) {
			for (var i = 0; i < paire[1]; i++) {
				lettres.push(tirage(paire[0]));
			}
		});
		var tous = minuscules + majuscules + chiffres;
		while (lettres.length < Math.max(12, regles.longueur)) {
			lettres.push(tirage(tous));
		}
		for (var i = lettres.length - 1; i > 0; i--) {  // mélange
			var nombre = new Uint32Array(1);
			window.crypto.getRandomValues(nombre);
			var j = nombre[0] % (i + 1), x = lettres[i];
			lettres[i] = lettres[j];
			lettres[j] = x;
		}
		return lettres.join('');
	}
	var boutonMdp = document.querySelector('[data-ec-generer-mdp]');
	if (boutonMdp) {
		boutonMdp.addEventListener('click', function () {
			var cartesListe = listeCartes();
			cartesListe.forEach(function (carte) { champ(carte, 'password').value = motDePasse(); });
			formulaire.dataset.ecConfirmer = "Les mots de passe générés n'ont pas été téléchargés : après l'enregistrement, "
				+ 'ils ne pourront plus être consultés. Enregistrer quand même ?';
			formulaire.dataset.ecConfirmerBouton = 'Enregistrer quand même';
			window.ecolle.notifier(cartesListe.length + ' mot' + (cartesListe.length > 1 ? 's' : '') + ' de passe généré'
				+ (cartesListe.length > 1 ? 's' : '') + ' : pensez à télécharger le fichier des identifiants avant d\'enregistrer.', 'info');
		});
	}

	/* ---------- 4. Fichier des identifiants ---------- */
	function cellule(valeur) {
		var texte = String(valeur).replace(/\s+/g, ' ').trim();
		if (/^[=+\-@]/.test(texte)) {
			texte = "'" + texte;
		}
		return /[";]/.test(texte) ? '"' + texte.replace(/"/g, '""') + '"' : texte;
	}
	function ligne(valeurs) {
		return valeurs.map(cellule).join(';') + '\r\n';
	}
	function texteChoix(carte, nom) {
		var liste = champ(carte, nom);
		if (liste && liste.tagName === 'SELECT') {
			return liste.selectedOptions.length ? liste.selectedOptions[0].textContent : '';
		}
		// menu de cases (colleurs : matières, classes)
		return Array.prototype.filter.call(carte.querySelectorAll('input[type="checkbox"][name$="-' + nom + '"]'), function (c) { return c.checked; })
			.map(function (c) { return c.closest('label').textContent.replace(/\s+/g, ' ').trim(); }).join(' - ');
	}
	var boutonFichier = document.querySelector('[data-ec-telecharger]');
	if (boutonFichier) {
		boutonFichier.addEventListener('click', function () {
			var contenu = ligne(['Nom', 'Prénom', 'Identifiant'].concat(eleves ? ['Classe'] : ['Matières', 'Classes'], ['Adresse électronique', 'Mot de passe']));
			listeCartes().forEach(function (carte) {
				var debut = [champ(carte, 'last_name').value.toUpperCase(), champ(carte, 'first_name').value, champ(carte, 'username').value];
				var milieu = eleves ? [texteChoix(carte, 'classe')] : [texteChoix(carte, 'matiere'), texteChoix(carte, 'classe')];
				contenu += ligne(debut.concat(milieu, [champ(carte, 'email').value, champ(carte, 'password').value]));
			});
			var lien = document.createElement('a');
			lien.href = URL.createObjectURL(new Blob(['﻿' + contenu], { type: 'text/csv;charset=utf-8' }));
			lien.download = 'identifiants.csv';
			delete formulaire.dataset.ecConfirmer;
			delete formulaire.dataset.ecConfirmerBouton;
			document.body.appendChild(lien);
			lien.click();
			lien.remove();
		});
	}

	/* ---------- 5. Élèves : langues, option et redoublant selon la classe ---------- */
	var classes = lireJson('classes-matieres') || {};
	function majClasse(carte) {
		var liste = champ(carte, 'classe');
		if (!eleves || !liste) {
			return;
		}
		var infos = classes[liste.value];
		[['lv1', 'matieres'], ['lv2', 'matieres'], ['option', 'options']].forEach(function (paire) {
			var select = champ(carte, paire[0]);
			if (!select) {
				return;
			}
			Array.prototype.forEach.call(select.options, function (option) {
				var permise = !option.value || !infos || infos[paire[1]].indexOf(Number(option.value)) !== -1;
				option.hidden = !permise;
				option.disabled = !permise;
			});
			if (select.selectedOptions.length && select.selectedOptions[0].disabled) {
				select.value = '';
			}
		});
		var redoublant = carte.querySelector('[data-ec-redoublant]');
		if (redoublant && infos) {
			redoublant.classList.toggle('d-none', infos.annee !== 2);  // d-flex : l'attribut hidden ne suffit pas
		}
	}
	listeCartes().forEach(majClasse);
	cartes.addEventListener('change', function (e) {
		if (e.target.matches('[name$="-classe"]')) {
			majClasse(e.target.closest('[data-ec-carte]'));
		}
	});
})();
