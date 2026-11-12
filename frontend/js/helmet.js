// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// Helmet violations page. Same patterns as records.html and
// live.html: one filter object shared by list/export/delete, polling, MJPEG
// <img> replaced only when the running camera changes.
const PAGE_SIZE = 25;
let currentPage = 1;
let currentTotal = 0;
let helmetCameras = [];
let lastStreamCameraId = null;

document.addEventListener('DOMContentLoaded', async () => {
    await loadHelmetCameras();
    await refreshStatus();
    await loadViolations();
    setInterval(refreshStatus, 2000);
    setInterval(loadViolations, 5000);
});

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

async function loadHelmetCameras() {
    try {
        helmetCameras = (await ApiClient.getCameras()).filter((c) => c.helmet_portal);
        const select = document.getElementById('filterCamera');
        helmetCameras.forEach((cam) => {
            const option = document.createElement('option');
            option.value = cam.id;
            option.textContent = `${cam.name} (${cam.helmet_portal})`;
            select.appendChild(option);
        });
    } catch (e) {
        console.error(e);
    }
}

function renderCameraList(status) {
    const list = document.getElementById('helmetCameras');
    if (helmetCameras.length === 0) {
        list.innerHTML = '<p class="subtitle">No helmet camera registered. Add a camera with a portal (MSK/KEL) on the Cameras page.</p>';
        return;
    }
    const running = status && status.status === 'running';
    list.innerHTML = helmetCameras.map((cam) => {
        const isThis = running && status.camera_id === cam.id;
        const action = isThis
            ? '<button class="btn btn-sm btn-danger" onclick="stopHelmet()">Stop</button>'
            : `<button class="btn btn-sm btn-primary" ${running ? 'disabled title="Stop the running helmet camera first"' : ''} onclick="startHelmet(${cam.id})">Start</button>`;
        const badge = isThis ? '<span class="badge badge-ok"><span class="live-dot"></span>Running</span>'
            : (status && status.status === 'error' && status.camera_id === cam.id ? '<span class="badge badge-danger">Error</span>' : '');
        return `<div class="detection-row"><span>${esc(cam.name)} <span class="mono" style="color:var(--text-faint)">${esc(cam.helmet_portal)}</span> ${badge}</span>${action}</div>`;
    }).join('');
}

async function refreshStatus() {
    const card = document.getElementById('streamCard');
    const toolbar = document.getElementById('videoToolbar');
    try {
        const status = await ApiClient.getHelmetStatus();
        renderCameraList(status);
        if (status.status === 'running') {
            toolbar.style.display = 'flex';
            document.getElementById('camName').textContent = `${status.camera_name} · ${status.portal} · ${status.model_version}`;
            document.getElementById('fpsReadout').textContent = `${status.fps} fps · ${status.violations_count} violation(s)`;
            if (status.camera_id !== lastStreamCameraId) {
                card.innerHTML = '<img src="/api/helmet/stream" alt="Live helmet detection stream">';
                lastStreamCameraId = status.camera_id;
            }
        } else {
            lastStreamCameraId = null;
            toolbar.style.display = 'none';
            const err = status.status === 'error' && status.error_message
                ? `<p class="subtitle" style="color:var(--text)">${esc(status.error_message)}</p>` : '';
            card.innerHTML = `<div class="empty-state"><p class="subtitle">No helmet camera is running.</p>${err}</div>`;
        }
    } catch (e) {
        console.error(e);
    }
}

async function startHelmet(id) {
    try {
        await ApiClient.startHelmet(id);
    } catch (e) {
        alert('Failed to start helmet camera: ' + e.message);
    }
    await refreshStatus();
}

async function stopHelmet() {
    try {
        await ApiClient.stopHelmet();
    } catch (e) {
        alert('Failed to stop: ' + e.message);
    }
    await refreshStatus();
}

function localInputToUtcIso(value) {
    return value ? new Date(value).toISOString() : '';
}

function currentFilterParams() {
    return {
        camera_id: document.getElementById('filterCamera').value,
        lane: document.getElementById('filterLane').value,
        review_status: document.getElementById('filterReview').value,
        start_time: localInputToUtcIso(document.getElementById('filterStart').value),
        end_time: localInputToUtcIso(document.getElementById('filterEnd').value),
    };
}

function hasActiveFilters() {
    return Object.values(currentFilterParams()).some((v) => v !== '' && v !== null && v !== undefined);
}

function applyFilters() {
    currentPage = 1;
    loadViolations();
}

function changePage(delta) {
    const next = currentPage + delta;
    if (next < 1 || (next - 1) * PAGE_SIZE >= currentTotal) return;
    currentPage = next;
    loadViolations();
}

const REVIEW_BADGE = {
    pending: '<span class="badge badge-warn">Pending</span>',
    confirmed: '<span class="badge badge-danger">Confirmed</span>',
    rejected: '<span class="badge badge-muted">Rejected</span>',
};

