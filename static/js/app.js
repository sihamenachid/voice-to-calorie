// ── State ─────────────────────────────────────────────────────────────────
let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;
let currentPlat = null;
let currentDetectedFoods = [];
let currentVariante = null;
let currentTexte = "";
let selectedIngredients = new Set();
let historyChart = null;

// ── Tab navigation ────────────────────────────────────────────────────────
function showTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active', 'hidden'));
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  document.getElementById(`tab-${name}`).classList.add('active');
  event.target.classList.add('active');
  if (name === 'history') loadHistory();
}

// ── Recording ─────────────────────────────────────────────────────────────
async function toggleRecording() {
  if (isRecording) {
    stopRecording();
  } else {
    await startRecording();
  }
}

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ 
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        sampleRate: 16000,
        channelCount: 1
      }
    });
    audioChunks = [];
    // Use webm with opus codec for better quality
    const options = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') 
      ? { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 128000 }
      : { audioBitsPerSecond: 128000 };
    mediaRecorder = new MediaRecorder(stream, options);
    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };
    mediaRecorder.onstop = sendAudio;
    mediaRecorder.start(100); // collect data every 100ms
    isRecording = true;
    document.getElementById('micBtn').classList.add('recording');
    document.getElementById('micStatus').textContent = '🔴 Enregistrement... (cliquer pour arrêter)';
  } catch (e) {
    alert('Microphone non accessible: ' + e.message);
  }
}

function stopRecording() {
  if (mediaRecorder) {
    mediaRecorder.stop();
    mediaRecorder.stream.getTracks().forEach(t => t.stop());
    isRecording = false;
    document.getElementById('micBtn').classList.remove('recording');
    document.getElementById('micStatus').textContent = 'Transcription en cours...';
  }
}

async function sendAudio() {
  const blob = new Blob(audioChunks, { type: 'audio/webm' });
  const formData = new FormData();
  formData.append('audio', blob, 'audio.webm');
  try {
    const resp = await fetch('/api/transcribe', { method: 'POST', body: formData });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    const box = document.getElementById('transcriptBox');
    box.textContent = '📝 ' + data.text;
    box.classList.remove('hidden');
    document.getElementById('textInput').value = data.text;
    document.getElementById('micStatus').textContent = 'Cliquer pour parler';
    currentTexte = data.text;
    if (data.complex_dish) {
      showVariantModal(data.complex_dish);
    }
  } catch (e) {
    document.getElementById('micStatus').textContent = 'Erreur: ' + e.message;
  }
}

// ── Analyze text ──────────────────────────────────────────────────────────
async function analyzeText() {
  const texte = document.getElementById('textInput').value.trim();
  if (!texte) return;
  currentTexte = texte;
  showLoading();
  try {
    const resp = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: texte })
    });
    const data = await resp.json();
    if (data.complex_dish) {
      hideLoading();
      currentDetectedFoods = (data.detected_foods || []).map(f => f.toLowerCase());
      showVariantModal(data.complex_dish);
    } else if (data.result) {
      showResultComparison(data.result, data.result.claude_result);
    } else {
      showError(data.error || 'Aucun aliment détecté');
    }
  } catch (e) {
    showError(e.message);
  }
}

// ── Variant modal ─────────────────────────────────────────────────────────
async function showVariantModal(platKey) {
  currentPlat = platKey;
  const resp = await fetch('/api/plats_complexes');
  const plats = await resp.json();
  const plat = plats[platKey];
  let html = `<h2>${plat.emoji} Quel type de ${plat.label} ?</h2>
    <img src="${plat.image}" style="width:100%;height:160px;object-fit:cover;border-radius:12px;margin:12px 0">
    <p style="color:#888;font-size:0.85rem;margin-bottom:4px">Ce plat varie selon les ingrédients — précise le type :</p>
    <div class="variant-grid">`;
  for (const [varKey, varData] of Object.entries(plat.variantes)) {
    html += `<div class="variant-card" onclick="selectVariant('${platKey}','${varKey}')">
      <img src="${varData.image}" onerror="this.style.display='none'">
      <div class="variant-card-label">${varData.label}</div>
    </div>`;
  }
  html += '</div>';
  document.getElementById('variantModalBody').innerHTML = html;
  document.getElementById('variantModal').classList.remove('hidden');
}

