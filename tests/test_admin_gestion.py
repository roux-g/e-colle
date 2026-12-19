"""Pages « liste + marge » de l'administrateur (lot 5a, administrateur/gestion.py) : matières,
classes (avec modèle, photos), établissements, semaines de colle (second semestre, génération).
Les jours fériés, qui suivent le même modèle, sont dans test_feries."""
import io
import os
import tempfile
import zipfile
from unittest import mock
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from django.urls import reverse

from accueil.models import Classe, Colleur, Config, Eleve, Etablissement, Matiere, Note, Prof, Semaine, User

from .outils import ADMIN, COLLEUR, TestAvecDonnees


class GestionTests(TestAvecDonnees):

    def setUp(self):
        self.connecter(ADMIN)

    def contenu(self, url):
        reponse = self.client.get(url)
        self.assertEqual(reponse.status_code, 200)
        return reponse.content.decode()

    def assertSansHeritage(self, contenu):
        for ancien in ("tableausimple", 'class="accueil"', "suppression.js", "gabarit.js", "matiere.js"):
            self.assertNotIn(ancien, contenu)

    # ---------- matières ----------

    def test_matieres_affichage(self):
        contenu = self.contenu(reverse("gestion_matiere"))
        self.assertSansHeritage(contenu)
        for texte in ('id="matiere-formulaire"', 'id="matiere-liste"', "Ajouter une matière", "data-ec-couleurs",
                      "Mathématiques", "bi-pencil", "bi-trash", "data-ec-confirmer"):
            self.assertIn(texte, contenu)
        # la matière la plus utilisée annonce ce que la suppression retirera
        self.assertIn("Elle sera retirée de 2 classes", contenu)
        # plus de suppression par lien
        maths = Matiere.objects.get(nom="mathématiques")
        self.assertNotIn('href="{}"'.format(reverse("suppr_matiere", args=(maths.pk,))), contenu)

    def test_matieres_ordre_alphabetique(self):
        """Ordre alphabétique sans tenir compte des majuscules ni des accents (en SQL, les noms en
        majuscules passaient d'abord et « Économie » en dernier), puis langue et durée."""
        for nom, lv, temps in (("Zoologie", 0, 30), ("Économie", 0, 30), ("SVT", 0, 20), ("Allemand", 2, 20),
                               ("allemand", 1, 20)):
            Matiere.objects.create(nom=nom, lv=lv, temps=temps, couleur="#FF6347")
        lignes = self.client.get(reverse("gestion_matiere")).context["objets"]
        noms = [(m.nom.lower(), m.lv) for m in lignes]
        self.assertEqual(noms, sorted(noms, key=lambda n: (n[0].replace("é", "e"), n[1])))
        self.assertLess(noms.index(("économie", 0)), noms.index(("svt", 0)))
        self.assertEqual(noms.index(("allemand", 2)), noms.index(("allemand", 1)) + 1)

    def test_matiere_ajout_htmx(self):
        reponse = self.post_htmx(reverse("gestion_matiere"), {"nom": "chimie", "lv": 0, "temps": 30,
                                                               "couleur": "#FF6347", "planche": "on"})
        self.assertFragment(reponse, 'id="matiere-formulaire"', "Ajouter une matière", 'hx-swap-oob="true"', "Chimie")
        self.assertNotification(reponse, "Matière ajoutée : Chimie (30 min).")
        chimie = Matiere.objects.get(nom="chimie")
        # nomcomplet : libellé technique de la version d'origine, plus affiché ni modifiable
        self.assertEqual((chimie.temps, chimie.couleur, chimie.planche, chimie.nomcomplet), (30, "#FF6347", True, "Chimie(30min)"))
        self.post_htmx(reverse("gestion_matiere"), {"nom": "physique", "nomcomplet": "Physique-Chimie", "lv": 0, "temps": 30,
                                                    "couleur": "#FF6347"})
        self.assertEqual(Matiere.objects.get(nom="physique", temps=30).nomcomplet, "Physique(30min)")
        # nom de 30 caractères (migration 0041) ; libellé technique tronqué à sa longueur
        long = "Enseignement de spécialité SII"
        self.assertEqual(len(long), 30)
        reponse = self.post_htmx(reverse("gestion_matiere"), {"nom": long, "lv": 0, "temps": 30, "couleur": "#FF6347"})
        self.assertNotification(reponse, "Matière ajoutée : {} (30 min).".format(long))
        self.assertEqual(Matiere.objects.get(nom=long).nomcomplet, (long.title() + "(30min)")[:30])  # `__str__` inchangé
        reponse = self.post_htmx(reverse("gestion_matiere"), {"nom": long + "x", "lv": 0, "temps": 30, "couleur": "#FF6347"})
        self.assertFalse(Matiere.objects.filter(nom=long + "x").exists())
        # doublon : refusé, avec un message clair
        reponse = self.post_htmx(reverse("gestion_matiere"), {"nom": "chimie", "lv": 0, "temps": 30, "couleur": "#FF6347"})
        self.assertFragment(reponse, "Cette matière existe déjà")
        self.assertEqual(Matiere.objects.filter(nom="chimie").count(), 1)

    def test_matiere_modification(self):
        physique = Matiere.objects.get(nom="physique")
        url = reverse("modif_matiere", args=(physique.pk,))
        contenu = self.get_htmx(url).content.decode()
        for texte in ("Modifier la matière « Physique (20 min) »", 'value="physique"', "Annuler", ">Nom<"):
            self.assertIn(texte, contenu)
        self.assertNotIn('name="nomcomplet"', contenu)
        reponse = self.post_htmx(url, {"nom": "Physique-Chimie", "lv": 0, "temps": 20, "couleur": "#4169E1"})
        self.assertNotification(reponse, "Matière modifiée : Physique-Chimie (20 min).")
        physique.refresh_from_db()
        self.assertEqual((physique.nom, physique.nomcomplet), ("Physique-Chimie", "Physique-Chimie(20min)"))

    def test_nom_affiche(self):
        """Tapé tout en minuscules, le nom prend une majuscule à chaque mot ; sinon il s'affiche tel
        quel. `nomcomplet` (« Physique-Chimie » d'une version de test, « Physique(20min) » de la
        version d'origine) n'est plus lu."""
        from accueil.models.matiere import afficher_nom, afficheur_noms
        from customfilter.templatetags.customfilter import matiere_duree, nom_affiche, nom_matiere
        for saisi, affiche in (("physique", "Physique"), ("sciences de l'ingénieur", "Sciences De L'Ingénieur"),
                               ("SII", "SII"), ("Histoire des Arts", "Histoire des Arts"), ("S.V.T.", "S.V.T."), ("", "")):
            self.assertEqual(afficher_nom(saisi), affiche)
            self.assertEqual(nom_affiche(saisi), affiche)
        self.assertEqual(nom_matiere(Matiere(nom="Allemand", lv=2)), "Allemand LV2")
        self.assertEqual(matiere_duree(Matiere(nom="SII", temps=30)), "SII – 30 min")
        physique = Matiere.objects.get(nom="physique")
        physique.nomcomplet = "Physique-Chimie"
        self.assertEqual(physique.nom_affiche, "Physique")
        # nom servant d'identifiant, mis en minuscules par une requête : retrouvé tel que saisi
        Matiere.objects.create(nom="SII", temps=30)
        Matiere.objects.create(nom="sii", temps=20)
        nom = afficheur_noms()
        self.assertEqual((nom("sii"), nom("SII"), nom("mathématiques"), nom("inconnue")),
                         ("SII", "SII", "Mathématiques", "Inconnue"))

    def test_nom_affiche_dans_les_pages(self):
        """Un nom avec majuscules s'affiche tel quel au colleur (barre, décompte) et au secrétariat
        (récapitulatif), qui regroupent toujours sur le nom en minuscules."""
        from secretariat import heures
        maths = Matiere.objects.get(nom="mathématiques")
        maths.nom = "Maths MP"
        maths.save()
        self.client.logout()
        self.connecter(COLLEUR)
        contenu = self.client.get(reverse("action_colleur")).content.decode()
        self.assertIn("Maths MP", contenu)
        self.assertNotIn("Maths Mp", contenu)
        contenu = self.client.get(reverse("decompte_colleur")).content.decode()
        self.assertIn("<h2>Maths MP</h2>", contenu)
        premiere, derniere = Semaine.objects.order_by('lundi').first(), Semaine.objects.order_by('lundi').last()
        recap = heures.recapitulatif(premiere.lundi, derniere.lundi + timedelta(days=6))
        self.assertIn("Maths MP", [g.libelle for g in recap.groupes])

    def test_matieres_homonymes(self):
        """Deux matières de (presque) même nom et de durées différentes : durée précisée dans les
        listes des classes et des colleurs."""
        from administrateur.forms import etiquettes_matieres, noms_proches
        self.assertTrue(noms_proches("Mathématiques", "Mathematiques"))
        self.assertTrue(noms_proches("Mathématiques", "Mathématique"))
        self.assertFalse(noms_proches("Physique", "Chimie"))
        maths = Matiere.objects.get(nom="mathématiques")
        maths30 = Matiere.objects.create(nom="mathematiques", temps=30)
        physique = Matiere.objects.get(nom="physique")
        self.assertEqual([e for _, e in etiquettes_matieres([maths, maths30, physique])],
                         ["Mathématiques (20 min)", "Mathematiques (30 min)", "Physique"])
        mpsi = Classe.objects.get(nom="MPSI")
        mpsi.matieres.add(maths30)
        martin = Colleur.objects.get(user__username=COLLEUR)
        martin.matieres.add(maths30)
        self.assertIn("Mathematiques (30 min)", self.client.get(reverse("gestion_classe")).content.decode())
        self.assertIn("Mathématiques (20 min)", self.client.get(reverse("gestion_colleur"), {"q": "martin"}).content.decode())

    def test_noms_proches_signales(self):
        """Deux noms très semblables mais différents (casse ignorée) : icône d'avertissement sur les
        deux lignes ; un même nom avec une autre casse ou une autre durée n'est pas signalé."""
        from administrateur.forms import faute_de_frappe_probable, matieres_proches
        self.assertNotIn("ec-cellule-alerte", self.contenu(reverse("gestion_matiere")))  # pas de colonne vide
        for a, b, attendu in (("physique", "Phyisque", True), ("anglais", "Anglias", True), ("S.V.T.", "SVT", True),
                              ("Allemand", "Allemands", True), ("Espagnol", "Español", True),
                              ("mathématiques", "MATHÉMATIQUES", False), ("SI", "SII", False),
                              ("Physique", "Physique-Chimie", False), ("Chimie", "Chinois", False), ("Italien", "Indien", False)):
            self.assertEqual(faute_de_frappe_probable(a, b), attendu, (a, b))
        maths = Matiere.objects.get(nom="mathématiques")
        physique = Matiere.objects.get(nom="physique")
        maths30 = Matiere.objects.create(nom="Mathematiques", temps=30)
        maths60 = Matiere.objects.create(nom="MATHÉMATIQUES", temps=60)  # même nom, autre casse
        phys = Matiere.objects.create(nom="phyisque", temps=30)
        proches = matieres_proches(Matiere.objects.all())
        self.assertEqual(proches[maths.pk], ["Mathematiques"])
        self.assertCountEqual(proches[maths30.pk], ["Mathématiques", "MATHÉMATIQUES"])
        self.assertEqual(proches[physique.pk], ["Phyisque"])
        self.assertNotIn(Matiere.objects.get(nom="anglais").pk, proches)
        contenu = self.contenu(reverse("gestion_matiere"))
        self.assertIn("Possible faute de frappe : le nom de cette matière est très similaire à « Phyisque ». "
                      "Si les deux lignes concernent la même matière, éditer les noms pour les faire coïncider.", contenu)
        self.assertTrue("très similaire à « Mathématiques » et « MATHÉMATIQUES ». Si ces lignes concernent" in contenu
                        or "très similaire à « MATHÉMATIQUES » et « Mathématiques ». Si ces lignes concernent" in contenu)
        self.assertEqual(contenu.count("bi-exclamation-triangle-fill"), 5)  # 3 maths, physique, phyisque
        self.assertIn('data-ec-infobulle="Possible faute de frappe', contenu)  # infobulle instantanée (ecolle.js)
        # corrigé : plus d'avertissement pour la physique
        self.post_htmx(reverse("modif_matiere", args=(phys.pk,)), {"nom": "physique", "lv": 0, "temps": 30, "couleur": "#4169E1"})
        self.assertNotIn("Phyisque", self.contenu(reverse("gestion_matiere")))
        self.assertNotIn(physique.pk, matieres_proches(Matiere.objects.all()))

    def test_suggestions_du_nom(self):
        """Le champ Nom propose les noms existants (sans doublon de casse) dans un <datalist>."""
        Matiere.objects.create(nom="MATHÉMATIQUES", temps=60)
        contenu = self.get_htmx(reverse("gestion_matiere")).content.decode()
        self.assertIn('list="id_nom-suggestions"', contenu)
        self.assertIn('<datalist id="id_nom-suggestions">', contenu)
        liste = contenu[contenu.index('<datalist'):contenu.index('</datalist>')]
        self.assertEqual(liste.count("<option"), Matiere.objects.values('nom').distinct().count() - 1)
        for nom in ("anglais", "français", "informatique", "mathématiques", "physique"):
            self.assertIn('<option value="{}">'.format(nom), liste)
        self.assertNotIn("MATHÉMATIQUES", liste)
        # aussi en modification
        maths = Matiere.objects.get(nom="mathématiques")
        self.assertIn('<datalist id="id_nom-suggestions">', self.get_htmx(reverse("modif_matiere", args=(maths.pk,))).content.decode())

    def test_matiere_suppression(self):
        # utilisée par des notes : refusée, avec la raison
        maths = Matiere.objects.get(nom="mathématiques")
        nb_notes = Note.objects.filter(matiere=maths).count()
        self.assertGreater(nb_notes, 0)
        reponse = self.post_htmx(reverse("suppr_matiere", args=(maths.pk,)))
        self.assertFragment(reponse, 'id="matiere-liste"')
        self.assertNotification(reponse, "Impossible de supprimer la matière « Mathématiques (20 min) » : {} notes".format(nb_notes))
        self.assertTrue(Matiere.objects.filter(pk=maths.pk).exists())
        # par lien (GET) : rien ne se passe
        chimie = Matiere.objects.create(nom="chimie", temps=20, nomcomplet="Chimie(20min)")
        self.assertRedirects(self.client.get(reverse("suppr_matiere", args=(chimie.pk,))), reverse("gestion_matiere"))
        self.assertTrue(Matiere.objects.filter(pk=chimie.pk).exists())
        reponse = self.post_htmx(reverse("suppr_matiere", args=(chimie.pk,)))
        self.assertNotification(reponse, "Matière supprimée : Chimie (20 min).")
        self.assertFalse(Matiere.objects.filter(pk=chimie.pk).exists())

    # ---------- établissements ----------

    def test_etablissements(self):
        url = reverse("gestion_etab")
        self.assertSansHeritage(self.contenu(url))
        reponse = self.post_htmx(url, {"nom": "Lycée Fermat"})
        self.assertNotification(reponse, "Établissement ajouté : Lycée Fermat.")
        fermat = Etablissement.objects.get(nom="Lycée Fermat")
        self.assertFragment(self.post_htmx(url, {"nom": "Lycée Fermat"}), "Cet établissement existe déjà.")
        # utilisé par un colleur : suppression refusée
        colleur = Colleur.objects.get(user__username=COLLEUR)
        colleur.etablissement = fermat
        colleur.save()
        reponse = self.post_htmx(reverse("suppr_etab", args=(fermat.pk,)))
        self.assertNotification(reponse, "Impossible de supprimer l&#x27;établissement « Lycée Fermat » : 1 colleur y fait référence.")
        colleur.etablissement = None
        colleur.save()
        self.assertNotification(self.post_htmx(reverse("suppr_etab", args=(fermat.pk,))), "Établissement supprimé : Lycée Fermat.")

    # ---------- classes ----------

    def test_classes_affichage(self):
        contenu = self.contenu(reverse("gestion_classe"))
        self.assertSansHeritage(contenu)
        mpsi = Classe.objects.get(nom="MPSI")
        for texte in ("data-ec-menu-cases", "Mêmes matières qu&#x27;une autre classe", "data-ec-si-coche", "administrateur.js",
                      reverse("photo_classe", args=(mpsi.pk,)), "{}?classe={}".format(reverse("gestion_eleve"), mpsi.pk)):
            self.assertIn(texte, contenu)

    def test_classe_ajout_libre_et_options(self):
        maths, physique = Matiere.objects.get(nom="mathématiques"), Matiere.objects.get(nom="physique")
        francais = Matiere.objects.get(nom="français")
        donnees = {"nom": "PCSI", "annee": 1, "matieres": [maths.pk, physique.pk], "option1": francais.pk}
        # option hors des matières de la classe : refusée sous le champ
        reponse = self.post_htmx(reverse("gestion_classe"), donnees)
        self.assertFragment(reponse, "Cette option doit faire partie des matières de la classe.")
        self.assertFalse(Classe.objects.filter(nom="PCSI").exists())
        donnees["matieres"].append(francais.pk)
        reponse = self.post_htmx(reverse("gestion_classe"), donnees)
        self.assertNotification(reponse, "Classe ajoutée : PCSI.")
        pcsi = Classe.objects.get(nom="PCSI")
        self.assertEqual((set(pcsi.matieres.all()), pcsi.option1), ({maths, physique, francais}, francais))

    def test_classe_ajout_avec_modele(self):
        """Nouvelle classe avec les matières (et les options) d'une classe existante."""
        mpsi = Classe.objects.get(nom="MPSI")
        mpsi.option1 = Matiere.objects.get(nom="informatique")
        mpsi.save()
        reponse = self.client.post(reverse("gestion_classe"), {"nom": "PCSI", "annee": 1, "gabarit": "on", "modele": ""})
        self.assertContains(reponse, "Choisissez la classe dont reprendre les matières.")
        reponse = self.client.post(reverse("gestion_classe"), {"nom": "MP", "annee": 2, "gabarit": "on", "modele": mpsi.pk})
        self.assertRedirects(reponse, reverse("gestion_classe"), fetch_redirect_response=False)
        classe = Classe.objects.get(nom="MP")
        self.assertEqual((classe.annee, set(classe.matieres.all()), classe.option1), (2, set(mpsi.matieres.all()), mpsi.option1))

    def test_classe_modification_matiere_notee(self):
        mpsi = Classe.objects.get(nom="MPSI")
        url = reverse("modif_classe", args=(mpsi.pk,))
        contenu = self.get_htmx(url).content.decode()
        self.assertNotIn("gabarit", contenu)  # pas de modèle à la modification
        matieres = [m.pk for m in mpsi.matieres.exclude(nom="mathématiques")]
        reponse = self.post_htmx(url, {"nom": "MPSI", "annee": 1, "matieres": matieres})
        self.assertFragment(reponse, "Impossible de retirer Mathématiques (20 min) : cette matière a des notes dans cette classe.")
        self.assertTrue(mpsi.matieres.filter(nom="mathématiques").exists())

    def test_classe_suppression(self):
        mpsi = Classe.objects.get(nom="MPSI")
        nb = Eleve.objects.filter(classe=mpsi).count()
        reponse = self.post_htmx(reverse("suppr_classe", args=(mpsi.pk,)))
        self.assertNotification(reponse, "Impossible de supprimer la classe « MPSI » : elle contient {} élèves.".format(nb))
        vide = Classe.objects.create(nom="BCPST")
        self.assertNotification(self.post_htmx(reverse("suppr_classe", args=(vide.pk,))), "Classe supprimée : BCPST.")

    def test_photos(self):
        mpsi = Classe.objects.get(nom="MPSI")
        eleve = Eleve.objects.filter(classe=mpsi).select_related("user").first()
        url = reverse("photo_classe", args=(mpsi.pk,))
        self.assertSansHeritage(self.contenu(url))
        image = io.BytesIO()
        Image.new("RGB", (3, 4), "white").save(image, "PNG")
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w") as archive:
            archive.writestr("{}_{}.PNG".format(eleve.user.last_name.upper(), eleve.user.first_name.title()), image.getvalue())
            archive.writestr("INCONNU_Personne.png", image.getvalue())
            archive.writestr("{}_{}.jpg".format(eleve.user.last_name, eleve.user.first_name), b"pas une image")
            archive.writestr("dossier/", b"")
        fichier = SimpleUploadedFile("photos.zip", tampon.getvalue(), content_type="application/zip")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media), \
                mock.patch("administrateur.forms.MEDIA_ROOT", media):
            reponse = self.client.post(url, {"fichier": fichier}, follow=True)
            self.assertContains(reponse, "1 photo importée pour la classe MPSI.")
            self.assertContains(reponse, "INCONNU_Personne.png")
            self.assertContains(reponse, "pas une image lisible")
            eleve.refresh_from_db()
            self.assertTrue(eleve.photo.name.startswith("photos/photo"))
            self.assertTrue(os.path.isfile(os.path.join(media, eleve.photo.name)))
        # pas une archive zip
        reponse = self.client.post(url, {"fichier": SimpleUploadedFile("photo.jpg", b"x")})
        self.assertContains(reponse, "Il faut déposer une archive zip")

    # ---------- semaines ----------

    def test_semaines_affichage(self):
        premiere = Semaine.objects.order_by("lundi").first()
        # une semaine de vacances entre la 1re et la 2e
        for semaine in Semaine.objects.exclude(pk=premiere.pk).order_by("-lundi"):
            semaine.lundi += timedelta(days=7)
            semaine.save()
        contenu = self.contenu(reverse("gestion_semaine"))
        self.assertSansHeritage(contenu)
        for texte in ('id="semestre-formulaire"', 'id="semaine-formulaire"', "1 semaine sans colle", 'type="date"'):
            self.assertIn(texte, contenu)
        # proposition : la semaine qui suit la dernière
        derniere = Semaine.objects.order_by("-lundi").first()
        self.assertIn('value="{}"'.format((derniere.lundi + timedelta(days=7)).isoformat()), contenu)

    def test_semaine_ajout_refuse(self):
        url = reverse("gestion_semaine")
        derniere = Semaine.objects.order_by("-lundi").first()
        mardi = derniere.lundi + timedelta(days=8)
        reponse = self.post_htmx(url, {"numero": 50, "lundi": mardi.isoformat()})
        self.assertFragment(reponse, "n&#x27;est pas un lundi")
        reponse = self.post_htmx(url, {"numero": derniere.numero, "lundi": (mardi - timedelta(days=1)).isoformat()})
        self.assertFragment(reponse, "La semaine n°{} existe déjà.".format(derniere.numero))
        reponse = self.post_htmx(url, {"numero": 50, "lundi": (mardi - timedelta(days=1)).isoformat()})
        self.assertNotification(reponse, "Semaine ajoutée : S50")
        self.assertTrue(Semaine.objects.filter(numero=50).exists())

    def test_semaine_suppression_protegee(self):
        semaine = Semaine.objects.filter(semainenote__isnull=False).first()
        reponse = self.post_htmx(reverse("suppr_semaine", args=(semaine.pk,)))
        self.assertNotification(reponse, "Impossible de supprimer la semaine « S{}".format(semaine.numero))
        self.assertFragment(reponse, 'id="semestre-formulaire" aria-labelledby="semestre-formulaire-titre" hx-swap-oob="true"')

    def test_second_semestre(self):
        reponse = self.post_htmx(reverse("semestre_admin"), {"semestre": 15})
        self.assertFragment(reponse, 'id="semestre-formulaire"', 'id="semaine-liste"', "début du 2<sup>nd</sup> semestre")
        self.assertNotification(reponse, "Second semestre : à partir de la semaine S15.")
        self.assertEqual(Config.objects.get_config().semestre2, 15)
        self.post_htmx(reverse("semestre_admin"), {"semestre": 0})
        self.assertEqual(Config.objects.get_config().semestre2, 0)
        reponse = self.post_htmx(reverse("semestre_admin"), {"semestre": 99})
        self.assertNotification(reponse, "Choix du second semestre impossible")
        # par lien : rien
        self.assertRedirects(self.client.get(reverse("semestre_admin")), reverse("gestion_semaine"))

    def test_generation_impossible_avec_des_semaines(self):
        reponse = self.client.get(reverse("genere_semaines"), follow=True)
        self.assertRedirects(reponse, reverse("gestion_semaine"))
        self.assertContains(reponse, "Il existe déjà des semaines de colle")

    # ---------- droits ----------

    def test_reserve_a_l_administrateur(self):
        self.client.logout()
        self.connecter(COLLEUR)
        mpsi = Classe.objects.get(nom="MPSI")
        for url in (reverse("gestion_matiere"), reverse("gestion_classe"), reverse("gestion_semaine"),
                    reverse("modif_classe", args=(mpsi.pk,)), reverse("photo_classe", args=(mpsi.pk,))):
            self.assertTrue(self.client.get(url)["Location"].startswith(reverse("login_admin")), url)
        self.client.post(reverse("suppr_classe", args=(Classe.objects.create(nom="X").pk,)))
        self.assertTrue(Classe.objects.filter(nom="X").exists())


