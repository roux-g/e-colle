from django.contrib.auth.models import AbstractUser
from django.db import models
from . import Destinataire, Information


class User(AbstractUser):
    eleve = models.OneToOneField("Eleve", null=True, on_delete=models.CASCADE)
    colleur = models.OneToOneField("Colleur", null=True, on_delete=models.CASCADE)
    THEMES = (('auto', "Automatique (selon l'appareil)"), ('clair', 'Clair'), ('sombre', 'Sombre'))
    # le champ s'appelle « css » pour des raisons historiques (il contenait le nom d'une feuille de style)
    css = models.CharField(
        verbose_name="Thème",
        default='auto',
        choices=THEMES,
        max_length=50,
    )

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
