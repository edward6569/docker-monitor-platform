<template>
  <div class="login-page">
    <el-card class="login-card">
      <template #header><div class="title">分布式服务器监控与运维管理平台</div></template>
      <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent="onSubmit">
        <el-form-item prop="username"><el-input v-model="form.username" placeholder="用户名" autocomplete="username" /></el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" placeholder="密码" show-password autocomplete="current-password" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="error" />
        <el-button type="primary" native-type="submit" :loading="loading" style="width: 100%">登录</el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

const formRef = ref()
const form = reactive({ username: '', password: '' })
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}
const loading = ref(false)
const error = ref('')
const router = useRouter()
const route = useRoute()
const user = useUserStore()

async function onSubmit() {
  if (!(await formRef.value.validate().catch(() => false))) return
  loading.value = true
  error.value = ''
  try {
    await user.login(form.username, form.password)
    router.push(route.query.redirect || '/')
  } catch (e) {
    error.value = e.response?.data?.detail || '登录失败，请检查网络'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page { height: 100%; display: flex; align-items: center; justify-content: center; background: #f0f2f5; }
.login-card { width: 380px; }
.title { font-size: 16px; font-weight: bold; text-align: center; }
.error { margin-bottom: 16px; }
</style>