class GenerationSemainesTests(TestCase):
    """Génération du calendrier sur une base sans semaine (début d'année)."""

    def setUp(self):
        self.client.force_login(User.objects.get(username="admin"))
        self.url = reverse("genere_semaines")

    def test_page_et_apercu(self):
        reponse = self.client.get(self.url)
        self.assertContains(reponse, "Générer les semaines de colle")
        self.assertNotContains(reponse, "tableausimple")
        # aperçu (htmx) : 3 semaines à partir du mercredi 2 septembre 2026 (lundi 31 août), vacances la 2e
        reponse = self.client.get(self.url, {"premiere_semaine": "2026-09-02", "nb_semaines": 3,
                                             "vacances": ["2026-09-07"]}, HTTP_HX_REQUEST="true")
        contenu = reponse.content.decode()
        self.assertNotIn("<html", contenu)
        self.assertIn("3 semaines de colle</strong>, du 31 août 2026 au 26 septembre 2026 · 1 semaine de vacances", contenu)
        self.assertIn('value="2026-09-07" id="vacances-2" checked', contenu)

    def test_creation(self):
        reponse = self.client.post(self.url, {"premiere_semaine": "2026-09-02", "nb_semaines": 3,
                                              "vacances": ["2026-09-07"]})
        self.assertRedirects(reponse, reverse("gestion_semaine"), fetch_redirect_response=False)
        self.assertEqual(list(Semaine.objects.order_by("numero").values_list("numero", "lundi")),
                         [(1, date(2026, 8, 31)), (2, date(2026, 9, 14)), (3, date(2026, 9, 21))])

    def test_creation_refusee(self):
        reponse = self.client.post(self.url, {"premiere_semaine": "", "nb_semaines": 50})
        self.assertContains(reponse, "is-invalid")
        self.assertFalse(Semaine.objects.exists())


