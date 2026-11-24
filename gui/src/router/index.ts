import { createRouter, createWebHashHistory } from 'vue-router'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {
      path: '/',
      name: 'overview',
      component: () => import('@/views/OverviewView.vue'),
    },
    {
      path: '/browse',
      name: 'browse',
      component: () => import('@/views/BrowseView.vue'),
    },
    {
      path: '/health',
      name: 'health',
      component: () => import('@/views/HealthView.vue'),
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/SettingsView.vue'),
    },
    {
      path: '/status',
      name: 'status',
      component: () => import('@/views/StatusView.vue'),
    },
    {
      path: '/slo',
      name: 'slo',
      component: () => import('@/views/SLOView.vue'),
    },
    {
      path: '/trace',
      name: 'trace',
      component: () => import('@/views/TraceView.vue'),
    },
  ],
})

export default router