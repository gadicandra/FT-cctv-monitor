// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
document.addEventListener('DOMContentLoaded', () => {
    initApp();
});

let currentCameras = [];
let activeWorker = null; // Contains status from /api/cameras/status

async function initApp() {
    await refreshCameras();
    await checkWorkerStatus();
    setInterval(checkWorkerStatus, 2000); // Poll status every 2 seconds
    
    // Bind modal close buttons
    document.querySelectorAll('.close-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.target.closest('.modal-overlay').classList.remove('active');
        });
    });
}

async function refreshCameras() {
    try {
        currentCameras = await ApiClient.getCameras();
        renderCameras();
    } catch (e) {
        console.error(e);
    }
}

async function checkWorkerStatus() {
    try {
        activeWorker = await ApiClient.getCameraStatus();
        renderCameras(); // Re-render to update UI badges/buttons
    } catch (e) {
        console.error(e);
    }
}

function renderCameras() {
    const grid = document.getElementById('camerasGrid');
    if (!grid) return;
    
    grid.innerHTML = '';

    if (currentCameras.length === 0) {
        grid.innerHTML = `<div class="card empty-card">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 8l5-3v14l-5-3"/><rect x="2" y="6" width="13" height="12" rx="2"/></svg>
            <h3>No cameras registered yet</h3>
            <p class="subtitle">Add a camera, calibrate it, then start monitoring vehicle speed.</p>
            <button class="btn btn-primary" onclick="showAddCameraModal()">Add your first camera</button>
        </div>`;
        return;
    }

    currentCameras.forEach(cam => {
        if (cam.helmet_portal && window.NETRA_EDITION === 'speed') return;  // no helmet analytic on this server
        if (cam.helmet_portal) {
            // Helmet cameras have lane polygons, not a calibration,
            // and run on their own worker -- controlled from /helmet.html.
            const card = document.createElement('div');
            card.className = 'card camera-card';
            card.innerHTML = `
                <h3>${cam.name}</h3>
                <p class="camera-meta">${cam.location || 'No location set'}</p>
                <div style="margin-bottom:1rem"><span class="badge badge-muted">Helmet · ${cam.helmet_portal}</span></div>
                <div class="camera-stats">
                    <div><span>Portal</span><span class="mono">${cam.helmet_portal}</span></div>
                    <div><span>Source</span><span class="mono">${cam.source_type}</span></div>
                </div>
                <div class="camera-actions">
                    <a class="btn btn-primary" href="/helmet.html">Open helmet view</a>
                </div>
            `;
            grid.appendChild(card);
            return;
        }
        const isRunning = activeWorker && activeWorker.status === 'running' && activeWorker.camera_id === cam.id;

        let statusBadge = '<span class="badge badge-muted">Idle</span>';
        let actionBtn = `<button class="btn btn-primary" onclick="startCamera(${cam.id})">Start monitoring</button>`;

        if (isRunning) {
            statusBadge = '<span class="badge badge-ok"><span class="live-dot"></span>Running</span>';
            actionBtn = `<button class="btn btn-danger" onclick="stopCamera()">Stop</button>`;
        } else if (cam.status === 'calibrated') {
            statusBadge = '<span class="badge badge-muted">Calibrated</span>';
        } else if (activeWorker && activeWorker.status === 'error' && activeWorker.camera_id === cam.id) {
            statusBadge = '<span class="badge badge-danger">Error</span>';
        } else if (cam.status === 'unconfigured') {
            statusBadge = '<span class="badge badge-warn">Needs calibration</span>';
        }

        const card = document.createElement('div');
        card.className = 'card camera-card';
        card.innerHTML = `
            <h3>${cam.name}</h3>
            <p class="camera-meta">${cam.location || 'No location set'}</p>
            <div style="margin-bottom:1rem">${statusBadge}</div>
            <div class="camera-stats">
                <div>
                    <span>Speed limit</span>
                    <span>
                        <span class="mono">${cam.speed_limit_kmh} km/h</span>
                        <button class="icon-btn" style="width:22px; height:22px; margin-left:0.4rem; vertical-align:middle;" title="Edit speed limit" aria-label="Edit speed limit" onclick="showEditSpeedLimitModal(${cam.id}, '${cam.name.replace(/'/g, "\\'")}', ${cam.speed_limit_kmh})">
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
                        </button>
                    </span>
                </div>
                <div><span>Source</span><span class="mono">${cam.source_type}</span></div>
            </div>
            <div class="camera-actions">
                ${actionBtn}
                <a class="btn" href="/calibrate.html?camera_id=${cam.id}">Calibrate</a>
            </div>
        `;
        grid.appendChild(card);
    });
}

