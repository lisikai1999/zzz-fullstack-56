<template>
  <div class="privacy-page">
    <el-page-header @back="$router.push('/sources')" title="返回">
      <template #content>隐私风险分析 - 数据源 #{{ sourceId }}</template>
    </el-page-header>

    <el-card class="config-card">
      <template #header>分析配置</template>
      <el-form :model="config" label-width="120px">
        <el-form-item label="表名">
          <el-select v-model="config.table_name">
            <el-option v-for="t in tables" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="准标识符">
          <div v-for="(qi, idx) in config.quasi_identifiers" :key="idx" class="qi-row">
            <el-input v-model="qi.column" placeholder="字段名" style="width:150px" />
            <el-select v-model="qi.type" style="width:140px;margin-left:8px">
              <el-option label="年龄" value="age" />
              <el-option label="邮编" value="zipcode" />
              <el-option label="性别" value="gender" />
              <el-option label="日期" value="date" />
              <el-option label="收入" value="income" />
              <el-option label="学历" value="education" />
              <el-option label="地区" value="region" />
              <el-option label="国籍" value="nationality" />
            </el-select>
            <el-button link type="danger" @click="config.quasi_identifiers.splice(idx, 1)" style="margin-left:8px">删除</el-button>
          </div>
          <el-button size="small" @click="config.quasi_identifiers.push({column:'',type:'age'})">+ 添加</el-button>
        </el-form-item>
        <el-form-item label="敏感属性列">
          <el-input v-model="config.sensitive_column" placeholder="可选，用于L-多样性" />
        </el-form-item>
        <el-form-item label="目标 K 值">
          <el-input-number v-model="config.target_k" :min="2" :max="100" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="analyze" :loading="analyzing">分析隐私风险</el-button>
          <el-button type="success" @click="applyKAnonymity" :loading="applying">应用 K-匿名</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Metrics Cards -->
    <el-row :gutter="16" v-if="report" class="report-row">
      <el-col :span="8">
        <el-card shadow="hover">
          <template #header>K-匿名</template>
          <div class="metric">
            <div class="metric-value" :class="report.k_anonymity >= config.target_k ? 'good' : 'bad'">
              K = {{ report.k_anonymity }}
            </div>
            <div class="metric-label">最小等价类大小</div>
            <div class="metric-detail">
              等价类数: {{ report.report_data?.k_anonymity?.equivalence_classes || '-' }}
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover">
          <template #header>L-多样性</template>
          <div class="metric">
            <div class="metric-value" :class="report.l_diversity >= 2 ? 'good' : 'bad'">
              L = {{ report.l_diversity }}
            </div>
            <div class="metric-label">最小敏感属性种类</div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover">
          <template #header>重标识风险</template>
          <div class="metric">
            <div class="metric-value" :class="report.reidentification_risk <= 0.05 ? 'good' : 'bad'">
              {{ (report.reidentification_risk * 100).toFixed(2) }}%
            </div>
            <div class="metric-label">最大重标识概率</div>
            <div class="metric-detail">
              高风险记录: {{ report.report_data?.reidentification_risk?.records_at_risk || 0 }} 条
              ({{ report.report_data?.reidentification_risk?.pct_at_risk || 0 }}%)
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Charts -->
    <el-row :gutter="16" v-if="report" class="chart-row">
      <el-col :span="12">
        <el-card>
          <template #header>隐私指标仪表盘</template>
          <div ref="gaugeChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>等价类大小分布</template>
          <div ref="barChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- K-Anonymity Result -->
    <el-card v-if="kAnonResult" class="kanon-card">
      <template #header>K-匿名处理结果</template>
      <el-descriptions :column="3" border>
        <el-descriptions-item label="达到 K 值">{{ kAnonResult.k_achieved }}</el-descriptions-item>
        <el-descriptions-item label="泛化级别">{{ JSON.stringify(kAnonResult.generalization_levels) }}</el-descriptions-item>
        <el-descriptions-item label="抑制记录数">{{ kAnonResult.suppressed_records }}</el-descriptions-item>
      </el-descriptions>
      <h4 style="margin-top:12px">数据预览 (泛化后)</h4>
      <el-table :data="kAnonResult.preview" size="small" max-height="300" stripe>
        <el-table-column v-for="col in kAnonCols" :key="col" :prop="col" :label="col" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { sourcesApi, privacyApi } from '../api/index.js'

const route = useRoute()
const sourceId = ref(parseInt(route.params.sourceId))
const tables = ref([])
const analyzing = ref(false)
const applying = ref(false)
const report = ref(null)
const kAnonResult = ref(null)

const gaugeChartRef = ref(null)
const barChartRef = ref(null)
let gaugeChart = null
let barChart = null

const config = ref({
  source_id: sourceId.value,
  table_name: '',
  quasi_identifiers: [{ column: '', type: 'age' }],
  sensitive_column: '',
  target_k: 5,
})

