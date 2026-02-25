<template>
  <div class="ml-64 pt-16 pb-12 min-h-screen">
    <div class="p-8">
      <!-- Description -->
      <div class="mb-8">
        <h1 class="text-3xl font-bold text-gray-900 dark:text-white mb-2">
          Global Overview
        </h1>
        <p class="text-lg text-gray-600 dark:text-gray-400">
          Overall system and portfolio overview
        </p>
      </div>

      <!-- Global Dashboard Content -->
      <div class="space-y-6">
        <!-- System Status Cards -->
        <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
          <!-- Market WebSocket Status -->
          <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
            <div class="flex items-center justify-between">
              <div>
                <h3 class="text-lg font-semibold text-gray-900 dark:text-white">Market WebSocket</h3>
                <p class="text-sm text-gray-600 dark:text-gray-400">Real-time market data</p>
              </div>
              <div
                :class="systemStatus.market_ws.running ? 'bg-green-500' : 'bg-red-500'"
                class="w-4 h-4 rounded-full"
              ></div>
            </div>
            <div class="mt-4">
              <span
                :class="systemStatus.market_ws.running ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'"
                class="text-sm font-medium"
              >
                {{ systemStatus.market_ws.running ? 'Running' : 'Stopped' }}
              </span>
            </div>
          </div>

          <!-- Strategy2 Status -->
          <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
            <div class="flex items-center justify-between">
              <div>
                <h3 class="text-lg font-semibold text-gray-900 dark:text-white">Strategy 2</h3>
                <p class="text-sm text-gray-600 dark:text-gray-400">Automated trading</p>
              </div>
              <div
                :class="systemStatus.strategy2.running ? 'bg-green-500' : 'bg-red-500'"
                class="w-4 h-4 rounded-full"
              ></div>
            </div>
            <div class="mt-4">
              <span
                :class="systemStatus.strategy2.running ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'"
                class="text-sm font-medium"
              >
                {{ systemStatus.strategy2.running ? 'Running' : 'Stopped' }}
              </span>
            </div>
          </div>

          <!-- Redis Status -->
          <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
            <div class="flex items-center justify-between">
              <div>
                <h3 class="text-lg font-semibold text-gray-900 dark:text-white">Redis</h3>
                <p class="text-sm text-gray-600 dark:text-gray-400">Data storage</p>
              </div>
              <div
                :class="systemStatus.redis.connected ? 'bg-green-500' : 'bg-red-500'"
                class="w-4 h-4 rounded-full"
              ></div>
            </div>
            <div class="mt-4">
              <span
                :class="systemStatus.redis.connected ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'"
                class="text-sm font-medium"
              >
                {{ systemStatus.redis.connected ? 'Connected' : 'Disconnected' }}
              </span>
            </div>
          </div>
        </div>

        <!-- Portfolio Overview -->
        <div class="backdrop-blur-md bg-white/60 dark:bg-gray-800/60 rounded-xl p-6 border border-gray-200/50 dark:border-gray-700/50 shadow-lg">
          <h3 class="text-xl font-semibold text-gray-900 dark:text-white mb-4">Portfolio Overview</h3>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <h4 class="text-sm font-medium text-gray-600 dark:text-gray-400 mb-2">Global P&L</h4>
              <div class="text-2xl font-bold" :class="liveDataStore.globalPnl >= 0 ? 'text-green-600' : 'text-red-600'">
                ₹{{ liveDataStore.globalPnl.toFixed(2) }}
              </div>
            </div>
            <div>
              <h4 class="text-sm font-medium text-gray-600 dark:text-gray-400 mb-2">Active Trades</h4>
              <div class="text-2xl font-bold text-blue-600">
                {{ liveDataStore.totalActiveTrades() }}
              </div>
            </div>
          </div>
        </div>

        <!-- Coming Soon Message -->
        <div class="backdrop-blur-md bg-gradient-to-r from-blue-50 to-purple-50 dark:from-blue-900/20 dark:to-purple-900/20 rounded-xl p-8 border border-blue-200/50 dark:border-blue-700/50">
          <div class="text-center">
            <h3 class="text-xl font-semibold text-gray-900 dark:text-white mb-2">
              More Strategies Coming Soon
            </h3>
            <p class="text-gray-600 dark:text-gray-400">
              Strategy 1 and Strategy 3 are currently under development. Check back soon for updates!
            </p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useStrategyStore } from '../stores/strategy.js'
import { useLiveDataStore } from '../stores/liveData.js'

const strategyStore = useStrategyStore()
const liveDataStore = useLiveDataStore()
</script>