import { createRouter, createWebHistory } from 'vue-router'

import AdminLayout from '../layouts/AdminLayout.vue'
import AgentView from '../views/AgentView.vue'
import CompetitorView from '../views/CompetitorView.vue'
import DatabaseView from '../views/DatabaseView.vue'
import DashboardView from '../views/DashboardView.vue'
import ImageSearchView from '../views/ImageSearchView.vue'
import KnowledgeQaView from '../views/KnowledgeQaView.vue'
import LoginView from '../views/LoginView.vue'
import ProductView from '../views/ProductView.vue'
import QualityPanelView from '../views/QualityPanelView.vue'
import ReportCenterView from '../views/ReportCenterView.vue'
import SettingsView from '../views/SettingsView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: LoginView,
    },
    {
      path: '/',
      component: AdminLayout,
      children: [
        {
          path: '',
          name: 'dashboard',
          component: DashboardView,
        },
        {
          path: 'product',
          name: 'product',
          component: ProductView,
        },
        {
          path: 'intelligence',
          name: 'intelligence',
          component: CompetitorView,
        },
        {
          path: 'knowledge',
          name: 'knowledge',
          component: KnowledgeQaView,
        },
        {
          path: 'database/:section?',
          name: 'database',
          component: DatabaseView,
        },
        {
          path: 'agent',
          name: 'agent',
          component: AgentView,
        },
        {
          path: 'image-search',
          name: 'image-search',
          component: ImageSearchView,
        },
        {
          path: 'reports',
          name: 'reports',
          component: ReportCenterView,
        },
        {
          path: 'quality',
          name: 'quality',
          component: QualityPanelView,
        },
        {
          path: 'settings',
          name: 'settings',
          component: SettingsView,
        },
      ],
    },
  ],
})

router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('cb_token')
  if (to.path === '/login' && token) {
    next('/')
    return
  }
  if (to.path !== '/login' && !token) {
    next('/login')
    return
  }
  next()
})

export default router