async function loadViolations() {
    document.getElementById('deleteBtnLabel').textContent = hasActiveFilters() ? 'Delete filtered' : 'Delete all';
    try {
        const data = await ApiClient.getHelmetViolations({ ...currentFilterParams(), page: currentPage, page_size: PAGE_SIZE });
        currentTotal = data.total;
        const tbody = document.getElementById('violationsBody');
        if (data.items.length === 0) {
            tbody.innerHTML = '<tr><td colspan="10" style="text-align:center; color:var(--text-muted);">No helmet violations found.</td></tr>';
        } else {
            tbody.innerHTML = data.items.map((v) => {
                const t = v.captured_at ? new Date(v.captured_at) : null;
                const head = v.has_evidence.head
                    ? `<a href="${ApiClient.helmetEvidenceUrl(v.id, 'subject')}" target="_blank"><img src="${ApiClient.helmetEvidenceUrl(v.id, 'head')}" alt="Head crop" style="height:56px;width:56px;object-fit:cover;border-radius:4px;"></a>`
                    : '<span style="color:var(--text-faint);">&mdash;</span>';
                const links = ['subject', 'context'].filter((k) => v.has_evidence[k])
                    .map((k) => `<a href="${ApiClient.helmetEvidenceUrl(v.id, k)}" target="_blank">${k === 'subject' ? 'Rider' : 'Frame'}</a>`).join(' · ') || '&mdash;';
                const actions = v.review_status === 'pending'
                    ? `<button class="btn btn-sm" onclick="review(${v.id}, 'confirmed')">Confirm</button> <button class="btn btn-sm" onclick="review(${v.id}, 'rejected')">Reject</button>`
                    : `<button class="btn btn-sm" onclick="review(${v.id}, 'pending')" title="Undo the review">Undo</button>`;
                return `<tr>
                    <td class="mono">#${v.id}</td>
                    <td>${head}</td>
                    <td>${esc(v.camera_name || v.camera_id)}</td>
                    <td class="mono">${esc(v.lane)}</td>
                    <td>${t ? t.toLocaleDateString() : '&mdash;'}</td>
                    <td class="mono">${t ? t.toLocaleTimeString() : '&mdash;'}</td>
                    <td style="text-transform:capitalize">${esc(v.role || '')}</td>
                    <td class="mono">${v.detection_confidence ?? '&mdash;'} <span style="color:var(--text-muted);font-size:0.8rem">vote ${v.vote_ratio ?? '?'} · ${v.n_frames}f</span></td>
                    <td>${REVIEW_BADGE[v.review_status] || esc(v.review_status)}<div style="margin-top:0.35rem">${actions}</div></td>
                    <td>${links}</td>
                </tr>`;
            }).join('');
        }
        const start = data.total === 0 ? 0 : (currentPage - 1) * PAGE_SIZE + 1;
        const end = Math.min(currentPage * PAGE_SIZE, data.total);
        document.getElementById('paginationSummary').textContent = `Showing ${start}-${end} of ${data.total}`;
        document.getElementById('prevPageBtn').disabled = currentPage <= 1;
        document.getElementById('nextPageBtn').disabled = currentPage * PAGE_SIZE >= data.total;
    } catch (e) {
        console.error(e);
    }
}

async function review(id, status) {
    try {
        await ApiClient.reviewHelmetViolation(id, status);
        await loadViolations();
    } catch (e) {
        alert(e.message);
    }
}

async function exportXlsx() {
    const filters = currentFilterParams();
    try {
        const { total } = await ApiClient.getHelmetViolations({ ...filters, page: 1, page_size: 1 });
        if (total === 0) {
            alert('No helmet violations match the current filters.');
            return;
        }
        window.location.href = ApiClient.helmetExportXlsxUrl({ ...filters, tz_offset_minutes: new Date().getTimezoneOffset() });
    } catch (e) {
        alert(e.message);
    }
}

async function deleteViolations() {
    const filters = currentFilterParams();
    try {
        const { total } = await ApiClient.getHelmetViolations({ ...filters, page: 1, page_size: 1 });
        if (total === 0) {
            alert('No helmet violations match the current filters.');
            return;
        }
        const scope = hasActiveFilters()
            ? `the ${total} violation(s) matching the current filters`
            : `ALL ${total} violation(s) (no filter is set)`;
        if (!confirm(`Permanently delete ${scope}, and their evidence images?\n\nThis cannot be undone.`)) return;
        const r = await ApiClient.deleteHelmetViolations(filters);
        alert(`Deleted ${r.deleted_violations} violation(s) and ${r.deleted_evidence_files} evidence file(s).`);
        currentPage = 1;
        await loadViolations();
    } catch (e) {
        alert(e.message);
    }
}