class ProfesseursTests(TestAvecDonnees):
    """Page « Professeurs des classes » (lot 5d) : cartes, modification sur place."""

    def setUp(self):
        self.connecter(ADMIN)
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.url = reverse("modif_prof", args=(self.mpsi.pk,))

    def test_affichage(self):
        contenu = self.client.get(reverse("gestion_prof")).content.decode()
        for texte in ('id="profs-{}"'.format(self.mpsi.pk), "Professeur principal", "Pierre MARTIN", "administrateur.js"):
            self.assertIn(texte, contenu)
        self.assertNotIn("tableausimple", contenu)
        self.assertNotIn("profprincipal.js", contenu)

    def test_modification_sur_place(self):
        self.assertFragment(self.get_htmx(self.url), "data-ec-profs", 'type="checkbox"', "Annuler")
        self.assertPageEntiere(self.client.get(self.url), "Professeurs de MPSI")
        maths = Matiere.objects.get(nom="mathématiques")
        durand = Colleur.objects.get(user__username="c.durand")
        reponse = self.post_htmx(self.url, {str(maths.pk): [durand.pk], "profprincipal": durand.pk})
        self.assertFragment(reponse, 'id="profs-{}"'.format(self.mpsi.pk), "ec-mis-a-jour", "Claire DURAND")
        self.assertNotification(reponse, "Professeurs de MPSI enregistrés.")
        self.mpsi.refresh_from_db()
        self.assertEqual(self.mpsi.profprincipal, durand)
        self.assertEqual(list(Prof.objects.filter(classe=self.mpsi).values_list("colleur__user__username", flat=True)), ["c.durand"])
        # professeur principal qui n'est pas coché : refusé sous la liste
        reponse = self.post_htmx(self.url, {str(maths.pk): [durand.pk], "profprincipal": Colleur.objects.get(user__username=COLLEUR).pk})
        self.assertFragment(reponse, "Le professeur principal doit faire partie des professeurs cochés.")
        # Annuler : la carte revient
        self.assertFragment(self.get_htmx(reverse("gestion_prof"), {"classe": self.mpsi.pk}), "bi-pencil", "Claire DURAND")


