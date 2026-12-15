import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import spacy
from backend.api_nutrition import get_nutrition
from backend.database import save_meal, creer_base

CONVERSIONS = {
    "assiette": 250, "bol": 300, "verre": 200,
    "portion": 200, "louche": 150, "tasse": 250,
    "tranche": 80, "tranches": 80, "morceau": 100,
    "morceaux": 100, "boulette": 50, "boulettes": 50,
    "sandwich": 200, "plat": 350, "tebsil": 250,
    "kas": 200, "bri3at": 80, "ksan": 200,
    "g": 1, "kg": 1000,
}

POIDS_UNITAIRE = {
    # Fruits & dattes (par pièce)
    "datte": 20, "dattes": 20, "tamr": 20, "tamrat": 20,
    "tin": 50, "mshmash": 35, "teffah": 150, "mouz": 120,
    "brtqal": 150, "limon": 60, "rommane": 200,
    # Oeufs
    "oeuf": 60, "oeufs": 60, "bida": 60,
    # Olives (par pièce)
    "olive": 5, "olives": 5, "zitoun": 5,
    # Pâtisseries & pains (par pièce)
    "chebakia": 30, "msemen": 80, "msammen": 80,
    "baghrir": 60, "brique": 80, "meloui": 90,
    "kaab_ghzal": 25, "ghriba": 20,
    # Condiments & liquides (par cuillère à soupe = 15-30g)
    "asel": 30, "miel": 30, "zibda": 20, "zit": 15,
    "smen": 15, "chermoula": 30,
    # Boissons (par verre = 200ml)
    "lben": 200, "leben": 200, "hlib": 200, "atay": 200,
    "qahwa": 150, "jus_limon": 200, "jus_brtqal": 200,
}

QUANTITES_TEXTE = {
    "un": 1, "une": 1, "deux": 2, "trois": 3,
    "quatre": 4, "cinq": 5, "demi": 0.5,
    "grand": 1, "grande": 1, "petit": 1,
    "wahed": 1, "juj": 2, "telt": 3, "rbaa": 4,
}

def charger_modele():
    print("Chargement du modele NER...")
    return spacy.load("ner/model/model-best")

def convertir_quantite(q):
    try:
        return float(q)
    except:
        return QUANTITES_TEXTE.get(q.lower(), 1)

def est_aliment_unitaire(nom):
    nom_lower = nom.lower()
    for key, poids in POIDS_UNITAIRE.items():
        if key in nom_lower:
            return poids
    return None

def extraire_entites_structurees(nlp, texte):
    doc = nlp(texte)
    entites = []
    for ent in doc.ents:
        entites.append({
            "texte": ent.text,
            "label": ent.label_,
            "debut": ent.start,
            "fin": ent.end
        })

    aliments = [e for e in entites if e["label"] == "ALIMENT"]
    quantites = [e for e in entites if e["label"] == "QUANTITE"]
    unites = [e for e in entites if e["label"] == "UNITE"]

    aliments_structures = []
    for i, aliment in enumerate(aliments):
        if i == 0:
            qtes_avant = [q for q in quantites if q["fin"] <= aliment["debut"]]
            unites_avant = [u for u in unites if u["fin"] <= aliment["debut"]]
            qte = qtes_avant[-1] if qtes_avant else None
            unite = unites_avant[-1] if unites_avant else None
        else:
            aliment_prec = aliments[i-1]
            qtes_entre = [q for q in quantites
                         if q["debut"] > aliment_prec["fin"]
                         and q["fin"] <= aliment["debut"]]
            unites_entre = [u for u in unites
                           if u["debut"] > aliment_prec["fin"]
                           and u["fin"] <= aliment["debut"]]
            qte = qtes_entre[-1] if qtes_entre else None
            unite = unites_entre[-1] if unites_entre else None

        poids_unit = est_aliment_unitaire(aliment["texte"])

        if poids_unit and qte:
            qty_num = convertir_quantite(qte["texte"])
            grammes = qty_num * poids_unit
            if qty_num == int(qty_num):
                qte_affichee = f"{int(qty_num)} unité(s)"
            else:
                qte_affichee = f"{qty_num} unité(s)"
        elif poids_unit:
            grammes = poids_unit
            qte_affichee = "1 unité"
        elif qte and unite:
            grammes = convertir_quantite(qte["texte"]) * CONVERSIONS.get(unite["texte"].lower(), 100)
            qte_affichee = str(qte["texte"]) + " " + str(unite["texte"])
        elif unite:
            grammes = CONVERSIONS.get(unite["texte"].lower(), 100)
            qte_affichee = "1 " + str(unite["texte"])
        else:
            grammes = 100
            qte_affichee = "100g"

        aliments_structures.append({
            "aliment": aliment["texte"],
            "grammes": grammes,
            "qte_affichee": qte_affichee
        })

    return aliments_structures


