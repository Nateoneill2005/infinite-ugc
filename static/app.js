// Drama Studio frontend
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];

let CHARACTERS = [];

// ---------- tabs ----------
$$('nav button').forEach(b => b.onclick = () => {
  $$('nav button').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  $$('.section').forEach(s => s.classList.remove('active'));
  $('#tab-' + b.dataset.tab).classList.add('active');
  if (b.dataset.tab === 'episodes') loadEpisodes();
  if (b.dataset.tab === 'builder' && $('#scenes').children.length === 0) addScene();
  if (b.dataset.tab === 'costs') loadCosts();
  if (b.dataset.tab === 'series') { loadSeries(); refreshSeriesSlots(); }
  if (b.dataset.tab === 'settings') loadSettings();
});

// ---------- env status ----------
async function loadEnv() {
  const r = await fetch('/api/system/env').then(r => r.json());
  const html = ['replicate','elevenlabs','openai','fish_audio'].map(k =>
    `<span class="env-pill ${r[k]?'ok':'no'}">${k}: ${r[k]?'✓':'×'}</span>`
  ).join('');
  $('#env-status').innerHTML = html;
}

async function refreshChatGPTStatus() {
  const btn = $('#chatgpt-login-btn');
  btn.textContent = 'ChatGPT: checking…';
  try {
    const r = await fetch('/api/chatgpt/status').then(r => r.json());
    btn.textContent = r.logged_in ? 'ChatGPT: ✓' : 'ChatGPT: log in';
    btn.style.background = r.logged_in ? '#163' : '#922';
  } catch {
    btn.textContent = 'ChatGPT: error';
  }
}
$('#chatgpt-login-btn').onclick = async () => {
  const r = await fetch('/api/chatgpt/login', {method:'POST'}).then(r => r.json());
  alert(r.message || 'Login started');
  setTimeout(refreshChatGPTStatus, 30000);
};

loadEnv();
refreshChatGPTStatus();

// ---------- characters ----------
async function loadCharacters() {
  CHARACTERS = await fetch('/api/characters').then(r => r.json());
  const html = CHARACTERS.map(c => `
    <div class="card">
      <img src="/api/characters/${c.id}/image" onerror="this.style.background='#222';this.removeAttribute('src')"/>
      <h3>${c.name}</h3>
      <p>${c.description || ''}</p>
      <p class="muted">voice: ${c.voice_id ? '✓ '+c.voice_id.slice(0,8) : '— none'}</p>
      <div class="actions">
        <button class="btn sec" onclick="fetchImage(${c.id})">📷 Pull Image</button>
        <button class="btn sec" onclick="cloneVoice(${c.id})">🎤 Clone Voice + Image</button>
        <button class="btn danger" onclick="deleteChar(${c.id})">×</button>
      </div>
    </div>`).join('');
  $('#char-cards').innerHTML = html || '<p class="muted">No characters yet.</p>';
}

$('#char-form').onsubmit = async e => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const r = await fetch('/api/characters', {method:'POST', body: fd});
  if (r.ok) { e.target.reset(); loadCharacters(); refreshTplSlots(); }
  else alert('Save failed');
};

// ---------- job log ----------
async function toggleJobLog() {
  const box = $('#job-log-box');
  if (box.style.display === 'none') {
    box.style.display = 'block';
    const rows = await fetch('/api/jobs/recent').then(r => r.json());
    const filtered = rows.filter(r => r.stage && r.stage.startsWith('auto_img') || r.stage && r.stage.startsWith('fetch_image'));
    if (!filtered.length) {
      $('#job-log').textContent = 'No image fetch jobs logged yet.';
    } else {
      $('#job-log').textContent = filtered.map(r =>
        `[${r.status}] ${r.stage}  →  ${r.log || '(no detail)'}`
      ).join('\n');
    }
  } else {
    box.style.display = 'none';
  }
}

