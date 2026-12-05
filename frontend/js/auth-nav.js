// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// Shared nav auth-status widget + login guard (FR-25). Include after
// api.js on any page that has <span id="authStatus"></span> in its
// navbar -- every page except login.html, since every API endpoint
// except /api/auth/* and /api/health now requires a session (M1.6 pilot
// addendum).
document.addEventListener('DOMContentLoaded', refreshAuthStatus);
document.addEventListener('DOMContentLoaded', applyEdition);
document.addEventListener('DOMContentLoaded', () => { checkAlerts(); setInterval(checkAlerts, 30000); });

// 24/7 speed camera alert (backend/app/services/watchdog.py): a red banner
// on every page once the camera failed ALWAYS_ON_MAX_RETRIES times in a row.
async function checkAlerts() {
    let a;
    try { a = await ApiClient.request('/alerts'); } catch (_) { return; }
    let banner = document.getElementById('alertBanner');
    if (!a.alert) { if (banner) banner.remove(); return; }
    if (!banner) {
        banner = document.createElement('div');
        banner.id = 'alertBanner';
        banner.setAttribute('role', 'alert');
        banner.style.cssText = 'position:sticky;top:0;z-index:50;background:#b00020;color:#fff;padding:.75rem 1rem;font-weight:600;';
        (document.querySelector('.main-content') || document.body).prepend(banner);
    }
    const since = a.alert_since ? new Date(a.alert_since).toLocaleString('id-ID') : '';
    banner.textContent = `Kamera kecepatan 24/7 mati: gagal ${a.failures}× berturut-turut sejak ${since}. `
        + `Sistem tetap mencoba tiap 10 menit. Penyebab terakhir: ${a.last_error || 'tidak diketahui'}`;
}

// NETRA_EDITION=speed (backend/app/main.py): no helmet analytic on this
// server, so hide its menu and camera options instead of showing dead links.
async function applyEdition() {
    try {
        const h = await fetch('/api/health').then((r) => r.json());
        window.NETRA_EDITION = h.edition;
        if (h.edition !== 'speed') return;
        if (typeof renderCameras === 'function' && typeof currentCameras !== 'undefined') renderCameras();
        if (window.location.pathname === '/helmet.html') { window.location.replace('/'); return; }
        document.querySelectorAll('a[href="/helmet.html"], option[value="MSK"], option[value="KEL"]').forEach((el) => el.remove());
    } catch (_) { /* health unreachable: leave the page as is */ }
}

async function refreshAuthStatus() {
    const el = document.getElementById('authStatus');
    try {
        await ApiClient.getCurrentUser().then((user) => {
            if (el) {
                el.innerHTML = `<span>${user.username}</span><a href="#" onclick="doLogout(event)">Log out</a>`;
            }
            applyRole(user.role);
        });
    } catch (e) {
        // Not logged in -- this page can't do anything useful without a
        // session, so redirect instead of rendering a broken page full of
        // failed API calls. `next` lets login.html send the person back
        // to where they were headed.
        const next = encodeURIComponent(window.location.pathname + window.location.search);
        window.location.href = `/login.html?next=${next}`;
    }
}

async function doLogout(event) {
    event.preventDefault();
    try {
        await ApiClient.logout();
    } catch (e) {
        console.error(e);
    }
    window.location.href = '/login.html';
}

// Viewer accounts only browse speed records and download Excel/ZIP; the
// server enforces this (403), this only hides what they cannot use.
const VIEWER_PAGES = ['/records.html'];
function applyRole(role) {
    window.NETRA_ROLE = role;
    if (role === 'developer') return;
    if (!VIEWER_PAGES.includes(window.location.pathname)) { window.location.replace('/records.html'); return; }
    document.querySelectorAll('.sidebar .nav-links a, .mobile-nav a').forEach((a) => {
        if (!VIEWER_PAGES.includes(a.getAttribute('href'))) a.remove();
    });
    document.querySelectorAll('[data-developer-only]').forEach((el) => el.remove());
}
