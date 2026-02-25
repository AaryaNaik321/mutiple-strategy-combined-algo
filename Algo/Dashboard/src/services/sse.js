// SSE (Server-Sent Events) service for real-time data streaming

import { useLiveDataStore } from '../stores/liveData.js'

class SSEManager {
  constructor() {
    this.eventSource = null
    this.reconnectAttempts = 0
    this.maxReconnectAttempts = 10
    this.reconnectDelay = 1000 // Start with 1 second
    this.maxReconnectDelay = 30000 // Max 30 seconds
    this.liveDataStore = useLiveDataStore()
  }

  // Connect to Strategy2 live PNL stream
  connectToStrategy2Pnl() {
    if (this.eventSource) {
      this.disconnect()
    }

    try {
      this.eventSource = new EventSource('http://localhost:8000/api/strategy2/live-pnl')

      this.eventSource.onopen = () => {
        console.log('SSE connected to Strategy2 live PNL')
        this.liveDataStore.setSSEConnected(true)
        this.reconnectAttempts = 0
        this.reconnectDelay = 1000
      }

      this.eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          this.handlePnlData(data)
        } catch (error) {
          console.error('Failed to parse SSE data:', error, event.data)
        }
      }

      this.eventSource.onerror = (error) => {
        console.error('SSE error:', error)
        this.liveDataStore.setSSEConnected(false)
        this.handleReconnect()
      }

    } catch (error) {
      console.error('Failed to create EventSource:', error)
      this.handleReconnect()
    }
  }

  // Handle incoming PNL data
  handlePnlData(data) {
    if (data.global_pnl !== undefined) {
      this.liveDataStore.updateGlobalPnl(data.global_pnl)
    }

    if (data.trade_id) {
      this.liveDataStore.updateTradePnl(data)
    }

    // Handle trade exit if pnl becomes very negative or other exit signals
    if (data.trade_id && data.pnl < -1000) { // Example threshold
      // This would be handled by the backend, but we can mark as exited
      console.log(`Trade ${data.trade_id} showing large loss: ${data.pnl}`)
    }
  }

  // Handle reconnection logic
  handleReconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('Max reconnection attempts reached')
      this.liveDataStore.setSSEReconnecting(false)
      return
    }

    this.reconnectAttempts++
    this.liveDataStore.setSSEReconnecting(true)

    console.log(`Attempting SSE reconnection ${this.reconnectAttempts}/${this.maxReconnectAttempts} in ${this.reconnectDelay}ms`)

    setTimeout(() => {
      this.connectToStrategy2Pnl()
    }, this.reconnectDelay)

    // Exponential backoff
    this.reconnectDelay = Math.min(this.reconnectDelay * 2, this.maxReconnectDelay)
  }

  // Disconnect from SSE
  disconnect() {
    if (this.eventSource) {
      this.eventSource.close()
      this.eventSource = null
      this.liveDataStore.setSSEConnected(false)
      this.liveDataStore.setSSEReconnecting(false)
      console.log('SSE disconnected')
    }
  }

  // Check if connected
  isConnected() {
    return this.eventSource && this.eventSource.readyState === EventSource.OPEN
  }
}

// Export singleton instance
export const sseManager = new SSEManager()