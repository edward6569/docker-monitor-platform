<template>
  <div>
    <div class="toolbar">
      <el-select v-model="hostFilter" placeholder="全部主机" clearable style="width: 180px">
        <el-option v-for="g in groups" :key="g.host_id" :label="`${g.host}${g.online ? '' : '（离线）'}`" :value="g.host_id" />
      </el-select>
      <el-radio-group v-model="statusFilter">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="running">运行中</el-radio-button>
        <el-radio-button value="stopped">未运行</el-radio-button>
      </el-radio-group>
      <el-input v-model="keyword" placeholder="按名称或镜像搜索" clearable style="width: 220px" :prefix-icon="Search" />
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="hint" v-if="!user.isAdmin">只读用户可以查看容器和日志，不能启停</span>
    </div>

    <el-table :data="rows" v-loading="loading" border size="small" empty-text="没有符合条件的容器" :row-class-name="rowClass">
      <el-table-column label="主机" width="130">
        <template #default="{ row }">
          <router-link :to="`/hosts/${row.host_id}`" class="host-link">{{ row.host }}</router-link>
          <el-tag v-if="!row.online" size="small" type="info" class="offline-tag">离线</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="name" label="容器" min-width="130" />
      <el-table-column prop="image" label="镜像" min-width="150" show-overflow-tooltip />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <!-- 主机离线时容器的真实状态无从得知，显示"未知"，悬停可看最后一次上报的状态 -->
          <el-tooltip v-if="!row.online" :content="`主机离线，最后一次上报为：${STATUS_LABELS[row.status] || row.status}`" placement="top">
            <el-tag type="info" size="small" effect="plain">未知</el-tag>
          </el-tooltip>
          <el-tag v-else :type="row.status === 'running' ? 'success' : 'info'" size="small">
            <el-icon class="tag-icon"><VideoPlay v-if="row.status === 'running'" /><VideoPause v-else /></el-icon>
            {{ STATUS_LABELS[row.status] || row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="CPU" width="90" align="right">
        <template #default="{ row }">{{ row.online && row.status === 'running' ? formatPercent(row.cpu_percent) : '-' }}</template>
      </el-table-column>
      <el-table-column label="内存" width="100" align="right">
        <template #default="{ row }">{{ row.online && row.status === 'running' ? formatBytes(row.mem_used) : '-' }}</template>
      </el-table-column>
      <el-table-column label="操作" :width="user.isAdmin ? 250 : 90" fixed="right">
        <template #default="{ row }">
          <template v-if="user.isAdmin">
            <!-- 主机离线时无法下发指令，按钮禁用并给出原因 -->
            <el-tooltip :disabled="row.online" content="主机离线，无法操作" placement="top">
              <span class="btns">
                <el-button v-if="row.status !== 'running'" size="small" type="success" plain :disabled="!row.online"
                           :loading="busy[row.key] === 'start'" @click="doAction(row, 'start')">启动</el-button>
                <el-button v-else size="small" type="warning" plain :disabled="!row.online"
                           :loading="busy[row.key] === 'stop'" @click="doAction(row, 'stop')">停止</el-button>
                <el-button size="small" plain :disabled="!row.online || row.status !== 'running'"
                           :loading="busy[row.key] === 'restart'" @click="doAction(row, 'restart')">重启</el-button>
              </span>
            </el-tooltip>
          </template>
          <el-button size="small" link type="primary" :disabled="!row.online" @click="openLogs(row)">日志</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 日志抽屉 -->
    <el-drawer v-model="logVisible" :title="logTitle" size="60%" @closed="stopAuto">
      <div class="log-toolbar">
        <span>最近</span>
        <el-select v-model="tail" style="width: 100px" @change="loadLogs">
          <el-option v-for="n in [100, 200, 500, 1000, 2000]" :key="n" :label="`${n} 行`" :value="n" />
        </el-select>
        <el-button :icon="Refresh" :loading="logLoading" @click="loadLogs">刷新</el-button>
        <el-switch v-model="autoRefresh" active-text="每 3 秒自动刷新" @change="onAutoChange" />
        <span class="hint" v-if="logTruncated">日志过长，仅显示最后 512 KB</span>
      </div>
      <pre ref="logBox" class="log-box" v-loading="logLoading && !logText">{{ logText || '（没有日志）' }}</pre>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import { containerApi } from '@/api'
import { useLiveStore } from '@/stores/live'
import { useUserStore } from '@/stores/user'
import { formatBytes, formatPercent } from '@/utils/format'

const STATUS_LABELS = { running: '运行中', exited: '已停止', paused: '已暂停', restarting: '重启中', created: '已创建', dead: '异常' }
const ACTION_TEXT = { start: '启动', stop: '停止', restart: '重启' }

const route = useRoute()
const user = useUserStore()
const live = useLiveStore()

const loading = ref(true)
const groups = ref([]) // [{ host_id, host, online, containers: [...] }]
const hostFilter = ref(route.query.host ? Number(route.query.host) : null)
const statusFilter = ref('')
const keyword = ref('')
const busy = reactive({}) // 行 key → 正在执行的操作，用于按钮 loading
let unsubscribe = null

async function load() {
  loading.value = true
  try {
    groups.value = await containerApi.list()
  } finally {
    loading.value = false
  }
}

// 展平成表格行；key 用"主机 ID/容器 ID"保证唯一
const rows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return groups.value
    .filter((g) => !hostFilter.value || g.host_id === hostFilter.value)
    .flatMap((g) => g.containers.map((c) => ({ ...c, key: `${g.host_id}/${c.id}`, host_id: g.host_id, host: g.host, online: g.online })))
    .filter((r) => !statusFilter.value || (statusFilter.value === 'running') === (r.online && r.status === 'running'))
    .filter((r) => !kw || r.name.toLowerCase().includes(kw) || (r.image || '').toLowerCase().includes(kw))
})
const rowClass = ({ row }) => (row.online ? '' : 'offline-row')

