"""Groupes de colle (mixte/groupes.py) : page commune aux professeurs et au secrétariat, droits,
création et modification dans la carte, glisser-déposer, suppression, semestres, exports et
import depuis un fichier CSV ou Excel."""
from io import BytesIO
from types import SimpleNamespace

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from accueil.models import Classe, Colle, Config, Eleve, Groupe, Matiere
from mixte.groupes import LigneImport, lire_groupes, rapprocher

from .outils import COLLEUR, SECRETARIAT, TestAvecDonnees


def autoriser_secretariat(valeur=True):
    Config.objects.filter(pk=Config.objects.get_config().pk).update(modif_secret_groupe=valeur)


class BaseGroupes(TestAvecDonnees):

    def setUp(self):
        self.mpsi = Classe.objects.get(nom="MPSI")
        self.mpstar = Classe.objects.get(nom="MP*")
        self.groupes = list(Groupe.objects.filter(classe=self.mpsi).order_by("nom"))
        self.connecter(COLLEUR)  # professeur principal de MPSI

    def url(self, nom, *args, role="colleur"):
        return reverse("{}_{}".format(nom, role), args=args or (self.mpsi.pk,))

    def membres(self, groupe, champ="groupe"):
        return set(Eleve.objects.filter(**{champ: groupe}))

    def nouveau_groupe(self, nom=20, eleves=()):
        groupe = Groupe.objects.create(nom=nom, classe=self.mpsi)
        Eleve.objects.filter(pk__in=[e.pk for e in eleves]).update(groupe=groupe)
        return groupe


class DroitsTests(BaseGroupes):

    def test_professeur_principal(self):
        self.assertPageEntiere(self.client.get(self.url("groupe")), "Groupes de colle de MPSI", "Élèves sans groupe")

    def test_colleur_sans_droit(self):
        # p.martin n'est ni professeur principal de MP* ni autorisé à y modifier les groupes
        self.assertEqual(self.client.get(self.url("groupe", self.mpstar.pk)).status_code, 403)
        groupe = Groupe.objects.filter(classe=self.mpstar).first()
        self.assertEqual(self.client.get(self.url("groupemodif", groupe.pk)).status_code, 403)
        self.assertEqual(self.client.post(self.url("groupesuppr", groupe.pk)).status_code, 403)
        self.assertTrue(Groupe.objects.filter(pk=groupe.pk).exists())
        self.client.logout()
        self.connecter("s.bernard")  # professeur de physique de MPSI, sans le droit des groupes
        self.assertEqual(self.client.get(self.url("groupe")).status_code, 403)

    def test_droit_retire_par_la_configuration(self):
        Config.objects.filter(pk=Config.objects.get_config().pk).update(modif_prof_groupe=False)
        self.assertEqual(self.client.get(self.url("groupe")).status_code, 403)

    def test_secretariat_selon_la_configuration(self):
        self.client.logout()
        self.connecter(SECRETARIAT)
        urls = [self.url(nom, role="secret") for nom in ("groupe", "groupecreer", "groupeimport", "groupecsv", "groupexlsx")]
        accueil = self.client.get(reverse("action_secret")).content.decode()
        self.assertNotIn(self.url("groupe", role="secret"), accueil)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.post(self.url("groupeSwap", role="secret"), {"semestres": "on"})
        self.assertFalse(Classe.objects.get(pk=self.mpsi.pk).semestres)
        autoriser_secretariat()
        self.assertIn(self.url("groupe", role="secret"), self.client.get(reverse("action_secret")).content.decode())
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertPageEntiere(self.client.get(urls[0]), "Groupes de colle de MPSI", "/secretariat/action/groupe/placer/")

    def test_eleve_d_une_autre_classe(self):
        intrus = Eleve.objects.filter(classe=self.mpstar).first()
        reponse = self.post_htmx(self.url("groupeplacer"), {"eleve": intrus.pk, "groupe": ""})
        self.assertEqual(reponse.status_code, 404)
        reponse = self.post_htmx(self.url("groupeplacer"), {"eleve": "abc", "groupe": ""})
        self.assertEqual(reponse.status_code, 404)
        groupe_mpstar = Groupe.objects.filter(classe=self.mpstar).first()
        eleve = Eleve.objects.filter(classe=self.mpsi).first()
        reponse = self.post_htmx(self.url("groupeplacer"), {"eleve": eleve.pk, "groupe": groupe_mpstar.pk})
        self.assertEqual(reponse.status_code, 404)
        # formulaire : un élève d'une autre classe n'est pas un choix valide
        reponse = self.post_htmx(self.url("groupecreer"), {"nom": 20, "eleve0": intrus.pk, "semestre": 1})
        self.assertFragment(reponse, "is-invalid")
        self.assertFalse(Groupe.objects.filter(classe=self.mpsi, nom=20).exists())


