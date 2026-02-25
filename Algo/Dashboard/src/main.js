import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { createPinia } from 'pinia'
import './style.css'
import App from './App.vue'

// Import views
import GlobalView from './views/GlobalView.vue'
import Strategy1View from './views/Strategy1View.vue'
import Strategy2View from './views/Strategy2View.vue'
import Strategy3View from './views/Strategy3View.vue'

// Create router
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/global' },
    { path: '/global', name: 'Global', component: GlobalView },
    { path: '/strategy1', name: 'Strategy1', component: Strategy1View },
    { path: '/strategy2', name: 'Strategy2', component: Strategy2View },
    { path: '/strategy3', name: 'Strategy3', component: Strategy3View },
  ]
})

// Create Pinia store
const pinia = createPinia()

// Create and mount app
const app = createApp(App)
app.use(router)
app.use(pinia)
app.mount('#app')
