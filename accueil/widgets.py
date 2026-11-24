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