class InformationsTests(TestAvecDonnees):
    """Informations d'accueil (lot 5d, mixte/informations.py) : chacun ne gère que les siennes."""

    def setUp(self):
        self.connecter(ADMIN)

    def test_ajout_modification_suppression(self):
        from accueil.models import Information
        contenu = self.client.get(reverse("information_admin")).content.decode()
        self.assertNotIn("tableausimple", contenu)
        reponse = self.client.post(reverse("informationmodif_admin", args=(0,)), {"destinataire": 1, "message": "<p>Bonjour</p>"})
        self.assertRedirects(reponse, reverse("information_admin"), fetch_redirect_response=False)
        info = Information.objects.get(expediteur=1, destinataire=1)
        self.assertContains(self.client.get(reverse("information_admin")), "Information publiée : colleurs.")
        # un seul message par public : erreur sous le champ
        reponse = self.client.post(reverse("informationmodif_admin", args=(0,)), {"destinataire": 1, "message": "x"})
        self.assertContains(reponse, "Il y a déjà une information pour ces destinataires")
        # suppression : plus par lien
        self.client.get(reverse("informationsuppr_admin", args=(info.pk,)))
        self.assertTrue(Information.objects.filter(pk=info.pk).exists())
        self.client.post(reverse("informationsuppr_admin", args=(info.pk,)))
        self.assertFalse(Information.objects.filter(pk=info.pk).exists())

    def test_informations_de_l_autre(self):
        """Le secrétariat ne modifie ni ne supprime une information de l'administrateur."""
        from accueil.models import Information
        from .outils import SECRETARIAT
        info = Information.objects.create(expediteur=1, destinataire=2, message="admin")
        self.client.logout()
        self.connecter(SECRETARIAT)
        self.assertNotContains(self.client.get(reverse("information_secret")), "admin</p>")
        self.assertEqual(self.client.get(reverse("informationmodif_secret", args=(info.pk,))).status_code, 404)
        self.client.post(reverse("informationsuppr_secret", args=(info.pk,)))
        self.assertTrue(Information.objects.filter(pk=info.pk).exists())


