// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// DISKA batch page (PRD §6.10, FR-34).

const STATUS_BADGE = { done: 'badge-ok', processing: 'badge-warn', queued: 'badge-muted', error: 'badge-danger', upload_error: 'badge-warn' };

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function wib(iso) {
    if (!iso) return '';
    return new Date(iso).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short' });
}

document.addEventListener('DOMContentLoaded', async () => {
    await Promise.all([loadConfig(), loadCameras()]);
    refreshStatus();
    loadFiles();
    setInterval(refreshStatus, 3000);
    setInterval(loadFiles, 10000);
});

async function loadConfig() {
    const el = document.getElementById('diskaConfig');
    try {
        const c = await ApiClient.request('/diska/config');
        el.innerHTML = c.configured
            ? `Input: <span class="mono">${esc(c.input_dir)}</span><br>Results: <span class="mono">${esc(c.output_dir)}</span>`
            : `DISKA is not configured on the server: ${esc(c.detail)}. See docs/diska_batch_guide.md.`;
        document.getElementById('startBtn').disabled = !c.configured;
    } catch (e) {
        el.textContent = e.message;
    }
}

async function loadCameras() {
    const select = document.getElementById('batchCamera');
    const cameras = (await ApiClient.getCameras()).filter(c => !c.helmet_portal && !c.is_deleted);
    select.innerHTML = cameras.length
        ? cameras.map(c => `<option value="${c.id}">${esc(c.name)}${c.status === 'unconfigured' ? ' (not calibrated)' : ''}</option>`).join('')
        : '<option value="">No speed camera</option>';
}

async function refreshStatus() {
    const el = document.getElementById('batchStatus');
    try {
        const s = await ApiClient.request('/diska/status');
        const running = s.status === 'running';
        document.getElementById('stopBtn').disabled = !running;
        if (running) {
            const pct = s.frame_count ? Math.round(100 * (s.frames_processed || 0) / s.frame_count) : 0;
            el.textContent = `Processing ${s.done + 1} of ${s.total}: ${s.current || '…'} — ${pct}% (${s.fps || 0} fps)`;
        } else {
            const labels = { idle: 'Idle.', finished: `Finished: ${s.done} of ${s.total} video(s).`, stopped: `Stopped after ${s.done} video(s).` };
            el.textContent = s.status === 'error' ? `Error: ${s.error}` : (labels[s.status] || s.status);
        }
    } catch (e) {
        el.textContent = e.message;
    }
}

async function startBatch() {
    const id = parseInt(document.getElementById('batchCamera').value, 10);
    if (!id) return;
    try {
        await ApiClient.request('/diska/start', { method: 'POST', body: JSON.stringify({ camera_id: id }) });
        refreshStatus();
    } catch (e) {
        alert(e.message);
    }
}

async function stopBatch() {
    await ApiClient.request('/diska/stop', { method: 'POST' });
    refreshStatus();
}

async function loadFiles() {
    const body = document.getElementById('filesBody');
    try {
        const files = await ApiClient.request('/diska/files');
        body.innerHTML = files.length ? files.map(f => `
            <tr>
                <td class="mono" style="white-space:normal; word-break:break-all;">${esc(f.name)}</td>
                <td>${wib(f.recording_start)}</td>
                <td><span class="badge ${STATUS_BADGE[f.status] || 'badge-muted'}">${esc(f.status)}</span></td>
                <td>${f.overspeed_count ?? ''}</td>
                <td class="mono">${esc(f.result_dir ? f.result_dir.split('/').pop() + '/' : '')}</td>
                <td style="white-space:normal; min-width:16rem;">${esc(f.error_message || '')}</td>
            </tr>`).join('')
            : '<tr><td colspan="6" class="subtitle">No video processed yet.</td></tr>';
    } catch (e) {
        body.innerHTML = `<tr><td colspan="6">${esc(e.message)}</td></tr>`;
    }
}
