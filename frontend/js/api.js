// Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
const API_BASE = '/api';

class ApiClient {
    static async request(endpoint, options = {}) {
        const url = `${API_BASE}${endpoint}`;
        const headers = {
            'Content-Type': 'application/json',
            ...options.headers,
        };

        const config = {
            ...options,
            headers,
        };

        try {
            const response = await fetch(url, config);
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || data.message || 'API request failed');
            }
            return data;
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    }

    static async getSpeedCameras() {
        return this.request('/speed-cameras');
    }

    static async getCameras() {
        return this.request('/cameras');
    }

    static async getCameraStatus() {
        return this.request('/cameras/status');
    }

    static async startCamera(cameraId) {
        return this.request('/cameras/start', {
            method: 'POST',
            body: JSON.stringify({ camera_id: cameraId }),
        });
    }

    static async stopCamera() {
        return this.request('/cameras/stop', { method: 'POST' });
    }

    static async createCamera(cameraData) {
        return this.request('/cameras', {
            method: 'POST',
            body: JSON.stringify(cameraData),
        });
    }

    static async updateCamera(cameraId, cameraData) {
        return this.request(`/cameras/${cameraId}`, {
            method: 'PUT',
            body: JSON.stringify(cameraData),
        });
    }
    
    static async createCalibration(cameraId, calibrationData) {
        return this.request(`/cameras/${cameraId}/calibrations`, {
            method: 'POST',
            body: JSON.stringify(calibrationData),
        });
    }

    static async getCamera(cameraId) {
        return this.request(`/cameras/${cameraId}`);
    }

    static async captureReferenceFrame(cameraId) {
        return this.request(`/cameras/${cameraId}/calibrations/reference-frame`, { method: 'POST' });
    }

    // Not a JSON endpoint (image/jpeg) -- callers set an <img>/canvas source
    // to this URL directly rather than going through request().
    static referenceFrameUrl(cameraId) {
        return `${API_BASE}/cameras/${cameraId}/calibrations/reference-frame?_=${Date.now()}`;
    }

    static async login(username, password) {
        return this.request('/auth/login', {
            method: 'POST',
            body: JSON.stringify({ username, password }),
        });
    }

    static async logout() {
        return this.request('/auth/logout', { method: 'POST' });
    }

    static async getCurrentUser() {
        return this.request('/auth/me');
    }

    static async getRetentionSettings() {
        return this.request('/settings');
    }

    static async updateRetentionSettings(settings) {
        return this.request('/settings', {
            method: 'PUT',
            body: JSON.stringify(settings),
        });
    }

    static async getSpeedRecords(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.set(key, value);
            }
        });
        const query = params.toString();
        return this.request(`/speed-records${query ? `?${query}` : ''}`);
    }

    static async getSnapshotsCount(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.set(key, value);
            }
        });
        return this.request(`/speed-records/snapshots-count?${params.toString()}`);
    }

    // Not a JSON endpoint (application/zip) -- callers navigate a link to
    // this URL directly so the browser's own download handling takes over,
    // rather than fetch()+blob() (see snapshots-count's docstring for why).
    static snapshotsZipUrl(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.set(key, value);
            }
        });
        return `${API_BASE}/speed-records/snapshots.zip?${params.toString()}`;
    }

    // Same direct-navigation download as the ZIP (spreadsheet of records).
    static exportXlsxUrl(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.set(key, value);
            }
        });
        return `${API_BASE}/speed-records/export.xlsx?${params.toString()}`;
    }

    // Irreversible: deletes every speed record matching the filters (and
    // its snapshot file) -- every record at all when no filter is set.
    // Callers must confirm with the person before calling this.
    static async deleteSpeedRecords(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') {
                params.set(key, value);
            }
        });
        const query = params.toString();
        return this.request(`/speed-records${query ? `?${query}` : ''}`, { method: 'DELETE' });
    }

    // --- Helmet violations --------------------------------------------------

    static _query(filters = {}) {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([key, value]) => {
            if (value !== null && value !== undefined && value !== '') params.set(key, value);
        });
        const q = params.toString();
        return q ? `?${q}` : '';
    }

    static async getHelmetStatus() {
        return this.request('/helmet/status');
    }

    static async startHelmet(cameraId) {
        return this.request('/helmet/start', { method: 'POST', body: JSON.stringify({ camera_id: cameraId }) });
    }

    static async stopHelmet() {
        return this.request('/helmet/stop', { method: 'POST' });
    }

    static async getHelmetViolations(filters = {}) {
        return this.request(`/helmet/violations${this._query(filters)}`);
    }

    static async reviewHelmetViolation(id, reviewStatus) {
        return this.request(`/helmet/violations/${id}/review`, {
            method: 'PUT', body: JSON.stringify({ review_status: reviewStatus }),
        });
    }

    // Image URL, not JSON -- used as an <img> src.
    static helmetEvidenceUrl(id, kind) {
        return `${API_BASE}/helmet/violations/${id}/evidence/${kind}`;
    }

    static helmetExportXlsxUrl(filters = {}) {
        return `${API_BASE}/helmet/violations/export.xlsx${this._query(filters)}`;
    }

    // Irreversible -- callers must confirm with the person first.
    static async deleteHelmetViolations(filters = {}) {
        return this.request(`/helmet/violations${this._query(filters)}`, { method: 'DELETE' });
    }
}
