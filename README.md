# Voice to Calorie

Application web qui estime les calories d'un repas à partir de la voix. L'utilisateur décrit son repas en français, avec des noms de plats et d'aliments marocains (darija), et l'application renvoie les calories et les macronutriments.

Exemple : « un bol de harira avec deux dattes » → aliments détectés, quantités en grammes, kcal, protéines, lipides, glucides.

## Fonctionnement

1. **Transcription** : l'audio est transcrit en texte avec Whisper (modèle `small`, langue française).
2. **Extraction (NER)** : un modèle spaCy entraîné détecte trois types d'entités : `ALIMENT`, `QUANTITE` et `UNITE`.
3. **Conversion** : les quantités sont converties en grammes (poids unitaires, mesures comme bol, verre, tebsil).
4. **Nutrition** : les valeurs viennent du fichier local `aliments_marocains.csv`, puis d'Open Food Facts si l'aliment est absent.
5. **Plats complexes** : tajine, couscous et harira proposent des variantes et une sélection d'ingrédients.
6. **Historique** : les repas sont enregistrés dans une base SQLite.

Une comparaison entre le NER spaCy et un NER par LLM (Claude) est disponible dans l'interface. Elle demande une clé API.

## Structure du projet

```
voice to calorie/
├── app.py                         # Application Flask et routes API
├── requirements.txt
├── config.env.example             # Modèle du fichier de configuration
├── backend/
│   ├── pipeline.py                # Extraction des entités et calcul des calories
│   ├── api_nutrition.py           # CSV local et Open Food Facts
│   ├── database.py                # Base SQLite (historique)
│   └── aliments_marocains.csv     # Base d'aliments marocains
├── ner/model/model-best/          # Modèle spaCy NER entraîné
├── templates/index.html           # Interface web
└── static/                        # JavaScript et CSS
```

## Installation

Prérequis : Python 3.10 ou plus récent et Git.

```
git clone https://github.com/sihamenachid/voice-to-calorie.git
cd voice-to-calorie
pip install -r requirements.txt pandas
```

## Configuration

Copier `config.env.example` en `config.env`, puis y mettre sa propre clé :

```
CLAUDE_API_KEY=votre_cle_ici
```

La clé n'est nécessaire que pour la comparaison spaCy / Claude. Ne jamais publier `config.env` : il est ignoré par Git.

## Lancement

Test rapide sans micro (texte vers calories) :

```
python backend/pipeline.py
```

Application complète :

```
python app.py
```

Ouvrir ensuite `http://127.0.0.1:5000` dans Chrome et autoriser le micro. Au premier enregistrement, Whisper télécharge son modèle (environ 460 Mo).

## Équipe

- Sihame Nachid : backend et application Flask (`app.py`, `backend/`)
- [Nom de la collègue] : interface, modèle NER et documentation (`templates/`, `static/`, `ner/`)