// 实时推送：Agent 每次上报都带完整容器列表，直接替换该主机的容器；新主机则重新拉列表
function onLive(msg) {
  const g = groups.value.find((x) => x.host_id === msg.host_id)
  if (!g) return load()
  if (msg.type === 'metrics') {
    g.online = true
    if (Array.isArray(msg.containers)) g.containers = msg.containers
  } else if (msg.type === 'host_status') {
    g.online = msg.online
  }
}

async function doAction(row, action) {
  // 停止、重启会中断服务，先确认；启动无副作用，直接执行
  if (action !== 'start') {
    try {
      await ElMessageBox.confirm(`确定要${ACTION_TEXT[action]} ${row.host} 上的容器 ${row.name} 吗？`, `${ACTION_TEXT[action]}容器`, {
        type: 'warning', confirmButtonText: ACTION_TEXT[action], cancelButtonText: '取消',
      })
    } catch {
      return
    }
  }
  busy[row.key] = action
  try {
    const res = await containerApi.action(row.host_id, row.id, action)
    ElMessage.success(`已${ACTION_TEXT[action]} ${row.name}（当前状态：${STATUS_LABELS[res.status] || res.status}）`)
    // 先用返回的状态更新这一行，Agent 随后会立即上报完整信息
    const g = groups.value.find((x) => x.host_id === row.host_id)
    const c = g?.containers.find((x) => x.id === row.id)
    if (c) c.status = res.status
  } catch {
    // 错误提示已由请求拦截器统一弹出（如"容器不存在"、"主机不在线"、超时）
  } finally {
    delete busy[row.key]
  }
}

// ---------- 日志 ----------
const logVisible = ref(false)
const logRow = ref(null)
const logText = ref('')
const logTruncated = ref(false)
const logLoading = ref(false)
const tail = ref(200)
const autoRefresh = ref(false)
const logBox = ref()
let autoTimer = null
const logTitle = computed(() => (logRow.value ? `日志：${logRow.value.host} / ${logRow.value.name}` : '日志'))

function openLogs(row) {
  logRow.value = row
  logText.value = ''
  logVisible.value = true
  loadLogs()
}

async function loadLogs() {
  if (!logRow.value) return
  const box = logBox.value
  // 用户正停留在底部时，刷新后继续保持在底部（跟随最新日志）；往上翻看时不打扰
  const atBottom = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 30
  logLoading.value = true
  try {
    const res = await containerApi.logs(logRow.value.host_id, logRow.value.id, tail.value)
    logText.value = res.logs
    logTruncated.value = res.truncated
    await nextTick()
    if (atBottom && logBox.value) logBox.value.scrollTop = logBox.value.scrollHeight
  } catch {
    stopAuto() // 主机离线等情况下停止自动刷新，避免反复弹错
  } finally {
    logLoading.value = false
  }
}

function onAutoChange(on) {
  clearInterval(autoTimer)
  if (on) autoTimer = setInterval(() => !logLoading.value && loadLogs(), 3000)
}
function stopAuto() {
  autoRefresh.value = false
  clearInterval(autoTimer)
}

onMounted(() => {
  load()
  unsubscribe = live.subscribe(onLive)
})
onBeforeUnmount(() => {
  unsubscribe?.()
  clearInterval(autoTimer)
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.hint { font-size: 12px; color: #666; }
.host-link { color: var(--el-color-primary); text-decoration: none; }
.offline-tag { margin-left: 6px; }
.tag-icon { vertical-align: -2px; margin-right: 2px; }
.btns { display: inline-flex; gap: 6px; margin-right: 8px; }
.btns .el-button + .el-button { margin-left: 0; }
:deep(.offline-row) { color: #999; }
.log-toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.log-box {
  margin: 0; height: calc(100vh - 170px); overflow: auto; background: #1e1e1e; color: #d4d4d4;
  font: 12px/1.6 Consolas, 'Courier New', monospace; padding: 12px; border-radius: 4px; white-space: pre-wrap; word-break: break-all;
}
</style>
