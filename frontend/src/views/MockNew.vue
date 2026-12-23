<template>
  <div class="mock-page tool-page stack">
    <div class="tool-hero">
      <div class="tool-hero__main">
        <div class="tool-hero__icon">
          <el-icon :size="24"><Document /></el-icon>
        </div>
        <div class="tool-hero__text">
          <span class="tool-hero__eyebrow">Mock 规则</span>
          <h1 class="tool-hero__title">Mock 服务规则</h1>
          <p class="tool-hero__subtitle">集中管理接口替身、命中统计和从抓包流量生成的响应规则。</p>
        </div>
      </div>
      <div class="tool-hero__actions">
          <el-button 
            type="primary" 
            @click="showCreateDialog = true"
            class="create-btn"
          >
            <el-icon><Plus /></el-icon>
            新建规则
          </el-button>
          <el-button 
            @click="showCurlImportDialog = true"
            class="import-btn"
          >
            <el-icon><Upload /></el-icon>
            cURL 导入
          </el-button>
          <el-button 
            @click="refreshRules"
            class="refresh-btn"
          >
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="metric-strip">
      <div class="metric-tile">
        <div class="metric-tile__icon">
          <el-icon><Document /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ stats.total }}</div>
          <div class="metric-tile__label">总规则数</div>
        </div>
      </div>
      
      <div class="metric-tile">
        <div class="metric-tile__icon success">
          <el-icon><Check /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ stats.enabled }}</div>
          <div class="metric-tile__label">启用规则</div>
        </div>
      </div>
      
      <div class="metric-tile">
        <div class="metric-tile__icon warning">
          <el-icon><Close /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ stats.disabled }}</div>
          <div class="metric-tile__label">禁用规则</div>
        </div>
      </div>
      
      <div class="metric-tile">
        <div class="metric-tile__icon info">
          <el-icon><TrendCharts /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ totalHits }}</div>
          <div class="metric-tile__label">总命中数</div>
        </div>
      </div>
    </div>

    <!-- 筛选和操作栏 -->
    <div class="filter-bar toolbar-panel">
      <div class="filter-left toolbar-panel__group">
        <el-input
          v-model="searchKeyword"
          placeholder="搜索规则名称、URL..."
          class="search-input"
          clearable
          @input="handleSearch"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
        
        <el-select v-model="filterMethod" placeholder="请求方法" clearable class="method-select" @change="handleFilterChange">
          <el-option label="GET" value="GET" />
          <el-option label="POST" value="POST" />
          <el-option label="PUT" value="PUT" />
          <el-option label="DELETE" value="DELETE" />
          <el-option label="PATCH" value="PATCH" />
        </el-select>
        
        <el-select v-model="filterEnabled" placeholder="状态" clearable class="status-select" @change="handleFilterChange">
          <el-option label="启用" :value="true" />
          <el-option label="禁用" :value="false" />
        </el-select>
        
        <el-select v-model="filterSource" placeholder="来源" clearable class="source-select" @change="handleFilterChange">
          <el-option label="手动创建" value="manual" />
          <el-option label="监控保存" value="monitor" />
          <el-option label="cURL 导入" value="curl" />
          <el-option label="AI 生成" value="ai" />
        </el-select>
      </div>
      
      <div class="filter-right toolbar-panel__group">
        <el-button 
          v-if="selectedRules.length > 0"
          type="success"
          @click="batchEnable"
          class="batch-btn"
        >
          <el-icon><Check /></el-icon>
          批量启用 ({{ selectedRules.length }})
        </el-button>
        <el-button 
          v-if="selectedRules.length > 0"
          type="warning"
          @click="batchDisable"
          class="batch-btn"
        >
          <el-icon><Close /></el-icon>
          批量禁用 ({{ selectedRules.length }})
        </el-button>
        <el-button 
          v-if="selectedRules.length > 0"
          type="danger"
          @click="batchDelete"
          class="batch-btn"
        >
          <el-icon><Delete /></el-icon>
          批量删除 ({{ selectedRules.length }})
        </el-button>
      </div>
    </div>

    <!-- 规则列表 -->
    <el-alert
      v-if="rulesLoadError"
      title="后端服务不可用，无法获取 Mock 规则"
      type="error"
      show-icon
      :closable="false"
      class="page-error-alert"
    >
      <template #default>
        <div class="page-error-alert__content">
          <span>{{ rulesLoadError }}</span>
          <div class="page-error-alert__actions">
            <el-button size="small" type="primary" @click="refreshRules">
              <el-icon><Refresh /></el-icon>
              重试
            </el-button>
            <el-button size="small" @click="openSettings">
              打开系统设置
            </el-button>
          </div>
        </div>
      </template>
    </el-alert>

    <div class="rules-table-container surface-panel">
      <div class="surface-panel__header">
        <h2 class="surface-panel__title">规则列表</h2>
        <span class="surface-panel__meta">{{ pagination.total }} 条规则</span>
      </div>
      <el-table 
        :data="rules" 
        v-loading="loading"
        @selection-change="handleSelectionChange"
        class="rules-table"
        stripe
        :flexible="true"
        :empty-text="rulesLoadError ? '获取失败，请重试或打开系统设置' : '暂无规则'"
      >
        <template #empty>
          <div class="table-empty-action">
            <span>{{ rulesLoadError ? '获取失败，请重试或打开系统设置' : '暂无规则' }}</span>
            <div class="empty-state-actions">
              <template v-if="rulesLoadError">
                <el-button size="small" type="primary" @click="refreshRules">
                  <el-icon><Refresh /></el-icon>
                  重试
                </el-button>
                <el-button size="small" @click="openSettings">
                  打开系统设置
                </el-button>
              </template>
              <template v-else>
                <el-button size="small" type="primary" @click="showCreateDialog = true">
                  <el-icon><Plus /></el-icon>
                  新建规则
                </el-button>
                <el-button size="small" @click="showCurlImportDialog = true">
                  <el-icon><Upload /></el-icon>
                  cURL 导入
                </el-button>
              </template>
            </div>
          </div>
        </template>
        <el-table-column type="selection" width="50" fixed="left" />
        
        <el-table-column label="规则名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="rule-name">
              <el-tooltip :content="row.name" placement="top">
                <div class="name-text text-ellipsis">{{ row.name }}</div>
              </el-tooltip>
              <el-tooltip :content="row.description" placement="top" v-if="row.description">
                <div class="description-text text-ellipsis">{{ row.description }}</div>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
        
        <el-table-column label="请求" min-width="300" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="request-info">
              <span class="method-tag" :class="row.method.toLowerCase()">
                {{ row.method }}
              </span>
              <el-tooltip :content="row.url_pattern" placement="top">
                <span class="url-pattern text-ellipsis">{{ row.url_pattern }}</span>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
        
        <el-table-column label="响应" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.mock_response_status)" size="small">
              {{ row.mock_response_status }}
            </el-tag>
          </template>
        </el-table-column>
        
        <el-table-column label="来源" width="85" align="center">
          <template #default="{ row }">
            <el-tag :type="getSourceType(row.source)" size="small">
              {{ getSourceLabel(row.source) }}
            </el-tag>
          </template>
        </el-table-column>
        
        <el-table-column label="状态" width="70" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="Boolean(row.is_enabled)"
              :aria-label="`${row.is_enabled ? '禁用' : '启用'}规则 ${row.name}`"
              @change="(value: string | number | boolean) => toggleRuleStatus(row, Boolean(value))"
              :loading="row.statusLoading"
              size="small"
            />
          </template>
        </el-table-column>
        
        <el-table-column label="命中" width="70" align="center">
          <template #default="{ row }">
            <span class="hit-count">{{ row.hit_count || 0 }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="操作" width="132" fixed="right" align="center">
          <template #default="{ row }">
            <div class="action-buttons">
              <el-button 
                type="primary"
                plain
                size="small" 
                @click="editRule(row)"
              >
                <el-icon><Edit /></el-icon>
                编辑
              </el-button>
              <el-dropdown
                trigger="click"
                @command="(command: string) => handleRuleMoreCommand(command, row)"
              >
                <el-button size="small" circle class="more-action-btn" aria-label="更多操作" title="更多操作">
                  <el-icon><MoreFilled /></el-icon>
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="ai">
                      <el-icon><MagicStick /></el-icon>
                      AI 生成
                    </el-dropdown-item>
                    <el-dropdown-item command="duplicate">
                      <el-icon><CopyDocument /></el-icon>
                      复制规则
                    </el-dropdown-item>
                    <el-dropdown-item command="delete" divided class="danger-menu-item">
                      <el-icon><Delete /></el-icon>
                      删除
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
        </el-table-column>
      </el-table>
      
      <!-- 分页 -->
      <div class="pagination-container">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.size"
          :page-sizes="[10, 20, 50, 100]"
          :total="pagination.total"
          layout="total, sizes, prev, pager, next, jumper"
          @size-change="handleSizeChange"
          @current-change="handleCurrentChange"
        />
      </div>
    </div>

    <!-- 创建/编辑规则对话框 -->
    <MockRuleDialog
      v-model="showCreateDialog"
      :rule="editingRule"
      @success="handleRuleSuccess"
    />

    <!-- cURL 导入对话框 -->
    <CurlImportDialog
      v-model="showCurlImportDialog"
      @success="handleCurlImportSuccess"
    />

    <!-- AI 生成对话框 -->
    <AIGenerateDialog
      v-model="showAIDialog"
      :rule="currentRule"
      @success="handleAIGenerateSuccess"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, onUnmounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Plus, Refresh, Upload, Search, Check, Close, Delete, Edit, 
  CopyDocument, MagicStick, Document, TrendCharts, MoreFilled
} from '@element-plus/icons-vue'
import MockRuleDialog from '@/components/MockRuleDialog.vue'
import CurlImportDialog from '@/components/CurlImportDialog.vue'
import AIGenerateDialog from '@/components/AIGenerateDialog.vue'
import { mockApi } from '@/utils/mockApi'
import { registerWorkbenchAction } from '@/utils/workbenchActions'

