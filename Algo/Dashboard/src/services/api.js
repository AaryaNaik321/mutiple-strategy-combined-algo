// API service functions for communicating with FastAPI backend

const API_BASE_URL = 'http://localhost:8000'

// Generic API call function
const apiCall = async (endpoint, options = {}) => {
  const url = `${API_BASE_URL}${endpoint}`

  const defaultOptions = {
    headers: {
      'Content-Type': 'application/json',
    },
  }

  const mergedOptions = { ...defaultOptions, ...options }

  try {
    const response = await fetch(url, mergedOptions)

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ detail: 'Unknown error' }))
      throw new Error(errorData.detail || `HTTP ${response.status}`)
    }

    return await response.json()
  } catch (error) {
    console.error(`API call failed for ${endpoint}:`, error)
    throw error
  }
}

// Strategy2 API functions
export const strategy2API = {
  // Start Strategy2
  start: () => apiCall('/api/strategy2/start', { method: 'POST' }),

  // Stop Strategy2
  stop: () => apiCall('/api/strategy2/stop', { method: 'POST' }),

  // Get Strategy2 status
  getStatus: () => apiCall('/api/strategy2/status'),

  // Get live PNL (SSE) - returns EventSource
  getLivePnlStream: () => {
    const url = `${API_BASE_URL}/api/strategy2/live-pnl`
    return new EventSource(url)
  }
}

// Market API functions
export const marketAPI = {
  // Get current index LTP
  getCurrentIndexLtp: () => apiCall('/api/market/index-ltp/current'),

  // Get index LTP stream (SSE) - returns EventSource
  getIndexLtpStream: () => {
    const url = `${API_BASE_URL}/api/market/index-ltp`
    return new EventSource(url)
  }
}

// System API functions
export const systemAPI = {
  // Get system status
  getStatus: () => apiCall('/api/system/status')
}

// Legacy API functions (for backward compatibility)
export const legacyAPI = {
  startStrategy2: () => apiCall('/strategy/strategy2/start', { method: 'POST' }),
  getAtmStrike: () => apiCall('/market/atm'),
  getIndexLtp: () => apiCall('/market/index')
}