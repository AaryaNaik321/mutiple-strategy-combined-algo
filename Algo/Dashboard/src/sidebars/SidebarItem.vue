<template>
  <router-link
    :to="route"
    :class="[
      'flex items-center px-4 py-3 mx-2 my-1 rounded-lg transition-all duration-200 group',
      isActive
        ? 'bg-blue-100 dark:bg-blue-900/50 text-blue-700 dark:text-blue-300 shadow-md'
        : 'text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800/50',
      isDisabled && 'opacity-50 cursor-not-allowed pointer-events-none'
    ]"
  >
    <div class="flex items-center space-x-3 w-full">
      <!-- Icon -->
      <div
        :class="[
          'w-8 h-8 rounded-lg flex items-center justify-center transition-colors duration-200',
          isActive
            ? 'bg-blue-200 dark:bg-blue-800 text-blue-700 dark:text-blue-300'
            : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-400 group-hover:bg-gray-300 dark:group-hover:bg-gray-600'
        ]"
      >
        <component :is="icon" class="w-4 h-4" />
      </div>

      <!-- Text -->
      <div class="flex-1">
        <div class="font-medium text-sm">{{ title }}</div>
        <div v-if="subtitle" class="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
          {{ subtitle }}
        </div>
      </div>

      <!-- Status indicator -->
      <div v-if="showStatus" class="flex flex-col items-end">
        <div
          :class="[
            'w-2 h-2 rounded-full',
            isActive && status === 'active' ? 'bg-green-500' :
            status === 'warning' ? 'bg-yellow-500' :
            status === 'error' ? 'bg-red-500' : 'bg-gray-400'
          ]"
        ></div>
      </div>
    </div>
  </router-link>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

// Props
const props = defineProps({
  route: {
    type: String,
    required: true
  },
  title: {
    type: String,
    required: true
  },
  subtitle: {
    type: String,
    default: ''
  },
  icon: {
    type: Object,
    required: true
  },
  isDisabled: {
    type: Boolean,
    default: false
  },
  status: {
    type: String,
    default: 'inactive', // 'active', 'warning', 'error', 'inactive'
  },
  showStatus: {
    type: Boolean,
    default: false
  }
})

// Composables
const route = useRoute()

// Computed
const isActive = computed(() => {
  return route.name === props.route.replace('/', '')
})
</script>