const AI_MOCK_DRAFT_KEY = 'netproxy:pendingMockDraft'
const route = useRoute()
const router = useRouter()

// 响应式数据
const loading = ref(false)
const rules = ref<any[]>([])
const rulesLoadError = ref('')
const selectedRules = ref<any[]>([])
const searchKeyword = ref('')
const filterMethod = ref('')
const filterEnabled = ref<boolean | undefined>(undefined)
const filterSource = ref('')

// 对话框状态
const showCreateDialog = ref(false)
const showCurlImportDialog = ref(false)
const showAIDialog = ref(false)
const editingRule = ref<any | null>(null)
const currentRule = ref<any | null>(null)

// 分页
const pagination = reactive({
  page: 1,
  size: 20,
  total: 0
})

// 统计数据
const stats = reactive({
  total: 0,
  enabled: 0,
  disabled: 0,
  sources: {},
  total_hits: 0
})
let searchTimer: number | null = null
let rulesRequestSeq = 0

// 计算属性 - 优先使用后端返回的total_hits，如果没有则前端计算
const totalHits = computed(() => {
  return stats.total_hits || rules.value.reduce((sum, rule) => sum + (rule.hit_count || 0), 0)
})

const openSettings = () => {
  router.push('/settings')
}

// 方法
const refreshRules = async () => {
  const requestSeq = ++rulesRequestSeq
  loading.value = true
  try {
    const params = {
      page: pagination.page,
      size: pagination.size,
      method: filterMethod.value || undefined,
      enabled: filterEnabled.value,
      source: filterSource.value || undefined,
      search: searchKeyword.value || undefined
    }
    
    // 获取规则列表
    const response = await mockApi.getRules(params)
    
    if (requestSeq !== rulesRequestSeq) return
    selectedRules.value = []
    rulesLoadError.value = ''
    if (response.total > 0 && pagination.page > Math.ceil(response.total / pagination.size)) {
      pagination.page = Math.ceil(response.total / pagination.size)
      return await refreshRules()
    }
    rules.value = (response.data || []).map((rule: any) => ({
      ...rule,
      statusLoading: false
    }))
    
    pagination.total = response.total
    
    // 获取统计数据
    const statsResponse = await mockApi.getStats()
    if (requestSeq !== rulesRequestSeq) return
    Object.assign(stats, statsResponse)
    rulesLoadError.value = ''
    
    // 清空选中状态（可选，根据需求）
    // selectedRules.value = []
    
  } catch (error) {
    if (requestSeq !== rulesRequestSeq) return
    console.error('获取 Mock 规则失败:', error)
    rulesLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与代理配置。'
    ElMessage.error('获取 Mock 规则失败')
  } finally {
    if (requestSeq === rulesRequestSeq) {
      loading.value = false
    }
  }
}