// ---------- Cantina URL import (single) ----------
$('#cantina-import-btn').onclick = async () => {
  const url = $('#cantina-single-url').value.trim();
  if (!url) { alert('Paste a Cantina URL first'); return; }
  const status = $('#cantina-import-status');
  status.textContent = 'Importing…';
  $('#cantina-import-btn').disabled = true;
  try {
    const r = await fetch('/api/characters/from_cantina', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url})
    });
    const j = await r.json();
    if (!r.ok) { status.textContent = 'Error: ' + (j.error || r.status); return; }
    status.textContent = `✓ "${j.name}" created — image fetching in background`;
    $('#cantina-single-url').value = '';
    loadCharacters();
    refreshTplSlots();
  } catch(err) {
    status.textContent = 'Network error: ' + err.message;
  } finally {
    $('#cantina-import-btn').disabled = false;
  }
};

// ---------- Cantina URL import (bulk) ----------
$('#bulk-cantina-btn').onclick = async () => {
  const raw = $('#bulk-cantina-urls').value;
  const urls = raw.split('\n').map(u => u.trim()).filter(Boolean);
  if (!urls.length) { alert('Paste at least one Cantina URL'); return; }
  const status = $('#bulk-cantina-status');
  status.textContent = `Importing ${urls.length} character(s)…`;
  $('#bulk-cantina-btn').disabled = true;
  try {
    const r = await fetch('/api/characters/bulk_cantina', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({urls})
    });
    const j = await r.json();
    if (!r.ok) { status.textContent = 'Error: ' + (j.error || r.status); return; }
    const n = j.created?.length || 0;
    status.textContent = `✓ ${n} character(s) created — images fetching in background`;
    $('#bulk-cantina-urls').value = '';
    loadCharacters();
    refreshTplSlots();
  } catch(err) {
    status.textContent = 'Network error: ' + err.message;
  } finally {
    $('#bulk-cantina-btn').disabled = false;
  }
};

// ---------- templates ----------
let TEMPLATES_LIST = [];
async function loadTemplates() {
  TEMPLATES_LIST = await fetch('/api/templates').then(r => r.json());
  $('#tpl-select').innerHTML = TEMPLATES_LIST
    .map(t => `<option value="${t.id}">${t.name}</option>`).join('');
  refreshTplDesc();
  refreshTplSlots();
}
function refreshTplDesc() {
  const t = TEMPLATES_LIST.find(x => x.id === $('#tpl-select').value);
  $('#tpl-desc').textContent = t?.description || '';
}
function refreshTplSlots() {
  const opts = '<option value="">— pick —</option>' +
    CHARACTERS.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
  $$('.tpl-slot').forEach(s => s.innerHTML = opts);
}
$('#tpl-select').onchange = refreshTplDesc;

async function applyTemplate(generate=false) {
  const tpl = $('#tpl-select').value;
  const char_ids = {};
  $$('.tpl-slot').forEach(s => { char_ids[s.dataset.slot] = s.value; });
  if (Object.values(char_ids).some(v => !v)) {
    alert('Pick a character for all 4 slots'); return;
  }
  const title = $('#tpl-title').value || null;
  const target_seconds = parseInt($('#tpl-length').value) || 20;
  const r = await fetch(`/api/templates/${tpl}/apply`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({char_ids, title, target_seconds})
  });
  const j = await r.json();
  if (!j.id) { alert(j.error || 'Failed'); return; }
  if (generate) {
    await fetch(`/api/episodes/${j.id}/generate`, {method:'POST'});
    alert('Episode #' + j.id + ' generation started — Episodes tab to watch.');
    $$('nav button').find(b => b.dataset.tab === 'episodes').click();
  } else {
    alert('Episode #' + j.id + ' created. Edit in Episodes tab if needed.');
  }
}
$('#tpl-apply').onclick = () => applyTemplate(false);
$('#tpl-apply-generate').onclick = () => applyTemplate(true);

loadTemplates();

// ---------- series ----------
function refreshSeriesSlots() {
  const opts = '<option value="">— pick —</option>' +
    CHARACTERS.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
  $$('.series-slot').forEach(s => s.innerHTML = opts);
}

async function loadSeries() {
  const list = await fetch('/api/series').then(r => r.json());
  if (!list.length) {
    $('#series-list').innerHTML = '<p class="muted">No series yet.</p>';
    return;
  }
  $('#series-list').innerHTML = list.map(s => `
    <div class="scene">
      <div class="scene-head">
        <h4>${s.name} <span class="tag">${s.episode_count} eps</span></h4>
        <div class="flex">
          <button class="btn" onclick="autoNextEp(${s.id})">⚡ Auto-write next</button>
        </div>
      </div>
      <p class="muted">${s.description || ''}</p>
    </div>`).join('');
}

