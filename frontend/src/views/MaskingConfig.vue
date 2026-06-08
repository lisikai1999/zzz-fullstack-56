<template>
  <div class="masking-page">
    <el-page-header @back="$router.push('/sources')" title="返回">
      <template #content>脱敏规则配置 - 数据源 #{{ sourceId }}</template>
    </el-page-header>

    <el-row :gutter="16" class="main-row">
      <el-col :span="12">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>脱敏规则</span>
              <el-button type="primary" size="small" @click="showAddRule = true">添加规则</el-button>
            </div>
          </template>

          <el-table :data="rules" v-loading="loadingRules" stripe size="small">
            <el-table-column prop="table_name" label="表" width="100" />
            <el-table-column prop="column_name" label="字段" width="100" />
            <el-table-column prop="sensitive_type" label="类型" width="80">
              <template #default="{ row }">
                <el-tag size="small">{{ row.sensitive_type }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="method" label="模式" width="80">
              <template #default="{ row }">
                <el-tag :type="row.method === 'reversible' ? 'success' : 'warning'" size="small">
                  {{ row.method === 'reversible' ? '可逆' : '不可逆' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="referential_group" label="一致性组" width="100" />
            <el-table-column label="操作" width="80">
              <template #default="{ row }">
                <el-button size="small" type="danger" link @click="deleteRule(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>

          <div class="actions" v-if="rules.length > 0">
            <el-button type="warning" @click="executeMasking" :loading="executing">执行脱敏</el-button>
          </div>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card>
          <template #header>脱敏前后对比预览</template>

          <el-form inline class="preview-form">
            <el-form-item label="表名">
              <el-select v-model="previewTable" placeholder="选择表">
                <el-option v-for="t in tables" :key="t" :label="t" :value="t" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button @click="loadPreview" :loading="loadingPreview">预览</el-button>
            </el-form-item>
          </el-form>

          <div v-if="preview" class="preview-section">
            <h4>原始数据</h4>
            <el-table :data="preview.original" size="small" max-height="200" stripe>
              <el-table-column v-for="col in previewCols" :key="'o'+col" :prop="col" :label="col" min-width="120" />
            </el-table>

            <h4 style="margin-top:12px">脱敏后数据</h4>
            <el-table :data="preview.masked" size="small" max-height="200" stripe>
              <el-table-column v-for="col in previewCols" :key="'m'+col" :prop="col" :label="col" min-width="120" />
            </el-table>

            <div class="rules-applied">
              <el-tag v-for="r in preview.rules_applied" :key="r" size="small" class="rule-tag">{{ r }}</el-tag>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="showAddRule" title="添加脱敏规则" width="500px">
      <el-form :model="newRule" label-width="100px">
        <el-form-item label="表名">
          <el-select v-model="newRule.table_name">
            <el-option v-for="t in tables" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="字段名">
          <el-input v-model="newRule.column_name" />
        </el-form-item>
        <el-form-item label="敏感类型">
          <el-select v-model="newRule.sensitive_type">
            <el-option label="手机号" value="phone" />
            <el-option label="身份证" value="id_card" />
            <el-option label="银行卡" value="bank_card" />
            <el-option label="邮箱" value="email" />
            <el-option label="地址" value="address" />
          </el-select>
        </el-form-item>
        <el-form-item label="脱敏模式">
          <el-radio-group v-model="newRule.method">
            <el-radio value="irreversible">不可逆</el-radio>
            <el-radio value="reversible">可逆</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="一致性组">
          <el-input v-model="newRule.referential_group" placeholder="同组值映射一致(可选)" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAddRule = false">取消</el-button>
        <el-button type="primary" @click="addRule">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { sourcesApi, maskingApi } from '../api/index.js'

const route = useRoute()
const sourceId = ref(parseInt(route.params.sourceId))
const rules = ref([])
const tables = ref([])
const loadingRules = ref(false)
const showAddRule = ref(false)
const executing = ref(false)
const loadingPreview = ref(false)
const preview = ref(null)
const previewTable = ref('')

const newRule = ref({
  source_id: sourceId.value,
  table_name: '',
  column_name: '',
  sensitive_type: 'phone',
  method: 'irreversible',
  preserve_format: true,
  referential_group: '',
})

const previewCols = computed(() => {
  if (!preview.value || !preview.value.original.length) return []
  return Object.keys(preview.value.original[0])
})

async function loadRules() {
  loadingRules.value = true
  try {
    const res = await maskingApi.listRules(sourceId.value)
    rules.value = res.data
  } catch (e) { /* ignore */ }
  finally { loadingRules.value = false }
}

async function loadTables() {
  try {
    const res = await sourcesApi.tables(sourceId.value)
    tables.value = res.data.tables || []
  } catch (e) { /* ignore */ }
}

async function addRule() {
  try {
    newRule.value.source_id = sourceId.value
    await maskingApi.createRule(newRule.value)
    ElMessage.success('规则添加成功')
    showAddRule.value = false
    loadRules()
  } catch (e) {
    ElMessage.error('添加失败')
  }
}

async function deleteRule(id) {
  await maskingApi.deleteRule(id)
  loadRules()
}

async function loadPreview() {
  if (!previewTable.value) return
  loadingPreview.value = true
  try {
    const res = await maskingApi.preview(sourceId.value, previewTable.value)
    preview.value = res.data
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '预览失败')
  } finally { loadingPreview.value = false }
}

async function executeMasking() {
  executing.value = true
  try {
    const res = await maskingApi.execute({ source_id: sourceId.value })
    ElMessage.success(`脱敏完成！处理 ${res.data.summary.rows_processed} 行`)
  } catch (e) {
    ElMessage.error('执行失败: ' + (e.response?.data?.detail || e.message))
  } finally { executing.value = false }
}

onMounted(() => { loadRules(); loadTables() })
</script>

<style scoped>
.main-row { margin-top: 16px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.actions { margin-top: 16px; text-align: right; }
.preview-form { margin-bottom: 12px; }
.rule-tag { margin: 4px 4px 0 0; }
h4 { font-size: 13px; color: #606266; margin-bottom: 8px; }
</style>
