from django import forms


class EditeurRiche(forms.Textarea):
    """Zone de texte remplacée dans le navigateur par l'éditeur Quill (public/javascript/editeur.js).

    Sans JavaScript, c'est une simple zone de texte. `barre` choisit la barre d'outils :
    « simple » (messages) ou « complete » (informations d'accueil : titres, couleurs, exposants).
    """

    def __init__(self, barre="simple", attrs=None):
        attrs = {"rows": 12, **(attrs or {}), "data-editeur": barre}
        super().__init__(attrs)

    def format_value(self, value):
        # le contenu est chargé dans l'éditeur sous forme de HTML : on le nettoie d'abord
        from accueil.texte_riche import nettoyer_html
        return nettoyer_html(super().format_value(value))

    @property
    def media(self):
        from accueil.statique import url_statique_versionnee
        return forms.Media(
            css={"all": (url_statique_versionnee("vendor/quill/quill.snow.css"),)},
            js=(url_statique_versionnee("vendor/quill/quill.js"), url_statique_versionnee("javascript/editeur.js")),
        )


class ChoixCouleur(forms.RadioSelect):
    """Choix d'une couleur (champ `couleur` d'une matière) : palette de pastilles dans un menu
    déroulant, dont le bouton montre la couleur choisie (gabarit partials/widgets/couleurs.html,
    ecolle.js section 10). Sans JavaScript, la palette est affichée directement."""
    template_name = "partials/widgets/couleurs.html"
    ec_personnalise = True  # rendu propre, pas la liste de boutons radio (accueil/formulaires.py)


class MenuCases(forms.CheckboxSelectMultiple):
    """Choix multiple dans un menu déroulant à cases à cocher (gabarit partials/widgets/menu_cases.html,
    ecolle.js section 10) : le bouton résume le choix (« Mathématiques, Physique… »). Pour des objets
    qui ont un attribut `couleur` (matières), chaque case est précédée de sa pastille.
    `vide` : texte du bouton quand rien n'est coché."""
    template_name = "partials/widgets/menu_cases.html"
    ec_personnalise = True

    def __init__(self, attrs=None, choices=(), vide="Aucun choix"):
        super().__init__(attrs, choices)
        self.vide = vide

    def get_context(self, name, value, attrs):
        contexte = super().get_context(name, value, attrs)
        contexte["widget"]["vide"] = self.vide
        return contexte

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        option["couleur"] = getattr(getattr(value, "instance", None), "couleur", None)
        return option


class ChampSuggestions(forms.TextInput):
    """Champ de texte avec une liste de suggestions du navigateur (`<datalist>`, sans JavaScript) :
    la frappe propose les valeurs de `suggestions` qui la contiennent, sans en imposer aucune.
    Exemple : nom d'une matière, proposé parmi les noms existants (`MatiereForm`)."""
    template_name = "partials/widgets/suggestions.html"

    def __init__(self, attrs=None, suggestions=()):
        super().__init__(attrs)
        self.suggestions = list(suggestions)

    def get_context(self, name, value, attrs):
        contexte = super().get_context(name, value, attrs)
        if self.suggestions:
            id_liste = "{}-suggestions".format(contexte['widget']['attrs'].get('id') or name)
            contexte['widget']['attrs']['list'] = id_liste
            contexte['widget']['id_liste'] = id_liste
            contexte['widget']['suggestions'] = self.suggestions
        return contexte