$('#series-create').onclick = async () => {
  const name = $('#series-name').value.trim();
  if (!name) return alert('Name required');
  const slots = {};
  $$('.series-slot').forEach(s => slots[s.dataset.slot] = s.value);
  if (Object.values(slots).some(v => !v)) return alert('Pick all 4 slots');
  const r = await fetch('/api/series', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name, description: $('#series-desc').value, slots})
  });
  const j = await r.json();
  if (j.error) return alert(j.error);
  $('#series-name').value = ''; $('#series-desc').value = '';
  loadSeries();
};

async function autoNextEp(sid) {
  const len = prompt('Length: 20, 30, or 45 seconds?', '20');
  const target_seconds = parseInt(len) || 20;
  if (![20, 30, 45].includes(target_seconds)) return alert('Pick 20, 30, or 45');
  const r = await fetch(`/api/series/${sid}/auto_episode`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({target_seconds})
  });
  const j = await r.json();
  if (j.error) return alert(j.error);
  if (confirm(`Episode "${j.title}" drafted (#${j.episode_id}, ${target_seconds}s). Generate now?`)) {
    await fetch(`/api/episodes/${j.episode_id}/generate`, {method:'POST'});
    $$('nav button').find(b => b.dataset.tab === 'episodes').click();
  }
}

// ---------- settings ----------
async function loadSettings() {
  const s = await fetch('/api/settings').then(r => r.json());
  $('#set-cap').value = s.daily_cost_cap_usd || '';
  $('#set-variants').value = s.variants_per_clip || '1';
  $('#set-music').value = s.music_volume || '0.18';
  $('#set-subs').value = s.burn_subtitles || '1';
  $('#set-platforms').value = s.platforms || '';
  $('#set-dropbox').value = s.phone_farm_dropbox || '';
  $('#set-headless').value = s.chatgpt_headless || '0';
  $('#set-preset-url').value = s.chatgpt_preset_url || '';
  $('#set-persona').value = s.chatgpt_inject_persona || '1';
  $('#set-tts-provider').value = s.tts_provider || 'elevenlabs';
  $('#set-video-mode').value = s.video_mode || 'lipsync';
  $('#set-virality-min').value = s.virality_min_score || '0';
  // Don't reflect anthropic key in UI
  // Music library list:
  // (poll a static path — we surface via filesystem but not exposed as API; show a static hint)
  $('#music-list').innerHTML = `<code>${s.music_count_hint || 'drop files into music_library/ and refresh'}</code>`;
}

$('#set-save').onclick = async () => {
  const body = {
    daily_cost_cap_usd: $('#set-cap').value,
    variants_per_clip: $('#set-variants').value,
    music_volume: $('#set-music').value,
    burn_subtitles: $('#set-subs').value,
    platforms: $('#set-platforms').value,
    phone_farm_dropbox: $('#set-dropbox').value,
    chatgpt_headless: $('#set-headless').value,
    chatgpt_preset_url: $('#set-preset-url').value,
    chatgpt_inject_persona: $('#set-persona').value,
    tts_provider: $('#set-tts-provider').value,
    video_mode: $('#set-video-mode').value,
    virality_min_score: $('#set-virality-min').value,
  };
  const ant = $('#set-anthropic').value.trim();
  if (ant) body.anthropic_api_key = ant;  // backend can persist to .env if desired
  await fetch('/api/settings', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body)
  });
  alert('Saved');
};

async function deleteChar(id) {
  if (!confirm('Delete this character?')) return;
  await fetch('/api/characters/'+id, {method:'DELETE'});
  loadCharacters();
}

async function fetchImage(id) {
  const ch = CHARACTERS.find(c => c.id === id);
  let url = ch.cantina_url || prompt('Cantina.ai profile URL:');
  if (!url) return;
  const r = await fetch(`/api/characters/${id}/fetch_image`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({cantina_url: url})
  });
  const j = await r.json();
  alert(j.message || j.error || 'Started');
  setTimeout(loadCharacters, 4000);
}

