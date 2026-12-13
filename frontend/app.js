const API = '';
let activeCollection = 'default';

async function loadCollections() {
  try {
    const r = await fetch(`${API}/collections`);
    const cols = await r.json();
    const container = document.getElementById('collectionsContainer');
    if (!cols.length) { container.innerHTML = '<div style="color:var(--muted);font-size:0.8rem">No collections yet. Ingest a document first.</div>'; return; }
    container.innerHTML = cols.map(c =>
      `<div class="stat"><span>${c.name}</span><span class="stat-val">${c.chunk_count} chunks</span></div>`
    ).join('');
    // Update query collection buttons
    const qc = document.getElementById('queryCollections');
    qc.innerHTML = cols.map(c =>
      `<span class="collection-tag${c.name === activeCollection ? ' active' : ''}" data-col="${c.name}" onclick="selectCollection('${c.name}')">${c.name}</span>`
    ).join('');
  } catch { document.getElementById('collectionsContainer').innerHTML = '<div style="color:var(--error);font-size:0.8rem">Failed to load</div>'; }
}

function selectCollection(name) {
  activeCollection = name;
  document.querySelectorAll('#queryCollections .collection-tag').forEach(t => t.classList.toggle('active', t.dataset.col === name));
}

function onFileSelect() {
  const f = document.getElementById('ingestFile').files[0];
  document.getElementById('ingestFileName').textContent = f ? f.name : '';
  document.getElementById('ingestBtn').disabled = !f;
  document.getElementById('ingestAlert').style.display = 'none';
}

async function ingestDoc() {
  const file = document.getElementById('ingestFile').files[0];
  if (!file) return;
  const btn = document.getElementById('ingestBtn');
  const alertEl = document.getElementById('ingestAlert');
  btn.innerHTML = '<span class="spinner"></span> Ingesting...';
  btn.disabled = true;
  alertEl.style.display = 'none';
  try {
    const col = document.getElementById('ingestCollection').value || 'default';
    const fd = new FormData(); fd.append('file', file);
    const r = await fetch(`${API}/ingest?collection=${encodeURIComponent(col)}`, { method: 'POST', body: fd });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || r.statusText);
    alertEl.className = 'alert badge-green'; alertEl.style.display = '';
    alertEl.innerHTML = `<span class="badge badge-green">✓</span> ${d.message}`;
    loadCollections();
  } catch (e) {
    alertEl.className = 'alert alert-error'; alertEl.style.display = '';
    alertEl.textContent = e.message;
  } finally {
    btn.innerHTML = 'Ingest Document'; btn.disabled = false;
  }
}

async function queryRAG() {
  const q = document.getElementById('questionInput').value.trim();
  if (!q) return;
  const btn = document.getElementById('queryBtn');
  btn.innerHTML = '<span class="spinner"></span> Thinking...';
  btn.disabled = true;
  document.getElementById('queryError').style.display = 'none';
  document.getElementById('answerBox').style.display = 'none';
  try {
    const topK = parseInt(document.getElementById('topK').value) || 5;
    const r = await fetch(`${API}/query`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, top_k: topK, collection: activeCollection }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || r.statusText);
    document.getElementById('answerText').textContent = d.answer;
    document.getElementById('modelTag').textContent = `Model: ${d.model_used}`;
    document.getElementById('sourcesList').innerHTML = d.sources.map((s) =>
      `<div class="source-item"><div class="source-header"><span class="source-name">📄 ${s.source}${s.page ? ` · p.${s.page}` : ''}</span><span class="source-score">score: ${s.score}</span></div><div class="source-text">${s.text}</div></div>`
    ).join('');
    document.getElementById('sourcesBox').style.display = d.sources.length ? '' : 'none';
    document.getElementById('answerBox').style.display = '';
  } catch (e) {
    document.getElementById('queryError').textContent = e.message;
    document.getElementById('queryError').style.display = '';
  } finally {
    btn.innerHTML = 'Ask Question'; btn.disabled = false;
  }
}

// Drag and drop for ingest
const zone = document.getElementById('ingestZone');
zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag'); });
zone.addEventListener('dragleave', () => zone.classList.remove('drag'));
zone.addEventListener('drop', e => {
  e.preventDefault(); zone.classList.remove('drag');
  const input = zone.querySelector('input');
  const dt = new DataTransfer(); dt.items.add(e.dataTransfer.files[0]);
  input.files = dt.files; input.dispatchEvent(new Event('change'));
});

// Enter key to submit question
document.getElementById('questionInput').addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.ctrlKey) queryRAG();
});

loadCollections();
