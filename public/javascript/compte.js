/* e-colle — page « Mon compte » (lot 3) : aide visuelle à la saisie du mot de passe, seulement.
   La validation qui compte est celle du serveur (AUTH_PASSWORD_VALIDATORS) ; les règles affichées
   viennent de accueil.forms.regles_mot_de_passe (attributs data-regle et data-min des <li>).
   1. Règles cochées et jauge de solidité pendant la frappe du nouveau mot de passe
   2. Correspondance de la confirmation
   Délégation d'événements : fonctionne aussi après le remplacement de la section par htmx. */
(function () {
	'use strict';

	var PONCTUATION = /[!"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~]/g;
	var NIVEAUX = ['—', 'très faible', 'faible', 'moyenne', 'bonne', 'excellente'];

	function compter(texte, motif) {
		return (texte.match(motif) || []).length;
	}

	/* une règle de accueil.forms.regles_mot_de_passe est-elle respectée ? */
	function regleRespectee(code, minimum, mdp) {
		switch (code) {
			case 'longueur': return mdp.length >= minimum;
			case 'minuscules': return compter(mdp, /[a-z]/g) >= minimum;
			case 'majuscules': return compter(mdp, /[A-Z]/g) >= minimum;
			case 'chiffres': return compter(mdp, /[0-9]/g) >= minimum;
			case 'ponctuation': return compter(mdp, PONCTUATION) >= minimum;
			case 'lettres': return !/^[0-9]*$/.test(mdp);
		}
		return true;
	}

	/* Estimation simple de la solidité (1 à 5) : variété des caractères et longueur, en ne comptant
	   pas les répétitions ni les suites évidentes (aaaa, 1234, abcd, azerty). */
	function solidite(mdp) {
		if (!mdp) {
			return 0;
		}
		var alphabet = 0;
		if (/[a-z]/.test(mdp)) { alphabet += 26; }
		if (/[A-Z]/.test(mdp)) { alphabet += 26; }
		if (/[0-9]/.test(mdp)) { alphabet += 10; }
		if (/[^a-zA-Z0-9]/.test(mdp)) { alphabet += 33; }
		var utiles = 0;
		var minuscule = mdp.toLowerCase();
		for (var i = 0; i < mdp.length; i++) {
			var ecart = i ? minuscule.charCodeAt(i) - minuscule.charCodeAt(i - 1) : 99;
			if (Math.abs(ecart) > 1) {  // ni répétition, ni suite (ab, 21…)
				utiles += 1;
			} else {
				utiles += 0.25;
			}
		}
		if (/azerty|qwerty|motdepasse|password|ecolle/.test(minuscule)) {
			utiles -= 4;
		}
		var bits = Math.max(utiles, 1) * Math.log2(Math.max(alphabet, 2));
		if (bits < 28) { return 1; }
		if (bits < 40) { return 2; }
		if (bits < 55) { return 3; }
		if (bits < 75) { return 4; }
		return 5;
	}

	function majNouveau(champ) {
		var form = champ.closest('form');
		var mdp = champ.value;
		var toutes = true;
		form.querySelectorAll('.ec-regles li[data-regle]').forEach(function (li) {
			var ok = regleRespectee(li.dataset.regle, parseInt(li.dataset.min, 10) || 0, mdp);
			toutes = toutes && ok;
			li.classList.toggle('ec-ok', mdp !== '' && ok);
			li.classList.toggle('ec-manque', mdp !== '' && !ok);
			li.querySelector('.bi').className = 'bi me-1 ' + (mdp === '' ? 'bi-dot' : ok ? 'bi-check-circle' : 'bi-x-circle');
		});
		var niveau = solidite(mdp);
		if (mdp && !toutes) {
			niveau = Math.min(niveau, 1);  // règles du site non respectées : refusé par le serveur
		}
		var jauge = form.querySelector('.ec-solidite');
		jauge.dataset.niveau = niveau;
		jauge.querySelector('.ec-solidite-texte').textContent =
			mdp && !toutes ? 'insuffisante (règles ci-dessous non respectées)' : NIVEAUX[niveau];
	}

	function majConfirmation(form) {
		var nouveau = form.querySelector('[name="new_password1"]').value;
		var confirmation = form.querySelector('[name="new_password2"]').value;
		var zone = form.querySelector('.ec-correspondance');
		if (!confirmation) {
			zone.textContent = '';
			return;
		}
		var ok = nouveau === confirmation;
		zone.className = 'small mb-3 ec-correspondance ' + (ok ? 'text-success-emphasis' : 'text-danger-emphasis');
		zone.innerHTML = '';
		var icone = document.createElement('i');
		icone.className = 'bi me-1 ' + (ok ? 'bi-check-circle' : 'bi-x-circle');
		zone.appendChild(icone);
		zone.appendChild(document.createTextNode(ok ? 'Les deux saisies sont identiques.' : 'Les deux saisies sont différentes.'));
	}

	document.addEventListener('input', function (e) {
		var form = e.target.closest('form[data-ec-motdepasse]');
		if (!form) {
			return;
		}
		if (e.target.name === 'new_password1') {
			majNouveau(e.target);
		}
		if (e.target.name === 'new_password1' || e.target.name === 'new_password2') {
			majConfirmation(form);
		}
	});
})();
