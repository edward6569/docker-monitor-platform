<template>
  <div>
    <el-form :inline="true" :model="filters" class="filters">
      <el-form-item label="用户"><el-input v-model="filters.username" placeholder="用户名" clearable style="width: 140px" /></el-form-item>
      <el-form-item label="操作">
        <el-select v-model="filters.action" placeholder="全部" clearable style="width: 140px">
          <el-option v-for="(label, key) in ACTION_LABELS" :key="key" :label="label" :value="key" />
        </el-select>
      </el-form-item>
      <el-form-item label="结果">
        <el-select v-model="filters.success" placeholder="全部" clearable style="width: 100px">
          <el-option label="成功" :value="true" />
          <el-option label="失败" :value="false" />
        </el-select>
      </el-form-item>
      <el-form-item label="时间">
        <el-date-picker v-model="filters.range" type="datetimerange" start-placeholder="开始" end-placeholder="结束" style="width: 340px" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="items" border stripe>
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ formatTime(row.ts) }}</template>
      </el-table-column>
      <el-table-column prop="username" label="用户" width="120" />
      <el-table-column label="操作" width="110">
        <template #default="{ row }">{{ ACTION_LABELS[row.action] || row.action }}</template>
      </el-table-column>
      <el-table-column prop="target" label="对象" width="140">
        <template #default="{ row }">{{ row.target || '-' }}</template>
      </el-table-column>
      <el-table-column label="结果" width="80">
        <template #default="{ row }">
          <el-tag :type="row.success ? 'success' : 'danger'" size="small">{{ row.success ? '成功' : '失败' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="detail" label="详情" min-width="180">
        <template #default="{ row }">{{ row.detail || '-' }}</template>
      </el-table-column>
      <el-table-column prop="ip" label="IP" width="130" />
    </el-table>

    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" :page-sizes="[20, 50, 100]"
                   layout="total, sizes, prev, pager, next" class="pager" @current-change="load" @size-change="search" />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { auditApi } from '@/api'
import { ACTION_LABELS, formatTime } from '@/utils/format'

const filters = reactive({ username: '', action: '', success: null, range: null })
const items = ref([])
const total = ref(0)
const page = ref(1)
const size = ref(20)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, size: size.value }
    if (filters.username) params.username = filters.username
    if (filters.action) params.action = filters.action
    if (filters.success !== null && filters.success !== '') params.success = filters.success
    if (filters.range) {
      // 日期选择器给的是本地时间，toISOString 转成 UTC，与后端存储一致
      params.start = filters.range[0].toISOString()
      params.end = filters.range[1].toISOString()
    }
    const res = await auditApi.list(params)
    items.value = res.items
    total.value = res.total
  } finally {
    loading.value = false
  }
}

function search() {
  page.value = 1
  load()
}

function resetFilters() {
  Object.assign(filters, { username: '', action: '', success: null, range: null })
  search()
}

onMounted(load)
</script>

<style scoped>
.filters { margin-bottom: 4px; }
.pager { margin-top: 12px; justify-content: flex-end; }
</style>
