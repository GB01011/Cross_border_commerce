<template>
  <el-container style="min-height: 100vh">
    <el-aside width="220px" style="background: #1f2937; color: #fff">
      <div style="padding: 16px; font-weight: 700">跨境运营中台</div>
      <el-menu
        background-color="#1f2937"
        text-color="#d1d5db"
        active-text-color="#f59e0b"
        router
      >
        <el-menu-item index="/">仪表盘</el-menu-item>
        <el-menu-item index="/product">私密产品库</el-menu-item>
        <el-menu-item index="/intelligence">竞品情报分析室</el-menu-item>
        <el-menu-item index="/agent">AI智能体工作流</el-menu-item>
        <el-menu-item index="/settings">模型与系统设置</el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header
        style="border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between"
      >
        <span>第2批商品业务版本</span>
        <el-button text type="danger" @click="logout">退出登录</el-button>
      </el-header>
      <el-main>
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()

function logout() {
  localStorage.removeItem('cb_token')
  router.push('/login')
}
</script>
