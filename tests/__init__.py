"""Tests automatisés d'e-colle : `.venv\\python.exe manage.py test`.

Les tests sont regroupés dans ce paquet à la racine du projet : les dossiers des applications
(`accueil/`, `colleur/`…) contiennent un fichier `__init.py__` (nom historique, sans le second
tiret bas) et ne sont donc pas de vrais paquets Python, ce qui empêche unittest d'y chercher des
tests.
"""
