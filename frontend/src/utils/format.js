// 后端时间均为 UTC 的 ISO 字符串（带 Z），这里转成浏览器本地时间显示
export function formatTime(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

// 审计操作类型的中文名称
export const ACTION_LABELS = {
  login: '登录',
  'password.change': '修改密码',
  'user.create': '新建用户',
  'user.update': '修改用户',
  'user.reset_password': '重置密码',
  'user.delete': '删除用户',
  'container.start': '启动容器',
  'container.stop': '停止容器',
  'container.restart': '重启容器',
}

export const ROLE_LABELS = { admin: '管理员', viewer: '只读' }

// 字节数转可读字符串：1536 → "1.5 KB"
export function formatBytes(n) {
  if (n == null) return '-'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024
    i++
  }
  return `${n.toFixed(n >= 100 || i === 0 ? 0 : 1)} ${units[i]}`
}

export function formatPercent(v) {
  return v == null ? '-' : `${Number(v).toFixed(1)}%`
}

// 距今多久："刚刚"、"12 秒前"、"3 分钟前"；now 由调用方传入，便于每秒刷新
export function timeAgo(iso, now = Date.now()) {
  if (!iso) return '-'
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 5) return '刚刚'
  if (s < 60) return `${s} 秒前`
  if (s < 3600) return `${Math.floor(s / 60)} 分钟前`
  if (s < 86400) return `${Math.floor(s / 3600)} 小时前`
  return `${Math.floor(s / 86400)} 天前`
}

// 资源使用率分级（卡片进度条颜色）：< 70% 正常，< 90% 偏高，≥ 90% 紧张
// 颜色取状态色（与图表系列色区分），并且总是和数值文字一起出现，不单靠颜色表达含义
export const LEVEL_COLORS = { good: '#0aac23', warning: '#fbb315', critical: '#dc3c3d' }
export function usageLevel(p) {
  if (p == null) return 'good'
  return p >= 90 ? 'critical' : p >= 70 ? 'warning' : 'good'
}

// 采集模式的中文说明
export const MODE_LABELS = { host: '主机模式', cgroup: '容器模式' }
