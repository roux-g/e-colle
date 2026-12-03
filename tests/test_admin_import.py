"""Ajout et modification des élèves et des colleurs, import CSV / Excel avec aperçu (lot 5c :
administrateur/forms.py EleveForm / ColleurForm, administrateur/importation.py)."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accueil.models import Classe, Colleur, Eleve, Groupe, Matiere, User

from .outils import ADMIN, TestAvecDonnees

MDP = "Un-mot-de-passe-2026"


def gestion(prefixe, formulaires, initial=0):
    """Données d'un ensemble de formulaires (formset) : management_form + champs numérotés."""
    donnees = {"form-TOTAL_FORMS": len(formulaires), "form-INITIAL_FORMS": initial,
               "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000}
    for i, champs in enumerate(formulaires):
        for cle, valeur in champs.items():
            donnees["form-{}-{}".format(i, cle)] = valeur
    return donnees


class AjoutModificationTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ADMIN)
        self.mpsi, self.mpetoile = Classe.objects.get(nom="MPSI"), Classe.objects.get(nom="MP*")

    def eleve(self, **champs):
        donnees = {"last_name": "Dupré", "first_name": "Anne", "username": "anne.dupre", "password": MDP,
                   "email": "", "classe": self.mpsi.pk}
        donnees.update(champs)
        return donnees

    def test_page_ajout(self):
        contenu = self.client.get(reverse("ajout_eleve")).content.decode()
        for texte in ("comptes.js", 'id="comptes-modele"', "form-__prefix__-last_name", "data-ec-generer-mdp",
                      'id="regles-mdp"', 'id="classes-matieres"', 'type="date"'):
            self.assertIn(texte, contenu)
        for ancien in ("motdepasse.js", "multiajout.js", "tableausimple", "eval("):
            self.assertNotIn(ancien, contenu)

    def test_ajout_eleves(self):
        reponse = self.client.post(reverse("ajout_eleve"), gestion("form", [
            self.eleve(), self.eleve(last_name="Martin", first_name="Zoé", username="zoe.martin", classe=self.mpetoile.pk,
                                     cube="on", ddn="2008-03-04", ine="123456789AB")]))
        self.assertRedirects(reponse, reverse("gestion_eleve"), fetch_redirect_response=False)
        anne = Eleve.objects.get(user__username="anne.dupre")
        self.assertEqual((anne.user.last_name, anne.user.first_name, anne.classe), ("dupré", "anne", self.mpsi))
        self.assertTrue(anne.user.check_password(MDP))
        zoe = Eleve.objects.get(user__username="zoe.martin")
        self.assertEqual((zoe.cube, str(zoe.ddn), zoe.ine), (True, "2008-03-04", "123456789AB"))
        self.assertIn("2 élèves ajoutés", self.client.get(reverse("gestion_eleve")).content.decode())

    def test_ajout_refuse(self):
        # mot de passe trop faible (il n'était pas vérifié auparavant), identifiant en double, déjà pris
        reponse = self.client.post(reverse("ajout_eleve"), gestion("form", [self.eleve(password="abc")]))
        self.assertContains(reponse, "is-invalid")
        self.assertContains(reponse, "trop court")
        reponse = self.client.post(reverse("ajout_eleve"), gestion("form", [self.eleve(), self.eleve(last_name="Autre")]))
        self.assertContains(reponse, "Le même identifiant est donné à plusieurs personnes : anne.dupre.")
        reponse = self.client.post(reverse("ajout_eleve"), gestion("form", [self.eleve(username="p.martin")]))
        self.assertContains(reponse, "Cet identifiant est déjà pris.")
        # langue absente de la classe, mot de passe obligatoire à l'ajout, INE mal formé
        espagnol = Matiere.objects.create(nom="espagnol", lv=1, temps=20, nomcomplet="Espagnol")
        reponse = self.client.post(reverse("ajout_eleve"), gestion("form", [self.eleve(lv1=espagnol.pk, password="", ine="12")]))
        self.assertContains(reponse, "Cette langue n&#x27;est pas enseignée en MPSI.")
        self.assertContains(reponse, "Ce champ est obligatoire.")
        self.assertContains(reponse, "Le numéro INE comporte 11 caractères.")
        self.assertFalse(User.objects.filter(username="anne.dupre").exists())

    def test_modification_eleve(self):
        eleve = Eleve.objects.filter(classe=self.mpsi).exclude(groupe=None).select_related("user", "groupe").first()
        ancien_hash = eleve.user.password
        url = reverse("modif_eleve", args=(str(eleve.pk),))
        contenu = self.client.get(url).content.decode()
        self.assertIn('value="{}"'.format(eleve.user.username), contenu)
        self.assertIn("Laisser vide pour ne pas le changer.", contenu)
        reponse = self.client.post(url, gestion("form", [{
            "last_name": eleve.user.last_name, "first_name": eleve.user.first_name, "username": eleve.user.username,
            "password": "", "email": "nouvelle@exemple.fr", "classe": self.mpetoile.pk}], initial=1))
        self.assertRedirects(reponse, reverse("gestion_eleve"), fetch_redirect_response=False)
        eleve.refresh_from_db()
        eleve.user.refresh_from_db()
        self.assertEqual((eleve.classe, eleve.groupe, eleve.user.email), (self.mpetoile, None, "nouvelle@exemple.fr"))
        self.assertEqual(eleve.user.password, ancien_hash)  # mot de passe inchangé
        self.assertEqual(self.client.get(reverse("modif_eleve", args=("99999",))).status_code, 404)

    def test_modification_colleur(self):
        martin = Colleur.objects.get(user__username="p.martin")
        maths = Matiere.objects.get(nom="mathématiques")
        url = reverse("modif_colleur", args=(str(martin.pk),))
        self.assertContains(self.client.get(url), "data-ec-menu-cases")
        champs = {"last_name": "martin", "first_name": "pierre", "username": "c.durand", "password": "", "email": "",
                  "grade": 4, "etablissement": "", "is_active": "on", "matiere": [maths.pk], "classe": [self.mpsi.pk]}
        # identifiant d'un autre compte : erreur sous le champ (auparavant : erreur 500)
        reponse = self.client.post(url, gestion("form", [champs], initial=1))
        self.assertContains(reponse, "Cet identifiant est déjà pris.")
        champs["username"] = "p.martin"
        reponse = self.client.post(url, gestion("form", [champs], initial=1))
        self.assertRedirects(reponse, reverse("gestion_colleur"), fetch_redirect_response=False)
        martin.refresh_from_db()
        self.assertEqual((martin.grade, list(martin.matieres.all()), list(martin.classes.all())), (4, [maths], [self.mpsi]))
        # mot de passe trop faible refusé (il n'était pas vérifié auparavant)
        champs["password"] = "abc"
        self.assertContains(self.client.post(url, gestion("form", [champs], initial=1)), "trop court")

    def test_ajout_colleur(self):
        maths = Matiere.objects.get(nom="mathématiques")
        reponse = self.client.post(reverse("ajout_colleur"), gestion("form", [{
            "last_name": "Neuf", "first_name": "Colleur", "username": "c.neuf", "password": MDP, "email": "",
            "grade": 3, "is_active": "on", "matiere": [maths.pk], "classe": [self.mpsi.pk, self.mpetoile.pk]}]))
        self.assertRedirects(reponse, reverse("gestion_colleur"), fetch_redirect_response=False)
        neuf = Colleur.objects.get(user__username="c.neuf")
        self.assertEqual((neuf.classes.count(), neuf.user.is_active, neuf.user.last_name), (2, True, "neuf"))


class ImportTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ADMIN)
        self.mpsi = Classe.objects.get(nom="MPSI")

    def deposer(self, url, contenu, nom="eleves.csv", **champs):
        fichier = SimpleUploadedFile(nom, contenu)
        return self.client.post(url, {"fichier": fichier, **champs})

    def test_import_eleves_csv(self):
        contenu = ("Nom;Prénom;Classe;Identifiant;Mot de passe;Date de naissance\n"
                   "Durand;Élise;MPSI;e.durand;{0};04/05/2008\n"
                   "Petit;Hugo;BCPST;h.petit;{0};\n"
                   "Roux;Léo;;p.martin;{0};\n"
                   "Blanc;Ève;mp*;e.blanc;court;\n").format(MDP).encode("cp1252")
        reponse = self.deposer(reverse("csv_eleve"), contenu)
        self.assertRedirects(reponse, reverse("apercu_eleve"), fetch_redirect_response=False)
        contenu = self.client.get(reverse("apercu_eleve")).content.decode()
        for texte in ("1 élève prêt", "3 lignes en erreur", "classe « BCPST » inconnue", "classe manquante",
                      "identifiant « p.martin » déjà pris", "mot de passe refusé", "04/05/2008"):
            self.assertIn(texte, contenu)
        # colonnes devinées d'après les en-têtes
        self.assertIn('<option value="0" selected>Nom</option>', contenu)
        # aperçu rechargé par htmx quand une colonne change : la classe par défaut ne joue que si elle est choisie au dépôt
        reponse = self.get_htmx(reverse("apercu_eleve"), {"nom": 0, "prenom": 1, "identifiant": 3, "motdepasse": 4})
        self.assertFragment(reponse, 'id="import-apercu"', "classe manquante")
        # création des lignes valides
        reponse = self.client.post(reverse("apercu_eleve"), {"nom": 0, "prenom": 1, "classe": 2, "identifiant": 3,
                                                             "motdepasse": 4, "ddn": 5, "action": "creer"})
        self.assertRedirects(reponse, reverse("gestion_eleve"), fetch_redirect_response=False)
        elise = Eleve.objects.get(user__username="e.durand")
        self.assertEqual((elise.classe, str(elise.ddn), elise.user.first_name), (self.mpsi, "2008-05-04", "élise"))
        self.assertTrue(elise.user.check_password(MDP))
        self.assertFalse(User.objects.filter(username__in=["h.petit", "e.blanc"]).exists())
        self.assertRedirects(self.client.get(reverse("apercu_eleve")), reverse("csv_eleve"), fetch_redirect_response=False)

    def test_import_sans_mot_de_passe_vers_la_page_d_ajout(self):
        contenu = "nom,prenom\nDurand,Élise\nPetit,Hugo\n".encode("utf-8")
        self.deposer(reverse("csv_eleve"), contenu, classe=self.mpsi.pk)
        contenu = self.client.get(reverse("apercu_eleve")).content.decode()
        self.assertIn("2 élèves prêts", contenu)
        self.assertIn("à générer", contenu)
        self.assertIn("elise.durand", contenu)  # identifiant créé
        self.assertRegex(contenu, r'value="creer" class="btn btn-primary" disabled')
        # création directe refusée sans mot de passe
        self.client.post(reverse("apercu_eleve"), {"nom": 0, "prenom": 1, "action": "creer"})
        self.assertFalse(User.objects.filter(username="elise.durand").exists())
        reponse = self.client.post(reverse("apercu_eleve"), {"nom": 0, "prenom": 1, "action": "retoucher"})
        self.assertRedirects(reponse, reverse("ajout_eleve") + "?depuis=import", fetch_redirect_response=False)
        contenu = self.client.get(reverse("ajout_eleve") + "?depuis=import").content.decode()
        self.assertIn('value="elise.durand"', contenu)
        self.assertIn('value="Hugo"', contenu)
        self.assertIn('name="form-TOTAL_FORMS" value="2"', contenu)

    def test_import_colleurs_excel(self):
        from openpyxl import Workbook
        classeur = Workbook()
        feuille = classeur.active
        feuille.append(["NOM", "Prénom", "Login", "Password", "Matières", "Classes"])
        feuille.append(["Neuf", "Paul", "p.neuf", MDP, "Mathématiques; Chinois", "MPSI;MP*"])
        tampon = io.BytesIO()
        classeur.save(tampon)
        reponse = self.deposer(reverse("csv_colleur"), tampon.getvalue(), nom="colleurs.xlsx")
        self.assertRedirects(reponse, reverse("apercu_colleur"), fetch_redirect_response=False)
        contenu = self.client.get(reverse("apercu_colleur")).content.decode()
        self.assertIn("1 colleur prêt", contenu)
        self.assertIn("matière « Chinois » inconnue, ignorée", contenu)
        reponse = self.client.post(reverse("apercu_colleur"), {"nom": 0, "prenom": 1, "identifiant": 2, "motdepasse": 3,
                                                               "matieres": 4, "classes": 5, "action": "creer"})
        self.assertRedirects(reponse, reverse("gestion_colleur"), fetch_redirect_response=False)
        neuf = Colleur.objects.get(user__username="p.neuf")
        self.assertEqual([m.nom for m in neuf.matieres.all()], ["mathématiques"])
        self.assertEqual(neuf.classes.count(), 2)

    def test_fichier_illisible(self):
        reponse = self.deposer(reverse("csv_eleve"), b"Nom;Prenom\n")
        self.assertContains(reponse, "aucune ligne sous la ligne d&#x27;en-têtes")
        reponse = self.deposer(reverse("csv_eleve"), b"PK\x03\x04pas un classeur", nom="faux.xlsx")
        self.assertContains(reponse, "Fichier illisible")
