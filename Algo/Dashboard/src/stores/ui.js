import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

export const useUIStore = defineStore('ui', () => {
  const darkMode = ref(false)

  // Initialize dark mode from localStorage or system preference
  const initDarkMode = () => {
    const saved = localStorage.getItem('darkMode')
    if (saved !== null) {
      darkMode.value = JSON.parse(saved)
    } else {
      darkMode.value = window.matchMedia('(prefers-color-scheme: dark)').matches
    }
    updateDocumentClass()
  }

  const toggleDarkMode = () => {
    darkMode.value = !darkMode.value
  }

  const updateDocumentClass = () => {
    if (darkMode.value) {
      document.documentElement.classList.add('dark')
    } else {
      document.documentElement.classList.remove('dark')
    }
  }

  // Watch for changes and save to localStorage
  watch(darkMode, (newValue) => {
    localStorage.setItem('darkMode', JSON.stringify(newValue))
    updateDocumentClass()
  })

  return {
    darkMode,
    initDarkMode,
    toggleDarkMode
  }
})