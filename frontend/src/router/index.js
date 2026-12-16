import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/layout/MainLayout.vue'
import { useUserStore } from '@/stores/user'

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/Login.vue'), meta: { public: true } },
  {
    path: '/',
    component: Layout,
    redirect: '/hosts',
    children: [
      { path: 'hosts', name: 'hosts', component: () => import('@/views/HostOverview.vue'), meta: { title: '主机总览' } },
      { path: 'hosts/:id', name: 'host-detail', component: () => import('@/views/HostDetail.vue'), meta: { title: '主机详情' } },
      { path: 'containers', name: 'containers', component: () => import('@/views/Containers.vue'), meta: { title: '容器管理' } },
      { path: 'alerts', name: 'alerts', component: () => import('@/views/Alerts.vue'), meta: { title: '告警' } },
      { path: 'audit', name: 'audit', component: () => import('@/views/AuditLogs.vue'), meta: { title: '审计日志' } },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

// 路由守卫：未登录访问非公开页面时跳转登录页
router.beforeEach((to) => {
  const user = useUserStore()
  if (!to.meta.public && !user.token) return { name: 'login', query: { redirect: to.fullPath } }
})

export default router
