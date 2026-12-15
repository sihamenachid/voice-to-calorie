import requests
import pandas as pd
import os

# Load local CSV as fallback
_csv_path = os.path.join(os.path.dirname(__file__), "aliments_marocains.csv")
df_local = pd.read_csv(_csv_path)

# Darija → French/English translation for Open Food Facts search
DARIJA_TO_FR = {
    "djaj": "poulet", "djaj_beldi": "poulet fermier", "dinde": "dinde",
    "lhm_ghnmi": "agneau", "lhm_m3zi": "chevre viande", "lhm_bgri": "boeuf",
    "lhout": "poisson", "hamam": "pigeon", "crevettes": "crevettes",
    "thon": "thon", "sardine": "sardine", "merlan": "merlan",
    "kefta": "kefta boeuf", "bida": "oeuf",
    "smeeda": "semoule", "riz": "riz", "khobz": "pain",
    "msemen": "msemen crepe marocaine", "baghrir": "baghrir",
    "harcha": "harcha semoule", "meloui": "meloui",
    "chebakia": "chebakia patisserie", "sellou": "sellou",
    "tamr": "dattes", "zbib": "raisins secs", "berkouk": "pruneaux",
    "tin": "figues", "mshmash": "abricot", "rommane": "grenade",
    "teffah": "pomme", "limon": "citron", "brtqal": "orange", "mouz": "banane",
    "inab": "raisin", "bttikh": "pasteque",
    "btata": "pomme de terre", "tamatim": "tomate", "bsla": "oignon",
    "khizo": "carotte", "lft": "navet", "courgette": "courgette",
    "felfel": "poivron", "kharshef": "artichaut", "kromb": "chou",
    "jelbana": "petits pois", "loubia": "haricots blancs",
    "hemmas": "pois chiches", "adas": "lentilles", "foul": "feves",
    "zitoun": "olives", "citron_confit": "citron confit",
    "zit": "huile olive", "zibda": "beurre", "smen": "beurre rance",
    "loz": "amandes", "joz": "noix", "fsdoq": "pistaches",
    "asel": "miel", "skkar": "sucre", "fromage": "fromage",
    "lben": "lben lait fermente", "leben": "lait fermente",
    "hlib": "lait", "raib": "yaourt",
    "atay": "the vert", "qahwa": "cafe",
    "bissara": "bissara soupe feves", "zaalouk": "zaalouk aubergine",
    "taktouka": "taktouka poivron tomate", "chermoula": "chermoula",
    "maaqouda": "maaqouda galette pomme de terre",
    "frites": "frites pommes de terre",
}

def chercher_openfoodfacts(nom):
    """Search Open Food Facts API — external source."""
    search_term = DARIJA_TO_FR.get(nom.lower(), nom)
    url = "https://world.openfoodfacts.org/api/v2/search"
    params = {
        "search_terms": search_term,
        "fields": "product_name,nutriments",
        "page_size": 5,
        "json": "true"
    }
    headers = {"User-Agent": "VoiceToCalorie/1.0 (university project)"}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=8)
        if response.status_code != 200:
            return None
        data = response.json()
        for produit in data.get("products", []):
            n = produit.get("nutriments", {})
            calories = n.get("energy-kcal_100g") or n.get("energy_100g")
            if calories and float(calories) > 0:
                return {
                    "nom": produit.get("product_name", nom),
                    "calories_100g": round(float(calories), 1),
                    "proteines_100g": round(float(n.get("proteins_100g", 0)), 1),
                    "lipides_100g": round(float(n.get("fat_100g", 0)), 1),
                    "glucides_100g": round(float(n.get("carbohydrates_100g", 0)), 1),
                    "source": "openfoodfacts"
                }
    except:
        pass
    return None

def chercher_local(nom):
    """Search local CSV as fallback."""
    nom_clean = nom.lower().strip().replace(" ", "_").replace("'", "")
    ligne = df_local[df_local["nom"].str.lower() == nom_clean]
    if not ligne.empty:
        r = ligne.iloc[0]
        return {
            "nom": nom,
            "calories_100g": float(r["calories_100g"]),
            "proteines_100g": float(r["proteines_100g"]),
            "lipides_100g": float(r["lipides_100g"]),
            "glucides_100g": float(r["glucides_100g"]),
            "source": "local (CSV)"
        }
    ligne = df_local[df_local["nom"].str.contains(nom_clean, case=False, na=False)]
    if not ligne.empty:
        r = ligne.iloc[0]
        return {
            "nom": nom,
            "calories_100g": float(r["calories_100g"]),
            "proteines_100g": float(r["proteines_100g"]),
            "lipides_100g": float(r["lipides_100g"]),
            "glucides_100g": float(r["glucides_100g"]),
            "source": "local (CSV)"
        }
    return None

def get_nutrition(nom):
    """
    Main function: Open Food Facts first (external source), 
    then local CSV as fallback.
    """
    # 1. Local CSV first (consistent values for known Moroccan foods)
    resultat = chercher_local(nom)
    if resultat:
        return resultat

    # 2. Open Food Facts API (external source for unknown foods)
    resultat = chercher_openfoodfacts(nom)
    if resultat:
        return resultat

    # 3. Default values if nothing found
    return {
        "nom": nom,
        "calories_100g": 100.0,
        "proteines_100g": 5.0,
        "lipides_100g": 3.0,
        "glucides_100g": 15.0,
        "source": "defaut"
    }
