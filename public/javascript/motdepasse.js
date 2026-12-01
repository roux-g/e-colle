function shuffleArray(array) {
  for (let i = array.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const temp = array[i];
    array[i] = array[j];
    array[j] = temp;
  }
}

var csv = false;
var taille = 10;
var min_minuscule = 0;
var min_majuscule = 0;
var min_chiffre = 0;
var min_ponctuation = 0;
var pwdmin = parseInt(document.getElementById("hide1").value);
if (!isNaN(pwdmin)) {
	taille = Math.max(10,pwdmin); 
}
var pwdspec = document.getElementById("hide2").value;
if (pwdspec != "None")
{
	var liste = eval(pwdspec);
	min_minuscule = liste[0];
	min_majuscule = liste[1];
	min_chiffre = liste[2];
	min_ponctuation = liste[3];
}

var listemdp = document.querySelectorAll("input[id$=password]");
var listenom = document.querySelectorAll("input[id$=last_name]");
var listeprenom = document.querySelectorAll("input[id$=first_name]");
var listeidentifiant = document.querySelectorAll("input[id$=username]");
var listeemail = document.querySelectorAll("input[id$=email]");
var listeclasse = document.querySelectorAll("select[id$=classe]");
var listematiere = document.querySelectorAll("select[id$=matiere]");
var matiere = false;
if (listematiere[0]) {
	matiere = true;
}
var titre = document.getElementById('titre');
var td = document.createElement("td");
var lien = document.createElement("a");
lien.innerHTML = "générer mots de passe";
td.appendChild(lien);
lien.href="#";
titre.parentNode.appendChild(td);
var td2 = document.createElement("td");
var lien2 = document.createElement("a");
lien2.innerHTML = "générer identifiants";
td2.appendChild(lien2);
lien2.href="#";
titre.parentNode.appendChild(td2);


function alea()
{
    var texte = [];
    var minuscule = "abcdefghijklmnopqrstuvwxyz"
    var majuscule = "ABCDEFGHIJkLMNOPQRSTUVWXYZ"
    var chiffre = "0123456789"
    var ponctuation = "!\"#$%&'()*+,-./:;<=>?@[\\]_{|}~"
    var possible = minuscule + majuscule + chiffre;
    for( var i=0; i < min_minuscule; i++ ) {
        texte.push(minuscule.charAt(Math.floor(Math.random() * minuscule.length)));
    }
    for( var i=0; i < min_majuscule; i++ ) {
        texte.push(majuscule.charAt(Math.floor(Math.random() * majuscule.length)));
    }
    for( var i=0; i < min_chiffre; i++ ) {
        texte.push(chiffre.charAt(Math.floor(Math.random() * chiffre.length)));
    }
    for( var i=0; i < min_ponctuation; i++ ) {
        texte.push(ponctuation.charAt(Math.floor(Math.random() * ponctuation.length)));
    }
    for( var i=0; i < taille - min_ponctuation - min_majuscule - min_minuscule - min_chiffre; i++ ) {
        texte.push(possible.charAt(Math.floor(Math.random() * possible.length)));
    }
    shuffleArray(texte);
    return texte.join("");
}

function createlien(){
	var td2 = document.createElement("td");
	var lien2 = document.createElement("a");
	lien2.innerHTML = "fichier csv";
	td2.appendChild(lien2);
	lien2.href="#";
	titre.parentNode.appendChild(td2);
	lien2.addEventListener('click',function(){
		createcsv();
	},true)
}

function changeMdp(){
	listemdp = document.querySelectorAll("input[id$=password]");
	for (var i = listemdp.length - 1; i >= 0; i--) {
		listemdp[i].value = alea();
	};
	if (!csv)
	{
		csv = true;
		createlien();
	}
}

function createUsername(){
	// on recrée les listes qui ont pu gagner des éléments
	listenom = document.querySelectorAll("input[id$=last_name]");
	listeprenom = document.querySelectorAll("input[id$=first_name]");
	listeidentifiant = document.querySelectorAll("input[id$=username]");
	for (var i = 0; i < listeidentifiant.length; i++) {
		listeidentifiant[i].value = (listeprenom[i].value.toLowerCase()+"."+listenom[i].value.toLowerCase()).replace(/ /g,"-").replace(/'/g,"");
	}
}

lien.addEventListener('click',function(){
	changeMdp();
},false)

lien2.addEventListener('click',function(){
	createUsername();
},false)

function createcsv(){
	var listemdp = document.querySelectorAll("input[id$=password]");
	var listenom = document.querySelectorAll("input[id$=last_name]");
	var listeprenom = document.querySelectorAll("input[id$=first_name]");
	var listeidentifiant = document.querySelectorAll("input[id$=username]");
	var listeemail = document.querySelectorAll("input[id$=email]");
	var listeclasse = document.querySelectorAll("select[id$=classe]");
	var listematiere = document.querySelectorAll("select[id$=matiere]");
	var a = window.document.createElement('a');
	// CSV lisible par Excel en français, comme les exports du serveur (accueil/exports.py) :
	// UTF-8 avec BOM, « ; », champs entre guillemets si besoin, formules neutralisées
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
	function choisis(select) {
		return Array.prototype.filter.call(select.options, function (o) { return o.selected; })
			.map(function (o) { return o.textContent; }).join('-');
	}
	var innerBlob = ligne(['nom', 'prenom', 'identifiant'].concat(matiere ? ['matieres', 'classes'] : ['classe'], ['email', 'mot de passe']));
	for (var i = 0 ; i < listenom.length; i++) {
		var debut = [listenom[i].value.toUpperCase(), listeprenom[i].value.toLowerCase(), listeidentifiant[i].value];
		var milieu = matiere ? [choisis(listematiere[i]), choisis(listeclasse[i])] : [choisis(listeclasse[i])];
		innerBlob += ligne(debut.concat(milieu, [listeemail[i].value, listemdp[i].value]));
	}
	a.href = window.URL.createObjectURL(new Blob(['﻿' + innerBlob], {type: 'text/csv;charset=utf-8'}));
	a.download = 'identifiants.csv';

	// Append anchor to body.
	document.body.appendChild(a);
	a.click();

	// Remove anchor from body
	document.body.removeChild(a);	
}

