// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
// Shared UI behaviour: theme toggle (dark/light), the mobile sidebar
// drawer, and fullscreen toggle for video panels. The initial theme
// itself is set by an inline script in <head> (before first paint, to
// avoid a flash of the wrong theme) -- this file only wires up the
// toggle button's click handler and icon state.

const SUN_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
const MOON_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.5A8.5 8.5 0 1 1 11.5 3a7 7 0 0 0 9.5 9.5z"/></svg>';
const EXPAND_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M21 16v3a2 2 0 0 1-2 2h-3M8 21H5a2 2 0 0 1-2-2v-3"/></svg>';
const COLLAPSE_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3v4a2 2 0 0 1-2 2H3M21 9h-4a2 2 0 0 1-2-2V3M3 15h4a2 2 0 0 1 2 2v4M15 21v-4a2 2 0 0 1 2-2h4"/></svg>';

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.theme-toggle').forEach((btn) => {
        btn.addEventListener('click', toggleTheme);
    });
    paintThemeIcon();
    document.querySelectorAll('.fullscreen-btn .fs-icon').forEach((el) => { el.innerHTML = EXPAND_ICON; });

    const backdrop = document.getElementById('sidebarBackdrop');
    if (backdrop) backdrop.addEventListener('click', closeSidebar);
});

document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    document.querySelectorAll('.video-wrap.is-fullscreen').forEach((el) => exitCssFullscreen(el));
    closeSidebar();
});

/* ---------------- Theme ---------------- */

function currentTheme() {
    return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
}

function toggleTheme() {
    const next = currentTheme() === 'light' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
    paintThemeIcon();
}

function paintThemeIcon() {
    // Icon shown is the mode a click switches TO.
    const icon = currentTheme() === 'light' ? MOON_ICON : SUN_ICON;
    document.querySelectorAll('.theme-toggle').forEach((btn) => { btn.innerHTML = icon; });
}

/* ---------------- Mobile sidebar drawer ---------------- */

function openSidebar() {
    document.getElementById('sidebar').classList.add('open');
    document.getElementById('sidebarBackdrop').classList.add('open');
}

function closeSidebar() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    if (sidebar) sidebar.classList.remove('open');
    if (backdrop) backdrop.classList.remove('open');
}

/* ---------------- Fullscreen ----------------
   A plain CSS class (.is-fullscreen on the toolbar+panel wrapper) is
   what actually guarantees "fill the screen" -- it works even where
   the Fullscreen API doesn't (iOS Safari has no requestFullscreen()
   for a plain <div>). The real Fullscreen API is attempted too, best
   effort, so browsers that support it also get the browser chrome
   hidden -- but the visible "large video" result never depends on it. */

function toggleFullscreen(wrapId) {
    const wrap = document.getElementById(wrapId);
    if (!wrap) return;

    if (wrap.classList.contains('is-fullscreen')) {
        exitCssFullscreen(wrap);
        return;
    }

    wrap.classList.add('is-fullscreen');
    paintFullscreenIcon(wrap, true);

    if (wrap.requestFullscreen) {
        wrap.requestFullscreen().catch(() => {
            // Not supported/blocked here -- the CSS class above already
            // did the job, so this is not a failure the person needs to see.
        });
    }
}

function exitCssFullscreen(wrap) {
    wrap.classList.remove('is-fullscreen');
    paintFullscreenIcon(wrap, false);
    if (document.fullscreenElement === wrap) {
        document.exitFullscreen().catch(() => {});
    }
}

function paintFullscreenIcon(wrap, active) {
    const btn = wrap.querySelector('.fullscreen-btn');
    if (!btn) return;
    btn.querySelector('.fs-icon').innerHTML = active ? COLLAPSE_ICON : EXPAND_ICON;
    btn.querySelector('.fs-label').textContent = active ? 'Exit fullscreen' : 'Fullscreen';
}

// If the person exits native fullscreen with the browser's own control
// (e.g. pressing the OS Escape/back gesture) rather than our button,
// keep the CSS class in sync instead of leaving a stale "big" panel.
document.addEventListener('fullscreenchange', () => {
    if (document.fullscreenElement) return;
    document.querySelectorAll('.video-wrap.is-fullscreen').forEach((wrap) => {
        wrap.classList.remove('is-fullscreen');
        paintFullscreenIcon(wrap, false);
    });
});
