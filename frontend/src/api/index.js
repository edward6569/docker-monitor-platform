import request from './request'

// 认证
export const authApi = {
  login: (username, password) => request.post('/auth/login', { username, password }, { silent: true }),
  me: () => request.get('/auth/me'),
  changePassword: (old_password, new_password) => request.post('/auth/password', { old_password, new_password }),
}

// 用户管理（仅管理员）
export const userApi = {
  list: () => request.get('/users'),
  create: (data) => request.post('/users', data),
  update: (id, data) => request.put(`/users/${id}`, data),
  resetPassword: (id, new_password) => request.post(`/users/${id}/reset-password`, { new_password }),
  remove: (id) => request.delete(`/users/${id}`),
}

// 审计日志
export const auditApi = {
  list: (params) => request.get('/audit', { params }),
}

// 主机
export const hostApi = {
  list: () => request.get('/hosts'),
  get: (id) => request.get(`/hosts/${id}`),
  // points：最多返回的点数，数据更多时后端按时间分桶求平均
  metrics: (id, minutes, points = 800) => request.get(`/hosts/${id}/metrics`, { params: { minutes, points } }),
}

// 容器：操作经服务端下发给 Agent 执行，停止/重启最多要等十几秒，单独放宽超时
export const containerApi = {
  list: () => request.get('/containers'),
  action: (hostId, cid, action) => request.post(`/hosts/${hostId}/containers/${cid}/${action}`, null, { timeout: 40000 }),
  logs: (hostId, cid, tail) => request.get(`/hosts/${hostId}/containers/${cid}/logs`, { params: { tail }, timeout: 20000 }),
}