class PageTests(BaseGroupes):

    def test_contenu(self):
        reponse = self.client.get(self.url("groupe"))
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).select_related("user").first()
        self.assertPageEntiere(reponse, "Groupe 1", eleve.user.last_name.upper(), "Tous les élèves ont un groupe.",
                               'id="sans-groupe-nombre">0<', 'data-ec-depot data-groupe="{}"'.format(self.groupes[0].pk))
        # boutons de l'en-tête : une seule fois (pas de copie hors bande dans la page entière)
        contenu = reponse.content.decode()
        self.assertEqual(contenu.count('id="groupes-actions"'), 1)
        self.assertNotIn("hx-swap-oob", contenu.split('id="groupes-actions"')[1].split(">")[0])
        self.assertNotIn('aria-label="Semestre"', reponse.content.decode())  # pas d'onglets

    def test_eleve_sans_groupe(self):
        eleve = Eleve.objects.filter(classe=self.mpsi).select_related("user").first()
        Eleve.objects.filter(pk=eleve.pk).update(groupe=None)
        reponse = self.client.get(self.url("groupe"))
        self.assertPageEntiere(reponse, 'id="sans-groupe-nombre">1<', "Place libre")

    def test_fragment_htmx(self):
        self.assertFragment(self.get_htmx(self.url("groupe")), 'id="groupes-zone"', "Groupe 6")

    def test_onglets_des_semestres(self):
        # sans groupes différents aux deux semestres, ?semestre=2 est ignoré
        self.assertNotIn("Recopier le semestre 1", self.client.get(self.url("groupe") + "?semestre=2").content.decode())
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        eleve = Eleve.objects.filter(classe=self.mpsi).select_related("user").first()
        Eleve.objects.filter(pk=eleve.pk).update(groupe2=self.groupes[1])
        reponse = self.get_htmx(self.url("groupe") + "?semestre=2")
        self.assertFragment(reponse, "Semestre 1", "Recopier le semestre 1", 'data-semestre="2"', 'id="sans-groupe-nombre">17<')
        # les boutons de l'en-tête suivent le semestre (hors bande)
        self.assertIn('id="groupes-actions" hx-swap-oob="true"', reponse.content.decode())
        self.assertIn("/creer/{}?semestre=2".format(self.mpsi.pk), reponse.content.decode())
        self.assertNotIn("Recopier le semestre 1", self.get_htmx(self.url("groupe")).content.decode())
        self.assertIn(eleve.user.last_name.upper(), reponse.content.decode())

    def test_langues_affichees_si_utiles(self):
        self.assertNotIn("ec-langue", self.client.get(self.url("groupe")).content.decode())
        allemand = Matiere.objects.create(nom="allemand", couleur="#ff0000", temps=20, lv=1)
        Eleve.objects.filter(pk=Eleve.objects.filter(classe=self.mpsi).first().pk).update(lv1=allemand)
        self.assertIn("LV1 : Allemand", self.client.get(self.url("groupe")).content.decode())


