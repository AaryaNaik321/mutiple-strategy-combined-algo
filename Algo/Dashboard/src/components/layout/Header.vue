<template>
  <header class="sticky top-0 z-50 backdrop-blur-md bg-white/80 dark:bg-gray-900/80 border-b border-gray-200/50 dark:border-gray-700/50 shadow-lg">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div class="flex justify-between items-center h-16">
        <!-- Left side - Name -->
        <div class="flex items-center">
          <h1 class="text-xl font-semibold text-gray-900 dark:text-white">
            Aarya Naik
          </h1>
        </div>

        <!-- Right side - Controls -->
        <div class="flex items-center space-x-4">
          <!-- Stop Strategy Button -->
          <button
            @click="handleStopStrategy"
            :disabled="!strategyStore.strategy2Running"
            class="px-4 py-2 rounded-lg font-medium transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
            :class="strategyStore.strategy2Running
              ? 'bg-red-500 hover:bg-red-600 text-white shadow-lg hover:shadow-xl'
              : 'bg-gray-300 dark:bg-gray-600 text-gray-500 dark:text-gray-400'"
          >
            <span class="flex items-center space-x-2">
              <div
                :class="strategyStore.strategy2Running ? 'bg-red-400' : 'bg-gray-400'"
                class="w-2 h-2 rounded-full animate-pulse"
              ></div>
              <span>STOP STRATEGY</span>
            </span>
          </button>

          <!-- Dark Mode Toggle -->
          <button
            @click="uiStore.toggleDarkMode"
            class="p-2 rounded-lg bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors duration-200"
            aria-label="Toggle dark mode"
          >
            <svg v-if="uiStore.darkMode" class="w-5 h-5 text-yellow-500" fill="currentColor" viewBox="0 0 20 20">
              <path fill-rule="evenodd" d="M10 2a1 1 0 011 1v1a1 1 0 11-2 0V3a1 1 0 011-1zm4 8a4 4 0 11-8 0 4 4 0 018 0zm-.464 4.95l.707.707a1 1 0 001.414-1.414l-.707-.707a1 1 0 00-1.414 1.414zm2.12-10.607a1 1 0 010 1.414l-.706.707a1 1 0 11-1.414-1.414l.707-.707a1 1 0 011.414 0zM17 11a1 1 0 100-2h-1a1 1 0 100 2h1zm-7 4a1 1 0 011 1v1a1 1 0 11-2 0v-1a1 1 0 011-1zM5.05 6.464A1 1 0 106.465 5.05l-.708-.707a1 1 0 00-1.414 1.414l.707.707zm1.414 8.486l-.707.707a1 1 0 01-1.414-1.414l.707-.707a1 1 0 011.414 1.414zM4 11a1 1 0 100-2H3a1 1 0 000 2h1z" clip-rule="evenodd" />
            </svg>
            <svg v-else class="w-5 h-5 text-gray-700 dark:text-gray-300" fill="currentColor" viewBox="0 0 20 20">
              <path d="M17.293 13.293A8 8 0 016.707 2.707a8.001 8.001 0 1010.586 10.586z" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  </header>
</template>

<script setup>
import { useUIStore } from '../../stores/ui.js'
import { useStrategyStore } from '../../stores/strategy.js'
import { strategy2API } from '../../services/api.js'

const uiStore = useUIStore()
const strategyStore = useStrategyStore()

const handleStopStrategy = async () => {
  if (!strategyStore.strategy2Running) return

  try {
    await strategy2API.stop()
    strategyStore.updateStrategy2Status(false)
    console.log('Strategy stopped successfully')
  } catch (error) {
    console.error('Failed to stop strategy:', error)
    // Could show a toast notification here
  }
}
</script>