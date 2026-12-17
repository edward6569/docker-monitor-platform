<template>
  <div v-loading="loading">
    <el-page-header @back="router.push('/hosts')" class="page-head">
      <template #content>
        <span class="host-name">{{ host?.name || '主机详情' }}</span>
        <el-tag v-if="host" :type="host.online ? 'success' : 'info'" effect="light" round class="status-tag">
          <el-icon class="tag-icon"><CircleCheckFilled v-if="host.online" /><CircleCloseFilled v-else /></el-icon>
          {{ host.online ? '在线' : '离线' }}
        </el-tag>
      </template>
    </el-page-header>

    <el-descriptions v-if="host" :column="4" border size="small" class="info">
      <el-descriptions-item label="采集模式">{{ MODE_LABELS[host.mode] || host.mode }}</el-descriptions-item>
      <el-descriptions-item label="CPU">{{ host.cpu_cores ? `${Number(host.cpu_cores)} 核` : '-' }}</el-descriptions-item>
      <el-descriptions-item label="内存上限">{{ formatBytes(host.mem_total) }}</el-descriptions-item>
      <el-descriptions-item label="最后上报">{{ formatTime(host.last_seen) }}（{{ timeAgo(host.last_seen, now) }}）</el-descriptions-item>
      <el-descriptions-item label="操作系统" :span="4">{{ host.os_info || '-' }}</el-descriptions-item>
    </el-descriptions>

    <el-tabs v-model="tab" class="tabs">
      <el-tab-pane label="实时（最近 10 分钟）" name="live">
        <el-alert v-if="host && !host.online" type="info" :closable="false" show-icon class="tip"
                  title="主机当前离线，曲线停止更新；重新上线后自动继续" />
        <el-row :gutter="16">
          <el-col :md="12"><MetricChart title="CPU 使用率" :points="liveCpu" :x-min="windowStart" :x-max="windowEnd" /></el-col>
          <el-col :md="12"><MetricChart title="内存使用率" :points="liveMem" :x-min="windowStart" :x-max="windowEnd" :extra-label="memLabel" /></el-col>
        </el-row>
      </el-tab-pane>

      <el-tab-pane label="历史" name="history" lazy>
        <div class="toolbar">
          <el-radio-group v-model="range" @change="loadHistory">
            <el-radio-button v-for="r in RANGES" :key="r.minutes" :value="r.minutes">{{ r.label }}</el-radio-button>
          </el-radio-group>
          <el-button :icon="Refresh" @click="loadHistory">刷新</el-button>
          <span class="hint">{{ historyHint }}</span>
        </div>
        <div v-loading="historyLoading">
          <el-row :gutter="16">
            <el-col :md="12"><MetricChart title="CPU 使用率" :points="histCpu" :gap-ms="histGap" zoom /></el-col>
            <el-col :md="12"><MetricChart title="内存使用率" :points="histMem" :gap-ms="histGap" zoom :extra-label="memLabel" /></el-col>
          </el-row>
        </div>
      </el-tab-pane>
    </el-tabs>

    <h4 class="section-title">容器（{{ containers.length }}）</h4>
    <el-table :data="containers" size="small" border empty-text="没有容器">
      <el-table-column prop="name" label="名称" min-width="140" />
      <el-table-column prop="image" label="镜像" min-width="160" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="row.status === 'running' ? 'success' : 'info'" size="small">{{ STATUS_LABELS[row.status] || row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="CPU" width="100" align="right">
        <template #default="{ row }">{{ formatPercent(row.cpu_percent) }}</template>
      </el-table-column>
      <el-table-column label="内存" width="120" align="right">
        <template #default="{ row }">{{ formatBytes(row.mem_used) }}</template>
      </el-table-column>
    </el-table>
    <div class="note">启动、停止、重启和查看日志请到
      <router-link :to="{ path: '/containers', query: { host: hostId } }">容器管理</router-link>（已筛选为本主机）。
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CircleCheckFilled, CircleCloseFilled, Refresh } from '@element-plus/icons-vue'
import { hostApi } from '@/api'
import { useLiveStore } from '@/stores/live'
import MetricChart from '@/components/MetricChart.vue'
import { MODE_LABELS, formatBytes, formatPercent, formatTime, timeAgo } from '@/utils/format'

const LIVE_MS = 10 * 60 * 1000 // 实时窗口 10 分钟
const RANGES = [
  { label: '1 小时', minutes: 60 },
  { label: '6 小时', minutes: 360 },
  { label: '24 小时', minutes: 1440 },
  { label: '7 天', minutes: 10080 },
]
const STATUS_LABELS = { running: '运行中', exited: '已停止', paused: '已暂停', restarting: '重启中', created: '已创建', dead: '异常' }

const route = useRoute()
const router = useRouter()
const live = useLiveStore()
const hostId = Number(route.params.id)

const loading = ref(true)
const host = ref(null)
const containers = ref([])
const tab = ref('live')
const now = ref(Date.now())

// 实时曲线数据：[[时间毫秒, 数值, 附加], ...]
const liveCpu = ref([])
const liveMem = ref([])
const windowEnd = ref(Date.now())
const windowStart = computed(() => windowEnd.value - LIVE_MS)

const range = ref(60)
const historyLoading = ref(false)
const histCpu = ref([])
const histMem = ref([])
const histGap = ref(20000)
const bucketSeconds = ref(0)
const historyHint = computed(() =>
  bucketSeconds.value ? `数据较多，每个点为 ${bucketSeconds.value} 秒内的平均值` : '原始数据，每 5 秒一个点',
)

let unsubscribe = null
let timer = null

const toPoint = (m, key) => [new Date(m.ts).getTime(), m[key], m]
const memLabel = (v) => (v[2]?.mem_used != null ? `已用 ${formatBytes(v[2].mem_used)} / ${formatBytes(v[2].mem_limit)}` : '')

async function loadHost() {
  try {
    host.value = await hostApi.get(hostId)
    containers.value = host.value.containers || []
  } catch {
    router.replace('/hosts')
  } finally {
    loading.value = false
  }
}

// 实时曲线先用最近 10 分钟的历史数据铺底，之后由推送逐点追加
async function loadLiveSeed() {
  const res = await hostApi.metrics(hostId, 10)
  liveCpu.value = res.items.map((m) => toPoint(m, 'cpu_percent'))
  liveMem.value = res.items.map((m) => toPoint(m, 'mem_percent'))
}

async function loadHistory() {
  historyLoading.value = true
  try {
    const res = await hostApi.metrics(hostId, range.value)
    bucketSeconds.value = res.bucket_seconds
    // 降采样后每个点代表一个桶，断线判定的间隔相应放大（3 个桶）
    histGap.value = Math.max(20000, res.bucket_seconds * 3000)
    histCpu.value = res.items.map((m) => toPoint(m, 'cpu_percent'))
    histMem.value = res.items.map((m) => toPoint(m, 'mem_percent'))
  } finally {
    historyLoading.value = false
  }
}

function onLive(msg) {
  if (msg.host_id !== hostId || !host.value) return
  if (msg.type === 'metrics') {
    const m = { ts: msg.ts, ...msg.metrics }
    const cut = Date.now() - LIVE_MS
    // 生成新数组而不是原地 push，图表组件据此感知变化；同时丢掉窗口外的旧点
    liveCpu.value = [...liveCpu.value.filter((p) => p[0] >= cut), toPoint(m, 'cpu_percent')]
    liveMem.value = [...liveMem.value.filter((p) => p[0] >= cut), toPoint(m, 'mem_percent')]
    host.value.online = true
    host.value.last_seen = msg.ts
    if (Array.isArray(msg.containers)) containers.value = msg.containers
  } else if (msg.type === 'host_status') {
    host.value.online = msg.online
    if (msg.last_seen) host.value.last_seen = msg.last_seen
  }
}

onMounted(async () => {
  unsubscribe = live.subscribe(onLive)
  // 每秒推进时间窗口，曲线平滑左移；同时刷新"x 秒前"
  timer = setInterval(() => {
    now.value = Date.now()
    windowEnd.value = now.value
  }, 1000)
  await loadHost()
  if (host.value) await Promise.all([loadLiveSeed(), loadHistory()])
})
onBeforeUnmount(() => {
  unsubscribe?.()
  clearInterval(timer)
})
</script>

<style scoped>
.page-head { margin-bottom: 16px; }
.host-name { font-size: 18px; font-weight: 600; margin-right: 10px; }
.status-tag { vertical-align: 2px; }
.tag-icon { vertical-align: -2px; margin-right: 2px; }
.info { margin-bottom: 8px; }
.tabs { background: #fff; }
.tip { margin-bottom: 12px; }
.toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.hint { font-size: 12px; color: #666; }
.section-title { margin: 20px 0 10px; font-weight: 600; }
.note { font-size: 12px; color: #666; margin-top: 8px; }
</style>
