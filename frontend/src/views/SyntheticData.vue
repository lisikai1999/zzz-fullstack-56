<template>
  <div class="synthetic-page">
    <el-page-header @back="$router.push('/sources')" title="返回">
      <template #content>合成数据生成 - 数据源 #{{ sourceId }}</template>
    </el-page-header>

    <el-card class="config-card">
      <template #header>生成配置</template>
      <el-form :model="config" label-width="120px">
        <el-form-item label="表名">
          <el-select v-model="config.table_name">
            <el-option v-for="t in tables" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="生成行数">
          <el-input-number v-model="config.row_count" :min="10" :max="100000" :step="100" />
        </el-form-item>
        <el-form-item label="随机种子">
          <el-input-number v-model="config.seed" :min="1" />
        </el-form-item>
        <el-form-item label="业务约束">
          <div v-for="(c, idx) in config.constraints" :key="idx" class="constraint-row">
            <el-select v-model="c.type" style="width:120px">
              <el-option label="时序约束" value="temporal_order" />
              <el-option label="值域约束" value="range" />
              <el-option label="非空约束" value="not_null" />
              <el-option label="唯一约束" value="unique" />
            </el-select>
            <el-input v-model="c.column" placeholder="字段" style="width:100px;margin-left:8px" v-if="c.type !== 'temporal_order'" />
            <el-input v-model="c.before" placeholder="早字段" style="width:100px;margin-left:8px" v-if="c.type === 'temporal_order'" />
            <el-input v-model="c.after" placeholder="晚字段" style="width:100px;margin-left:8px" v-if="c.type === 'temporal_order'" />
            <el-button link type="danger" @click="config.constraints.splice(idx, 1)" style="margin-left:8px">删除</el-button>
          </div>
          <el-button size="small" @click="config.constraints.push({type:'temporal_order', before:'', after:''})">+ 添加约束</el-button>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="generate" :loading="generating">生成合成数据</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Data Preview -->
    <el-card v-if="result" class="result-card">
      <template #header>合成数据预览 ({{ result.row_count }} 行)</template>
      <el-table :data="result.preview" size="small" max-height="260" stripe>
        <el-table-column v-for="col in resultCols" :key="col" :prop="col" :label="col" min-width="120" />
      </el-table>
    </el-card>

    <!-- Statistics Table -->
    <el-card v-if="result" class="stats-card">
      <template #header>分布统计对比</template>
      <el-table :data="distributionData" size="small" stripe>
        <el-table-column prop="column" label="字段" width="120" />
        <el-table-column prop="type" label="类型" width="80" />
        <el-table-column label="原始均值" width="110">
          <template #default="{ row }">{{ row.orig_mean ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="合成均值" width="110">
          <template #default="{ row }">{{ row.syn_mean ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="原始标准差" width="110">
          <template #default="{ row }">{{ row.orig_std ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="合成标准差" width="110">
          <template #default="{ row }">{{ row.syn_std ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="KS统计量" width="100">
          <template #default="{ row }">
            <span :style="{ color: row.ks_stat < 0.15 ? '#67c23a' : row.ks_stat < 0.3 ? '#e6a23c' : '#f56c6c', fontWeight:'bold' }">
              {{ row.ks_stat ?? '-' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="质量" width="80">
          <template #default="{ row }">
            <el-tag :type="row.quality_tag" size="small">{{ row.quality_label }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- Distribution Charts -->
    <el-row :gutter="16" v-if="result" class="chart-row">
      <el-col :span="12">
        <el-card>
          <template #header>数值列分布对比</template>
          <div ref="numericChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>分类列频率对比</template>
          <div ref="categoricalChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Correlation Heatmap -->
    <el-row :gutter="16" v-if="correlationData" class="chart-row">
      <el-col :span="12">
        <el-card>
          <template #header>原始数据相关性</template>
          <div ref="origCorrRef" class="chart-container"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>合成数据相关性</template>
          <div ref="synCorrRef" class="chart-container"></div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { sourcesApi, syntheticApi } from '../api/index.js'

const route = useRoute()
const sourceId = ref(parseInt(route.params.sourceId))
const tables = ref([])
const generating = ref(false)
const result = ref(null)

const numericChartRef = ref(null)
const categoricalChartRef = ref(null)
const origCorrRef = ref(null)
const synCorrRef = ref(null)

let numericChart = null
let categoricalChart = null
let origCorrChart = null
let synCorrChart = null

const config = ref({
  source_id: sourceId.value,
  table_name: '',
  row_count: 1000,
  seed: 42,
  constraints: [],
})

const resultCols = computed(() => {
  if (!result.value?.preview?.length) return []
  return Object.keys(result.value.preview[0])
})

const distributionData = computed(() => {
  if (!result.value?.statistics) return []
  const items = []
  for (const [col, data] of Object.entries(result.value.statistics)) {
    if (col.startsWith('_')) continue
    const item = { column: col, type: data.type || 'unknown' }
    if (data.type === 'numeric') {
      item.orig_mean = data.original?.mean?.toFixed(2)
      item.syn_mean = data.synthetic?.mean?.toFixed(2)
      item.orig_std = data.original?.std?.toFixed(2)
      item.syn_std = data.synthetic?.std?.toFixed(2)
      item.ks_stat = data.ks_statistic?.toFixed(4)
      if (data.ks_statistic < 0.1) { item.quality_tag = 'success'; item.quality_label = '优秀' }
      else if (data.ks_statistic < 0.2) { item.quality_tag = 'warning'; item.quality_label = '良好' }
      else { item.quality_tag = 'danger'; item.quality_label = '较差' }
    } else {
      item.quality_tag = 'info'
      item.quality_label = '分类型'
    }
    items.push(item)
  }
  return items
})

const correlationData = computed(() => {
  return result.value?.statistics?._correlation || null
})

function renderNumericChart() {
  if (!numericChartRef.value || !result.value?.statistics) return
  if (!numericChart) numericChart = echarts.init(numericChartRef.value)

  const stats = result.value.statistics
  const numericCols = Object.entries(stats)
    .filter(([k, v]) => !k.startsWith('_') && v.type === 'numeric')
    .slice(0, 6)

  if (numericCols.length === 0) {
    numericChart.setOption({ title: { text: '无数值列', left: 'center', top: 'middle' } })
    return
  }

  const categories = numericCols.map(([k]) => k)
  const origMeans = numericCols.map(([, v]) => v.original?.mean || 0)
  const synMeans = numericCols.map(([, v]) => v.synthetic?.mean || 0)

  numericChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['原始均值', '合成均值'], top: 0 },
    xAxis: { type: 'category', data: categories, axisLabel: { fontSize: 11, rotate: 15 } },
    yAxis: { type: 'value' },
    series: [
      { name: '原始均值', type: 'bar', data: origMeans, itemStyle: { color: '#409eff' } },
      { name: '合成均值', type: 'bar', data: synMeans, itemStyle: { color: '#67c23a' } },
    ],
    grid: { top: 40, bottom: 40, left: 60, right: 20 },
  })
}

