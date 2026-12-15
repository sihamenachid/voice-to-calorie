import sys, os, tempfile, json, subprocess, base64, urllib.request
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify, render_template
from backend.pipeline import traiter_repas, charger_modele
from backend.database import creer_base, get_historique, get_calories_par_jour, save_meal

# ── Load Gemini key from config.env ─────────────────────────────────────────
GEMINI_KEY = ""
GROQ_KEY = ""
OPENROUTER_KEY = ""
XAI_KEY = ""
CLAUDE_KEY = ""
config_path = os.path.join(os.path.dirname(__file__), "config.env")
if os.path.exists(config_path):
    for line in open(config_path):
        if line.startswith("GEMINI_API_KEY="):
            GEMINI_KEY = line.strip().split("=", 1)[1]
        if line.startswith("GROQ_API_KEY="):
            GROQ_KEY = line.strip().split("=", 1)[1]
        if line.startswith("OPENROUTER_API_KEY="):
            OPENROUTER_KEY = line.strip().split("=", 1)[1]
        elif line.startswith("XAI_API_KEY="):
            XAI_KEY = line.strip().split("=", 1)[1]
        elif line.startswith("CLAUDE_API_KEY="):
            CLAUDE_KEY = line.strip().split("=", 1)[1]

app = Flask(__name__)
creer_base()

# ── Load NER model once ──────────────────────────────────────────────────────
print("Loading NER model...")
nlp = charger_modele()
print("NER model ready!")

# ── Gemini transcription ─────────────────────────────────────────────────────
def gemini_transcribe(audio_bytes, mime_type="audio/webm"):
    if not GEMINI_KEY:
        return None, "No Gemini API key"
    try:
        b64 = base64.b64encode(audio_bytes).decode()
        payload = json.dumps({
            "contents": [{
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": b64}},
                    {"text": "Transcris exactement ce que dit cette personne. Elle parle en français avec des mots en darija marocain (noms de plats et aliments). Retourne uniquement le texte transcrit, sans explication."}
                ]
            }]
        }).encode()
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_KEY}",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text, None
    except Exception as e:
        return None, str(e)

# ── Claude NER (Anthropic) ───────────────────────────────────────────────────
def groq_ner(phrase, key=None):
    key = key or CLAUDE_KEY or XAI_KEY or OPENROUTER_KEY or GEMINI_KEY or GROQ_KEY
    if not key:
        return [], [], "No API key"
    try:
        prompt = f"""Extract food items and quantities from this sentence in Moroccan Darija or French.
Reply ONLY with valid JSON, no markdown: {{"aliments": ["..."], "quantites": ["..."]}}
Sentence: "{phrase}" """
        payload = json.dumps({
            "model": "claude-haiku-4-5-20251001",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 200
        }).encode()
        # Try chat/completions first, fallback to responses
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-api-key": key,
                "anthropic-version": "2023-06-01"
            }
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
            text = data["content"][0]["text"].strip()
            text = text.replace("```json","").replace("```","").strip()
            parsed = json.loads(text)
            return parsed.get("aliments", []), parsed.get("quantites", []), None
    except Exception as e:
        return [], [], str(e)

