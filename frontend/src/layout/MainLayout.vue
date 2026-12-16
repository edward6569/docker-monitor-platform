<template>
  <el-container class="layout">
    <el-aside width="200px" class="aside">
      <div class="logo">监控运维平台</div>
      <el-menu :default-active="activeMenu" router background-color="#1f2d3d" text-color="#bfcbd9" active-text-color="#409eff">
        <el-menu-item index="/hosts">主机总览</el-menu-item>
        <el-menu-item index="/containers">容器管理</el-menu-item>
        <el-menu-item index="/alerts">告警</el-menu-item>
        <el-menu-item index="/audit">审计日志</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span>{{ route.meta.title }}</span>
        <span>
          {{ user.username }}（{{ user.isAdmin ? '管理员' : '只读' }}）
          <el-button link type="primary" @click="onLogout">退出</el-button>
        </span>
      </el-header>
      <el-main><router-view /></el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const user = useUserStore()

// 主机详情页高亮"主机总览"菜单
const activeMenu = computed(() => (route.path.startsWith('/hosts') ? '/hosts' : route.path))

function onLogout() {
  user.logout()
  router.push('/login')
}
</script>

<style scoped>
.layout { height: 100%; }
.aside { background: #1f2d3d; }
.logo { color: #fff; font-size: 16px; font-weight: bold; text-align: center; line-height: 60px; }
.header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #eee; }
</style>
