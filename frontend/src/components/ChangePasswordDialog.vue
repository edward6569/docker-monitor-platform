<template>
  <el-dialog v-model="visible" title="修改密码" width="420px" @closed="reset">
    <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
      <el-form-item label="原密码" prop="old"><el-input v-model="form.old" type="password" show-password /></el-form-item>
      <el-form-item label="新密码" prop="new1"><el-input v-model="form.new1" type="password" show-password /></el-form-item>
      <el-form-item label="确认新密码" prop="new2"><el-input v-model="form.new2" type="password" show-password /></el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="loading" @click="submit">确定</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { authApi } from '@/api'

const visible = defineModel({ type: Boolean })
const formRef = ref()
const loading = ref(false)
const form = reactive({ old: '', new1: '', new2: '' })
const rules = {
  old: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new1: [{ required: true, min: 6, max: 72, message: '新密码 6~72 位', trigger: 'blur' }],
  new2: [{
    trigger: 'blur',
    validator: (_, v, cb) => (v === form.new1 ? cb() : cb(new Error('两次输入的新密码不一致'))),
  }],
}

function reset() {
  formRef.value?.resetFields()
}

async function submit() {
  if (!(await formRef.value.validate().catch(() => false))) return
  loading.value = true
  try {
    await authApi.changePassword(form.old, form.new1)
    ElMessage.success('密码已修改')
    visible.value = false
  } finally {
    loading.value = false
  }
}
</script>