class ConfigurationTests(TestAvecDonnees):
    """Page « Configuration » (fin du lot 5) : sections, réglages dépendants, enregistrement."""

    def setUp(self):
        self.connecter(ADMIN)

    def donnees(self, **changements):
        """Données POST de la configuration actuelle, avec les `changements`."""
        config = Config.objects.get_config()
        donnees = {"nom_etablissement": config.nom_etablissement, "ects_modif": config.ects_modif,
                   "nom_adresse_etablissement": config.nom_adresse_etablissement, "ville": config.ville,
                   "academie": config.academie}
        for case in ("app_mobile", "modif_secret_col", "modif_secret_groupe", "modif_prof_col", "default_modif_col",
                     "modif_prof_groupe", "default_modif_groupe", "message_eleves", "mathjax", "ects"):
            if getattr(config, case):
                donnees[case] = "on"
        donnees.update(changements)
        return {cle: valeur for cle, valeur in donnees.items() if valeur is not None}

    def test_affichage(self):
        contenu = self.client.get(reverse("config")).content.decode()
        for ancien in ("tableausimple", 'class="accueil"', "config.js"):
            self.assertNotIn(ancien, contenu)
        for texte in ("Établissement", "Colloscope et groupes de colle", "Options", "Fiches de crédits ECTS",
                      'class="ec-config-dependant"', "Lycée de démonstration", "Enregistrer"):
            self.assertIn(texte, contenu)
        self.assertEqual(contenu.count('ec-config-option"'), 3)

    def test_enregistrement(self):
        reponse = self.client.post(reverse("config"), self.donnees(nom_etablissement="Lycée du Parc", ects="on",
                                                                     ville="Lyon", message_eleves=None))
        self.assertRedirects(reponse, reverse("config"), fetch_redirect_response=False)
        config = Config.objects.get_config()
        self.assertEqual((config.nom_etablissement, config.ects, config.ville, config.message_eleves),
                         ("Lycée du Parc", True, "Lyon", False))
        self.assertContains(self.client.get(reverse("config")), "Configuration enregistrée.")

    def test_refus(self):
        avant = Config.objects.get_config().nom_etablissement
        reponse = self.client.post(reverse("config"), self.donnees(nom_etablissement="x" * 31, ects_modif=9))
        self.assertEqual(reponse.status_code, 400)
        self.assertContains(reponse, "is-invalid", status_code=400)
        self.assertEqual(Config.objects.get_config().nom_etablissement, avant)

    def test_ancienne_adresse_et_droits(self):
        self.assertRedirects(self.client.get(reverse("configconfirm")), reverse("config"))
        self.client.logout()
        self.connecter(COLLEUR)
        self.assertNotEqual(self.client.get(reverse("config")).status_code, 200)