async function cloneVoice(id) {
  const ch = CHARACTERS.find(c => c.id === id);
  let url = ch.cantina_url || prompt('Cantina.ai profile URL:');
  if (!url) return;
  const r = await fetch(`/api/characters/${id}/clone_voice`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({cantina_url: url, voice_name: ch.name, max_videos: 5})
  });
  const j = await r.json();
  alert(j.message || j.error || 'Started');
  setTimeout(loadCharacters, 5000);
}

loadCharacters();

// ---------- episodes ----------
async function loadEpisodes() {
  const eps = await fetch('/api/episodes').then(r => r.json());
  if (!eps.length) {
    $('#episode-list').innerHTML = '<p class="muted">No episodes yet. Build one in the next tab.</p>';
    return;
  }
  $('#episode-list').innerHTML = eps.map(e => `
    <div class="scene">
      <div class="scene-head">
        <h4>${e.title} <span class="tag ${e.status}">${e.status}</span></h4>
        <div class="flex">
          <button class="btn sec" onclick="generateEp(${e.id})">Generate</button>
          <button class="btn sec" onclick="viewEp(${e.id})">View</button>
        </div>
      </div>
      <div id="ep-detail-${e.id}"></div>
    </div>`).join('');
}

async function generateEp(id) {
  const r = await fetch(`/api/episodes/${id}/generate`, {method:'POST'});
  const j = await r.json();
  if (j.error) alert(j.error);
  loadEpisodes();
  // Auto-open the live stream view for this episode
  setTimeout(() => viewEp(id), 500);
}

async function cancelEp(id) {
  await fetch(`/api/episodes/${id}/cancel`, {method:'POST'});
  loadEpisodes();
}

// Server-Sent Events live log streaming
const STREAMS = {};
function streamEp(id) {
  if (STREAMS[id]) return;
  const detailEl = $('#ep-detail-'+id);
  if (!detailEl) return;
  const logEl = $('.live-log', detailEl);
  if (!logEl) return;
  const ev = new EventSource(`/api/episodes/${id}/stream`);
  STREAMS[id] = ev;
  ev.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.type === 'job') {
      const t = new Date(d.job.updated_at*1000).toLocaleTimeString();
      logEl.textContent += `[${t}] ${d.job.stage}: ${d.job.status}${d.job.log? ' — '+d.job.log : ''}\n`;
      logEl.scrollTop = logEl.scrollHeight;
    } else if (d.type === 'status') {
      if (['done','error','cancelled'].includes(d.status)) {
        ev.close();
        delete STREAMS[id];
        loadEpisodes();
        viewEp(id);
      }
    }
  };
  ev.onerror = () => { ev.close(); delete STREAMS[id]; };
}