# ── Complex dishes data ───────────────────────────────────────────────────────
PLATS_COMPLEXES = {
    "tajine": {
        "label": "Tajine", "emoji": "🫕",
        "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/41/Tajine-cooking.jpg/640px-Tajine-cooking.jpg",
        "variantes": {
            "tajine_lhm_ghnmi": {
                "label": "Tajine Lhm Ghnmi (Agneau)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/41/Tajine-cooking.jpg/640px-Tajine-cooking.jpg",
                "ingredients": [
                    {"nom": "lhm_ghnmi", "label": "Lhm Ghnmi (Agneau)", "cal100": 250, "prot": 21, "lip": 18, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Lamb_chops.jpg/320px-Lamb_chops.jpg"},
                    {"nom": "btata", "label": "Btata (Pommes de terre)", "cal100": 77, "prot": 2, "lip": 0.1, "gluc": 17, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Potato_je.jpg/320px-Potato_je.jpg"},
                    {"nom": "bsla", "label": "Bsla (Oignon)", "cal100": 40, "prot": 1.1, "lip": 0.1, "gluc": 9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2e/Onions.jpg/320px-Onions.jpg"},
                    {"nom": "khizo", "label": "Khizo (Carotte)", "cal100": 41, "prot": 0.9, "lip": 0.2, "gluc": 10, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a2/Vegetarian-diet.jpg/320px-Vegetarian-diet.jpg"},
                    {"nom": "berkouk", "label": "Berkouk (Pruneaux)", "cal100": 240, "prot": 2.2, "lip": 0.4, "gluc": 63, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/19/Dried_Prunes.jpg/320px-Dried_Prunes.jpg"},
                    {"nom": "lft", "label": "Lft (Navet)", "cal100": 28, "prot": 0.9, "lip": 0.1, "gluc": 6, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Turnip_2622027.jpg/320px-Turnip_2622027.jpg"},
                    {"nom": "zitoun", "label": "Zitoun (Olives)", "cal100": 145, "prot": 1, "lip": 15, "gluc": 4, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/42/Olives_noirs.jpg/320px-Olives_noirs.jpg"},
                    {"nom": "zit", "label": "Zit (Huile d'olive)", "cal100": 884, "prot": 0, "lip": 100, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e9/Olijfolie.jpg/320px-Olijfolie.jpg"},
                ]
            },
            "tajine_djaj": {
                "label": "Tajine Djaj (Poulet)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Couscous_at_Essaouira.jpg/640px-Couscous_at_Essaouira.jpg",
                "ingredients": [
                    {"nom": "djaj", "label": "Djaj (Poulet)", "cal100": 165, "prot": 31, "lip": 3.6, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6d/Good_Food_Display_-_NCI_Visuals_Online.jpg/320px-Good_Food_Display_-_NCI_Visuals_Online.jpg"},
                    {"nom": "zitoun", "label": "Zitoun (Olives)", "cal100": 145, "prot": 1, "lip": 15, "gluc": 4, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/42/Olives_noirs.jpg/320px-Olives_noirs.jpg"},
                    {"nom": "citron_confit", "label": "Citron confit", "cal100": 29, "prot": 1.1, "lip": 0.3, "gluc": 9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/Lemons.jpg/320px-Lemons.jpg"},
                    {"nom": "btata", "label": "Btata (Pommes de terre)", "cal100": 77, "prot": 2, "lip": 0.1, "gluc": 17, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Potato_je.jpg/320px-Potato_je.jpg"},
                    {"nom": "bsla", "label": "Bsla (Oignon)", "cal100": 40, "prot": 1.1, "lip": 0.1, "gluc": 9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2e/Onions.jpg/320px-Onions.jpg"},
                    {"nom": "kharshef", "label": "Kharshef (Artichaut)", "cal100": 53, "prot": 2.9, "lip": 0.2, "gluc": 11, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7c/Artichaut_1.jpg/320px-Artichaut_1.jpg"},
                ]
            },
            "tajine_lhout": {
                "label": "Tajine Lhout (Poisson)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Grilled_fish_01.jpg/320px-Grilled_fish_01.jpg",
                "ingredients": [
                    {"nom": "lhout", "label": "Lhout (Poisson)", "cal100": 120, "prot": 22, "lip": 3, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Grilled_fish_01.jpg/320px-Grilled_fish_01.jpg"},
                    {"nom": "tamatim", "label": "Tamatim (Tomates)", "cal100": 18, "prot": 0.9, "lip": 0.2, "gluc": 3.9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/Tomato_je.jpg/320px-Tomato_je.jpg"},
                    {"nom": "felfel", "label": "Felfel (Poivrons)", "cal100": 31, "prot": 1, "lip": 0.3, "gluc": 6, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/72/Peppers_of_different_colours.jpg/320px-Peppers_of_different_colours.jpg"},
                    {"nom": "chermoula", "label": "Chermoula", "cal100": 60, "prot": 1, "lip": 4, "gluc": 5, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Fried_egg.jpg/320px-Fried_egg.jpg"},
                    {"nom": "zitoun", "label": "Zitoun (Olives)", "cal100": 145, "prot": 1, "lip": 15, "gluc": 4, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/42/Olives_noirs.jpg/320px-Olives_noirs.jpg"},
                ]
            },
        }
    },
    "couscous": {
        "label": "Couscous", "emoji": "🍲",
        "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Couscous_at_Essaouira.jpg/640px-Couscous_at_Essaouira.jpg",
        "variantes": {
            "couscous_djaj": {
                "label": "Couscous Djaj (Poulet)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Couscous_at_Essaouira.jpg/640px-Couscous_at_Essaouira.jpg",
                "ingredients": [
                    {"nom": "smeeda", "label": "Smeeda (Semoule)", "cal100": 360, "prot": 12, "lip": 1, "gluc": 75, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c9/Couscous-1.jpg/320px-Couscous-1.jpg"},
                    {"nom": "djaj", "label": "Djaj (Poulet)", "cal100": 165, "prot": 31, "lip": 3.6, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6d/Good_Food_Display_-_NCI_Visuals_Online.jpg/320px-Good_Food_Display_-_NCI_Visuals_Online.jpg"},
                    {"nom": "khizo", "label": "Khizo (Carotte)", "cal100": 41, "prot": 0.9, "lip": 0.2, "gluc": 10, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a2/Vegetarian-diet.jpg/320px-Vegetarian-diet.jpg"},
                    {"nom": "courgette", "label": "Courgette", "cal100": 17, "prot": 1.2, "lip": 0.3, "gluc": 3.1, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f6/Courgettes.jpg/320px-Courgettes.jpg"},
                    {"nom": "hemmas", "label": "Hemmas (Pois chiches)", "cal100": 164, "prot": 8.9, "lip": 2.6, "gluc": 27, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/GarbanzoBeans.jpg/320px-GarbanzoBeans.jpg"},
                    {"nom": "lft", "label": "Lft (Navet)", "cal100": 28, "prot": 0.9, "lip": 0.1, "gluc": 6, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Turnip_2622027.jpg/320px-Turnip_2622027.jpg"},
                ]
            },
            "couscous_lhm": {
                "label": "Couscous Lhm (Viande)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Couscous_at_Essaouira.jpg/640px-Couscous_at_Essaouira.jpg",
                "ingredients": [
                    {"nom": "smeeda", "label": "Smeeda (Semoule)", "cal100": 360, "prot": 12, "lip": 1, "gluc": 75, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c9/Couscous-1.jpg/320px-Couscous-1.jpg"},
                    {"nom": "lhm_ghnmi", "label": "Lhm Ghnmi (Agneau)", "cal100": 250, "prot": 21, "lip": 18, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Lamb_chops.jpg/320px-Lamb_chops.jpg"},
                    {"nom": "hemmas", "label": "Hemmas (Pois chiches)", "cal100": 164, "prot": 8.9, "lip": 2.6, "gluc": 27, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/GarbanzoBeans.jpg/320px-GarbanzoBeans.jpg"},
                    {"nom": "zbib", "label": "Zbib (Raisins secs)", "cal100": 299, "prot": 3.1, "lip": 0.5, "gluc": 79, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ec/Raisins.jpg/320px-Raisins.jpg"},
                    {"nom": "courgette", "label": "Courgette", "cal100": 17, "prot": 1.2, "lip": 0.3, "gluc": 3.1, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f6/Courgettes.jpg/320px-Courgettes.jpg"},
                    {"nom": "lft", "label": "Lft (Navet)", "cal100": 28, "prot": 0.9, "lip": 0.1, "gluc": 6, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Turnip_2622027.jpg/320px-Turnip_2622027.jpg"},
                ]
            },
            "couscous_bidawi": {
                "label": "Couscous Bidawi (7 légumes)",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Couscous_at_Essaouira.jpg/640px-Couscous_at_Essaouira.jpg",
                "ingredients": [
                    {"nom": "smeeda", "label": "Smeeda (Semoule)", "cal100": 360, "prot": 12, "lip": 1, "gluc": 75, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c9/Couscous-1.jpg/320px-Couscous-1.jpg"},
                    {"nom": "khizo", "label": "Khizo (Carotte)", "cal100": 41, "prot": 0.9, "lip": 0.2, "gluc": 10, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a2/Vegetarian-diet.jpg/320px-Vegetarian-diet.jpg"},
                    {"nom": "courgette", "label": "Courgette", "cal100": 17, "prot": 1.2, "lip": 0.3, "gluc": 3.1, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f6/Courgettes.jpg/320px-Courgettes.jpg"},
                    {"nom": "lft", "label": "Lft (Navet)", "cal100": 28, "prot": 0.9, "lip": 0.1, "gluc": 6, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ef/Turnip_2622027.jpg/320px-Turnip_2622027.jpg"},
                    {"nom": "hemmas", "label": "Hemmas (Pois chiches)", "cal100": 164, "prot": 8.9, "lip": 2.6, "gluc": 27, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/GarbanzoBeans.jpg/320px-GarbanzoBeans.jpg"},
                    {"nom": "zbib", "label": "Zbib (Raisins secs)", "cal100": 299, "prot": 3.1, "lip": 0.5, "gluc": 79, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ec/Raisins.jpg/320px-Raisins.jpg"},
                ]
            },
        }
    },
    "harira": {
        "label": "Harira", "emoji": "🍜",
        "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4b/Harira_Soup.jpg/640px-Harira_Soup.jpg",
        "variantes": {
            "harira_lhm": {
                "label": "Harira avec Viande",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4b/Harira_Soup.jpg/640px-Harira_Soup.jpg",
                "ingredients": [
                    {"nom": "lhm_ghnmi", "label": "Lhm (Viande)", "cal100": 250, "prot": 21, "lip": 18, "gluc": 0, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Lamb_chops.jpg/320px-Lamb_chops.jpg"},
                    {"nom": "adas", "label": "Adas (Lentilles)", "cal100": 116, "prot": 9, "lip": 0.4, "gluc": 20, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8c/Red_Lentils.jpg/320px-Red_Lentils.jpg"},
                    {"nom": "hemmas", "label": "Hemmas (Pois chiches)", "cal100": 164, "prot": 8.9, "lip": 2.6, "gluc": 27, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/GarbanzoBeans.jpg/320px-GarbanzoBeans.jpg"},
                    {"nom": "tamatim", "label": "Tamatim (Tomates)", "cal100": 18, "prot": 0.9, "lip": 0.2, "gluc": 3.9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/Tomato_je.jpg/320px-Tomato_je.jpg"},
                ]
            },
            "harira_vegetarienne": {
                "label": "Harira Végétarienne",
                "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4b/Harira_Soup.jpg/640px-Harira_Soup.jpg",
                "ingredients": [
                    {"nom": "adas", "label": "Adas (Lentilles)", "cal100": 116, "prot": 9, "lip": 0.4, "gluc": 20, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8c/Red_Lentils.jpg/320px-Red_Lentils.jpg"},
                    {"nom": "hemmas", "label": "Hemmas (Pois chiches)", "cal100": 164, "prot": 8.9, "lip": 2.6, "gluc": 27, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/GarbanzoBeans.jpg/320px-GarbanzoBeans.jpg"},
                    {"nom": "tamatim", "label": "Tamatim (Tomates)", "cal100": 18, "prot": 0.9, "lip": 0.2, "gluc": 3.9, "image": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/Tomato_je.jpg/320px-Tomato_je.jpg"},
                ]
            },
        }
    },
}

COMPLEX_KEYWORDS = list(PLATS_COMPLEXES.keys())

def detect_complex_dish(text):
    t = text.lower()
    for plat_key in COMPLEX_KEYWORDS:
        if plat_key in t:
            return plat_key
    return None

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/transcribe", methods=["POST"])
def transcribe():
    if "audio" not in request.files:
        return jsonify({"error": "No audio file"}), 400
    audio_file = request.files["audio"]
    raw_path, wav_path = None, None
    try:
        import whisper, subprocess
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            audio_file.save(f.name)
            raw_path = f.name

        wav_path = raw_path + "_16k.wav"
        subprocess.run(
            [ffmpeg_exe, "-y", "-i", raw_path,
             "-ar", "16000", "-ac", "1", "-f", "wav", wav_path],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        wmodel = whisper.load_model("small")
        result = wmodel.transcribe(
            wav_path, 
            language="fr",
            fp16=False,
            temperature=0.0,
            best_of=1,
            beam_size=5,
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
            initial_prompt="Je décris mon repas marocain: tajine, couscous, msemen, harira, lben, djaj, kefta, btata, zitoun"
        )
        texte = result["text"].strip()
        # Detect hallucination loop (repeated phrases)
        words = texte.split()
        if len(words) > 10:
            unique = len(set(words))
            if unique < len(words) * 0.3:  # less than 30% unique words = loop
                return jsonify({"error": "Audio non reconnu — parle plus clairement près du micro"}), 400
        plat = detect_complex_dish(texte)
        return jsonify({"text": texte, "complex_dish": plat})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        for p in [raw_path, wav_path]:
            if p:
                try: os.unlink(p)
                except: pass

@app.route("/api/analyze", methods=["POST"])
def analyze():
    data = request.json
    texte = data.get("text", "")
    if not texte:
        return jsonify({"error": "No text"}), 400
    plat = detect_complex_dish(texte)
    if plat:
        # Run NER to detect which ingredients were mentioned
        doc = nlp(texte)
        detected_foods = [ent.text.lower() for ent in doc.ents if ent.label_ == "ALIMENT"]
        return jsonify({"complex_dish": plat, "dish_data": PLATS_COMPLEXES[plat], "detected_foods": detected_foods})
    try:
        # ── SpaCy NER + nutrition ──
        result = traiter_repas(texte, nlp, sauvegarder=False)
        if not result or not result["aliments"]:
            return jsonify({"error": "Aucun aliment détecté"}), 404

        # ── Claude NER + nutrition ──
        try:
            from backend.api_nutrition import get_nutrition
            claude_aliments, _, _ = groq_ner(texte)
            if claude_aliments:
                claude_details = []
                # Use same portion sizes as SpaCy for fair comparison
                PORTIONS = {
                    "msemen": 80, "msammen": 80, "baghrir": 60, "khobz": 100,
                    "djaj": 200, "lhm": 200, "lhout": 200, "kefta": 100,
                    "btata": 150, "tamatim": 100, "bsla": 80, "khizo": 80,
                    "zitoun": 20, "asel": 30, "zibda": 20, "zit": 15,
                    "lben": 200, "hlib": 200, "atay": 200,
                    "jus_brtqal": 200, "jus brtqal": 200, "jus_limon": 200, "jus limon": 200, "jus_rommane": 200,
                    "tamr": 20, "zbib": 20, "mouz": 120,
                    "hemmas": 60, "adas": 60, "foul": 60,
                    "couscous": 200, "riz": 150, "smeeda": 150,
                }
                QTE_MOTS = {
                    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
                    "cinq": 5, "demi": 0.5, "wahed": 1, "juj": 2, "telt": 3,
                    "2": 2, "3": 3, "4": 4, "5": 5
                }
                # Detect quantity words in text
                texte_lower = texte.lower()
                detected_qty = 1
                for mot, val in QTE_MOTS.items():
                    if f" {mot} " in f" {texte_lower} ":
                        detected_qty = val
                        break

                for i, nom in enumerate(claude_aliments):
                    n = get_nutrition(nom)
                    # Apply detected quantity to first main ingredient
                    base_g = PORTIONS.get(nom.lower(), 100)
                    qty = detected_qty if i == 0 else 1
                    g = base_g * qty
                    f = g / 100
                    # Unit-based foods show count, others show grams
                    UNIT_FOODS = ["msemen", "msammen", "baghrir", "khobz", "bida", 
                                  "tamr", "chebakia", "briouate", "meloui", "harcha"]
                    if nom.lower() in UNIT_FOODS:
                        qte_aff = f"{qty} unité(s) (~{g}g)" if qty > 1 else f"1 unité (~{g}g)"
                    elif base_g <= 30:
                        qte_aff = f"{qty} c.à.s (~{g}g)" if qty > 1 else f"1 c.à.s (~{g}g)"
                    elif base_g >= 150:
                        qte_aff = f"{qty} portion(s) (~{g}g)" if qty > 1 else f"1 portion (~{g}g)"
                    else:
                        qte_aff = f"{g}g"
                    claude_details.append({
                        "nom": nom,
                        "quantite": g,
                        "quantite_affichee": qte_aff,
                        "calories": round(n["calories_100g"] * f, 1),
                        "proteines": round(n["proteines_100g"] * f, 1),
                        "lipides": round(n["lipides_100g"] * f, 1),
                        "glucides": round(n["glucides_100g"] * f, 1),
                        "source": n["source"]
                    })
                result["claude_result"] = {
                    "aliments": claude_details,
                    "total_calories": round(sum(a["calories"] for a in claude_details), 1),
                    "total_proteines": round(sum(a["proteines"] for a in claude_details), 1),
                    "total_lipides": round(sum(a["lipides"] for a in claude_details), 1),
                    "total_glucides": round(sum(a["glucides"] for a in claude_details), 1),
                }
            else:
                result["claude_result"] = None
        except:
            result["claude_result"] = None

        # Save meal with both SpaCy and Claude results
        from backend.database import save_meal
        save_meal(texte, result["aliments"], claude_result=result.get("claude_result"))
        return jsonify({"result": result})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Standard weights per ingredient type
POIDS_UNITAIRE = {
    "btata": 150, "btata_djaj": 150, "btata_hlwa": 150,
    "tamatim": 100, "tamatim_lhout": 100, "tamatim_har": 100, "tamatim_veg": 100,
    "bsla": 80, "bsla_djaj": 80, "bsla_lhout": 80, "bsla_lhm": 80,
    "khizo": 80, "khizo_csc": 80, "khizo_bid": 80,
    "lft": 100, "lft_csc": 100, "lft_bid": 100,
    "courgette": 120, "courgette_lhm": 120, "courgette_bid": 120,
    "felfel": 100,
    "kharshef": 80,
    "berkouk": 30, "zbib": 20, "zbib_bid": 20,
    "zitoun": 20, "zitoun_lhout": 20,
    "citron": 60,
    "zit": 15, "zit_djaj": 15, "zit_lhm": 15,  # spoon
    "chermoula": 30,
    "lhm_ghnmi": 200, "agneau_csc": 200,
    "djaj": 200, "djaj_csc": 200, "djaj_past": 200,
    "lhout": 200, "lhout_past": 200,
    "smeeda": 150, "smeeda_lhm": 150, "smeeda_bid": 150,
    "hemmas": 60, "pois_chiches": 60, "pois_chiches_lhm": 60, "pois_chiches_bid": 60,
    "adas": 60, "adas_veg": 60,
    "lhm_har": 150,
    "vermicelles": 50, "vermicelles_veg": 50,
    "warqa": 80, "warqa_lhout": 80,
    "amandes": 30,
    "oeufs_past": 60,
    "sucre_can": 10,
    "crevettes": 150,
    "beurre": 20,
}

@app.route("/api/complex_ingredients", methods=["POST"])
def complex_ingredients():
    data = request.json
    plat_key = data.get("plat_key")
    variante_key = data.get("variante_key")
    ingredients_selected = data.get("ingredients", {})
    # Handle both list format (old) and dict format (new with quantities)
    if isinstance(ingredients_selected, list):
        ingredients_selected = {nom: 1 for nom in ingredients_selected}
    texte = data.get("texte", "")
    variante = PLATS_COMPLEXES[plat_key]["variantes"][variante_key]
    resultats = []
    for ing in variante["ingredients"]:
        qty = ingredients_selected.get(ing["nom"], 0)
        if qty and int(qty) > 0:
            qty = int(qty)
            unit_g = POIDS_UNITAIRE.get(ing["nom"], 150)
            g = unit_g * qty
            f = g / 100
            # Format display
            if unit_g <= 20:
                qte_aff = f"{qty} c.à.s" if qty > 1 else "1 c.à.s"
            elif unit_g <= 80:
                qte_aff = f"{qty} unité(s) (~{g}g)"
            else:
                qte_aff = f"{qty} pièce(s) (~{g}g)"
            resultats.append({
                "nom": ing["label"], "quantite": g,
                "quantite_affichee": qte_aff,
                "calories": ing["cal100"] * f,
                "proteines": ing["prot"] * f,
                "lipides": ing["lip"] * f,
                "glucides": ing["gluc"] * f,
                "source": "local"
            })
    if not resultats:
        return jsonify({"error": "Aucun ingrédient sélectionné"}), 400
    total_cal = sum(r["calories"] for r in resultats)
    total_prot = sum(r["proteines"] for r in resultats)
    total_lip = sum(r["lipides"] for r in resultats)
    total_gluc = sum(r["glucides"] for r in resultats)
    label = variante["label"]
    save_meal(f"{texte} ({label})", resultats)
    return jsonify({
        "result": {
            "texte": texte, "aliments": resultats,
            "total_calories": total_cal, "total_proteines": total_prot,
            "total_lipides": total_lip, "total_glucides": total_gluc
        }
    })

@app.route("/api/history")
def history():
    historique = get_historique()
    par_jour = get_calories_par_jour()
    return jsonify({"historique": historique, "par_jour": par_jour})

@app.route("/api/ner_compare", methods=["POST"])
def ner_compare():
    data = request.json
    phrases = data.get("phrases", [])
    results = []
    for phrase in phrases:
        doc = nlp(phrase)
        aliments_spacy = [e.text for e in doc.ents if e.label_ == "ALIMENT"]
        quantites_spacy = [e.text for e in doc.ents if e.label_ == "QUANTITE"]
        item = {
            "phrase": phrase,
            "spacy_aliments": aliments_spacy,
            "spacy_quantites": quantites_spacy,
            "spacy_detected": len(aliments_spacy) > 0,
            "gemini_aliments": [],
            "gemini_detected": False,
        }
        ui_groq_key = data.get("groq_key", "").strip()
        effective_key = ui_groq_key or CLAUDE_KEY or XAI_KEY or OPENROUTER_KEY or GEMINI_KEY or GROQ_KEY
        print(f"NER using key: {effective_key[:15] if effective_key else 'NONE'}...")
        if effective_key:
            import time
            time.sleep(0.3)  # small delay for Claude
            aliments, quantites, err = groq_ner(phrase, effective_key)
            item["gemini_aliments"] = aliments
            item["gemini_quantites"] = quantites
            item["gemini_detected"] = len(aliments) > 0
            if err:
                item["gemini_error"] = err
        results.append(item)
    return jsonify({"results": results})

@app.route("/api/plats_complexes")
def get_plats_complexes():
    return jsonify(PLATS_COMPLEXES)

if __name__ == "__main__":
    app.run(debug=True, port=5000)
