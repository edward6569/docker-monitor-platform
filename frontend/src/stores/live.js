import { defineStore } from 'pinia'
import { useUserStore } from './user'

// 浏览器实时推送：整个应用只维护一条 /ws/live 连接，由主布局在登录后启动、退出时停止。
// 页面通过 subscribe() 订阅原始消息（详情页追加曲线点），通过 latest/online 读取最新状态（总览页卡片）。

let ws = null // 当前 WebSocket（不放进响应式状态，避免被 Vue 代理）
let retryTimer = null
let pingTimer = null
let retryDelay = 1000 // 断线重连退避：1s 起，翻倍，最多 30s
let stopped = true
const listeners = new Set()

export const useLiveStore = defineStore('live', {
  state: () => ({
    status: 'idle', // idle 未启动 | connecting 连接中 | open 已连接 | closed 已断开（等待重连）
    latest: {}, // 主机 ID → 最近一次推送 { ts, metrics, containers }
    online: {}, // 主机 ID → 是否在线（以推送为准，覆盖页面加载时 REST 拿到的值）
  }),
  actions: {
    start() {
      stopped = false
      if (ws) return
      this._connect()
    },
    stop() {
      stopped = true
      clearTimeout(retryTimer)
      clearInterval(pingTimer)
      if (ws) ws.close(1000)
      ws = null
      this.status = 'idle'
      this.latest = {}
      this.online = {}
    },
    // 订阅原始推送消息，返回取消订阅函数（组件卸载时调用）
    subscribe(fn) {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
    _connect() {
      const user = useUserStore()
      if (!user.token) return
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      // 浏览器 WebSocket 不能设置请求头，令牌只能放在查询参数里
      const sock = new WebSocket(`${proto}://${location.host}/ws/live?token=${encodeURIComponent(user.token)}`)
      ws = sock
      this.status = 'connecting'

      sock.onopen = () => {
        this.status = 'open'
        retryDelay = 1000
        // 定期发一个 ping：一是让服务端借机复查权限，二是防止中间代理因长时间无上行数据断开
        clearInterval(pingTimer)
        pingTimer = setInterval(() => sock.readyState === WebSocket.OPEN && sock.send('ping'), 30000)
      }
      sock.onmessage = (ev) => {
        let msg
        try {
          msg = JSON.parse(ev.data)
        } catch {
          return
        }
        if (msg.type === 'metrics') {
          this.latest[msg.host_id] = { ts: msg.ts, metrics: msg.metrics, containers: msg.containers }
          this.online[msg.host_id] = true
        } else if (msg.type === 'host_status') {
          this.online[msg.host_id] = msg.online
        }
        listeners.forEach((fn) => fn(msg))
      }
      sock.onclose = async (ev) => {
        if (ws !== sock) return // 已被 stop() 或新连接替换
        ws = null
        clearInterval(pingTimer)
        if (stopped) return
        if (ev.code === 4401) {
          // 令牌过期或账号被禁用：与 REST 401 一样退回登录页
          this.stop()
          user.logout()
          const { default: router } = await import('@/router')
          router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
          return
        }
        this.status = 'closed'
        retryTimer = setTimeout(() => this._connect(), retryDelay)
        retryDelay = Math.min(retryDelay * 2, 30000)
      }
    },
  },
})