class FormulaireTests(BaseGroupes):

    def test_affichage(self):
        reponse = self.get_htmx(self.url("groupecreer") + "?semestre=1")
        self.assertFragment(reponse, "Nouveau groupe", 'id="groupe-nouveau"', "data-ec-liste", "Élève fictif")
        # numéros proposés : seulement les libres
        self.assertNotIn('<option value="1">', reponse.content.decode())
        self.assertIn('<option value="7" selected>', reponse.content.decode())
        # élève déjà placé : son groupe est indiqué ; sans JavaScript, page entière
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).select_related("user").first()
        self.assertIn("{} {} (G1)".format(eleve.user.last_name.upper(), eleve.user.first_name.title()), reponse.content.decode())
        self.assertPageEntiere(self.client.get(self.url("groupecreer")), "Nouveau groupe", "breadcrumb")
        reponse = self.get_htmx(self.url("groupemodif", self.groupes[0].pk))
        self.assertFragment(reponse, 'id="groupe-{}"'.format(self.groupes[0].pk), "Groupe 1", '<option value="1" selected>')

    def test_creation_avec_deplacement(self):
        a, b = list(Eleve.objects.filter(groupe=self.groupes[0]).select_related("user"))[:2]
        reponse = self.post_htmx(self.url("groupecreer"), {"nom": 7, "eleve0": a.pk, "eleve1": b.pk, "eleve2": "", "semestre": 1})
        self.assertFragment(reponse, 'id="groupes-zone"', "Groupe 7")
        self.assertEqual(reponse["HX-Retarget"], "#groupes-zone")
        self.assertNotification(reponse, "a quitté le groupe 1")
        nouveau = Groupe.objects.get(classe=self.mpsi, nom=7)
        self.assertEqual(self.membres(nouveau), {a, b})
        self.assertEqual(len(self.membres(self.groupes[0])), 1)

    def test_modification(self):
        groupe = self.groupes[0]
        garde = Eleve.objects.filter(groupe=groupe).first()
        reponse = self.post_htmx(self.url("groupemodif", groupe.pk), {"nom": 12, "eleve0": garde.pk, "semestre": 1})
        self.assertNotification(reponse, "Groupe 12 enregistré.")
        groupe.refresh_from_db()
        self.assertEqual(groupe.nom, 12)
        self.assertEqual(self.membres(groupe), {garde})
        self.assertEqual(Eleve.objects.filter(classe=self.mpsi, groupe=None).count(), 2)

    def test_sans_javascript(self):
        eleve = Eleve.objects.filter(groupe=self.groupes[1]).first()
        reponse = self.client.post(self.url("groupemodif", self.groupes[0].pk), {"nom": 1, "eleve0": eleve.pk})
        self.assertRedirects(reponse, self.url("groupe"), fetch_redirect_response=False)
        self.assertEqual(self.membres(self.groupes[0]), {eleve})

    def test_refus(self):
        eleve = Eleve.objects.filter(classe=self.mpsi).first()
        reponse = self.post_htmx(self.url("groupecreer"), {"nom": 7, "eleve0": eleve.pk, "eleve1": eleve.pk, "semestre": 1})
        self.assertFragment(reponse, "qu&#x27;une fois dans un groupe")
        self.assertNotIn("HX-Retarget", reponse)
        reponse = self.post_htmx(self.url("groupecreer"), {"nom": 2, "semestre": 1})  # numéro pris
        self.assertFragment(reponse, "is-invalid")
        reponse = self.post_htmx(self.url("groupecreer"), {"nom": 31, "semestre": 1})
        self.assertFragment(reponse, "is-invalid")
        self.assertEqual(Groupe.objects.filter(classe=self.mpsi).count(), 6)

    def test_trente_groupes(self):
        for nom in range(7, 31):
            Groupe.objects.create(nom=nom, classe=self.mpsi)
        self.assertNotIn("Nouveau groupe</a>", self.client.get(self.url("groupe")).content.decode())
        self.assertFragment(self.get_htmx(self.url("groupecreer")), "Les 30 numéros de groupe sont déjà pris.")

    def test_second_semestre(self):
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        self.post_htmx(self.url("groupemodif", self.groupes[1].pk), {"nom": 2, "eleve0": eleve.pk, "semestre": 2})
        eleve.refresh_from_db()
        self.assertEqual((eleve.groupe, eleve.groupe2), (self.groupes[0], self.groupes[1]))


