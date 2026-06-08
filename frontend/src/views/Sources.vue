<template>
  <div class="sources-page">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>数据源列表</span>
          <el-button type="primary" @click="showAddDialog = true">添加数据源</el-button>
        </div>
      </template>

      <el-table :data="sources" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="名称" />
        <el-table-column prop="description" label="描述" />
        <el-table-column prop="connection_string" label="连接路径" />
        <el-table-column label="操作" width="400">
          <template #default="{ row }">
            <el-button size="small" @click="$router.push(`/scan/${row.id}`)">敏感扫描</el-button>
            <el-button size="small" type="warning" @click="$router.push(`/masking/${row.id}`)">脱敏配置</el-button>
            <el-button size="small" type="success" @click="$router.push(`/privacy/${row.id}`)">隐私分析</el-button>
            <el-button size="small" type="primary" @click="$router.push(`/synthetic/${row.id}`)">合成数据</el-button>
            <el-button size="small" type="danger" @click="deleteSource(row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="showAddDialog" title="添加数据源" width="500px">
      <el-form :model="newSource" label-width="100px">
        <el-form-item label="名称">
          <el-input v-model="newSource.name" placeholder="如: 用户数据库" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="newSource.description" placeholder="可选描述" />
        </el-form-item>
        <el-form-item label="SQLite路径">
          <el-input v-model="newSource.connection_string" placeholder="如: /path/to/database.db" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAddDialog = false">取消</el-button>
        <el-button type="primary" @click="addSource">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { sourcesApi } from '../api/index.js'

const sources = ref([])
const loading = ref(false)
const showAddDialog = ref(false)
const newSource = ref({ name: '', description: '', connection_string: '' })

async function loadSources() {
  loading.value = true
  try {
    const res = await sourcesApi.list()
    sources.value = res.data
  } catch (e) {
    ElMessage.error('加载数据源失败')
  } finally {
    loading.value = false
  }
}

async function addSource() {
  try {
    await sourcesApi.create(newSource.value)
    ElMessage.success('添加成功')
    showAddDialog.value = false
    newSource.value = { name: '', description: '', connection_string: '' }
    loadSources()
  } catch (e) {
    ElMessage.error('添加失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function deleteSource(id) {
  try {
    await sourcesApi.delete(id)
    ElMessage.success('删除成功')
    loadSources()
  } catch (e) {
    ElMessage.error('删除失败')
  }
}

onMounted(loadSources)
</script>

<style scoped>
.card-header { display: flex; justify-content: space-between; align-items: center; }
</style>
