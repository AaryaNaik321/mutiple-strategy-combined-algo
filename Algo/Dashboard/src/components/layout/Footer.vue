<template>
  <footer class="fixed bottom-0 left-0 right-0 backdrop-blur-md bg-white/80 dark:bg-gray-900/80 border-t border-gray-200/50 dark:border-gray-700/50">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3">
      <div class="flex justify-between items-center text-sm">
        <!-- System Status -->
        <div class="flex items-center space-x-6">
          <div class="flex items-center space-x-2">
            <div
              :class="systemStatus.market_ws.running ? 'bg-green-500' : 'bg-red-500'"
              class="w-2 h-2 rounded-full"
            ></div>
            <span class="text-gray-600 dark:text-gray-400">
              Market WS: {{ systemStatus.market_ws.running ? 'Running' : 'Stopped' }}
            </span>
          </div>

          <div class="flex items-center space-x-2">
            <div
              :class="systemStatus.strategy2.running ? 'bg-green-500' : 'bg-red-500'"
              class="w-2 h-2 rounded-full"
            ></div>
            <span class="text-gray-600 dark:text-gray-400">
              Strategy2: {{ systemStatus.strategy2.running ? 'Running' : 'Stopped' }}
            </span>
          </div>

          <div class="flex items-center space-x-2">
            <div
              :class="systemStatus.redis.connected ? 'bg-green-500' : 'bg-red-500'"
              class="w-2 h-2 rounded-full"
            ></div>
            <span class="text-gray-600 dark:text-gray-400">
              Redis: {{ systemStatus.redis.connected ? 'Connected' : 'Disconnected' }}
            </span>
          </div>
        </div>

        <!-- Timestamp -->
        <div class="text-gray-500 dark:text-gray-500 text-xs">
          Last updated: {{ formatTimestamp(systemStatus.timestamp) }}
        </div>
      </div>
    </div>
  </footer>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { useStrategyStore } from '../../stores/strategy.js'
import { systemAPI } from '../../services/api.js'

const strategyStore = useStrategyStore()
const updateInterval = ref(null)

const formatTimestamp = (timestamp) => {
  if (!timestamp) return 'Never'
  try {
    return new Date(timestamp).toLocaleTimeString()
  } catch {
    return 'Invalid'
  }
}

const fetchSystemStatus = async () => {
  try {
    const status = await systemAPI.getStatus()
    strategyStore.updateSystemStatus(status)
  } catch (error) {
    console.error('Failed to fetch system status:', error)
  }
}

// Fetch status on mount and set up periodic updates
onMounted(() => {
  fetchSystemStatus()
  updateInterval.value = setInterval(fetchSystemStatus, 5000) // Update every 5 seconds
})

onUnmounted(() => {
  if (updateInterval.value) {
    clearInterval(updateInterval.value)
  }
})
</script>