class PlacerTests(BaseGroupes):

    def placer(self, eleve, groupe=None, echange=None, semestre=1):
        donnees = {"eleve": eleve.pk, "groupe": groupe.pk if groupe else "", "semestre": semestre}
        if echange:
            donnees["echange"] = echange.pk
        return self.post_htmx(self.url("groupeplacer"), donnees)

    def test_retrait_puis_placement(self):
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        reponse = self.placer(eleve)
        self.assertFragment(reponse, 'id="groupes-zone"', 'id="sans-groupe-nombre">1<', 'hx-swap-oob="true"')
        eleve.refresh_from_db()
        self.assertIsNone(eleve.groupe)
        reponse = self.placer(eleve, self.groupes[0])
        eleve.refresh_from_db()
        self.assertEqual(eleve.groupe, self.groupes[0])
        self.assertIn("ec-mis-a-jour", reponse.content.decode())

    def test_groupe_complet(self):
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        reponse = self.placer(eleve, self.groupes[1])
        self.assertNotification(reponse, "Le groupe 2 est complet")
        eleve.refresh_from_db()
        self.assertEqual(eleve.groupe, self.groupes[0])

    def test_echange(self):
        a = Eleve.objects.filter(groupe=self.groupes[0]).first()
        b = Eleve.objects.filter(groupe=self.groupes[1]).first()
        self.placer(a, self.groupes[1], echange=b)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.groupe, b.groupe), (self.groupes[1], self.groupes[0]))
        # échange avec un élève sans groupe : refusé sans erreur (rien ne change)
        Eleve.objects.filter(pk=b.pk).update(groupe=None)
        self.placer(a, None, echange=b)
        a.refresh_from_db()
        self.assertEqual(a.groupe, self.groupes[1])

    def test_get_refuse(self):
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        reponse = self.client.get(self.url("groupeplacer"), {"eleve": eleve.pk, "groupe": ""})
        self.assertEqual(reponse.status_code, 302)
        eleve.refresh_from_db()
        self.assertEqual(eleve.groupe, self.groupes[0])

    def test_second_semestre(self):
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        self.placer(eleve, self.groupes[0], semestre=2)
        eleve.refresh_from_db()
        self.assertEqual((eleve.groupe, eleve.groupe2), (self.groupes[0], self.groupes[0]))
        # classe sans semestres : le semestre 2 demandé est ignoré
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=False)
        self.placer(eleve, None, semestre=2)
        eleve.refresh_from_db()
        self.assertEqual((eleve.groupe, eleve.groupe2), (None, self.groupes[0]))


class SuppressionTests(BaseGroupes):

    def test_groupe_du_colloscope(self):
        groupe = self.groupes[0]
        self.assertTrue(Colle.objects.filter(groupe=groupe).exists())
        reponse = self.post_htmx(self.url("groupesuppr", groupe.pk))
        self.assertNotification(reponse, "Impossible de supprimer le groupe 1 : il figure dans")
        self.assertTrue(Groupe.objects.filter(pk=groupe.pk).exists())

    def test_suppression(self):
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        groupe = self.nouveau_groupe(eleves=[eleve])
        self.assertEqual(self.client.get(self.url("groupesuppr", groupe.pk)).status_code, 302)  # GET : rien
        self.assertTrue(Groupe.objects.filter(pk=groupe.pk).exists())
        reponse = self.post_htmx(self.url("groupesuppr", groupe.pk), {"semestre": 1})
        self.assertNotification(reponse, "Groupe 20 supprimé.")
        self.assertFalse(Groupe.objects.filter(pk=groupe.pk).exists())
        eleve.refresh_from_db()
        self.assertIsNone(eleve.groupe)
        self.assertEqual(eleve.classe, self.mpsi)


