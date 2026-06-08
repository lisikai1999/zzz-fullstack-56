<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <h1>数据脱敏与合成平台</h1>
      <el-menu mode="horizontal" :router="true" :default-active="activeMenu" :ellipsis="false">
        <el-menu-item index="/sources">数据源管理</el-menu-item>
        <el-menu-item v-if="sourceId" :index="`/scan/${sourceId}`">敏感扫描</el-menu-item>
        <el-menu-item v-if="sourceId" :index="`/masking/${sourceId}`">脱敏配置</el-menu-item>
        <el-menu-item v-if="sourceId" :index="`/privacy/${sourceId}`">隐私分析</el-menu-item>
        <el-menu-item v-if="sourceId" :index="`/synthetic/${sourceId}`">合成数据</el-menu-item>
      </el-menu>
    </el-header>
    <el-main>
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const sourceId = computed(() => route.params.sourceId || null)
const activeMenu = computed(() => route.path)
</script>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; }
.app-container { min-height: 100vh; }
.app-header { display: flex; align-items: center; gap: 24px; background: #fff; border-bottom: 1px solid #e4e7ed; padding: 0 24px; }
.app-header h1 { font-size: 18px; white-space: nowrap; color: #303133; }
.el-main { padding: 24px; max-width: 1400px; margin: 0 auto; }
</style>
