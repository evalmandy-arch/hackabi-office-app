import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './app/App.vue'
import { routes } from './app/routes'
import './styles/tokens.css'
import './styles/app.css'

const router = createRouter({ history: createWebHistory('/unified-office/'), routes })
createApp(App).use(router).mount('#app')