class SemestresTests(BaseGroupes):

    def test_activation_recopie_puis_conserve(self):
        self.assertFalse(Eleve.objects.filter(classe=self.mpsi, groupe2__isnull=False).exists())
        reponse = self.client.post(self.url("groupeSwap"), {"semestres": "on"})
        self.assertRedirects(reponse, self.url("groupe"), fetch_redirect_response=False)
        self.assertTrue(Classe.objects.get(pk=self.mpsi.pk).semestres)
        for eleve in Eleve.objects.filter(classe=self.mpsi):
            self.assertEqual(eleve.groupe2_id, eleve.groupe_id)
        # composition propre au second semestre, conservée si l'on décoche puis recoche
        eleve = Eleve.objects.filter(groupe=self.groupes[0]).first()
        Eleve.objects.filter(pk=eleve.pk).update(groupe2=None)
        self.client.post(self.url("groupeSwap"), {})
        self.assertFalse(Classe.objects.get(pk=self.mpsi.pk).semestres)
        self.client.post(self.url("groupeSwap"), {"semestres": "on"})
        eleve.refresh_from_db()
        self.assertIsNone(eleve.groupe2)
        # GET : rien ne change ; htmx : changement de page
        self.client.get(self.url("groupeSwap"))
        self.assertTrue(Classe.objects.get(pk=self.mpsi.pk).semestres)
        self.assertHxRedirect(self.post_htmx(self.url("groupeSwap"), {}), self.url("groupe"))

    def test_recopier(self):
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        reponse = self.client.post(self.url("groupecopie"))
        self.assertRedirects(reponse, self.url("groupe") + "?semestre=2", fetch_redirect_response=False)
        for eleve in Eleve.objects.filter(classe=self.mpsi):
            self.assertEqual(eleve.groupe2_id, eleve.groupe_id)


class ExportsTests(BaseGroupes):

    def test_excel(self):
        reponse = self.client.get(self.url("groupexlsx"))
        self.assertIn("groupes_MPSI.xlsx", reponse["Content-Disposition"])
        feuille = load_workbook(BytesIO(reponse.content)).active
        lignes = list(feuille.iter_rows(values_only=True))
        self.assertEqual(lignes[0], ("groupe", "eleve 1", "eleve 2", "eleve 3"))
        self.assertEqual(len(lignes), 7)
        self.assertEqual(lignes[1][0], 1)


def eleve_fictif(pk, nom, prenom):
    return SimpleNamespace(pk=pk, user=SimpleNamespace(last_name=nom, first_name=prenom))


