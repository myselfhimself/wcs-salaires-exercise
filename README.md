 # Outil statistique RH du groupe
_Exercice Wild Code School 2026 - DevIA Agentique - fait avec 5% d'IA générative..._ 

 Cet outil affiche les statistiques de salaires du groupe en console, en JSON, en deux fichiers CSV ou dans une application Streamlit.

## Installation
 Ce projet nécessite [Click](https://click.palletsprojects.com/en/stable/), [Streamlit](https://streamlit.io/) et [JSON Schema](https://python-jsonschema.readthedocs.io/en/stable/).

```sh
pip install -r requirements.txt
```

## Lancement
La commande unique prend une base de données JSON facultative :

```sh
python3 salaires.py # lira employes-data.json
# ou
python3 salaires.py employes-data.json
```

Pour de l'aide :
```sh
python3 salaires.py --help # ou avec -h
```

Pour exporter en `.json` ou `.csv` :
```sh
python3 salaires.py -o sortie.json
```

Pour ouvrir l'application Streamlit :
```sh
python3 salaires.py --streamlit
```
Un fichier JSON peut être indiqué avec `python3 salaires.py --streamlit employes-data.json`.

Pour régler la verbosité :
```sh
python3 salaires.py -q # quiet
# ou
python3 salaires.py -v # verbose
```

## Licence
Domaine public

# Checklist pédagogique
### Modalités pédagogiques
1. Importation et Préparation des Données
    - [x] Charger le fichier JSON fourni contenant les informations des employés.
2. Calcul des Salaires Mensuels
   - [x] Pour chaque employé, calculer le salaire mensuel en tenant compte des heures supplémentaires.
   - [x] Les heures supplémentaires sont rémunérées à un taux majoré (1,5 fois le taux horaire normal) au-delà des heures contractuelles.
   - [x] Les heures contractuelles peuvent varier d'un employé à l'autre.
   - [x] Faites x4 semaines pour obtenir le salaire mensuel.

3. Calcul des Statistiques Salariales
    - [x] Calculer les statistiques globales pour l'ensemble de l'entreprise :
      - [x] Salaire moyen
      - [x] Salaire le plus élevé
      - [x] Salaire le plus bas
      - [x] Calculer les mêmes statistiques pour chaque filiale.
4. Affichage des Résultats
    - [x] Présenter les résultats de manière claire et lisible dans la console :
      - [x] Les salaires mensuels de chaque employé avec leur nom et poste.
      - [x] Les statistiques salariales globales et par filiale.
      - [x] Utiliser des messages formatés et structurés pour faciliter la lecture (espaces, indentations, etc.)
5. Qualité du Code
   - [x] Le code doit être parfaitement commenté.
   - [x] Utiliser des docstrings pour décrire les fonctions (inclure les entrées, les sorties, le rôle de la fonction).
   - [x] Utiliser des annotations de type (type hints) pour améliorer la lisibilité et la maintenance du code.
   - [x] Respecter les bonnes pratiques de nommage et de structuration du code.
6. Bonus 1 (Optionnel)
   - [x] Générer un fichier CSV ou Excel contenant les résultats :
     - [x] Les salaires mensuels des employés.
     - [x] Les statistiques salariales.
     - [x] Le fichier doit être structuré et exploitable par d'autres logiciels.​
7. Bonus 2 (Optionnel)
   - [x] Développer une application graphique simple pour afficher les résultats de manière interactive :
     - [x] Utiliser ~Tkinter~ ou **Streamlit**.
     - L'application peut permettre de :
       - [x] Visualiser les salaires par filiale.
       - [x] Afficher les statistiques salariales.
       - [x] Rechercher un employé spécifique.
