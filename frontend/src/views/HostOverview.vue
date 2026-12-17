<template>
  <div v-loading="loading">
    <!-- 顶部汇总：单个数字用统计卡片，不画图 -->
    <el-row :gutter="16" class="summary">
      <el-col :xs="12" :sm="6"><div class="stat"><div class="stat-label">主机总数</div><div class="stat-value">{{ hosts.length }}</div></div></el-col>
      <el-col :xs="12" :sm="6"><div class="stat"><div class="stat-label">在线</div><div class="stat-value">{{ onlineCount }}</div></div></el-col>
      <el-col :xs="12" :sm="6"><div class="stat"><div class="stat-label">离线</div><div class="stat-value" :class="{ alert: offlineCount > 0 }">{{ offlineCount }}</div></div></el-col>
      <el-col :xs="12" :sm="6"><div class="stat"><div class="stat-label">运行中容器 / 容器总数</div><div class="stat-value">{{ containerStats.running }} / {{ containerStats.total }}</div></div></el-col>
    </el-row>

    <el-empty v-if="!loading && hosts.length === 0" description="还没有主机接入，启动 Agent 后会自动出现在这里" />

    <el-row :gutter="16">
      <el-col v-for="h in hosts" :key="h.id" :xs="24" :sm="12" :lg="8" class="card-col">
        <el-card shadow="hover" class="host-card" :class="{ offline: !h.online }" @click="router.push(`/hosts/${h.id}`)">
          <div class="card-head">
            <div>
              <div class="host-name">{{ h.name }}</div>
              <div class="host-sub">{{ MODE_LABELS[h.mode] || h.mode }} · {{ coresText(h) }} · 内存 {{ formatBytes(h.mem_total) }}</div>
            </div>
            <!-- 状态用 图标 + 文字，不单靠颜色 -->
            <el-tag :type="h.online ? 'success' : 'info'" effect="light" round>
              <el-icon class="tag-icon"><CircleCheckFilled v-if="h.online" /><CircleCloseFilled v-else /></el-icon>
              {{ h.online ? '在线' : '离线' }}
            </el-tag>
          </div>

          <div class="meter" v-for="m in meters(h)" :key="m.label">
            <div class="meter-label">
              <span>{{ m.label }}</span>
              <span class="meter-value">{{ formatPercent(m.value) }}<span v-if="m.sub" class="meter-sub">（{{ m.sub }}）</span></span>
            </div>
            <el-progress :percentage="clamp(m.value)" :color="h.online ? LEVEL_COLORS[usageLevel(m.value)] : '#c2c2c2'" :show-text="false" :stroke-width="8" />
          </div>

          <div class="card-foot">
            <span>容器 {{ runningCount(h) }} / {{ h.container_count }} 运行中</span>
            <span>{{ h.online ? '更新于' : '最后上报' }} {{ timeAgo(h.last_seen, now) }}</span>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { CircleCheckFilled, CircleCloseFilled } from '@element-plus/icons-vue'
import { hostApi } from '@/api'
import { useLiveStore } from '@/stores/live'
import { LEVEL_COLORS, MODE_LABELS, formatBytes, formatPercent, timeAgo, usageLevel } from '@/utils/format'

const router = useRouter()
const live = useLiveStore()
const loading = ref(true)
const hosts = ref([])
const now = ref(Date.now())
let timer = null
let unsubscribe = null

async function load() {
  try {
    // 按主机名排序（host-1、host-2、host-3），比按注册顺序更直观
    hosts.value = (await hostApi.list()).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN', { numeric: true }))
  } finally {
    loading.value = false
  }
}

// 实时推送到达时就地更新对应卡片；出现未知主机（新接入）时重新拉一次列表
function onLive(msg) {
  const h = hosts.value.find((x) => x.id === msg.host_id)
  if (!h) {
    load()
    return
  }
  if (msg.type === 'metrics') {
    const m = msg.metrics || {}
    h.online = true
    h.last_seen = msg.ts
    h.latest = { ...h.latest, ts: msg.ts, cpu_percent: m.cpu_percent, mem_percent: m.mem_percent, mem_used: m.mem_used, mem_limit: m.mem_limit, disk_percent: m.disk_percent }
    if (m.cpu_limit_cores) h.cpu_cores = m.cpu_limit_cores
    if (m.mem_limit) h.mem_total = m.mem_limit
    if (Array.isArray(msg.containers)) {
      h.containers = msg.containers
      h.container_count = msg.containers.length
    }
  } else if (msg.type === 'host_status') {
    h.online = msg.online
    if (msg.last_seen) h.last_seen = msg.last_seen
  }
}

// 卡片上的指标条：容器模式的主机没有磁盘数据，不显示磁盘
function meters(h) {
  const l = h.latest || {}
  const list = [
    { label: 'CPU', value: l.cpu_percent },
    { label: '内存', value: l.mem_percent, sub: l.mem_used != null ? `${formatBytes(l.mem_used)} / ${formatBytes(l.mem_limit)}` : '' },
  ]
  if (l.disk_percent != null) list.push({ label: '磁盘', value: l.disk_percent })
  return list
}

const clamp = (v) => Math.max(0, Math.min(100, Number(v) || 0))
const coresText = (h) => (h.cpu_cores ? `${Number(h.cpu_cores)} 核` : '- 核')
// 列表接口只返回容器数量；收到推送后才有每个容器的状态，在那之前按总数显示
const runningCount = (h) => (Array.isArray(h.containers) ? h.containers.filter((c) => c.status === 'running').length : h.container_count)

const onlineCount = computed(() => hosts.value.filter((h) => h.online).length)
const offlineCount = computed(() => hosts.value.length - onlineCount.value)
const containerStats = computed(() => ({
  running: hosts.value.reduce((s, h) => s + (h.online ? runningCount(h) : 0), 0),
  total: hosts.value.reduce((s, h) => s + (h.container_count || 0), 0),
}))

onMounted(() => {
  load()
  unsubscribe = live.subscribe(onLive)
  timer = setInterval(() => (now.value = Date.now()), 1000)
})
onBeforeUnmount(() => {
  unsubscribe?.()
  clearInterval(timer)
})
</script>

<style scoped>
.summary { margin-bottom: 16px; }
.stat { background: #fff; border: 1px solid var(--el-border-color-light); border-radius: 8px; padding: 14px 16px; margin-bottom: 8px; }
.stat-label { font-size: 13px; color: #666; }
.stat-value { font-size: 26px; font-weight: 600; color: #191919; margin-top: 4px; font-variant-numeric: tabular-nums; }
.stat-value.alert { color: #dc3c3d; }
.card-col { margin-bottom: 16px; }
.host-card { cursor: pointer; }
/* 离线卡片只把读数调淡（是"最后一次"的值），状态标签保持清晰 */
.host-card.offline .meter, .host-card.offline .card-foot, .host-card.offline .host-sub { opacity: 0.5; }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 14px; }
.host-name { font-size: 17px; font-weight: 600; }
.host-sub { font-size: 12px; color: #666; margin-top: 4px; }
.tag-icon { vertical-align: -2px; margin-right: 2px; }
.meter { margin-bottom: 10px; }
.meter-label { display: flex; justify-content: space-between; font-size: 13px; color: #666; margin-bottom: 4px; }
.meter-value { color: #191919; font-variant-numeric: tabular-nums; }
.meter-sub { color: #666; font-size: 12px; }
.card-foot { display: flex; justify-content: space-between; font-size: 12px; color: #666; margin-top: 12px; border-top: 1px solid var(--el-border-color-lighter); padding-top: 10px; }
</style>
