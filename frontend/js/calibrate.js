// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// FR-05/FR-06/FR-08 calibration wizard: capture a reference frame, click a
// ground-plane quadrilateral (FAR-LEFT, FAR-RIGHT, NEAR-RIGHT, NEAR-LEFT --
// the exact order vision/calibration/homography.py requires), then an entry
// line and an exit line, then submit to the existing calibration API.

const STAGES = ['capture', 'quad', 'entry', 'exit', 'review'];
const QUAD_LABELS = ['P1 (far-left)', 'P2 (far-right)', 'P3 (near-right)', 'P4 (near-left)'];
const LINE_LABELS = ['point A', 'point B'];

let cameraId = null;
let stage = 'capture';
let quadPoints = [];
let entryPoints = [];
let exitPoints = [];

let canvas = null;
let ctx = null;
let refImage = null;

document.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    cameraId = params.get('camera_id');
    if (!cameraId) {
        document.getElementById('cameraSubtitle').textContent = 'No camera_id given in the URL.';
        return;
    }

    canvas = document.getElementById('calibCanvas');
    ctx = canvas.getContext('2d');
    canvas.addEventListener('click', onCanvasClick);

    setStage('capture');
    loadCamera();
    tryLoadExistingFrame();
});

async function loadCamera() {
    try {
        const cam = await ApiClient.getCamera(cameraId);
        document.getElementById('cameraSubtitle').textContent = `${cam.name} -- ${cam.location || 'no location'}`;
        document.getElementById('cameraName').textContent = cam.name;
    } catch (e) {
        document.getElementById('cameraSubtitle').textContent = `Camera #${cameraId}`;
    }
}

function tryLoadExistingFrame() {
    const img = new Image();
    img.onload = () => {
        refImage = img;
        showCanvas();
        setStage('quad');
    };
    img.onerror = () => {
        // No reference frame captured yet -- normal first-visit state.
    };
    img.src = ApiClient.referenceFrameUrl(cameraId);
}

async function captureFrame() {
    const btn = document.getElementById('captureBtn');
    btn.disabled = true;
    btn.textContent = 'Capturing...';
    try {
        await ApiClient.captureReferenceFrame(cameraId);
        const img = new Image();
        img.onload = () => {
            refImage = img;
            showCanvas();
            setStage('quad');
        };
        img.src = ApiClient.referenceFrameUrl(cameraId);
    } catch (e) {
        alert('Failed to capture reference frame: ' + e.message);
        btn.disabled = false;
        btn.textContent = 'Capture Reference Frame';
    }
}

function showCanvas() {
    document.getElementById('captureEmptyState').style.display = 'none';
    document.getElementById('canvasWrap').style.display = 'flex';
    canvas.width = refImage.naturalWidth;
    canvas.height = refImage.naturalHeight;
    redraw();
}

function setStage(next) {
    stage = next;
    document.querySelectorAll('.wizard-step').forEach((el) => {
        const s = el.dataset.step;
        el.classList.remove('active', 'done');
        if (s === stage) el.classList.add('active');
        else if (STAGES.indexOf(s) < STAGES.indexOf(stage)) el.classList.add('done');
    });

    const title = document.getElementById('instructionTitle');
    const text = document.getElementById('instructionText');
    const pointActions = document.getElementById('pointActions');
    const reviewForm = document.getElementById('reviewForm');
    const resultPanel = document.getElementById('resultPanel');

    pointActions.style.display = (stage === 'quad' || stage === 'entry' || stage === 'exit') ? 'flex' : 'none';
    reviewForm.style.display = stage === 'review' ? 'block' : 'none';
    if (stage !== 'review') resultPanel.style.display = 'none';

    if (stage === 'capture') {
        title.textContent = 'Step 1: Reference frame';
        text.textContent = "Capture a still frame from the camera's source to use as the calibration canvas.";
    } else if (stage === 'quad') {
        title.textContent = 'Step 2: Ground plane';
        text.textContent = `Click ${QUAD_LABELS[quadPoints.length]} on the road surface (${quadPoints.length}/4 placed).`;
    } else if (stage === 'entry') {
        title.textContent = 'Step 3: Entry line';
        text.textContent = `Click the entry line's ${LINE_LABELS[entryPoints.length]} (${entryPoints.length}/2 placed).`;
    } else if (stage === 'exit') {
        title.textContent = 'Step 4: Exit line';
        text.textContent = `Click the exit line's ${LINE_LABELS[exitPoints.length]} (${exitPoints.length}/2 placed).`;
    } else if (stage === 'review') {
        title.textContent = 'Step 5: Confirm';
        text.textContent = 'Enter the real-world dimensions of the quadrilateral, then save.';
    }

    renderPointList();
}

