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
    
    static async createCalibration(cameraId, calibrationData) {
        return this.request(`/cameras/${cameraId}/calibrations`, {
            method: 'POST',
            body: JSON.stringify(calibrationData),
        });
    }
    
    static async getSpeedRecords() {
        return this.request('/speed-records');
    }
}
