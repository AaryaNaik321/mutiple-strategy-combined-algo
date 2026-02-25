<template>
  <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-8 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
    <div class="text-center">
      <h3 class="text-lg font-semibold text-gray-700 dark:text-gray-300 mb-4">
        Live Portfolio P&L
      </h3>

      <!-- Global PnL Display -->
      <div class="mb-6">
        <div
          class="text-6xl font-bold transition-all duration-500 ease-out"
          :class="liveDataStore.globalPnl >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'"
        >
          ₹{{ formatCurrency(liveDataStore.globalPnl) }}
        </div>
        <div class="text-sm text-gray-500 dark:text-gray-400 mt-2">
          Total Portfolio Value
        </div>
      </div>

      <!-- Status Indicators -->
      <div class="flex justify-center space-x-6 text-sm">
        <div class="flex items-center space-x-2">
          <div
            :class="liveDataStore.sseConnected ? 'bg-green-500' : 'bg-red-500'"
            class="w-2 h-2 rounded-full animate-pulse"
          ></div>
          <span class="text-gray-600 dark:text-gray-400">
            Live Data: {{ liveDataStore.sseConnected ? 'Connected' : 'Disconnected' }}
          </span>
        </div>

        <div class="flex items-center space-x-2">
          <div
            :class="liveDataStore.totalActiveTrades() > 0 ? 'bg-blue-500' : 'bg-gray-400'"
            class="w-2 h-2 rounded-full"
          ></div>
          <span class="text-gray-600 dark:text-gray-400">
            Active Trades: {{ liveDataStore.totalActiveTrades() }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useLiveDataStore } from '../../stores/liveData.js'

const liveDataStore = useLiveDataStore()

const formatCurrency = (value) => {
  return Math.abs(value).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })
}
</script>