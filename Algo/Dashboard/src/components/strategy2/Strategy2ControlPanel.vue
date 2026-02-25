<template>
  <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
    <h3 class="text-lg font-semibold text-gray-900 dark:text-white mb-6">
      Strategy Configuration
    </h3>

    <div class="space-y-6">
      <!-- Control Buttons -->
      <div class="flex space-x-4">
        <button
          @click="handleStartStrategy"
          :disabled="strategyStore.strategy2Running"
          class="flex-1 px-6 py-3 rounded-lg font-medium transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
          :class="strategyStore.strategy2Running
            ? 'bg-gray-300 dark:bg-gray-600 text-gray-500 dark:text-gray-400'
            : 'bg-green-500 hover:bg-green-600 text-white shadow-lg hover:shadow-xl'"
        >
          <span class="flex items-center justify-center space-x-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14.828 14.828a4 4 0 01-5.656 0M9 10h1.586a1 1 0 01.707.293l.707.707A1 1 0 0012.414 11H15m2 0h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
            </svg>
            <span>{{ strategyStore.strategy2Running ? 'Strategy Running' : 'Start Strategy' }}</span>
          </span>
        </button>

        <button
          @click="handleStopStrategy"
          :disabled="!strategyStore.strategy2Running"
          class="flex-1 px-6 py-3 rounded-lg font-medium transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
          :class="!strategyStore.strategy2Running
            ? 'bg-gray-300 dark:bg-gray-600 text-gray-500 dark:text-gray-400'
            : 'bg-red-500 hover:bg-red-600 text-white shadow-lg hover:shadow-xl'"
        >
          <span class="flex items-center justify-center space-x-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z M9 10h6m-6 4h6m-6 4h6"></path>
            </svg>
            <span>{{ !strategyStore.strategy2Running ? 'Strategy Stopped' : 'Stop Strategy' }}</span>
          </span>
        </button>
      </div>

      <!-- Configuration Inputs -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <!-- Number of Lots -->
        <div>
          <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Number of Lots
          </label>
          <input
            v-model.number="localConfig.lots"
            @input="updateConfig"
            type="number"
            min="1"
            max="10"
            :disabled="!strategyStore.strategy2Running"
            class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>

        <!-- Quantity per Lot -->
        <div>
          <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Quantity per Lot
          </label>
          <input
            v-model.number="localConfig.quantityPerLot"
            @input="updateConfig"
            type="number"
            min="1"
            :disabled="!strategyStore.strategy2Running"
            class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>

        <!-- Stop Loss -->
        <div>
          <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Stop Loss (₹)
          </label>
          <input
            v-model.number="localConfig.stopLoss"
            @input="updateConfig"
            type="number"
            min="1"
            :disabled="!strategyStore.strategy2Running"
            class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>

        <!-- Target -->
        <div>
          <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Target (₹)
          </label>
          <input
            v-model.number="localConfig.target"
            @input="updateConfig"
            type="number"
            min="0"
            :disabled="!strategyStore.strategy2Running"
            class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>
      </div>

      <!-- Status Message -->
      <div v-if="statusMessage" class="mt-4 p-3 rounded-lg" :class="statusType === 'success' ? 'bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-700' : 'bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700'">
        <p :class="statusType === 'success' ? 'text-green-700 dark:text-green-300' : 'text-red-700 dark:text-red-300'">
          {{ statusMessage }}
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useStrategyStore } from '../../stores/strategy.js'
import { strategy2API } from '../../services/api.js'

const strategyStore = useStrategyStore()

// Local reactive copy of config
const localConfig = reactive({
  lots: 1,
  quantityPerLot: 65,
  stopLoss: 25,
  target: 0
})

// Status messages
const statusMessage = ref('')
const statusType = ref('')

// Initialize local config from store
onMounted(() => {
  strategyStore.loadStrategy2Config()
  Object.assign(localConfig, strategyStore.strategy2Config)
})

const updateConfig = () => {
  // Validate inputs
  if (localConfig.lots < 1 || localConfig.lots > 10) {
    showStatus('Number of lots must be between 1 and 10', 'error')
    return
  }
  if (localConfig.quantityPerLot < 1) {
    showStatus('Quantity per lot must be positive', 'error')
    return
  }
  if (localConfig.stopLoss < 1) {
    showStatus('Stop loss must be positive', 'error')
    return
  }
  if (localConfig.target < 0) {
    showStatus('Target cannot be negative', 'error')
    return
  }

  // Update store
  strategyStore.updateStrategy2Config(localConfig)
  showStatus('Configuration updated successfully', 'success')
}

const handleStartStrategy = async () => {
  try {
    await strategy2API.start()
    strategyStore.updateStrategy2Status(true)
    showStatus('Strategy started successfully', 'success')
  } catch (error) {
    console.error('Failed to start strategy:', error)
    showStatus('Failed to start strategy', 'error')
  }
}

const handleStopStrategy = async () => {
  try {
    await strategy2API.stop()
    strategyStore.updateStrategy2Status(false)
    showStatus('Strategy stopped successfully', 'success')
  } catch (error) {
    console.error('Failed to stop strategy:', error)
    showStatus('Failed to stop strategy', 'error')
  }
}

const showStatus = (message, type) => {
  statusMessage.value = message
  statusType.value = type
  setTimeout(() => {
    statusMessage.value = ''
  }, 3000)
}
</script>