async function startCamera(id) {
    try {
        await ApiClient.startCamera(id);
        await checkWorkerStatus();
    } catch (e) {
        let msg = typeof e === 'object' ? JSON.stringify(e) : e.message;
        alert("Failed to start camera: " + msg);
    }
}

async function stopCamera() {
    try {
        await ApiClient.stopCamera();
        await checkWorkerStatus();
    } catch (e) {
        alert("Failed to stop camera: " + e.message);
    }
}

function showAddCameraModal() {
    document.getElementById('addCameraModal').classList.add('active');
}

// Speed limit and direction labels mean nothing for a helmet
// camera. Hidden fields are also un-required, or the browser would block
// submit on an input the person cannot see.
function toggleAnalyticFields(form) {
    const isHelmet = Boolean(form.querySelector('[name=helmet_portal]').value);
    form.querySelectorAll('[data-speed-only]').forEach((el) => {
        el.hidden = isHelmet;
        el.querySelectorAll('input').forEach((input) => { input.required = !isHelmet; });
    });
}

async function submitAddCamera(event) {
    event.preventDefault();
    const formData = new FormData(event.target);
    const helmetPortal = formData.get('helmet_portal') || null;
    const data = {
        name: formData.get('name'),
        location: formData.get('location'),
        source_type: formData.get('source_type'),
        source_url: formData.get('source_url'),
        credential_ref: formData.get('credential_ref') || null,
        helmet_portal: helmetPortal,
    };
    if (!helmetPortal) {
        data.speed_limit_kmh = parseInt(formData.get('speed_limit_kmh'));
        data.direction_a_label = formData.get('direction_a');
        data.direction_b_label = formData.get('direction_b');
    }
    
    try {
        await ApiClient.createCamera(data);
        document.getElementById('addCameraModal').classList.remove('active');
        event.target.reset();
        toggleAnalyticFields(event.target);
        await refreshCameras();
    } catch (e) {
        alert("Failed: " + e.message);
    }
}

function showEditSpeedLimitModal(cameraId, cameraName, currentLimit) {
    const form = document.getElementById('editSpeedLimitForm');
    form.querySelector('[name=camera_id]').value = cameraId;
    form.querySelector('[name=speed_limit_kmh]').value = currentLimit;
    document.getElementById('editSpeedLimitCameraName').textContent = cameraName;
    document.getElementById('editSpeedLimitError').style.display = 'none';
    document.getElementById('editSpeedLimitModal').classList.add('active');
}

async function submitEditSpeedLimit(event) {
    event.preventDefault();
    const formData = new FormData(event.target);
    const cameraId = formData.get('camera_id');
    const errorEl = document.getElementById('editSpeedLimitError');
    errorEl.style.display = 'none';
    try {
        await ApiClient.updateCamera(cameraId, {
            speed_limit_kmh: parseInt(formData.get('speed_limit_kmh')),
        });
        document.getElementById('editSpeedLimitModal').classList.remove('active');
        await refreshCameras();
    } catch (e) {
        errorEl.textContent = e.message || 'Failed to save';
        errorEl.style.display = 'block';
    }
}