# Darija singular/plural normalization
DARIJA_NORMALIZE = {
    "msemna": "msemen", "msemnat": "msemen", "msamna": "msemen",
    "bghrira": "baghrir", "baghrirat": "baghrir",
    "hrrira": "harira", "lhrira": "harira",
    "tajin": "tajine", "tjin": "tajine",
    "djaja": "djaj", "djajat": "djaj", "poulet": "djaj",
    "lhma": "lhm", "viande": "lhm",
    "btata": "btata", "btatat": "btata",
    "tamra": "tamr", "tamrat": "tamr", "datte": "tamr",
    "zitona": "zitoun", "zitounat": "zitoun",
    "bida": "bida", "bidat": "bida",
    "khobza": "khobz", "pain": "khobz",
    "fromage": "fromage", "jben": "fromage",
}

def normaliser_darija(texte):
    words = texte.lower().split()
    result = []
    for w in words:
        w_clean = w.strip(".,!?")
        result.append(DARIJA_NORMALIZE.get(w_clean, w))
    return " ".join(result)

def traiter_repas(texte, nlp, sauvegarder=True):
    texte = normaliser_darija(texte)
    print("Analyse : " + texte)
    print("-" * 55)
    aliments_structures = extraire_entites_structurees(nlp, texte)

    if not aliments_structures:
        print("Aucun aliment detecte")
        return None

    resultats = []
    for item in aliments_structures:
        aliment = item["aliment"]
        grammes = item["grammes"]
        qte_affichee = item["qte_affichee"]
        nutrition = get_nutrition(aliment)
        facteur = grammes / 100

        calories = round(nutrition["calories_100g"] * facteur, 1)
        proteines = round(nutrition["proteines_100g"] * facteur, 1)
        lipides = round(nutrition["lipides_100g"] * facteur, 1)
        glucides = round(nutrition["glucides_100g"] * facteur, 1)

        resultat = {
            "nom": aliment,
            "quantite": grammes,
            "unite": "g",
            "quantite_affichee": qte_affichee,
            "calories": calories,
            "proteines": proteines,
            "lipides": lipides,
            "glucides": glucides,
            "source": nutrition["source"]
        }
        resultats.append(resultat)
        print("  " + aliment.ljust(15) + " " + qte_affichee.ljust(20) +
              " -> " + str(int(calories)) + " kcal (" + str(int(grammes)) + "g)")

    total_cal = sum(r["calories"] for r in resultats)
    total_prot = sum(r["proteines"] for r in resultats)
    total_lip = sum(r["lipides"] for r in resultats)
    total_gluc = sum(r["glucides"] for r in resultats)

    print("  TOTAL -> " + str(int(total_cal)) + " kcal")
    print("  Proteines: " + str(round(total_prot,1)) + "g | " +
          "Lipides: " + str(round(total_lip,1)) + "g | " +
          "Glucides: " + str(round(total_gluc,1)) + "g")

    if sauvegarder:
        repas_id = save_meal(texte, resultats)
        print("  Sauvegarde ID: " + str(repas_id))

    return {
        "texte": texte,
        "aliments": resultats,
        "total_calories": total_cal,
        "total_proteines": total_prot,
        "total_lipides": total_lip,
        "total_glucides": total_gluc
    }


if __name__ == "__main__":
    creer_base()
    nlp = charger_modele()
    phrases = [
        "Un bol de harira avec deux dattes",
        "Un verre de lben et trois dattes",
        "Quatre boulettes de kefta avec des frites",
        "klit wahed tebsil d couscous m3a djaj",
        "3andi wahed bol d harira m3a tamr",
    ]
    for phrase in phrases:
        traiter_repas(phrase, nlp)
# Alias for compatibility
traiter_repas_custom = traiter_repas
