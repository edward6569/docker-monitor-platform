import axios from 'axios'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'

// 统一的 axios 实例：自动带令牌、统一提示错误、401 时退回登录页
const request = axios.create({ baseURL: '/api', timeout: 15000 })

request.interceptors.request.use((config) => {
  const user = useUserStore()
  if (user.token) config.headers.Authorization = `Bearer ${user.token}`
  return config
})

request.interceptors.response.use(
  (res) => res.data,
  async (err) => {
    const status = err.response?.status
    const detail = err.response?.data?.detail
    // FastAPI 校验失败时 detail 是数组，取第一条的提示
    const msg = Array.isArray(detail) ? detail[0]?.msg : detail || err.message
    const isLogin = err.config?.url?.includes('/auth/login')
    if (status === 401 && !isLogin) {
      // 令牌过期、被禁用或被删除：清空登录状态回到登录页（动态导入避免循环依赖）
      useUserStore().logout()
      const { default: router } = await import('@/router')
      router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
      ElMessage.warning('登录已失效，请重新登录')
    } else if (!err.config?.silent) {
      ElMessage.error(msg || '请求失败')
    }
    return Promise.reject(err)
  },
)

export default request
