import { defineStore } from 'pinia'

// 登录用户状态：令牌持久化到 localStorage，刷新页面不丢失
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
    setLogin({ token, username, role }) {
      Object.assign(this, { token, username, role })
      localStorage.setItem('token', token)
      localStorage.setItem('username', username)
      localStorage.setItem('role', role)
    },
    logout() {
      this.$reset()
      this.token = this.username = this.role = ''
      localStorage.removeItem('token')
      localStorage.removeItem('username')
      localStorage.removeItem('role')
    },
  },
})
