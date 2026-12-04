// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// Upload to DISKA: the browser slices each file into chunks and sends them
// one by one to /api/diska/upload/chunk; the server relays them to DISKA.
// A failed chunk is retried; a stopped or failed upload resumes because
// /begin reports the chunks DISKA already has.
const UP = '/api/diska/upload';
const CHUNK_TRIES = 4;
let CHUNK = 50 * 1024 * 1024;
let queue = [];   // {file, state: 'waiting'|'uploading'|'done'|'skipped'|'error'|'stopped', sent, msg}
let running = false;
let stopRequested = false;

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmtSize = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : `${Math.round(n / 1e6).toLocaleString('id-ID')} MB`;
const fmtTime = (s) => { s = Math.round(s); return s >= 3600 ? `${Math.floor(s / 3600)} j ${Math.floor(s % 3600 / 60)} m` : `${Math.floor(s / 60)} m ${s % 60} d`; };
const STATE = {
    waiting: ['badge-muted', 'Menunggu'], uploading: ['badge-warn', 'Mengunggah'], done: ['badge-ok', 'Selesai'],
    skipped: ['badge-ok', 'Sudah ada'], error: ['badge-danger', 'Gagal'], stopped: ['badge-muted', 'Dihentikan'],
};

async function call(path, opts = {}) {
    const r = await fetch(UP + path, { credentials: 'same-origin', ...opts });
    let data = {};
    try { data = await r.json(); } catch (_) { /* empty body */ }
    if (r.status === 401) { window.location.href = `/login.html?next=${encodeURIComponent('/upload.html')}`; throw new Error('Sesi habis'); }
    if (!r.ok) {
        const e = new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${r.status}`);
        e.status = r.status;
        throw e;
    }
    return data;
}
const post = (path, body) => call(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

function folder() { return $('folder').value.trim().replace(/^\/+|\/+$/g, ''); }
function target(f) { return { name: f.name, size: f.size, last_modified: f.lastModified, folder: folder() }; }

function friendly(msg) {
    if (/HTTP 401/.test(msg)) return `${msg} — username atau app password DISKA di .env salah`;
    if (/HTTP 404/.test(msg)) return `${msg} — folder tidak ditemukan; cek ejaan path`;
    if (/HTTP 403/.test(msg)) return `${msg} — folder tidak punya izin edit`;
    if (/HTTP 507/.test(msg)) return `${msg} — kuota DISKA penuh`;
    return msg;
}

// --- config ---------------------------------------------------------------
async function loadConfig() {
    try {
        const c = await call('/config');
        if (!c.configured) {
            $('cfgStatus').innerHTML = `DISKA belum diatur di <code>.env</code>: ${esc(c.detail)}. Isi lalu jalankan ulang server.`;
            $('drop').style.display = 'none';
            return;
        }
        CHUNK = c.chunk_bytes;
        try { $('folder').value = localStorage.getItem('uploadFolder') || c.folder; } catch (_) { $('folder').value = c.folder; }
        $('cfgStatus').textContent = 'DISKA siap. Folder tujuan bisa diganti di bawah.';
    } catch (e) {
        $('cfgStatus').textContent = `Gagal membaca pengaturan: ${e.message}`;
    }
}

async function checkFolder() {
    const btn = $('checkBtn');
    btn.disabled = true;
    $('cfgStatus').textContent = 'Menghubungi DISKA…';
    try {
        const r = await call(`/check?folder=${encodeURIComponent(folder())}`, { method: 'POST' });
        $('cfgStatus').textContent = `✔ Terhubung. Folder "${r.folder}" berisi ${r.files} berkas dan ${r.folders} folder.`;
    } catch (e) {
        $('cfgStatus').textContent = `✖ ${friendly(e.message)}`;
    } finally {
        btn.disabled = false;
    }
}

// --- queue ----------------------------------------------------------------
function addFiles(files) {
    for (const f of files) {
        if (!queue.some((q) => q.file.name === f.name && q.file.size === f.size)) {
            queue.push({ file: f, state: 'waiting', sent: 0, msg: '' });
        } else {
            const q = queue.find((q) => q.file.name === f.name && q.file.size === f.size);
            if (!running && (q.state === 'error' || q.state === 'stopped')) { q.file = f; q.state = 'waiting'; q.msg = ''; }
        }
    }
    render();
}

function removeItem(i) { if (!running || queue[i].state !== 'uploading') { queue.splice(i, 1); render(); } }
function clearDone() { queue = queue.filter((q) => q.state !== 'done' && q.state !== 'skipped'); render(); }

function render() {
    const body = $('queueBody');
    body.innerHTML = queue.length ? '' : '<tr><td colspan="5" class="subtitle">Belum ada video.</td></tr>';
    queue.forEach((q, i) => {
        const pct = q.file.size ? Math.min(100, (q.sent / q.file.size) * 100) : 100;
        const [cls, label] = STATE[q.state];
        const tr = document.createElement('tr');
        tr.innerHTML = `<td style="word-break:break-all;">${esc(q.file.name)}</td>
            <td style="white-space:nowrap;">${fmtSize(q.file.size)}</td>
            <td><div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct.toFixed(0)}"><span style="width:${pct}%"></span></div>
                <div class="meta">${pct.toFixed(1)}%${q.msg ? ' · ' + esc(q.msg) : ''}</div></td>
            <td><span class="badge ${cls}">${label}</span></td>
            <td>${running && q.state === 'uploading' ? '' : `<button class="btn btn-sm" aria-label="Hapus ${esc(q.file.name)} dari antrean" onclick="removeItem(${i})">✕</button>`}</td>`;
        body.appendChild(tr);
    });
    const todo = queue.filter((q) => ['waiting', 'error', 'stopped'].includes(q.state));
    $('startBtn').disabled = running || !todo.length;
    $('stopBtn').disabled = !running;
    $('folder').disabled = running;
    $('queueTitle').textContent = queue.length ? `Antrean (${queue.length} video, ${fmtSize(queue.reduce((a, q) => a + q.file.size, 0))})` : 'Antrean';
}

// --- upload ---------------------------------------------------------------
async function sendChunk(q, index, blob) {
    const p = new URLSearchParams({ name: q.file.name, size: q.file.size, last_modified: q.file.lastModified, index, folder: folder() });
    for (let t = 1; ; t++) {
        try {
            return await call(`/chunk?${p}`, { method: 'PUT', headers: { 'Content-Type': 'application/octet-stream' }, body: blob });
        } catch (e) {
            // 4xx other than timeouts is a real refusal (bad password, quota): don't retry.
            const retry = !e.status || (e.status >= 500 && e.status !== 502) || e.status === 408 || e.status === 429;
            if (!retry || t >= CHUNK_TRIES || stopRequested) throw e;
            q.msg = `koneksi putus, coba lagi (${t}/${CHUNK_TRIES - 1})…`; render();
            await new Promise((r) => setTimeout(r, 2000 * 2 ** (t - 1)));
        }
    }
}

async function uploadOne(q, totals) {
    const f = q.file;
    q.state = 'uploading'; q.sent = 0; q.msg = 'menyiapkan…'; render();
    const begin = await post('/begin', target(f));
    if (begin.exists) { q.state = 'skipped'; q.sent = f.size; q.msg = 'nama & ukuran sama sudah ada di DISKA'; return; }
    const n = Math.max(1, Math.ceil(f.size / CHUNK));
    const t0 = performance.now();
    let sentNow = 0;
    for (let i = 0; i < n; i++) {
        if (stopRequested) { q.state = 'stopped'; q.msg = 'lanjutkan dengan Mulai upload'; return; }
        const start = i * CHUNK, end = Math.min(f.size, start + CHUNK);
        const name = String(i + 1).padStart(5, '0');
        if (begin.chunks[name] !== end - start) {
            await sendChunk(q, i, f.slice(start, end));
            sentNow += end - start;
        }
        q.sent = end;
        const secs = (performance.now() - t0) / 1000;
        const rate = sentNow / Math.max(secs, 0.001);
        const left = (f.size - end) + totals.after;
        q.msg = rate > 0 && sentNow ? `${(rate / 1e6).toFixed(1)} MB/s · sisa ± ${fmtTime(left / rate)}` : 'melanjutkan…';
        $('overall').textContent = `Total ${fmtSize(totals.before + end)} / ${fmtSize(totals.all)}`;
        render();
    }
    q.msg = 'DISKA menyatukan potongan…'; render();
    await post('/finish', target(f));
    q.state = 'done'; q.msg = `tersimpan di ${folder()}`;
}

async function startUpload() {
    if (!folder()) { $('cfgStatus').textContent = 'Isi folder tujuan dulu.'; $('folder').focus(); return; }
    try { localStorage.setItem('uploadFolder', folder()); } catch (_) { /* private mode */ }
    running = true; stopRequested = false;
    const todo = queue.filter((q) => ['waiting', 'error', 'stopped'].includes(q.state));
    todo.forEach((q) => { q.state = 'waiting'; q.msg = ''; });
    render();
    const all = todo.reduce((a, q) => a + q.file.size, 0);
    let before = 0;
    for (const [k, q] of todo.entries()) {
        if (stopRequested) { q.state = 'stopped'; continue; }
        const after = todo.slice(k + 1).reduce((a, x) => a + x.file.size, 0);
        try {
            await uploadOne(q, { before, after, all });
        } catch (e) {
            q.state = 'error'; q.msg = friendly(e.message);
        }
        before += q.file.size;
        render();
    }
    running = false;
    const failed = queue.filter((q) => q.state === 'error').length;
    $('overall').textContent = stopRequested ? 'Dihentikan. Klik Mulai upload untuk melanjutkan.'
        : failed ? `${failed} video gagal. Klik Mulai upload untuk mencoba lagi — potongan yang sudah terkirim tidak diulang.`
        : 'Semua selesai. Periksa berkasnya di DISKA.';
    render();
}

function stopUpload() { stopRequested = true; $('stopBtn').disabled = true; $('overall').textContent = 'Menghentikan setelah potongan yang sedang dikirim…'; }

// --- wiring ---------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
    const drop = $('drop'), picker = $('picker');
    drop.addEventListener('click', () => picker.click());
    drop.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); picker.click(); } });
    picker.addEventListener('change', () => { addFiles(picker.files); picker.value = ''; });
    ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
    ['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
    drop.addEventListener('drop', (e) => addFiles(e.dataTransfer.files));
    window.addEventListener('beforeunload', (e) => { if (running) { e.preventDefault(); e.returnValue = ''; } });
    loadConfig();
    render();
});
