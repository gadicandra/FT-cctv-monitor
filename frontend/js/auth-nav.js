// Shared nav auth-status widget (FR-25). Include after api.js on any page
// that has <span id="authStatus"></span> in its navbar.
document.addEventListener('DOMContentLoaded', refreshAuthStatus);

async function refreshAuthStatus() {
    const el = document.getElementById('authStatus');
    if (!el) return;
    try {
        const user = await ApiClient.getCurrentUser();
        el.innerHTML = `${user.username} &middot; <a href="#" onclick="doLogout(event)">Logout</a>`;
    } catch (e) {
        el.innerHTML = '<a href="/login.html">Login</a>';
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
