<template>
  <aside class="fixed left-0 top-16 bottom-12 w-64 backdrop-blur-md bg-white/80 dark:bg-gray-900/80 border-r border-gray-200/50 dark:border-gray-700/50 shadow-lg overflow-y-auto">
    <nav class="p-4 space-y-2">
      <!-- Global -->
      <SidebarItem
        route="/global"
        title="Global"
        subtitle="System Overview"
        :icon="GlobalIcon"
        status="active"
        :show-status="true"
      />

      <!-- Strategy 1 (Disabled) -->
      <SidebarItem
        route="/strategy1"
        title="Strategy 1"
        subtitle="Coming Soon"
        :icon="StrategyIcon"
        :is-disabled="true"
        status="inactive"
        :show-status="false"
      />

      <!-- Strategy 2 (Active) -->
      <SidebarItem
        route="/strategy2"
        title="Strategy 2"
        subtitle="Live Trading"
        :icon="StrategyIcon"
        :status="strategyStore.strategy2Running ? 'active' : 'inactive'"
        :show-status="true"
      />

      <!-- Strategy 3 (Disabled) -->
      <SidebarItem
        route="/strategy3"
        title="Strategy 3"
        subtitle="Coming Soon"
        :icon="StrategyIcon"
        :is-disabled="true"
        status="inactive"
        :show-status="false"
      />
    </nav>

    <!-- Live Data Indicator -->
    <div class="absolute bottom-4 left-4 right-4">
      <div class="backdrop-blur-sm bg-gray-100/50 dark:bg-gray-800/50 rounded-lg p-3 border border-gray-200/50 dark:border-gray-700/50">
        <div class="flex items-center justify-between text-xs">
          <span class="text-gray-600 dark:text-gray-400">Live Data</span>
          <div class="flex items-center space-x-2">
            <div
              :class="liveDataStore.sseConnected ? 'bg-green-500' : liveDataStore.sseReconnecting ? 'bg-yellow-500' : 'bg-red-500'"
              class="w-2 h-2 rounded-full animate-pulse"
            ></div>
            <span
              :class="liveDataStore.sseConnected ? 'text-green-600 dark:text-green-400' :
                     liveDataStore.sseReconnecting ? 'text-yellow-600 dark:text-yellow-400' :
                     'text-red-600 dark:text-red-400'"
            >
              {{ liveDataStore.sseConnected ? 'Connected' :
                 liveDataStore.sseReconnecting ? 'Reconnecting' : 'Disconnected' }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { useStrategyStore } from '../stores/strategy.js'
import { useLiveDataStore } from '../stores/liveData.js'
import SidebarItem from './SidebarItem.vue'

// Icons (using inline SVG components)
const GlobalIcon = {
  template: `
    <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3.055 11H5a2 2 0 012 2v1a2 2 0 002 2 2 2 0 012 2v2.945M8 3.935V5.5A2.5 2.5 0 0010.5 8h.5a2 2 0 012 2 2 2 0 104 0 2 2 0 012-2h1.064M15 20.488V18a2 2 0 012-2h3.064"></path>
    </svg>
  `
}

const StrategyIcon = {
  template: `
    <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path>
    </svg>
  `
}

// Composables
const strategyStore = useStrategyStore()
const liveDataStore = useLiveDataStore()
</script>