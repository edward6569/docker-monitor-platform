import { defineStore } from 'pinia'
import { authApi } from '@/api'

const KEYS = ['token', 'username', 'role']

// 登录用户状态：持久化到 localStorage，刷新页面不丢失
export const useUserStore = defineStore('user', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    username: localStorage.getItem('username') || '',
    role: localStorage.getItem('role') || '', // admin 或 viewer
  }),
  getters: {
    isAdmin: (s) => s.role === 'admin',
  },
  actions: {
    async login(username, password) {
      const res = await authApi.login(username, password)
      this.token = res.access_token
      this.username = res.user.username
      this.role = res.user.role
      KEYS.forEach((k) => localStorage.setItem(k, this[k]))
    },
    // 刷新页面后向后端核对一次角色（管理员可能已修改了该用户的角色）
    async refresh() {
      const me = await authApi.me()
      this.username = me.username
      this.role = me.role
      KEYS.forEach((k) => localStorage.setItem(k, this[k]))
    },
    logout() {
      this.token = this.username = this.role = ''
      KEYS.forEach((k) => localStorage.removeItem(k))
    },
  },
})
