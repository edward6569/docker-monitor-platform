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
  metrics: (id, minutes) => request.get(`/hosts/${id}/metrics`, { params: { minutes } }),
}