const kAnonCols = computed(() => {
  if (!kAnonResult.value?.preview?.length) return []
  return Object.keys(kAnonResult.value.preview[0])
})

function renderGaugeChart() {
  if (!gaugeChartRef.value || !report.value) return
  if (!gaugeChart) gaugeChart = echarts.init(gaugeChartRef.value)

  const risk = report.value.reidentification_risk
  const kNorm = Math.min(report.value.k_anonymity / config.value.target_k, 1)
  const lNorm = Math.min(report.value.l_diversity / 5, 1)

  gaugeChart.setOption({
    series: [
      {
        type: 'gauge',
        center: ['25%', '55%'],
        radius: '70%',
        startAngle: 200,
        endAngle: -20,
        min: 0, max: 1,
        title: { text: 'K-匿名\n达标率', offsetCenter: [0, '70%'], fontSize: 12 },
        detail: { formatter: (v) => `${(v * 100).toFixed(0)}%`, offsetCenter: [0, '40%'], fontSize: 16 },
        data: [{ value: kNorm }],
        axisLine: { lineStyle: { width: 12, color: [[0.3, '#f56c6c'], [0.7, '#e6a23c'], [1, '#67c23a']] } },
        pointer: { length: '60%', width: 4 },
        splitLine: { show: false },
        axisTick: { show: false },
        axisLabel: { show: false },
      },
      {
        type: 'gauge',
        center: ['75%', '55%'],
        radius: '70%',
        startAngle: 200,
        endAngle: -20,
        min: 0, max: 1,
        title: { text: '安全评分', offsetCenter: [0, '70%'], fontSize: 12 },
        detail: { formatter: (v) => `${(v * 100).toFixed(0)}`, offsetCenter: [0, '40%'], fontSize: 16 },
        data: [{ value: Math.max(0, 1 - risk) }],
        axisLine: { lineStyle: { width: 12, color: [[0.3, '#f56c6c'], [0.7, '#e6a23c'], [1, '#67c23a']] } },
        pointer: { length: '60%', width: 4 },
        splitLine: { show: false },
        axisTick: { show: false },
        axisLabel: { show: false },
      }
    ]
  })
}

function renderBarChart() {
  if (!barChartRef.value || !report.value) return
  if (!barChart) barChart = echarts.init(barChartRef.value)

  const dist = report.value.report_data?.k_anonymity?.size_distribution || {}
  const sizes = Object.keys(dist).map(Number).sort((a, b) => a - b)
  const counts = sizes.map(s => dist[s] || dist[String(s)] || 0)

  barChart.setOption({
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: sizes.map(s => `size=${s}`), name: '等价类大小', axisLabel: { fontSize: 11 } },
    yAxis: { type: 'value', name: '类数' },
    series: [{
      type: 'bar',
      data: counts,
      itemStyle: {
        color: (params) => {
          const sz = sizes[params.dataIndex]
          if (sz < config.value.target_k) return '#f56c6c'
          if (sz < config.value.target_k * 2) return '#e6a23c'
          return '#67c23a'
        }
      },
      label: { show: true, position: 'top', fontSize: 11 },
    }],
    grid: { top: 30, bottom: 40, left: 50, right: 20 },
  })
}

watch(report, async () => {
  await nextTick()
  renderGaugeChart()
  renderBarChart()
})

async function loadTables() {
  try {
    const res = await sourcesApi.tables(sourceId.value)
    tables.value = res.data.tables || []
  } catch (e) { /* ignore */ }
}

async function analyze() {
  analyzing.value = true
  try {
    config.value.source_id = sourceId.value
    const res = await privacyApi.analyze(config.value)
    report.value = res.data
    ElMessage.success('分析完成')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '分析失败')
  } finally { analyzing.value = false }
}

async function applyKAnonymity() {
  applying.value = true
  try {
    config.value.source_id = sourceId.value
    const res = await privacyApi.applyKAnonymity(config.value)
    kAnonResult.value = res.data
    ElMessage.success(`达到 K=${res.data.k_achieved}`)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '处理失败')
  } finally { applying.value = false }
}

onMounted(loadTables)
</script>

<style scoped>
.config-card, .kanon-card { margin-top: 16px; }
.report-row, .chart-row { margin-top: 16px; }
.qi-row { display: flex; align-items: center; margin-bottom: 8px; }
.metric { text-align: center; padding: 12px 0; }
.metric-value { font-size: 32px; font-weight: bold; }
.metric-value.good { color: #67c23a; }
.metric-value.bad { color: #f56c6c; }
.metric-label { color: #909399; margin-top: 4px; }
.metric-detail { color: #606266; font-size: 12px; margin-top: 8px; }
.chart-container { width: 100%; height: 280px; }
</style>
