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
        grid.innerHTML = '<div class="glass-card"><p>No cameras registered yet.</p></div>';
        return;
    }
    
    currentCameras.forEach(cam => {
        const isRunning = activeWorker && activeWorker.status === 'running' && activeWorker.camera_id === cam.id;
        
        let statusBadge = '<span class="badge badge-inactive">Inactive</span>';
        let actionBtn = `<button class="btn btn-primary" onclick="startCamera(${cam.id})">Start Monitoring</button>`;
        
        if (isRunning) {
            statusBadge = '<span class="badge badge-active">Running (Live)</span>';
            actionBtn = `<button class="btn btn-danger" onclick="stopCamera()">Stop Camera</button>`;
        } else if (activeWorker && activeWorker.status === 'error') {
             if (activeWorker.camera_id === cam.id) {
                 statusBadge = '<span class="badge badge-warning">Error / Uncalibrated</span>';
             }
        }
        
        const card = document.createElement('div');
        card.className = 'glass-card';
        card.innerHTML = `
            <h3>${cam.name}</h3>
            <p class="subtitle" style="margin-bottom:1rem">${cam.location || 'No location'}</p>
            <div style="margin-bottom:1rem">
                ${statusBadge}
            </div>
            <p><strong>Speed Limit:</strong> ${cam.speed_limit_kmh} km/h</p>
            <p style="margin-bottom: 2rem"><strong>Source:</strong> ${cam.source_type}</p>
            
            <div style="display:flex; gap:1rem;">
                ${actionBtn}
                <button class="btn" style="border:1px solid var(--card-border); color:white; background:transparent;" onclick="showCalibrationModal(${cam.id})">Calibrate</button>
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

async function submitAddCamera(event) {
    event.preventDefault();
    const formData = new FormData(event.target);
    const data = {
        name: formData.get('name'),
        location: formData.get('location'),
        source_type: formData.get('source_type'),
        source_url: formData.get('source_url'),
        speed_limit_kmh: parseInt(formData.get('speed_limit_kmh')),
        direction_a_label: formData.get('direction_a'),
        direction_b_label: formData.get('direction_b'),
    };
    
    try {
        await ApiClient.createCamera(data);
        document.getElementById('addCameraModal').classList.remove('active');
        event.target.reset();
        await refreshCameras();
    } catch (e) {
        alert("Failed: " + e.message);
    }
}

function showCalibrationModal(cameraId) {
    document.getElementById('calibrationModal').classList.add('active');
    document.getElementById('calibCameraId').value = cameraId;
}

async function submitCalibration(event) {
    event.preventDefault();
    const cameraId = document.getElementById('calibCameraId').value;
    const jsonStr = document.getElementById('calibJson').value;
    
    try {
        const payload = JSON.parse(jsonStr);
        await ApiClient.createCalibration(cameraId, payload);
        document.getElementById('calibrationModal').classList.remove('active');
        event.target.reset();
        alert("Calibration applied successfully!");
    } catch (e) {
        alert("Failed to apply calibration: " + e.message);
    }
}