async function viewEp(id) {
  const [ep, costs, vir] = await Promise.all([
    fetch(`/api/episodes/${id}`).then(r => r.json()),
    fetch(`/api/episodes/${id}/costs`).then(r => r.json()),
    fetch(`/api/episodes/${id}/virality`).then(r => r.ok ? r.json() : null).catch(() => null),
  ]);
  const jobs = (ep.jobs || []).map(j =>
    `[${new Date(j.updated_at*1000).toLocaleTimeString()}] ${j.stage}: ${j.status}`
  ).join('\n');
  const video = ep.output_path
    ? `<video controls src="/api/episodes/${id}/output"></video>` : '';
  const costLines = costs.items.map(c =>
    `<div class="cost-line"><span>${c.provider} · ${c.item} · ${c.units} ${c.unit_label}</span><span class="amt">$${c.cost_usd.toFixed(4)}</span></div>`
  ).join('') || '<p class="muted">no charges yet</p>';
  const viralityHtml = vir ? `
    <h4 style="margin:12px 0 6px;font-size:13px;">Virality Score <span style="color:var(--acc)">(Higgsfield Brain Activity)</span></h4>
    <div class="row" style="gap:8px;margin-bottom:8px;">
      <div class="stat" style="flex:1"><div class="v" style="color:${(vir.overall_score||0)>=50?'#10b981':'#ef4444'}">${vir.overall_score ?? '—'}/100</div><div class="l">Overall</div></div>
      <div class="stat" style="flex:1"><div class="v">${vir.hook_strength != null ? vir.hook_strength.toFixed(3) : '—'}</div><div class="l">Hook</div></div>
      <div class="stat" style="flex:1"><div class="v">${vir.sustain_score != null ? vir.sustain_score.toFixed(3) : '—'}</div><div class="l">Sustain</div></div>
      <div class="stat" style="flex:1"><div class="v">${vir.distraction_risk ?? '—'}</div><div class="l">Distraction</div></div>
      <div class="stat" style="flex:1"><div class="v">${vir.peak_attention_sec ?? '—'}s</div><div class="l">Peak Sec</div></div>
    </div>
    <details><summary class="muted">full brain activity report</summary>
      <pre class="log">${JSON.stringify(vir, null, 2)}</pre></details>` : '';
  const isRunning = ep.status === 'running';
  const cancelBtn = isRunning
    ? `<button class="btn danger" onclick="cancelEp(${id})" style="margin-left:6px;">Cancel</button>` : '';
  $('#ep-detail-'+id).innerHTML = `
    <div class="flex">${cancelBtn}</div>
    <h4 style="margin:8px 0 4px;font-size:12px;color:var(--mut);">Live log</h4>
    <pre class="log live-log">${jobs || 'no logs yet'}</pre>
    ${video}
    ${viralityHtml}
    <h4 style="margin:12px 0 6px;font-size:13px;">Costs · total <span style="color:var(--acc)">$${costs.total.toFixed(4)}</span></h4>
    ${costLines}
    <details style="margin-top:8px;"><summary class="muted">config</summary>
      <pre class="log">${JSON.stringify(ep.config, null, 2)}</pre></details>`;
  if (isRunning) streamEp(id);
}

// ---------- costs dashboard ----------
async function loadCosts() {
  const s = await fetch('/api/costs/summary').then(r => r.json());
  $('#stat-total').innerHTML = `<div class="v">$${s.total_usd.toFixed(4)}</div><div class="l">Lifetime spend</div>`;
  $('#stat-episodes').innerHTML = `<div class="v">${s.episode_count}</div><div class="l">Episodes</div>`;
  $('#stat-avg').innerHTML = `<div class="v">$${s.avg_per_episode.toFixed(4)}</div><div class="l">Avg / episode</div>`;
  $('#cost-providers').innerHTML = s.by_provider.length
    ? s.by_provider.map(p => `<div class="cost-line"><span>${p.provider}</span><span class="amt">$${p.cost_usd.toFixed(4)}</span></div>`).join('')
    : '<p class="muted">No spending yet.</p>';
  $('#cost-recent').innerHTML = s.recent.length
    ? `<table class="cost"><tr><th>when</th><th>ep</th><th>provider</th><th>item</th><th>units</th><th>$</th></tr>` +
      s.recent.map(r => `<tr>
        <td>${new Date(r.created_at*1000).toLocaleString()}</td>
        <td>${r.episode_id || '-'}</td>
        <td>${r.provider}</td>
        <td>${r.item}</td>
        <td>${r.units} ${r.unit_label}</td>
        <td class="amt" style="color:var(--acc)">$${r.cost_usd.toFixed(4)}</td>
      </tr>`).join('') + '</table>'
    : '<p class="muted">No charges yet.</p>';
}