const handleSearch = () => {
  pagination.page = 1
  if (searchTimer) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    refreshRules()
    searchTimer = null
  }, 250)
}

const handleFilterChange = () => {
  pagination.page = 1
  if (searchTimer) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }
  refreshRules()
}

const handleSelectionChange = (selection: any[]) => {
  selectedRules.value = selection
}

const toggleRuleStatus = async (rule: any, target: boolean) => {
  if (rule.statusLoading) return
  const originalStatus = rule.is_enabled
  rule.statusLoading = true
  
  try {
    await mockApi.updateRule(rule.id, { is_enabled: target }, { silentError: true })
    rule.is_enabled = target
    ElMessage.success(`规则${target ? '启用' : '禁用'}成功`)
    
    // 刷新列表以获取最新数据
    await refreshRules()
  } catch (error: any) {
    rule.is_enabled = originalStatus
    ElMessage.error(error?.message || '规则状态切换失败')
  } finally {
    // 由于refreshRules会重新设置rules.value，这里的statusLoading可能已经被重置
    // 但为了防御性编程，还是保留这个finally块
    rule.statusLoading = false
  }
}

const editRule = (rule: any) => {
  // 使用深拷贝避免引用问题
  editingRule.value = JSON.parse(JSON.stringify(rule))
  showCreateDialog.value = true
}