async function selectVariant(platKey, varKey) {
  closeModal('variantModal');
  currentVariante = varKey;
  const resp = await fetch('/api/plats_complexes');
  const plats = await resp.json();
  const varData = plats[platKey].variantes[varKey];
  selectedIngredients = new Set();
  // Auto-select detected foods from voice/text
  for (const ing of varData.ingredients) {
    const n = ing.nom.toLowerCase();
    const l = ing.label.toLowerCase();
    if (currentDetectedFoods.some(f => n.includes(f) || f.includes(n) || l.includes(f) || f.includes(l.split(' ')[0]))) {
      selectedIngredients.add(ing.nom);
    }
  }
  let html = `<h2>🧺 ${varData.label}</h2>
    <p style="color:#888;font-size:0.85rem;margin-bottom:4px">Sélectionne les ingrédients présents :</p>
    <div class="ing-grid" id="ingGrid">`;
  for (const ing of varData.ingredients) {
    const isAuto = selectedIngredients.has(ing.nom);
    const cardCls = isAuto ? "ing-card auto-selected" : "ing-card";
    html += `<div class="${cardCls}" id="ing-${ing.nom}" onclick="toggleIngredient('${ing.nom}', this)">
      <img src="${ing.image}" onerror="this.style.display='none'">
      <div class="ing-card-body">
        <div class="ing-card-name">${ing.label}</div>
        <div class="ing-card-cal">~${ing.cal100} kcal/100g</div>
        ${isAuto ? '<div style="font-size:0.7rem;color:#2d6a4f;font-weight:600">🎤 détecté</div>' : ''}
      </div>
    </div>`;
  }
  html += `</div>
    <div class="modal-footer">
      <span id="ingCount">0 ingrédient(s) sélectionné(s)</span>
      <button class="btn-primary" style="flex:0;padding:10px 24px" onclick="confirmIngredients()">Confirmer →</button>
    </div>`;
  document.getElementById('ingredientModalBody').innerHTML = html;
  document.getElementById('ingredientModal').classList.remove('hidden');
}

function toggleIngredient(nom, el) {
  if (selectedIngredients.has(nom)) {
    selectedIngredients.delete(nom);
    el.classList.remove('selected');
  } else {
    selectedIngredients.add(nom);
    el.classList.add('selected');
  }
  document.getElementById('ingCount').textContent = `${selectedIngredients.size} ingrédient(s) sélectionné(s)`;
}

async function confirmIngredients() {
  if (selectedIngredients.size === 0) {
    alert('Sélectionne au moins un ingrédient !');
    return;
  }
  closeModal('ingredientModal');
  showLoading();
  try {
    const resp = await fetch('/api/complex_ingredients', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        plat_key: currentPlat,
        variante_key: currentVariante,
        ingredients: Array.from(selectedIngredients),
        texte: currentTexte
      })
    });
    const data = await resp.json();
    if (data.result) showResultComparison(data.result, data.result.claude_result);
    else showError(data.error);
  } catch (e) {
    showError(e.message);
  }
}