// ---------- builder ----------
function sceneHTML(idx) {
  const pills = CHARACTERS.map(c =>
    `<label><input type="checkbox" class="sc-char-cb" value="${c.id}" onchange="refreshDialogue(${idx})"> <img src="/api/characters/${c.id}/image" style="width:28px;height:28px;border-radius:50%;object-fit:cover;vertical-align:middle;margin-right:4px;" onerror="this.style.display='none'"> ${c.name}</label>`
  ).join('');
  return `
  <div class="scene" data-idx="${idx}">
    <div class="scene-head">
      <h4>Scene ${idx+1}</h4>
      <button class="btn danger" onclick="removeScene(${idx})">×</button>
    </div>
    <label>Characters</label>
    <div class="char-pills" style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;">${pills}</div>

    <div class="sc-dialogue" style="margin-top:8px;">
      <label style="margin-bottom:6px;">Voiceover / Dialogue</label>
      <div class="dialogue-lines"></div>
      <button class="btn sec" style="font-size:11px;padding:4px 10px;margin-top:6px;" onclick="addDialogueLine(${idx})">+ Add line</button>
    </div>

    <div class="sc-vo-simple">
      <label>Voiceover line (~80 chars)</label>
      <input class="sc-vo" />
    </div>

    <label>Image source</label>
    <select class="sc-imgsrc" onchange="toggleImgMode(this, ${idx})">
      <option value="replicate" selected>GPT Image 2 via Replicate ✓</option>
      <option value="flux">Flux Kontext Pro ($0.04/img, best consistency)</option>
      <option value="chatgpt">ChatGPT Playwright ($0, slower)</option>
      <option value="openai">OpenAI API direct (needs OpenAI key)</option>
      <option value="manual">Manual upload (pre-made frames)</option>
    </select>

    <div class="sc-api-fields">
      <label style="color:var(--mut);">Scene prompt — describe what happens / where characters are${idx === 0 ? '' : ' <span style="color:#555;font-weight:normal;">(scene starts from prev end frame automatically)</span>'}</label>
      <textarea class="sc-end" placeholder="e.g. Coach Doug slams his fist on the kitchen counter, yelling"></textarea>
      <input type="hidden" class="sc-start" value="" />
    </div>

    <div class="sc-manual-fields" style="display:none">
      <label>Start frame (PNG/JPG)${idx === 0 ? ' — required for scene 1' : ' — optional, defaults to prev scene end'}</label>
      <input type="file" class="sc-manual-start" accept="image/*"
             onchange="uploadFrame(this, ${idx}, 'start')" />
      <div class="sc-start-preview"></div>
      <label>End frame (PNG/JPG)</label>
      <input type="file" class="sc-manual-end" accept="image/*"
             onchange="uploadFrame(this, ${idx}, 'end')" />
      <div class="sc-end-preview"></div>
    </div>

    <label>Motion prompt (Kling, ≤25 words)</label>
    <input class="sc-motion" placeholder="e.g. slow zoom in, dramatic head turn" />
    <label>Duration — auto matches clip to VO length (or override)</label>
    <select class="sc-dur">
      <option value="auto" selected>auto (from VO)</option>
      <option value="5">5s</option>
      <option value="10">10s</option>
    </select>

    <input type="hidden" class="sc-manual-start-path" />
    <input type="hidden" class="sc-manual-end-path" />
  </div>`;
}

function _dialogueLineHTML(checkedIds) {
  const opts = checkedIds.map(cid => {
    const ch = CHARACTERS.find(c => String(c.id) === String(cid));
    return `<option value="${cid}">${ch ? ch.name : cid}</option>`;
  }).join('');
  return `<div class="dialogue-line" style="display:flex;gap:6px;align-items:center;margin-bottom:6px;">
    <select class="dl-char" style="width:160px;flex-shrink:0;">${opts}</select>
    <input class="dl-line" placeholder="What they say..." style="flex:1;" />
    <button onclick="this.closest('.dialogue-line').remove()" style="background:none;border:none;color:#888;cursor:pointer;font-size:16px;">×</button>
  </div>`;
}

function refreshDialogue(idx) {
  const scene = $$('.scene', $('#scenes'))[idx];
  if (!scene) return;
  const checkedIds = $$('.sc-char-cb:checked', scene).map(cb => cb.value).filter(Boolean);
  const lines = $$('.dialogue-line', scene);
  // Update existing line selects to reflect current checked chars
  lines.forEach(dl => {
    const sel = $('.dl-char', dl);
    if (!sel) return;
    const cur = sel.value;
    sel.innerHTML = checkedIds.map(cid => {
      const ch = CHARACTERS.find(c => String(c.id) === String(cid));
      return `<option value="${cid}"${String(cid) === String(cur) ? ' selected' : ''}>${ch ? ch.name : cid}</option>`;
    }).join('');
  });
  // Auto-add first line if chars selected but no lines yet
  if (checkedIds.length > 0 && lines.length === 0) {
    $('.dialogue-lines', scene).insertAdjacentHTML('beforeend', _dialogueLineHTML(checkedIds));
  }
  // Show/hide simple VO based on whether dialogue lines exist
  const hasLines = $$('.dialogue-line', scene).length > 0;
  const simpleVo = $('.sc-vo-simple', scene);
  if (simpleVo) simpleVo.style.display = hasLines ? 'none' : 'block';
}

