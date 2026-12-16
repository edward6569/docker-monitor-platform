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
      { path: 'users', name: 'users', component: () => import('@/views/Users.vue'), meta: { title: '用户管理', admin: true } },
    ],
  },
  // 未知路径回首页
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({ history: createWebHistory(), routes })

// 路由守卫：未登录跳登录页；已登录访问登录页回首页；非管理员访问管理员页面回首页
router.beforeEach((to) => {
  const user = useUserStore()
  if (!to.meta.public && !user.token) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'login' && user.token) return '/'
  if (to.meta.admin && !user.isAdmin) return '/'
})

export default router
