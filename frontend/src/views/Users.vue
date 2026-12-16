<template>
  <div>
    <div class="toolbar">
      <el-button type="primary" @click="openCreate">新建用户</el-button>
      <el-button @click="load">刷新</el-button>
    </div>
    <el-table v-loading="loading" :data="users" border stripe>
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="username" label="用户名" min-width="140">
        <template #default="{ row }">
          {{ row.username }} <el-tag v-if="row.id === selfId" size="small" type="success">当前登录</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="角色" width="160">
        <template #default="{ row }">
          <el-select :model-value="row.role" size="small" :disabled="row.id === selfId" @change="(v) => update(row, { role: v })">
            <el-option label="管理员" value="admin" />
            <el-option label="只读" value="viewer" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-switch :model-value="row.is_active" :disabled="row.id === selfId" active-text="启用"
                     @change="(v) => update(row, { is_active: v })" />
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="180">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="190">
        <template #default="{ row }">
          <el-button link type="primary" @click="openReset(row)">重置密码</el-button>
          <el-popconfirm :title="`确定删除用户 ${row.username}？`" @confirm="remove(row)">
            <template #reference>
              <el-button link type="danger" :disabled="row.id === selfId">删除</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新建用户 -->
    <el-dialog v-model="createVisible" title="新建用户" width="420px">
      <el-form ref="createRef" :model="createForm" :rules="createRules" label-width="70px">
        <el-form-item label="用户名" prop="username"><el-input v-model="createForm.username" /></el-form-item>
        <el-form-item label="密码" prop="password"><el-input v-model="createForm.password" type="password" show-password /></el-form-item>
        <el-form-item label="角色" prop="role">
          <el-radio-group v-model="createForm.role">
            <el-radio value="viewer">只读</el-radio>
            <el-radio value="admin">管理员</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitCreate">确定</el-button>
      </template>
    </el-dialog>

    <!-- 重置密码 -->
    <el-dialog v-model="resetVisible" :title="`重置 ${resetTarget?.username} 的密码`" width="420px">
      <el-form ref="resetRef" :model="resetForm" :rules="resetRules" label-width="70px">
        <el-form-item label="新密码" prop="password"><el-input v-model="resetForm.password" type="password" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitReset">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { authApi, userApi } from '@/api'
import { formatTime } from '@/utils/format'

const users = ref([])
const loading = ref(false)
const saving = ref(false)
const me = ref(null)
const selfId = computed(() => me.value?.id)

const pwdRule = [{ required: true, min: 6, max: 72, message: '密码 6~72 位', trigger: 'blur' }]

async function load() {
  loading.value = true
  try {
    ;[users.value, me.value] = await Promise.all([userApi.list(), authApi.me()])
  } finally {
    loading.value = false
  }
}

async function update(row, data) {
  try {
    await userApi.update(row.id, data)
    ElMessage.success('已保存')
  } finally {
    load() // 失败时（如"至少保留一个管理员"）也重新加载，恢复界面上的值
  }
}

async function remove(row) {
  await userApi.remove(row.id)
  ElMessage.success('已删除')
  load()
}

// 新建
const createVisible = ref(false)
const createRef = ref()
const createForm = reactive({ username: '', password: '', role: 'viewer' })
const createRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_.-]{3,32}$/, message: '3~32 位字母、数字或 _ . -', trigger: 'blur' },
  ],
  password: pwdRule,
}
function openCreate() {
  Object.assign(createForm, { username: '', password: '', role: 'viewer' })
  createVisible.value = true
  createRef.value?.clearValidate()
}
async function submitCreate() {
  if (!(await createRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    await userApi.create({ ...createForm })
    ElMessage.success('用户已创建')
    createVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

// 重置密码
const resetVisible = ref(false)
const resetRef = ref()
const resetTarget = ref(null)
const resetForm = reactive({ password: '' })
const resetRules = { password: pwdRule }
function openReset(row) {
  resetTarget.value = row
  resetForm.password = ''
  resetVisible.value = true
  resetRef.value?.clearValidate()
}
async function submitReset() {
  if (!(await resetRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    await userApi.resetPassword(resetTarget.value.id, resetForm.password)
    ElMessage.success('密码已重置')
    resetVisible.value = false
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar { margin-bottom: 12px; }
</style>
