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
}

export const ROLE_LABELS = { admin: '管理员', viewer: '只读' }
