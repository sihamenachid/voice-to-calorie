import sqlite3
from datetime import datetime

DB_PATH = "backend/calories.db"

def creer_base():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS repas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            heure TEXT NOT NULL,
            description TEXT NOT NULL,
            spacy_calories REAL,
            spacy_proteines REAL,
            spacy_lipides REAL,
            spacy_glucides REAL,
            claude_calories REAL,
            claude_proteines REAL,
            claude_lipides REAL,
            claude_glucides REAL,
            spacy_aliments TEXT,
            claude_aliments TEXT
        )
    """)

    # Keep old columns for compatibility
    try:
        c.execute("ALTER TABLE repas ADD COLUMN spacy_calories REAL")
    except: pass
    try:
        c.execute("ALTER TABLE repas ADD COLUMN claude_calories REAL")
    except: pass
    try:
        c.execute("ALTER TABLE repas ADD COLUMN spacy_aliments TEXT")
    except: pass
    try:
        c.execute("ALTER TABLE repas ADD COLUMN claude_aliments TEXT")
    except: pass

    conn.commit()
    conn.close()
    print("✅ Base de données créée : backend/calories.db")


def save_meal(description, aliments, claude_aliments=None, claude_result=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    heure = now.strftime("%H:%M")

    spacy_cal = sum(a.get("calories", 0) for a in aliments)
    spacy_prot = sum(a.get("proteines", 0) for a in aliments)
    spacy_lip = sum(a.get("lipides", 0) for a in aliments)
    spacy_gluc = sum(a.get("glucides", 0) for a in aliments)

    claude_cal = claude_result["total_calories"] if claude_result else None
    claude_prot = claude_result["total_proteines"] if claude_result else None
    claude_lip = claude_result["total_lipides"] if claude_result else None
    claude_gluc = claude_result["total_glucides"] if claude_result else None

    import json
    spacy_names = json.dumps([a["nom"] for a in aliments])
    claude_names = json.dumps([a["nom"] for a in claude_result["aliments"]] if claude_result else [])

    c.execute("""
        INSERT INTO repas (date, heure, description,
            spacy_calories, spacy_proteines, spacy_lipides, spacy_glucides,
            claude_calories, claude_proteines, claude_lipides, claude_glucides,
            spacy_aliments, claude_aliments)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (date, heure, description,
          spacy_cal, spacy_prot, spacy_lip, spacy_gluc,
          claude_cal, claude_prot, claude_lip, claude_gluc,
          spacy_names, claude_names))

    conn.commit()
    conn.close()


def get_historique():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, heure, description,
               spacy_calories, spacy_proteines, spacy_lipides, spacy_glucides,
               claude_calories, claude_proteines, claude_lipides, claude_glucides,
               spacy_aliments, claude_aliments
        FROM repas
        ORDER BY date DESC, heure DESC
        LIMIT 50
    """)
    repas = c.fetchall()
    conn.close()
    return repas


def get_calories_par_jour():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, SUM(spacy_calories) as spacy_cal, SUM(claude_calories) as claude_cal
        FROM repas
        GROUP BY date
        ORDER BY date ASC
    """)
    data = c.fetchall()
    conn.close()
    return data