// ── Result display ────────────────────────────────────────────────────────
function showResultComparison(spacy_result, claude_result) {
  function makeTable(aliments) {
    if (!aliments || aliments.length === 0) return '<p style="color:#aaa;font-size:0.82rem">Aucun aliment détecté</p>';
    return `<table class="food-table"><thead><tr><th>Aliment</th><th>Qté</th><th>kcal</th><th>Prot</th></tr></thead><tbody>
      ${aliments.map(a => `<tr>
        <td>${a.nom}</td>
        <td style="font-size:0.75rem;color:#888">${a.quantite_affichee || Math.round(a.quantite)+'g'}</td>
        <td><strong>${Math.round(a.calories)}</strong></td>
        <td>${a.proteines.toFixed(1)}g</td>
      </tr>`).join('')}
    </tbody></table>`;
  }
  function makeMacros(r) {
    return `<div style="display:flex;gap:6px;margin:8px 0;flex-wrap:wrap">
      <div class="macro-chip" style="flex:1"><div class="macro-val">${r.total_proteines.toFixed(1)}g</div><div class="macro-name">Protéines</div></div>
      <div class="macro-chip" style="flex:1"><div class="macro-val">${r.total_lipides.toFixed(1)}g</div><div class="macro-name">Lipides</div></div>
      <div class="macro-chip" style="flex:1"><div class="macro-val">${r.total_glucides.toFixed(1)}g</div><div class="macro-name">Glucides</div></div>
    </div>`;
  }
  const cal = spacy_result.total_calories;
  const score = cal < 300 ? "🟢 Léger" : cal < 600 ? "🟡 Modéré" : cal < 900 ? "🟠 Consistant" : "🔴 Très calorique";

  document.getElementById('resultContent').innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px">
      <div style="background:#f0faf4;border-radius:12px;padding:14px;border:2px solid #52b788">
        <div style="font-size:0.72rem;font-weight:700;color:#2d6a4f;text-transform:uppercase;margin-bottom:6px">🟢 SpaCy NER</div>
        <div style="font-size:1.6rem;font-weight:700;color:#2d6a4f">${Math.round(spacy_result.total_calories)} <span style="font-size:0.8rem">kcal</span></div>
        ${makeMacros(spacy_result)}
        ${makeTable(spacy_result.aliments)}
      </div>
      <div style="background:#f5f3ff;border-radius:12px;padding:14px;border:2px solid #6366f1">
        <div style="font-size:0.72rem;font-weight:700;color:#6366f1;text-transform:uppercase;margin-bottom:6px">🟣 Claude Haiku</div>
        ${claude_result ? `
          <div style="font-size:1.6rem;font-weight:700;color:#6366f1">${Math.round(claude_result.total_calories)} <span style="font-size:0.8rem">kcal</span></div>
          ${makeMacros(claude_result)}
          ${makeTable(claude_result.aliments)}
        ` : '<p style="color:#aaa;font-size:0.82rem;margin-top:8px">Non disponible</p>'}
      </div>
    </div>
    <div style="text-align:center;font-size:0.88rem">${score}</div>`;
  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('resultContent').classList.remove('hidden');
}

function showResult(r) {
  const cal = r.total_calories;
  let score, scoreColor;
  if (cal < 300) { score = '🟢 Léger'; scoreColor = '#16a34a'; }
  else if (cal < 600) { score = '🟡 Modéré'; scoreColor = '#ca8a04'; }
  else if (cal < 900) { score = '🟠 Consistant'; scoreColor = '#ea580c'; }
  else { score = '🔴 Très calorique'; scoreColor = '#dc2626'; }

  let rowsHtml = r.aliments.map(a => `
    <tr>
      <td>${a.nom}</td>
      <td>${a.quantite_affichee || Math.round(a.quantite) + 'g'}</td>
      <td><strong>${Math.round(a.calories)}</strong></td>
      <td>${a.proteines.toFixed(1)}g</td>
      <td style="font-size:0.75rem;color:#888">${a.source}</td>
    </tr>`).join('');

  document.getElementById('resultContent').innerHTML = `
    <div class="kcal-hero">
      <div class="kcal-num">${Math.round(cal)}</div>
      <div class="kcal-label">kcal totales</div>
      <div class="score-badge" style="color:${scoreColor}">${score}</div>
    </div>
    <div class="macros-row">
      <div class="macro-chip">
        <div class="macro-val">${r.total_proteines.toFixed(1)}g</div>
        <div class="macro-name">Protéines</div>
      </div>
      <div class="macro-chip">
        <div class="macro-val">${r.total_lipides.toFixed(1)}g</div>
        <div class="macro-name">Lipides</div>
      </div>
      <div class="macro-chip">
        <div class="macro-val">${r.total_glucides.toFixed(1)}g</div>
        <div class="macro-name">Glucides</div>
      </div>
    </div>
    <table class="food-table">
      <thead><tr><th>Aliment</th><th>Qté</th><th>kcal</th><th>Prot</th><th>Source</th></tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table>`;

  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('resultContent').classList.remove('hidden');
}

function showNERComparison(spacy, claude) {
  const spacyHtml = spacy.map(a => `<span class="ner-tag ner-spacy">${a}</span>`).join(' ');
  const claudeHtml = claude.length > 0 
    ? claude.map(a => `<span class="ner-tag ner-claude">${a}</span>`).join(' ')
    : '<span style="color:#aaa">—</span>';
  
  const existing = document.getElementById('nerLiveBox');
  if (existing) existing.remove();

  const box = document.createElement('div');
  box.id = 'nerLiveBox';
  box.style.cssText = 'background:#f8f8f8;border-radius:12px;padding:16px;margin-bottom:16px;border:1px solid #e0e0e0';
  box.innerHTML = `
    <div style="font-size:0.8rem;font-weight:700;color:#555;margin-bottom:10px;text-transform:uppercase;letter-spacing:0.05em">🔬 Comparaison NER en temps réel</div>
    <div style="display:flex;gap:12px;flex-wrap:wrap">
      <div style="flex:1;min-width:140px">
        <div style="font-size:0.72rem;color:#2d6a4f;font-weight:700;margin-bottom:6px">SpaCy NER</div>
        <div>${spacyHtml}</div>
      </div>
      <div style="flex:1;min-width:140px">
        <div style="font-size:0.72rem;color:#6366f1;font-weight:700;margin-bottom:6px">Claude Haiku</div>
        <div>${claudeHtml}</div>
      </div>
    </div>`;
  
  document.getElementById('resultContent').prepend(box);
}

function showLoading() {
  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('resultContent').innerHTML = `
    <div style="text-align:center;padding:60px;color:#888">
      <div style="font-size:2rem;margin-bottom:12px">⏳</div>
      Analyse en cours...
    </div>`;
  document.getElementById('resultContent').classList.remove('hidden');
}

function hideLoading() {
  document.getElementById('resultContent').classList.add('hidden');
  document.getElementById('emptyState').classList.remove('hidden');
}

function showError(msg) {
  document.getElementById('resultContent').innerHTML = `
    <div style="text-align:center;padding:40px;color:#dc2626">
      <div style="font-size:2rem;margin-bottom:12px">⚠️</div>
      ${msg}
    </div>`;
  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('resultContent').classList.remove('hidden');
}

function showNERComparison(spacy, claude) {
  const spacyHtml = spacy.map(a => `<span class="ner-tag ner-spacy">${a}</span>`).join(' ');
  const claudeHtml = claude.length > 0 
    ? claude.map(a => `<span class="ner-tag ner-claude">${a}</span>`).join(' ')
    : '<span style="color:#aaa">—</span>';
  
  const existing = document.getElementById('nerLiveBox');
  if (existing) existing.remove();

  const box = document.createElement('div');
  box.id = 'nerLiveBox';
  box.style.cssText = 'background:#f8f8f8;border-radius:12px;padding:16px;margin-bottom:16px;border:1px solid #e0e0e0';
  box.innerHTML = `
    <div style="font-size:0.8rem;font-weight:700;color:#555;margin-bottom:10px;text-transform:uppercase;letter-spacing:0.05em">🔬 Comparaison NER en temps réel</div>
    <div style="display:flex;gap:12px;flex-wrap:wrap">
      <div style="flex:1;min-width:140px">
        <div style="font-size:0.72rem;color:#2d6a4f;font-weight:700;margin-bottom:6px">SpaCy NER</div>
        <div>${spacyHtml}</div>
      </div>
      <div style="flex:1;min-width:140px">
        <div style="font-size:0.72rem;color:#6366f1;font-weight:700;margin-bottom:6px">Claude Haiku</div>
        <div>${claudeHtml}</div>
      </div>
    </div>`;
  
  document.getElementById('resultContent').prepend(box);
}

function clearAll() {
  document.getElementById('textInput').value = '';
  document.getElementById('transcriptBox').classList.add('hidden');
  document.getElementById('resultContent').classList.add('hidden');
  document.getElementById('emptyState').classList.remove('hidden');
}

function closeModal(id) {
  document.getElementById(id).classList.add('hidden');
}

// ── History ───────────────────────────────────────────────────────────────
async function loadHistory() {
  const resp = await fetch('/api/history');
  const data = await resp.json();
  renderHistory(data);
}

function renderHistory(data) {
  if (!data) return;
  const goal = parseInt(document.getElementById('goalInput').value) || 2000;
  const parJour = data.par_jour || [];
  const historique = data.historique || [];

  // Chart
  const ctx = document.getElementById('historyChart').getContext('2d');
  if (historyChart) historyChart.destroy();
  historyChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: parJour.map(r => r[0]),
      datasets: [
        {
          label: '🟢 SpaCy NER',
          data: parJour.map(r => r[1] || 0),
          backgroundColor: '#52b788',
          borderRadius: 6,
        },
        {
          label: '🟣 Claude Haiku',
          data: parJour.map(r => r[2] || 0),
          backgroundColor: '#6366f1',
          borderRadius: 6,
        }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: true, position: 'top' } },
      scales: {
        y: { beginAtZero: true, grid: { color: '#f0f0f0' }, title: { display: true, text: 'Calories (kcal)' } },
        x: { grid: { display: false } }
      }
    }
  });

  // Stats
  if (parJour.length > 0) {
    const cals = parJour.map(r => r[1]);
    const avg = cals.reduce((a, b) => a + b, 0) / cals.length;
    const max = Math.max(...cals);
    const min = Math.min(...cals);
    document.getElementById('statsRow').innerHTML = `
      <div class="stat-card"><div class="stat-val">${Math.round(avg)}</div><div class="stat-label">Moyenne / jour (kcal)</div></div>
      <div class="stat-card"><div class="stat-val">${Math.round(max)}</div><div class="stat-label">Journée max (kcal)</div></div>
      <div class="stat-card"><div class="stat-val">${Math.round(min)}</div><div class="stat-label">Journée min (kcal)</div></div>`;
  }

  // Table - two rows per meal (SpaCy + Claude)
  document.getElementById('historyBody').innerHTML = historique.length ? historique.map(r => {
    const spacyAliments = r[11] ? JSON.parse(r[11]) : [];
    const claudeAliments = r[12] ? JSON.parse(r[12]) : [];
    return `
      <tr style="background:#f0faf4">
        <td rowspan="2" style="vertical-align:middle;font-weight:600">${r[0]}</td>
        <td rowspan="2" style="vertical-align:middle">${r[1]}</td>
        <td rowspan="2" style="vertical-align:middle;font-size:0.82rem;max-width:180px">${r[2]}</td>
        <td><span style="background:#e8f5e9;color:#2d6a4f;padding:2px 8px;border-radius:20px;font-size:0.75rem;font-weight:700">🟢 SpaCy</span></td>
        <td style="font-size:0.82rem">${spacyAliments.join(', ') || '—'}</td>
        <td style="font-weight:700;color:#2d6a4f">${r[3] ? Math.round(r[3]) : '—'}</td>
        <td>${r[4] ? r[4].toFixed(1)+'g' : '—'}</td>
        <td>${r[5] ? r[5].toFixed(1)+'g' : '—'}</td>
        <td>${r[6] ? r[6].toFixed(1)+'g' : '—'}</td>
      </tr>
      <tr style="background:#f5f3ff">
        <td><span style="background:#ede9fe;color:#6366f1;padding:2px 8px;border-radius:20px;font-size:0.75rem;font-weight:700">🟣 Claude</span></td>
        <td style="font-size:0.82rem">${claudeAliments.join(', ') || '—'}</td>
        <td style="font-weight:700;color:#6366f1">${r[7] ? Math.round(r[7]) : '—'}</td>
        <td>${r[8] ? r[8].toFixed(1)+'g' : '—'}</td>
        <td>${r[9] ? r[9].toFixed(1)+'g' : '—'}</td>
        <td>${r[10] ? r[10].toFixed(1)+'g' : '—'}</td>
      </tr>`;
  }).join('') : '<tr><td colspan="9" style="text-align:center;color:#888;padding:24px">Aucun repas enregistré</td></tr>';
}

// ── NER Comparison ────────────────────────────────────────────────────────
const TEST_PHRASES = [
  "j'ai mangé un tajine poulet avec des btata et zitoun",
  "klit msemen m3a asel w lben",
  "un bol de harira avec deux tamr",
  "couscous viande avec zbib et hemmas",
  "quatre boulettes de kefta avec des frites",
  "j'ai pris un verre de lben et trois tamr",
  "rfissa djaj avec adas",
  "pastilla lhout avec crevettes",
  "couscous bidawi m3a sba3 khodra w hemmas",
  "tajine djaj m3a zitoun w citron confit",
  "trois msemen m3a asel w zibda",
  "un plat de bissara avec khobz",
  "sandwich thon avec salade",
  "baghrir m3a asel w zibda",
  "bol de zaalouk avec khobz",
  "djaj mchouah avec riz",
  "deux bida avec khobz grillé",
  "jus brtqal avec msemen",
  "tajine lhout m3a felfel w tamatim",
  "couscous lhm m3a zbib w hemmas",
];

async function runNER() {
  const geminiKey = ""; // key loaded from config.env automatically
  document.getElementById('nerProgress').classList.remove('hidden');
  document.getElementById('nerScores').classList.add('hidden');
  document.getElementById('nerTableWrap').classList.add('hidden');

  const batchSize = 5;
  const allResults = [];

  for (let i = 0; i < TEST_PHRASES.length; i += batchSize) {
    const batch = TEST_PHRASES.slice(i, i + batchSize);
    const pct = Math.round((i / TEST_PHRASES.length) * 100);
    document.getElementById('nerProgressBar').style.width = pct + '%';
    document.getElementById('nerProgressText').textContent = `Analyse ${i + 1}-${Math.min(i + batchSize, TEST_PHRASES.length)} / ${TEST_PHRASES.length}`;

    const resp = await fetch('/api/ner_compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phrases: batch, groq_key: geminiKey })
    });
    const data = await resp.json();
    allResults.push(...data.results);
  }

  document.getElementById('nerProgressBar').style.width = '100%';
  document.getElementById('nerProgressText').textContent = 'Terminé !';

  const spacyOk = allResults.filter(r => r.spacy_detected).length;
  const geminiOk = allResults.filter(r => r.gemini_detected).length;
  const total = allResults.length;
  const spacyPct = Math.round(spacyOk / total * 100);
  const geminiPct = geminiKey ? Math.round(geminiOk / total * 100) : '—';

  document.getElementById('scoreCards').innerHTML = `
    <div class="score-card">
      <div class="score-card-val score-spacy">${spacyPct}%</div>
      <div class="score-card-label">SpaCy NER — ${spacyOk}/${total} détections</div>
    </div>
    <div class="score-card">
      <div class="score-card-val score-gemini">${geminiPct}%</div>
      <div class="score-card-label">Claude Haiku — ${geminiOk}/${total} détections</div>
    </div>`;

  document.getElementById('nerBody').innerHTML = allResults.map(r => `
    <tr>
      <td>${r.phrase.substring(0, 50)}${r.phrase.length > 50 ? '…' : ''}</td>
      <td style="color:#2d6a4f">${r.spacy_aliments.join(', ') || '—'}</td>
      <td style="color:#6366f1">${r.gemini_aliments.join(', ') || (r.gemini_error ? '⚠️ ' + r.gemini_error.substring(0,30) : '—')}</td>
      <td><span class="${r.spacy_detected ? 'tag-ok' : 'tag-fail'}">${r.spacy_detected ? '✅' : '❌'}</span></td>
      <td><span class="${r.gemini_detected ? 'tag-ok' : 'tag-fail'}">${r.gemini_detected ? '✅' : (geminiKey ? '❌' : '—')}</span></td>
    </tr>`).join('');

  document.getElementById('nerScores').classList.remove('hidden');
  document.getElementById('nerTableWrap').classList.remove('hidden');
}
