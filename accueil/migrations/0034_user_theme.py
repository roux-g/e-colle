from django.db import migrations, models


def feuilles_vers_themes(apps, schema_editor):
    """Les anciennes valeurs (noms de feuilles de style) deviennent le thème automatique."""
    User = apps.get_model("accueil", "User")
    User.objects.exclude(css__in=("auto", "clair", "sombre")).update(css="auto")


class Migration(migrations.Migration):

    dependencies = [
        ('accueil', '0033_planche_commentaire_colleur'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='css',
            field=models.CharField(choices=[('auto', "Automatique (selon l'appareil)"), ('clair', 'Clair'), ('sombre', 'Sombre')], default='auto', max_length=50, verbose_name='Thème'),
        ),
        migrations.RunPython(feuilles_vers_themes, migrations.RunPython.noop),
    ]