class RapprochementTests(SimpleTestCase):
    """Rapprochement des lignes du fichier et des élèves (sans base de données)."""

    ELEVES = [("L'Héritier-Faure", "Hugo"), ("Poysat Sansone", "Léa"), ("Dupont", "Pierre"), ("Dupond", "Paul"),
              ("Martin", "Jean-Baptiste"), ("Müller", "Zoé"), ("Petit", "Inès"), ("Petit", "Inès")]

    def rapprocher(self, *lignes):
        eleves = [eleve_fictif(i, nom, prenom) for i, (nom, prenom) in enumerate(self.ELEVES)]
        objets = [LigneImport(nom, prenom, 1) for nom, prenom in lignes]
        rapprocher(objets, eleves)
        return [(o.eleve.pk if o.eleve else None, o.approchee) for o in objets]

    def test_exact(self):
        self.assertEqual(self.rapprocher(("DUPONT", "pierre"), ("l heritier faure", "hugo"), ("Muller", "Zoe")),
                         [(2, False), (0, False), (5, False)])

    def test_colonnes_inversees_ou_case_unique(self):
        self.assertEqual(self.rapprocher(("Pierre", "Dupont"), ("DUPOND Paul", ""), ("Zoé Müller", "")),
                         [(2, False), (3, False), (5, False)])

    def test_fautes_de_frappe(self):
        self.assertEqual(self.rapprocher(("Duppont", "Piere"), ("Mulller", "Zoe")), [(2, True), (5, True)])

    def test_nom_compose(self):
        self.assertEqual(self.rapprocher(("Faure", "Hugo"), ("Sansone", "Léa")), [(0, True), (1, True)])
        self.assertEqual(self.rapprocher(("l'hériter", "Hugo"), ("Poysat", "Lea")), [(0, True), (1, True)])
        self.assertEqual(self.rapprocher(("Martin", "Jean")), [(4, True)])

    def test_exact_avant_approche(self):
        # « Dupond Pierre » ressemble à Dupont Pierre, mais celui-ci correspond exactement à une
        # ligne suivante : il lui revient, et la première ligne reste sans élève
        self.assertEqual(self.rapprocher(("Dupond", "Pierre"), ("Dupont", "Pierre")), [(None, False), (2, False)])
        self.assertEqual(self.rapprocher(("Dupond", "Pierre")), [(2, True)])

    def test_sans_correspondance_ambigue_ou_doublon(self):
        self.assertEqual(self.rapprocher(("Inconnu", "Paul"), ("Petit", "Inès"), ("Faure", "Léa")),
                         [(None, False), (None, False), (None, False)])
        self.assertEqual(self.rapprocher(("Dupont", "Pierre"), ("Dupont", "Pierre")), [(2, False), (None, False)])

    def test_blocs(self):
        lignes = [["Nom", "Prénom"], ["A", "a"], ["B", "b", "ignoré"], ["", ""], [], [" ", ""], ["C", "c"], [""], ["D"]]
        blocs = lire_groupes(lignes)
        self.assertEqual([[str(l) for l in bloc] for bloc in blocs], [["A a", "B b"], ["C c"], ["D"]])
        self.assertEqual([bloc[0].groupe for bloc in blocs], [1, 2, 3])
        self.assertEqual(len(lire_groupes([["Dupont", "Pierre"]])), 1)  # sans en-têtes


