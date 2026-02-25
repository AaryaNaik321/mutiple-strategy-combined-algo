<template>
  <div class="space-y-8">
    <!-- Live PnL Display -->
    <PnLDisplay />

    <!-- Control Panel -->
    <Strategy2ControlPanel />

    <!-- Active Trades Grid -->
    <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
      <div class="flex justify-between items-center mb-6">
        <h3 class="text-xl font-semibold text-gray-900 dark:text-white">
          Active Trades
        </h3>
        <div class="text-sm text-gray-600 dark:text-gray-400">
          {{ liveDataStore.totalActiveTrades() }} active
        </div>
      </div>

      <!-- Trades Grid -->
      <div v-if="liveDataStore.totalActiveTrades() > 0" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <TradeCard
          v-for="trade in liveDataStore.activeTrades()"
          :key="trade.id"
          :trade="trade"
        />
      </div>

      <!-- No Active Trades Message -->
      <div v-else class="text-center py-12">
        <svg class="w-16 h-16 text-gray-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path>
        </svg>
        <h4 class="text-lg font-medium text-gray-900 dark:text-white mb-2">
          No Active Trades
        </h4>
        <p class="text-gray-600 dark:text-gray-400">
          Start the strategy to begin automated trading
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted } from 'vue'
import { useLiveDataStore } from '../../stores/liveData.js'
import { useStrategyStore } from '../../stores/strategy.js'
import { sseManager } from '../../services/sse.js'
import PnLDisplay from './PnLDisplay.vue'
import Strategy2ControlPanel from './Strategy2ControlPanel.vue'
import TradeCard from './TradeCard.vue'

const liveDataStore = useLiveDataStore()
const strategyStore = useStrategyStore()

onMounted(() => {
  // Connect to SSE when component mounts
  sseManager.connectToStrategy2Pnl()

  // Load initial strategy config
  strategyStore.loadStrategy2Config()
})

onUnmounted(() => {
  // Disconnect SSE when component unmounts
  sseManager.disconnect()
})
</script>