function renderPointList() {
    const list = document.getElementById('pointList');
    list.innerHTML = '';
    const rows = [];
    quadPoints.forEach((p, i) => rows.push([QUAD_LABELS[i], p]));
    entryPoints.forEach((p, i) => rows.push([`Entry ${LINE_LABELS[i]}`, p]));
    exitPoints.forEach((p, i) => rows.push([`Exit ${LINE_LABELS[i]}`, p]));

    rows.forEach(([label, p]) => {
        const row = document.createElement('div');
        row.className = 'point-row';
        row.innerHTML = `<span>${label}</span><span>(${p[0]}, ${p[1]})</span>`;
        list.appendChild(row);
    });
}

function onCanvasClick(event) {
    if (stage !== 'quad' && stage !== 'entry' && stage !== 'exit') return;

    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const x = Math.round((event.clientX - rect.left) * scaleX);
    const y = Math.round((event.clientY - rect.top) * scaleY);

    if (stage === 'quad') {
        quadPoints.push([x, y]);
        if (quadPoints.length === 4) setStage('entry');
        else setStage('quad');
    } else if (stage === 'entry') {
        entryPoints.push([x, y]);
        if (entryPoints.length === 2) setStage('exit');
        else setStage('entry');
    } else if (stage === 'exit') {
        exitPoints.push([x, y]);
        if (exitPoints.length === 2) setStage('review');
        else setStage('exit');
    }

    redraw();
}

function undoPoint() {
    if (stage === 'quad' || (stage === 'entry' && entryPoints.length === 0)) {
        if (quadPoints.length > 0) quadPoints.pop();
        setStage('quad');
    } else if (stage === 'entry' || (stage === 'exit' && exitPoints.length === 0)) {
        if (entryPoints.length > 0) entryPoints.pop();
        setStage('entry');
    } else if (stage === 'exit' || stage === 'review') {
        if (exitPoints.length > 0) {
            exitPoints.pop();
            setStage('exit');
        } else if (entryPoints.length > 0) {
            entryPoints.pop();
            setStage('entry');
        }
    }
    redraw();
}

function resetPoints() {
    quadPoints = [];
    entryPoints = [];
    exitPoints = [];
    setStage('quad');
    redraw();
}

function redraw() {
    if (!refImage) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(refImage, 0, 0);

    drawPolyline(quadPoints, quadPoints.length === 4, '#f5c518', QUAD_LABELS);
    drawPolyline(entryPoints, false, '#4a7dc4', ['Entry', '']);
    drawPolyline(exitPoints, false, '#ffffff', ['Exit', '']);
}

function drawPolyline(points, close, color, labels) {
    if (points.length === 0) return;

    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = Math.max(2, canvas.width / 400);

    ctx.beginPath();
    points.forEach(([x, y], i) => {
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    if (close) ctx.closePath();
    ctx.stroke();

    const radius = Math.max(4, canvas.width / 250);
    points.forEach(([x, y], i) => {
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, 2 * Math.PI);
        ctx.fill();
        if (labels[i]) {
            ctx.font = `${Math.max(12, canvas.width / 90)}px sans-serif`;
            ctx.fillText(labels[i], x + radius + 4, y - radius - 4);
        }
    });
}

async function submitCalibrationWizard(event) {
    event.preventDefault();
    const formData = new FormData(event.target);
    const payload = {
        image_points: quadPoints,
        world_width_m: parseFloat(formData.get('world_width_m')),
        world_height_m: parseFloat(formData.get('world_height_m')),
        entry_line: entryPoints,
        exit_line: exitPoints,
        // The frame size these points were clicked on, so a larger
        // same-view source (the 4K main stream) can be scaled down to it.
        frame_width: canvas.width,
        frame_height: canvas.height,
    };

    const resultPanel = document.getElementById('resultPanel');
    try {
        const calibration = await ApiClient.createCalibration(cameraId, payload);
        const warn = calibration.zone_distance_m < 10;
        resultPanel.style.display = 'block';
        resultPanel.innerHTML = `
            <p class="result-ok">Calibration saved (version ${calibration.version}).</p>
            <p>Zone distance: <strong>${calibration.zone_distance_m.toFixed(3)} m</strong></p>
            <p>Reprojection error: <strong>${calibration.reprojection_error_px.toFixed(3)} px</strong></p>
            ${warn ? '<p class="result-warn">Zone distance is under 10m -- FR-08 warns that measurement error will be high at this distance.</p>' : ''}
            <p><a href="/">&larr; Back to Cameras</a></p>
        `;
    } catch (e) {
        resultPanel.style.display = 'block';
        resultPanel.innerHTML = `<p class="result-warn">Calibration rejected: ${e.message}</p>`;
    }
}
