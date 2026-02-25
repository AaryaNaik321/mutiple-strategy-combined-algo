import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'

export const useStrategyStore = defineStore('strategy', () => {
  // Strategy 2 state
  const strategy2Running = ref(false)
  const strategy2Config = reactive({
    lots: 1,
    quantityPerLot: 65,
    stopLoss: 25,
    target: 0
  })

  // System status
  const systemStatus = reactive({
    marketWs: { running: false },
    strategy2: { running: false },
    redis: { connected: false },
    timestamp: null
  })

  // Actions
  const updateStrategy2Status = (running) => {
    strategy2Running.value = running
    systemStatus.strategy2.running = running
  }

  const updateStrategy2Config = (config) => {
    Object.assign(strategy2Config, config)
    // Persist to localStorage
    localStorage.setItem('strategy2Config', JSON.stringify(strategy2Config))
  }

  const loadStrategy2Config = () => {
    const saved = localStorage.getItem('strategy2Config')
    if (saved) {
      try {
        const parsed = JSON.parse(saved)
        Object.assign(strategy2Config, parsed)
      } catch (e) {
        console.warn('Failed to parse saved strategy config:', e)
      }
    }
  }

  const updateSystemStatus = (status) => {
    Object.assign(systemStatus, status)
  }

  return {
    // State
    strategy2Running,
    strategy2Config,
    systemStatus,

    // Actions
    updateStrategy2Status,
    updateStrategy2Config,
    loadStrategy2Config,
    updateSystemStatus
  }
})