function addDialogueLine(idx) {
  const scene = $$('.scene', $('#scenes'))[idx];
  if (!scene) return;
  const checkedIds = $$('.sc-char-cb:checked', scene).map(cb => cb.value).filter(Boolean);
  if (!checkedIds.length) { alert('Select at least one character first'); return; }
  $('.dialogue-lines', scene).insertAdjacentHTML('beforeend', _dialogueLineHTML(checkedIds));
  const simpleVo = $('.sc-vo-simple', scene);
  if (simpleVo) simpleVo.style.display = 'none';
}

function toggleImgMode(sel, idx) {
  const scene = $$('.scene', $('#scenes'))[idx];
  const v = sel.value;
  // All API-based sources need prompts; only manual hides them
  $('.sc-api-fields', scene).style.display = v === 'manual' ? 'none' : 'block';
  $('.sc-manual-fields', scene).style.display = v === 'manual' ? 'block' : 'none';
}

async function uploadFrame(input, idx, which) {
  const f = input.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append('file', f);
  fd.append('label', `s${idx+1}_${which}`);
  const r = await fetch('/api/upload/scene_frame', {method:'POST', body: fd});
  const j = await r.json();
  if (!j.path) { alert('Upload failed'); return; }
  const scene = $$('.scene', $('#scenes'))[idx];
  $(`.sc-manual-${which}-path`, scene).value = j.path;
  $(`.sc-${which}-preview`, scene).innerHTML =
    `<img src="${j.url}" style="max-width:120px;margin-top:4px;border-radius:4px;"/>`;
}

function addScene() {
  const idx = $('#scenes').children.length;
  $('#scenes').insertAdjacentHTML('beforeend', sceneHTML(idx));
}

function removeScene(idx) {
  $$('.scene', $('#scenes'))[idx]?.remove();
  $$('.scene', $('#scenes')).forEach((el, i) => {
    el.dataset.idx = i;
    $('h4', el).textContent = 'Scene ' + (i+1);
  });
}

$('#add-scene').onclick = addScene;

function collectConfig() {
  const scenes = $$('.scene', $('#scenes')).map(el => {
    const charCbs = $$('.sc-char-cb:checked', el).map(cb => cb.value).filter(Boolean);
    const dialogueLines = $$('.dialogue-line', el).map(dl => ({
      character_id: $('.dl-char', dl)?.value || null,
      line: $('.dl-line', dl)?.value || '',
    })).filter(d => d.line.trim());
    return {
      character_id: charCbs[0] || null,
      character_ids: charCbs.length > 1 ? charCbs : undefined,
      dialogue: dialogueLines.length > 0 ? dialogueLines : undefined,
      vo_line: dialogueLines.length === 0 ? ($('.sc-vo', el)?.value || '') : '',
      image_source: $('.sc-imgsrc', el).value,
      end_prompt: $('.sc-end', el)?.value || '',
      start_prompt: $('.sc-end', el)?.value || '',  // scene 1 fallback; scenes 2+ use prev end frame
      manual_start_image: $('.sc-manual-start-path', el).value || null,
      manual_end_image: $('.sc-manual-end-path', el).value || null,
      motion_prompt: $('.sc-motion', el).value,
      duration: $('.sc-dur', el).value === 'auto' ? 'auto' : (parseInt($('.sc-dur', el).value) || 'auto'),
    };
  });
  return {
    title: $('#ep-title').value || 'Untitled',
    config: {
      voice_id: $('#ep-voice').value || null,
      scenes,
    }
  };
}

async function saveEpisode() {
  const body = collectConfig();
  const r = await fetch('/api/episodes', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body)
  });
  const j = await r.json();
  return j.id;
}

$('#save-ep').onclick = async () => {
  const id = await saveEpisode();
  alert('Saved as episode #' + id);
};

$('#save-and-generate').onclick = async () => {
  const id = await saveEpisode();
  await fetch(`/api/episodes/${id}/generate`, {method:'POST'});
  alert('Generation started for episode #' + id + '. Check Episodes tab.');
  $$('nav button').find(b => b.dataset.tab === 'episodes').click();
};