function renderCategoricalChart() {
  if (!categoricalChartRef.value || !result.value?.statistics) return
  if (!categoricalChart) categoricalChart = echarts.init(categoricalChartRef.value)

  const stats = result.value.statistics
  const catCol = Object.entries(stats).find(([k, v]) => !k.startsWith('_') && v.type === 'categorical')

  if (!catCol) {
    categoricalChart.setOption({ title: { text: '无分类列', left: 'center', top: 'middle' } })
    return
  }

  const [colName, colData] = catCol
  const origDist = colData.original_distribution || {}
  const synDist = colData.synthetic_distribution || {}
  const allKeys = [...new Set([...Object.keys(origDist), ...Object.keys(synDist)])].slice(0, 10)

  categoricalChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['原始频率', '合成频率'], top: 0 },
    title: { text: colName, left: 'center', top: 20, textStyle: { fontSize: 13 } },
    xAxis: { type: 'category', data: allKeys, axisLabel: { fontSize: 10, rotate: 20 } },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => `${(v*100).toFixed(0)}%` } },
    series: [
      { name: '原始频率', type: 'bar', data: allKeys.map(k => origDist[k] || 0), itemStyle: { color: '#409eff' } },
      { name: '合成频率', type: 'bar', data: allKeys.map(k => synDist[k] || 0), itemStyle: { color: '#67c23a' } },
    ],
    grid: { top: 60, bottom: 40, left: 60, right: 20 },
  })
}

function renderCorrHeatmap(container, corrData, chartRef) {
  if (!container) return null
  const chart = chartRef || echarts.init(container)

  if (!corrData) {
    chart.setOption({ title: { text: '无相关性数据', left: 'center', top: 'middle' } })
    return chart
  }

  const cols = Object.keys(corrData)
  const data = []
  let min = -1, max = 1

  cols.forEach((row, i) => {
    cols.forEach((col, j) => {
      const val = corrData[row]?.[col] ?? 0
      data.push([j, i, parseFloat(val.toFixed(3))])
    })
  })

  chart.setOption({
    tooltip: { formatter: (p) => `${cols[p.value[1]]} × ${cols[p.value[0]]}: ${p.value[2]}` },
    xAxis: { type: 'category', data: cols, axisLabel: { fontSize: 10, rotate: 30 } },
    yAxis: { type: 'category', data: cols, axisLabel: { fontSize: 10 } },
    visualMap: { min: -1, max: 1, calculable: true, orient: 'vertical', right: 0, top: 'center',
      inRange: { color: ['#313695', '#4575b4', '#74add1', '#abd9e9', '#fee090', '#fdae61', '#f46d43', '#d73027'] },
      textStyle: { fontSize: 10 } },
    series: [{ type: 'heatmap', data, label: { show: cols.length <= 5, fontSize: 10 } }],
    grid: { top: 10, bottom: 60, left: 60, right: 80 },
  })
  return chart
}

watch(result, async () => {
  await nextTick()
  renderNumericChart()
  renderCategoricalChart()
  if (correlationData.value) {
    origCorrChart = renderCorrHeatmap(origCorrRef.value, correlationData.value.original, origCorrChart)
    synCorrChart = renderCorrHeatmap(synCorrRef.value, correlationData.value.synthetic, synCorrChart)
  }
})

async function loadTables() {
  try {
    const res = await sourcesApi.tables(sourceId.value)
    tables.value = res.data.tables || []
  } catch (e) { /* ignore */ }
}

async function generate() {
  generating.value = true
  try {
    config.value.source_id = sourceId.value
    const res = await syntheticApi.generate(config.value)
    result.value = res.data
    ElMessage.success(`生成完成，共 ${res.data.row_count} 行合成数据`)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '生成失败')
  } finally { generating.value = false }
}

onMounted(loadTables)
</script>

<style scoped>
.config-card, .result-card, .stats-card { margin-top: 16px; }
.chart-row { margin-top: 16px; }
.constraint-row { display: flex; align-items: center; margin-bottom: 8px; }
.chart-container { width: 100%; height: 300px; }
</style>
