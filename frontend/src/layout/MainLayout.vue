<template>
  <el-container class="layout">
    <el-aside width="200px" class="aside">
      <div class="logo">监控运维平台</div>
      <el-menu :default-active="activeMenu" router background-color="#1f2d3d" text-color="#bfcbd9" active-text-color="#409eff">
        <el-menu-item index="/hosts">主机总览</el-menu-item>
        <el-menu-item index="/containers">容器管理</el-menu-item>
        <el-menu-item index="/alerts">告警</el-menu-item>
        <el-menu-item index="/audit">审计日志</el-menu-item>
        <!-- 用户管理仅管理员可见；后端接口同样校验，前端隐藏只是体验优化 -->
        <el-menu-item v-if="user.isAdmin" index="/users">用户管理</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="page-title">{{ route.meta.title }}</span>
        <div class="header-right">
          <!-- 实时推送连接状态：圆点 + 文字 -->
          <span class="live-status" :title="LIVE_TEXT[live.status]">
            <i class="dot" :class="live.status" />{{ LIVE_TEXT[live.status] }}
          </span>
          <el-dropdown @command="onCommand">
          <span class="user-info">
            {{ user.username }}
            <el-tag size="small" :type="user.isAdmin ? 'danger' : 'info'">{{ ROLE_LABELS[user.role] }}</el-tag>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="password">修改密码</el-dropdown-item>
              <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
          </el-dropdown>
        </div>
      </el-header>
      <el-main><router-view /></el-main>
    </el-container>
    <ChangePasswordDialog v-model="pwdVisible" />
  </el-container>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useLiveStore } from '@/stores/live'
import { ROLE_LABELS } from '@/utils/format'
import ChangePasswordDialog from '@/components/ChangePasswordDialog.vue'

const route = useRoute()
const router = useRouter()
const user = useUserStore()
const live = useLiveStore()
const LIVE_TEXT = { idle: '实时推送未启动', connecting: '实时推送连接中', open: '实时推送已连接', closed: '实时推送已断开，重连中' }
const pwdVisible = ref(false)

// 主机详情页高亮"主机总览"菜单
const activeMenu = computed(() => (route.path.startsWith('/hosts') ? '/hosts' : route.path))

// 进入主界面时核对一次身份；令牌失效会由请求拦截器统一跳回登录页
onMounted(() => {
  user.refresh().catch(() => {})
  live.start() // 登录后整个主界面共用一条实时推送连接
})
onBeforeUnmount(() => live.stop())

function onCommand(cmd) {
  if (cmd === 'password') pwdVisible.value = true
  if (cmd === 'logout') {
    live.stop()
    user.logout()
    router.push('/login')
  }
}
</script>

<style scoped>
.layout { height: 100%; }
.aside { background: #1f2d3d; }
.logo { color: #fff; font-size: 16px; font-weight: bold; text-align: center; line-height: 60px; }
.header { background: #fff; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--el-border-color-light); }
.page-title { font-size: 16px; font-weight: 500; }
.header-right { display: flex; align-items: center; gap: 20px; }
.live-status { font-size: 12px; color: #666; display: flex; align-items: center; gap: 6px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #c2c2c2; display: inline-block; }
.dot.open { background: #0aac23; }
.dot.connecting, .dot.closed { background: #fbb315; }
.user-info { cursor: pointer; display: flex; align-items: center; gap: 6px; outline: none; }
</style>