const duplicateRule = (rule: any) => {
  // 使用深拷贝避免引用问题
  const ruleCopy = JSON.parse(JSON.stringify(rule))
  editingRule.value = {
    ...ruleCopy,
    id: undefined,
    name: `${rule.name} - 副本`,
    created_at: undefined,
    updated_at: undefined
  }
  showCreateDialog.value = true
}

const deleteRule = async (rule: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除规则 "${rule.name}" 吗？`,
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    
    await mockApi.deleteRule(rule.id)
    ElMessage.success('删除成功')
    refreshRules()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error('删除失败')
    }
  }
}

const handleRuleMoreCommand = (command: string, rule: any) => {
  if (command === 'ai') {
    showAIGenerateDialog(rule)
    return
  }
  if (command === 'duplicate') {
    duplicateRule(rule)
    return
  }
  if (command === 'delete') {
    deleteRule(rule)
  }
}

const batchEnable = async () => {
  try {
    await mockApi.batchOperation({
      rule_ids: selectedRules.value.map(r => r.id),
      operation: 'enable'
    })
    ElMessage.success('批量启用成功')
    await refreshRules()
  } catch (error) {
    console.error('批量启用失败:', error)
    ElMessage.error('批量启用失败')
  }
}

const batchDisable = async () => {
  try {
    await mockApi.batchOperation({
      rule_ids: selectedRules.value.map(r => r.id),
      operation: 'disable'
    })
    ElMessage.success('批量禁用成功')
    await refreshRules()
  } catch (error) {
    console.error('批量禁用失败:', error)
    ElMessage.error('批量禁用失败')
  }
}

const batchDelete = async () => {
  try {
    await ElMessageBox.confirm(
      `确定要删除选中的 ${selectedRules.value.length} 个规则吗？`,
      '确认批量删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    
    await mockApi.batchOperation({
      rule_ids: selectedRules.value.map(r => r.id),
      operation: 'delete'
    })
    ElMessage.success('批量删除成功')
    await refreshRules()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      console.error('批量删除失败:', error)
      ElMessage.error('批量删除失败')
    }
  }
}

const showAIGenerateDialog = (rule: any) => {
  currentRule.value = rule
  showAIDialog.value = true
}

const handleRuleSuccess = async () => {
  try {
    // 先关闭对话框和清空编辑状态
    showCreateDialog.value = false
    editingRule.value = null
    
    // 然后刷新规则列表
    await refreshRules()
  } catch (error) {
    console.error('刷新规则列表失败:', error)
    ElMessage.error('刷新规则列表失败，请手动刷新')
  }
}

const handleCurlImportSuccess = async () => {
  try {
    showCurlImportDialog.value = false
    await refreshRules()
  } catch (error) {
    console.error('刷新规则列表失败:', error)
    ElMessage.error('刷新规则列表失败，请手动刷新')
  }
}

const handleAIGenerateSuccess = async () => {
  try {
    showAIDialog.value = false
    currentRule.value = null
    await refreshRules()
  } catch (error) {
    console.error('刷新规则列表失败:', error)
    ElMessage.error('刷新规则列表失败，请手动刷新')
  }
}

const handleSizeChange = (size: number) => {
  pagination.size = size
  pagination.page = 1
  refreshRules()
}

const handleCurrentChange = (page: number) => {
  pagination.page = page
  refreshRules()
}

const openMockDraft = (draft: any) => {
  if (!draft || typeof draft !== 'object') return false
  editingRule.value = {
    ...draft,
    id: undefined,
    source: draft.source || 'ai',
    is_enabled: draft.is_enabled ?? false
  }
  showCreateDialog.value = true
  return true
}

const readPendingMockDraftText = () => {
  try {
    return sessionStorage.getItem(AI_MOCK_DRAFT_KEY)
  } catch (error) {
    console.warn('读取 AI Mock 草稿会话存储失败:', error)
    return null
  }
}

const clearPendingMockDraft = () => {
  try {
    sessionStorage.removeItem(AI_MOCK_DRAFT_KEY)
  } catch (error) {
    console.warn('清理 AI Mock 草稿失败:', error)
  }
}

const openPendingMockDraft = () => {
  const raw = readPendingMockDraftText()
  if (!raw) return false

  try {
    const draft = JSON.parse(raw)
    clearPendingMockDraft()
    return openMockDraft(draft)
  } catch (error) {
    console.warn('读取 AI Mock 草稿失败:', error)
    clearPendingMockDraft()
    return false
  }
}

const handleOpenMockDraft = (event: Event) => {
  const detail = (event as CustomEvent).detail
  if (!openMockDraft(detail)) {
    openPendingMockDraft()
  }
}

const handleMockRuleCreated = () => {
  refreshRules()
}

// 辅助函数
const getStatusType = (status: number) => {
  if (status >= 200 && status < 300) return 'success'
  if (status >= 300 && status < 400) return 'warning'
  if (status >= 400) return 'danger'
  return 'info'
}

const getSourceType = (source: string) => {
  const types: Record<string, string> = {
    'manual': 'primary',
    'monitor': 'success',
    'curl': 'warning',
    'ai': 'info'
  }
  return types[source] || 'info'
}

const getSourceLabel = (source: string) => {
  const labels: Record<string, string> = {
    'manual': '手动',
    'monitor': '监控',
    'curl': 'cURL',
    'ai': 'AI'
  }
  return labels[source] || '未知'
}

watch(() => route.query.draft, async (draftFlag) => {
  if (!draftFlag) return
  const opened = openPendingMockDraft()
  if (opened) {
    const query = { ...route.query }
    delete query.draft
    await router.replace({ path: route.path, query })
  }
}, { immediate: true })

watch(showCreateDialog, (visible) => {
  if (!visible) {
    editingRule.value = null
  }
})

// 组件挂载
let unregisterMockDraft: (() => void) | undefined
onMounted(() => {
  unregisterMockDraft = registerWorkbenchAction('mock-draft', openMockDraft)
  refreshRules()
  window.addEventListener('netproxy:open-mock-draft', handleOpenMockDraft)
  window.addEventListener('netproxy:mock-rule-created', handleMockRuleCreated)
})

onUnmounted(() => {
  rulesRequestSeq++
  unregisterMockDraft?.()
  if (searchTimer) {
    window.clearTimeout(searchTimer)
    searchTimer = null
  }
  window.removeEventListener('netproxy:open-mock-draft', handleOpenMockDraft)
  window.removeEventListener('netproxy:mock-rule-created', handleMockRuleCreated)
})
</script>

<style scoped>
.mock-page {
  padding: 0;
  background: transparent;
  min-height: calc(100vh - 96px);
}

/* 页面头部 */
.page-header {
  background: rgba(255, 255, 255, 0.96);
  padding: 18px 20px;
  margin-bottom: 12px;
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
}

.header-content {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-text {
  flex: 1;
}

.page-title {
  font-size: 22px;
  font-weight: 750;
  color: #0f172a;
  margin: 0 0 6px 0;
  letter-spacing: 0;
}

.page-subtitle {
  font-size: 14px;
  color: #6b7280;
  margin: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.create-btn {
  background: #0f6b7e;
  border-color: #0f6b7e;
}

.import-btn {
  background: var(--np-primary-soft);
  border-color: #b8d2ff;
  color: var(--np-primary-strong);
}

/* 统计卡片 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.stat-card {
  background: rgba(255, 255, 255, 0.96);
  padding: 16px;
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.05);
  display: flex;
  align-items: center;
  gap: 16px;
  transition: all 0.18s ease;
}

.stat-card:hover {
  border-color: #cbd5e1;
}

.stat-icon {
  width: 44px;
  height: 44px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  color: white;
}

.stat-icon.total {
  background: #0f6b7e;
}

.stat-icon.success {
  background: #0f8a5f;
}

.stat-icon.warning {
  background: #b7791f;
}

.stat-icon.info {
  background: #2563eb;
}

.stat-content {
  flex: 1;
}

.stat-value {
  font-size: 24px;
  font-weight: 600;
  color: #1f2937;
  margin-bottom: 4px;
}

.stat-label {
  font-size: 14px;
  color: #6b7280;
}

/* 筛选栏 */
.filter-bar {
  background: rgba(255, 255, 255, 0.96);
  padding: 12px 16px;
  margin-bottom: 12px;
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.05);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.filter-left {
  display: flex;
  gap: 12px;
  align-items: center;
  flex: 1;
}

.search-input {
  width: 300px;
}

.method-select,
.status-select,
.source-select {
  width: 120px;
}

.filter-right {
  display: flex;
  gap: 8px;
}

.batch-btn {
  font-size: 12px;
}

/* 规则表格 */
.rules-table-container {
  background: rgba(255, 255, 255, 0.98);
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
  overflow: hidden;
  width: 100%;
}

.rules-table {
  width: 100%;
}

/* 表格自适应优化 */
.rules-table :deep(.el-table__body-wrapper) {
  overflow-x: auto;
}

.rules-table :deep(.el-table__header),
.rules-table :deep(.el-table__body) {
  width: 100% !important;
}

.rule-name {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

/* 通用文本省略样式 */
.text-ellipsis {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.name-text {
  font-weight: 500;
  color: #1f2937;
}

.description-text {
  font-size: 12px;
  color: #6b7280;
}

.request-info {
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  overflow: hidden;
}

/* 复用Monitor页面的method-tag样式 */
.method-tag {
  padding: 3px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
  color: white;
  display: inline-block;
  min-width: 50px;
  text-align: center;
  text-transform: uppercase;
  letter-spacing: 0;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
  flex-shrink: 0;
}

.method-tag.get { 
  background: #f0f9ff;
  color: #0369a1;
  border: 1px solid #0ea5e9;
}
.method-tag.post { 
  background: #fef3c7;
  color: #92400e;
  border: 1px solid #f59e0b;
}
.method-tag.put { 
  background: #ecfeff;
  color: #0e7490;
  border: 1px solid #22d3ee;
}
.method-tag.delete { 
  background: #fef2f2;
  color: #dc2626;
  border: 1px solid #f87171;
}
.method-tag.patch { 
  background: #f0fdf4;
  color: #16a34a;
  border: 1px solid #22c55e;
}
.method-tag.options { 
  background: #eef2ff;
  color: #3730a3;
  border: 1px solid #818cf8;
}
.method-tag.head { 
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #64748b;
}
.method-tag.connect { 
  background: #f8fafc;
  color: #334155;
  border: 1px solid #94a3b8;
}
.method-tag.trace { 
  background: #f0fdfa;
  color: #0f766e;
  border: 1px solid #14b8a6;
}

.url-pattern {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  color: #374151;
  flex: 1;
  min-width: 0;
}

.hit-count {
  font-weight: 500;
  color: #059669;
}

.action-buttons {
  display: flex;
  justify-content: center;
  gap: 8px;
  flex-wrap: nowrap;
  align-items: center;
}

.action-buttons .el-button {
  padding: 5px 10px;
  font-size: 12px;
}

.more-action-btn {
  width: 28px;
  min-height: 28px;
  padding: 0;
}

.danger-menu-item {
  color: #dc2626;
}

/* 分页 */
.pagination-container {
  padding: 16px 24px;
  display: flex;
  justify-content: center;
  border-top: 1px solid #e5e7eb;
}

/* 响应式设计 */
@media (max-width: 1200px) {
  .stats-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
  }
  
  .filter-left {
    flex-wrap: wrap;
  }
  
  .search-input {
    width: 100%;
  }
}

@media (max-width: 768px) {
  .page-header {
    padding: 16px;
  }
  
  .header-content {
    flex-direction: column;
    gap: 16px;
    align-items: stretch;
  }
  
  .header-actions {
    justify-content: center;
  }
  
  .stats-grid {
    grid-template-columns: 1fr;
  }
  
  .action-buttons {
    flex-direction: row;
  }

  .pagination-container {
    justify-content: flex-start;
    overflow-x: auto;
    padding: 10px 12px;
  }

  .pagination-container :deep(.el-pagination) {
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: flex-start;
  }
}
</style>
