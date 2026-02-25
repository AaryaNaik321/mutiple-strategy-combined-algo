<template>
  <div class="ml-64 pt-16 pb-12 min-h-screen">
    <div class="p-8">
      <!-- Description -->
      <div class="mb-8">
        <h1 class="text-3xl font-bold text-gray-900 dark:text-white mb-2">
          Strategy 2
        </h1>
        <p class="text-lg text-gray-600 dark:text-gray-400">
          Live automated straddle strategy with real-time PnL
        </p>
      </div>

      <!-- Strategy2 Dashboard -->
      <Strategy2Dashboard />
    </div>
  </div>
</template>

<script setup>
import Strategy2Dashboard from '../components/strategy2/Strategy2Dashboard.vue'
</script>