class ImportTests(BaseGroupes):

    def setUp(self):
        super().setUp()
        self.eleves = list(Eleve.objects.filter(classe=self.mpsi).select_related("user").order_by("user__last_name", "user__first_name"))

    def fichier_csv(self, blocs, nom="groupes.csv"):
        lignes = ["Nom;Prénom"]
        for bloc in blocs:
            lignes += ["{};{}".format(n, p) for n, p in bloc] + [";"]
        return SimpleUploadedFile(nom, "\n".join(lignes).encode("cp1252"), content_type="text/csv")

    def fichier_xlsx(self, blocs):
        classeur = Workbook()
        feuille = classeur.active
        feuille.append(["Nom", "Prénom"])
        for bloc in blocs:
            for ligne in bloc:
                feuille.append(list(ligne))
            feuille.append([])
            feuille.append([])
        tampon = BytesIO()
        classeur.save(tampon)
        return SimpleUploadedFile("groupes.xlsx", tampon.getvalue())

    def noms(self, *eleves):
        return [(e.user.last_name, e.user.first_name) for e in eleves]

    def test_page(self):
        self.assertPageEntiere(self.client.get(self.url("groupeimport")), "Format attendu", "data-ec-confirmer")
        self.assertNotIn("Second semestre", self.client.get(self.url("groupeimport")).content.decode())

    def test_import_csv(self):
        e = self.eleves
        blocs = [self.noms(e[0], e[1], e[2]), self.noms(e[3]) + [("Inconnu", "Personne")],
                 [(e[4].user.last_name.upper() + "x", e[4].user.first_name)]]
        reponse = self.client.post(self.url("groupeimport"), {"fichier": self.fichier_csv(blocs)}, follow=True)
        self.assertRedirects(reponse, self.url("groupe"))
        contenu = reponse.content.decode()
        self.assertIn("Groupes importés : 5 élèves placés dans 3 groupes.", contenu)
        self.assertIn("les groupes 4, 5, 6 sont désormais vides", contenu)
        self.assertIn("Inconnu Personne (groupe 2)", contenu)
        self.assertIn("Correspondances approchées", contenu)
        g = {groupe.nom: groupe for groupe in Groupe.objects.filter(classe=self.mpsi)}
        self.assertEqual(self.membres(g[1]), set(e[:3]))
        self.assertEqual(self.membres(g[2]), {e[3]})
        self.assertEqual(self.membres(g[3]), {e[4]})
        self.assertEqual(self.membres(g[4]), set())
        self.assertEqual(Eleve.objects.filter(classe=self.mpsi, groupe=None).count(), 13)
        self.assertEqual(Groupe.objects.filter(classe=self.mpsi).count(), 6)  # groupes vidés, pas supprimés

    def test_import_excel_au_second_semestre(self):
        Classe.objects.filter(pk=self.mpsi.pk).update(semestres=True)
        self.assertIn("Second semestre", self.client.get(self.url("groupeimport")).content.decode())
        e = self.eleves
        avant = {eleve.pk: eleve.groupe_id for eleve in e}
        reponse = self.client.post(self.url("groupeimport"), {"fichier": self.fichier_xlsx([self.noms(e[0], e[1])] * 1 + [self.noms(e[2])]), "semestre": 2})
        self.assertRedirects(reponse, self.url("groupe") + "?semestre=2", fetch_redirect_response=False)
        g = {groupe.nom: groupe for groupe in Groupe.objects.filter(classe=self.mpsi)}
        self.assertEqual(self.membres(g[1], "groupe2"), {e[0], e[1]})
        self.assertEqual(self.membres(g[2], "groupe2"), {e[2]})
        self.assertEqual({eleve.pk: eleve.groupe_id for eleve in Eleve.objects.filter(classe=self.mpsi)}, avant)

    def test_nouveaux_groupes_crees(self):
        e = self.eleves
        blocs = [self.noms(eleve) for eleve in e[:8]]  # 8 groupes d'un élève
        self.client.post(self.url("groupeimport"), {"fichier": self.fichier_csv(blocs)})
        self.assertEqual(Groupe.objects.filter(classe=self.mpsi).count(), 8)
        self.assertEqual(self.membres(Groupe.objects.get(classe=self.mpsi, nom=8)), {e[7]})

    def test_refus(self):
        e = self.eleves
        avant = {eleve.pk: eleve.groupe_id for eleve in e}
        reponse = self.client.post(self.url("groupeimport"), {"fichier": self.fichier_csv([self.noms(*e[:4])])})
        self.assertPageEntiere(reponse, "le groupe 1 en compte davantage")
        reponse = self.client.post(self.url("groupeimport"), {"fichier": SimpleUploadedFile("vide.csv", b"Nom;Prenom\n")})
        self.assertPageEntiere(reponse, "ne contient aucun élève")
        reponse = self.client.post(self.url("groupeimport"), {"fichier": SimpleUploadedFile("faux.xlsx", b"PK\x03\x04nimportequoi")})
        self.assertPageEntiere(reponse, "Fichier illisible")
        self.assertEqual({eleve.pk: eleve.groupe_id for eleve in Eleve.objects.filter(classe=self.mpsi)}, avant)

    def test_secretariat(self):
        autoriser_secretariat()
        self.client.logout()
        self.connecter(SECRETARIAT)
        e = self.eleves
        reponse = self.client.post(self.url("groupeimport", role="secret"), {"fichier": self.fichier_csv([self.noms(*e[:3])])})
        self.assertRedirects(reponse, self.url("groupe", role="secret"), fetch_redirect_response=False)
        self.assertEqual(self.membres(Groupe.objects.get(classe=self.mpsi, nom=1)), set(e[:3]))
