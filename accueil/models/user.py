from django.contrib.auth.models import AbstractUser
from django.db import models
from . import Destinataire, Information


class User(AbstractUser):
    eleve = models.OneToOneField("Eleve", null=True, on_delete=models.CASCADE)
    colleur = models.OneToOneField("Colleur", null=True, on_delete=models.CASCADE)
    # Thème = palette + mode. La palette Ardoise (par défaut) s'écrit sans préfixe, si bien que les
    # valeurs d'avant les palettes (auto, clair, sombre) la désignent ; la palette classique porte le
    # préfixe « classique- ». Lire le champ par theme_palette / theme_mode, l'écrire par valeur_theme.
    PALETTES = (('ardoise', 'Ardoise'), ('classique', 'Classique'))
    MODES = (('auto', "Automatique (selon l'appareil)"), ('clair', 'Clair'), ('sombre', 'Sombre'))
    THEMES = (
        ('auto', "Ardoise · automatique"), ('clair', "Ardoise · clair"), ('sombre', "Ardoise · sombre"),
        ('classique-auto', "Classique · automatique"), ('classique-clair', "Classique · clair"),
        ('classique-sombre', "Classique · sombre"),
    )
    # le champ s'appelle « css » pour des raisons historiques (il contenait le nom d'une feuille de style)
    css = models.CharField(
        verbose_name="Thème",
        default='auto',
        choices=THEMES,
        max_length=50,
    )

    @staticmethod
    def valeur_theme(palette, mode):
        """Valeur du champ css pour une palette et un mode (non vérifiés : le formulaire s'en charge)."""
        return mode if palette == 'ardoise' else "{}-{}".format(palette, mode)

    @property
    def theme_palette(self):
        """ardoise | classique"""
        return 'classique' if self.css.startswith('classique-') else 'ardoise'

    @property
    def theme_mode(self):
        """auto | clair | sombre"""
        mode = self.css.rpartition('-')[2]
        return mode if mode in dict(self.MODES) else 'auto'

    def totalmessages(self):
        return Destinataire.objects.filter(user=self).count()

    def messagesnonlus(self):
        return Destinataire.objects.filter(user=self,lu=False).count()

    def get_info(self):
        if self.colleur:
            return Information.objects.filter(destinataire=1).order_by('-date')
        if self.eleve:
            return Information.objects.filter(destinataire=2).order_by('-date')

    def __str__(self):
        return "{} {}".format(self.first_name.title(),self.last_name.upper())
