<template>
  <div class="login-page">
    <el-card class="login-card" header="分布式服务器监控与运维管理平台">
      <el-form :model="form" @submit.prevent="onSubmit">
        <el-form-item><el-input v-model="form.username" placeholder="用户名" /></el-form-item>
        <el-form-item><el-input v-model="form.password" type="password" placeholder="密码" show-password /></el-form-item>
        <el-button type="primary" native-type="submit" style="width: 100%">登录</el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

const form = reactive({ username: '', password: '' })
const router = useRouter()
const route = useRoute()
const user = useUserStore()

// 骨架阶段：后端登录接口尚未实现，暂时直接写入一个本地令牌以便浏览各页面
function onSubmit() {
  user.setLogin({ token: 'dev-token', username: form.username || 'admin', role: 'admin' })
  router.push(route.query.redirect || '/')
}
</script>

<style scoped>
.login-page { height: 100%; display: flex; align-items: center; justify-content: center; background: #f0f2f5; }
.login-card { width: 380px; }
</style>
