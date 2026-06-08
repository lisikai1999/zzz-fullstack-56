<template>
  <div class="scan-page">
    <el-page-header @back="$router.push('/sources')" title="返回">
      <template #content>敏感字段扫描 - 数据源 #{{ sourceId }}</template>
    </el-page-header>

    <el-card class="action-card">
      <el-form inline>
        <el-form-item label="采样行数">
          <el-input-number v-model="sampleSize" :min="50" :max="5000" :step="50" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="runScan" :loading="scanning">开始扫描</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="results.length > 0" class="results-card">
      <template #header>
        <span>扫描结果 (共发现 {{ results.length }} 个敏感字段)</span>
      </template>

      <el-table :data="results" stripe>
        <el-table-column prop="table_name" label="表名" width="150" />
        <el-table-column prop="column_name" label="字段名" width="150" />
        <el-table-column prop="sensitive_type" label="敏感类型" width="120">
          <template #default="{ row }">
            <el-tag :type="typeTagColor(row.sensitive_type)">{{ typeLabel(row.sensitive_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="confidence" label="置信度" width="100">
          <template #default="{ row }">
            <el-progress :percentage="Math.round(row.confidence * 100)" :stroke-width="8" />
          </template>
        </el-table-column>
        <el-table-column prop="sample_values" label="示例值">
          <template #default="{ row }">
            <span class="sample-values">{{ (row.sample_values || []).slice(0, 3).join(', ') }}</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-empty v-else-if="!scanning && scanned" description="未发现敏感字段" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { sourcesApi } from '../api/index.js'

const route = useRoute()
const sourceId = ref(parseInt(route.params.sourceId))
const sampleSize = ref(200)
const results = ref([])
const scanning = ref(false)
const scanned = ref(false)

const typeLabels = { phone: '手机号', id_card: '身份证', bank_card: '银行卡', email: '邮箱', address: '地址' }
const typeColors = { phone: 'primary', id_card: 'danger', bank_card: 'warning', email: 'info', address: 'success' }

function typeLabel(t) { return typeLabels[t] || t }
function typeTagColor(t) { return typeColors[t] || 'info' }

async function runScan() {
  scanning.value = true
  try {
    const res = await sourcesApi.scan(sourceId.value, { source_id: sourceId.value, sample_size: sampleSize.value })
    results.value = res.data
    scanned.value = true
    ElMessage.success(`扫描完成，发现 ${res.data.length} 个敏感字段`)
  } catch (e) {
    ElMessage.error('扫描失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    scanning.value = false
  }
}

async function loadExistingResults() {
  try {
    const res = await sourcesApi.scanResults(sourceId.value)
    results.value = res.data
    if (res.data.length > 0) scanned.value = true
  } catch (e) { /* ignore */ }
}

onMounted(loadExistingResults)
</script>

<style scoped>
.action-card { margin: 16px 0; }
.results-card { margin-top: 16px; }
.sample-values { font-size: 12px; color: #909399; font-family: monospace; }
</style>
