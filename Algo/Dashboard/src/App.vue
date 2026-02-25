<script setup>
import { onMounted } from 'vue'
import { useUIStore } from './stores/ui.js'
import Header from './components/layout/Header.vue'
import Footer from './components/layout/Footer.vue'
import StrategySidebar from './sidebars/StrategySidebar.vue'

const uiStore = useUIStore()

onMounted(() => {
  uiStore.initDarkMode()
})
</script>

<template>
  <div class="min-h-screen bg-gray-50 dark:bg-gray-900 transition-colors duration-300">
    <!-- Header -->
    <Header />

    <!-- Main Layout -->
    <div class="flex">
      <!-- Sidebar -->
      <StrategySidebar />

      <!-- Main Content -->
      <main class="flex-1">
        <router-view />
      </main>
    </div>

    <!-- Footer -->
    <Footer />
  </div>
</template>

<style scoped>
/* Custom scrollbar for sidebar */
::-webkit-scrollbar {
  width: 6px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: rgba(156, 163, 175, 0.3);
  border-radius: 3px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(156, 163, 175, 0.5);
}

/* Dark mode scrollbar */
.dark ::-webkit-scrollbar-thumb {
  background: rgba(75, 85, 99, 0.3);
}
.dark ::-webkit-scrollbar-thumb:hover {
  background: rgba(75, 85, 99, 0.5);
}
</style>
