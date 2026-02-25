<template>
  <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg hover:shadow-xl transition-all duration-300">
    <!-- Header -->
    <div class="flex justify-between items-start mb-4">
      <div>
        <h4 class="text-lg font-semibold text-gray-900 dark:text-white">
          Trade {{ trade.id.split('-')[1] }}
        </h4>
        <div class="flex items-center space-x-2 mt-1">
          <span
            :class="trade.status === 'ACTIVE' ? 'bg-green-100 dark:bg-green-900/50 text-green-700 dark:text-green-300' : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400'"
            class="px-2 py-1 rounded-full text-xs font-medium"
          >
            {{ trade.status }}
          </span>
        </div>
      </div>

      <!-- Combined P&L -->
      <div class="text-right">
        <div
          class="text-2xl font-bold transition-all duration-500 ease-out"
          :class="trade.pnl >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'"
        >
          ₹{{ formatCurrency(trade.pnl) }}
        </div>
        <div class="text-sm text-gray-500 dark:text-gray-400">
          Combined P&L
        </div>
      </div>
    </div>

    <!-- CE and PE Details -->
    <div class="grid grid-cols-2 gap-4">
      <!-- CE Leg -->
      <div class="backdrop-blur-sm bg-blue-50/50 dark:bg-blue-900/20 rounded-lg p-4 border border-blue-200/50 dark:border-blue-700/50">
        <div class="flex justify-between items-center mb-2">
          <span class="text-sm font-medium text-blue-700 dark:text-blue-300">CE</span>
          <span class="text-xs text-gray-500 dark:text-gray-400">{{ trade.ceToken }}</span>
        </div>
        <div class="space-y-1">
          <div class="flex justify-between text-sm">
            <span class="text-gray-600 dark:text-gray-400">LTP:</span>
            <span class="font-mono">₹{{ formatPrice(trade.ceLtp) }}</span>
          </div>
          <div class="flex justify-between text-sm">
            <span class="text-gray-600 dark:text-gray-400">P&L:</span>
            <span
              class="font-mono font-semibold"
              :class="getPnLColor(trade.ceLtp - 100)"
            >
              ₹{{ formatCurrency(trade.ceLtp - 100) }}
            </span>
          </div>
        </div>
      </div>

      <!-- PE Leg -->
      <div class="backdrop-blur-sm bg-purple-50/50 dark:bg-purple-900/20 rounded-lg p-4 border border-purple-200/50 dark:border-purple-700/50">
        <div class="flex justify-between items-center mb-2">
          <span class="text-sm font-medium text-purple-700 dark:text-purple-300">PE</span>
          <span class="text-xs text-gray-500 dark:text-gray-400">{{ trade.peToken }}</span>
        </div>
        <div class="space-y-1">
          <div class="flex justify-between text-sm">
            <span class="text-gray-600 dark:text-gray-400">LTP:</span>
            <span class="font-mono">₹{{ formatPrice(trade.peLtp) }}</span>
          </div>
          <div class="flex justify-between text-sm">
            <span class="text-gray-600 dark:text-gray-400">P&L:</span>
            <span
              class="font-mono font-semibold"
              :class="getPnLColor(trade.peLtp - 100)"
            >
              ₹{{ formatCurrency(trade.peLtp - 100) }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <!-- Combined LTP -->
    <div class="mt-4 pt-4 border-t border-gray-200/50 dark:border-gray-700/50">
      <div class="flex justify-between items-center">
        <span class="text-sm font-medium text-gray-700 dark:text-gray-300">Combined LTP</span>
        <span class="text-lg font-mono font-bold text-gray-900 dark:text-white">
          ₹{{ formatPrice(trade.combinedLtp) }}
        </span>
      </div>
    </div>
  </div>
</template>

<script setup>
// Props
defineProps({
  trade: {
    type: Object,
    required: true
  }
})

const formatCurrency = (value) => {
  return Math.abs(value).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })
}

const formatPrice = (price) => {
  return price.toFixed(2)
}

const getPnLColor = (pnl) => {
  return pnl >= 0
    ? 'text-green-600 dark:text-green-400'
    : 'text-red-600 dark:text-red-400'
}
</script>