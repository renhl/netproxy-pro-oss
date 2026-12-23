<template>
  <div class="ai-cases-page tool-page">
    <section class="case-index-shell" aria-labelledby="ai-case-index-title">
      <h1 id="ai-case-index-title" class="visually-hidden">AI 用例库</h1>

      <header class="case-index-intro">
        <div class="case-index-intro__copy">
          <p>生成 → 审核 → 保存 → 运行，让每一步都可控。</p>
          <span>这里管理已保存的用例；AI 助手中的草稿不会自动入库。运行前会确认真实请求的目标。</span>
        </div>
        <div class="case-index-intro__actions">
          <el-button :loading="loading" @click="loadCases">
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
          <el-button v-if="cases.length && selectedIds.length === 0" type="primary" @click="goMonitor">
            <el-icon><Monitor /></el-icon>
            从抓包生成
          </el-button>
        </div>
      </header>

      <dl class="case-result-summary" aria-label="当前筛选结果摘要">
        <div class="case-result-summary__lead">
          <dt>当前结果</dt>
          <dd>{{ caseStats.total }}</dd>
        </div>
        <div>
          <dt>已通过</dt>
          <dd class="is-success">{{ caseStats.passed }}</dd>
        </div>
        <div>
          <dt>未通过</dt>
          <dd class="is-danger">{{ caseStats.failed }}</dd>
        </div>
        <div>
          <dt>待运行</dt>
          <dd>{{ caseStats.ready }}</dd>
        </div>
        <div>
          <dt>来源</dt>
          <dd>{{ caseStats.sources }}</dd>
        </div>
      </dl>

      <el-alert
        v-if="casesLoadError"
        title="后端服务不可用，无法获取 AI 用例"
        type="error"
        show-icon
        :closable="false"
        class="page-error-alert"
      >
        <template #default>
          <div class="page-error-alert__content">
            <span>{{ casesLoadError }}</span>
            <div class="page-error-alert__actions">
              <el-button size="small" type="primary" plain :loading="loading" @click="loadCases">重试</el-button>
              <el-button size="small" @click="openSettings">打开系统设置</el-button>
            </div>
          </div>
        </template>
      </el-alert>

      <div class="case-index-panel">
        <div class="case-desktop-filters" aria-label="用例筛选">
          <el-input
            v-model="filters.keyword"
            placeholder="搜索用例名 / URL"
            clearable
            class="case-search"
            @keyup.enter="loadCases"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-select v-model="filters.status" placeholder="全部状态" clearable class="case-select">
            <el-option label="待运行" value="ready" />
            <el-option label="已通过" value="passed" />
            <el-option label="未通过" value="failed" />
            <el-option label="草稿" value="draft" />
          </el-select>
          <el-select v-model="filters.source_type" placeholder="全部来源" clearable class="case-select">
            <el-option label="抓包流量" value="traffic" />
            <el-option label="单请求" value="request" />
            <el-option label="场景录制" value="scenario" />
          </el-select>
          <el-button :loading="loading" @click="loadCases">应用筛选</el-button>
        </div>

        <details ref="filterDisclosure" class="case-filter-disclosure">
          <summary>
            <span><el-icon><Filter /></el-icon>筛选</span>
            <em v-if="activeFiltersCount">{{ activeFiltersCount }}</em>
          </summary>
          <div class="case-filter-disclosure__body">
            <el-input v-model="filters.keyword" placeholder="搜索用例名 / URL" clearable @keyup.enter="applyFilters">
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-select v-model="filters.status" placeholder="全部状态" clearable>
              <el-option label="待运行" value="ready" />
              <el-option label="已通过" value="passed" />
              <el-option label="未通过" value="failed" />
              <el-option label="草稿" value="draft" />
            </el-select>
            <el-select v-model="filters.source_type" placeholder="全部来源" clearable>
              <el-option label="抓包流量" value="traffic" />
              <el-option label="单请求" value="request" />
              <el-option label="场景录制" value="scenario" />
            </el-select>
            <el-button type="primary" :loading="loading" aria-label="应用筛选" @click="applyFilters">应用筛选</el-button>
          </div>
        </details>

        <div v-if="selectedIds.length" class="case-batch-bar" role="status">
          <span>已选择 <strong>{{ selectedIds.length }}</strong> 条可运行用例</span>
          <div>
            <el-button :disabled="batchRunning" @click="clearSelection">取消选择</el-button>
            <el-button type="primary" :loading="batchRunning" @click="runSelectedCases">
              <el-icon><VideoPlay /></el-icon>
              运行选中（{{ runnableSelectedIds.length }}）
            </el-button>
          </div>
        </div>

        <div class="case-list-heading">
          <div>
            <h2>用例索引</h2>
            <p>{{ cases.length }} 条当前结果 · {{ caseStats.sources }} 种来源</p>
          </div>
          <span v-if="filters.status || filters.source_type || filters.keyword">筛选已启用</span>
        </div>

        <el-table
          ref="caseTable"
          v-loading="loading"
          :data="cases"
          row-key="id"
          height="calc(100dvh - 286px)"
          class="ai-case-table"
          @selection-change="handleSelectionChange"
        >
          <el-table-column type="selection" width="46" :selectable="isCaseRunnable" reserve-selection />
          <el-table-column label="#" width="66">
            <template #default="scope"><span class="case-id">{{ scope.row.id }}</span></template>
          </el-table-column>
          <el-table-column label="用例" min-width="250">
            <template #default="scope">
              <div class="case-name-cell">
                <button type="button" class="case-name-button" @click.stop="openCase(scope.row)">
                  {{ scope.row.name }}
                </button>
                <span>{{ getSourceTypeText(scope.row.source_type) }} · {{ scope.row.category }} · {{ scope.row.priority }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="请求" min-width="330">
            <template #default="scope">
              <div class="request-cell">
                <el-tag size="small" effect="plain">{{ scope.row.method }}</el-tag>
                <span>{{ scope.row.url }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="结果" min-width="270">
            <template #default="scope">
              <div class="case-result-cell">
                <div>
                  <el-tag :type="statusTagType(getDisplayStatus(scope.row))" size="small" effect="light">
                    {{ getCaseStatusText(getDisplayStatus(scope.row)) }}
                  </el-tag>
                  <time v-if="scope.row.last_run_at">{{ formatRunTime(scope.row.last_run_at) }}</time>
                </div>
                <span :class="{ 'is-unavailable': !isCaseRunnable(scope.row) }">
                  {{ getCaseResultSummary(scope.row) }}
                </span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="196" fixed="right">
            <template #default="scope">
              <div class="case-row-actions">
                <el-tooltip :content="getRunUnavailableReason(scope.row)" :disabled="isCaseRunnable(scope.row)" placement="top">
                  <span>
                    <el-button
                      size="small"
                      :loading="isCaseRunning(scope.row.id)"
                      :disabled="!isCaseRunnable(scope.row) || batchRunning"
                      @click.stop="runCase(scope.row)"
                    >
                      <el-icon><VideoPlay /></el-icon>
                      运行
                    </el-button>
                  </span>
                </el-tooltip>
                <el-tooltip content="复制 cURL" placement="top">
                  <el-button size="small" :disabled="!scope.row.curl" aria-label="复制 cURL" @click.stop="copyCurl(scope.row)">
                    <el-icon><CopyDocument /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="删除用例" placement="top">
                  <el-button
                    size="small"
                    type="danger"
                    plain
                    :disabled="isCaseRunning(scope.row.id) || batchRunning"
                    aria-label="删除用例"
                    @click.stop="deleteCase(scope.row)"
                  >
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <div class="table-empty-action">
              <el-empty :description="casesLoadError ? '获取失败，请重试或打开系统设置' : '暂无 AI 用例'">
                <div class="empty-state-actions">
                  <template v-if="casesLoadError">
                    <el-button size="small" type="primary" plain :loading="loading" @click="loadCases">重试</el-button>
                    <el-button size="small" @click="openSettings">打开系统设置</el-button>
                  </template>
                  <template v-else>
                    <el-button size="small" type="primary" @click="goMonitor">从抓包生成</el-button>
                  </template>
                </div>
              </el-empty>
            </div>
          </template>
        </el-table>

        <div class="case-mobile-list" role="list" aria-label="AI 用例列表">
          <article v-for="item in cases" :key="item.id" class="case-mobile-card" role="listitem">
            <header>
              <el-checkbox
                :model-value="selectedIds.includes(item.id)"
                :disabled="!isCaseRunnable(item) || batchRunning"
                :aria-label="`选择用例：${item.name}`"
                @change="toggleCaseSelection(item, Boolean($event))"
              />
              <div class="case-mobile-card__title">
                <button type="button" class="case-name-button" @click="openCase(item)">{{ item.name }}</button>
                <span>#{{ item.id }} · {{ getSourceTypeText(item.source_type) }} · {{ item.priority }}</span>
              </div>
              <el-tag :type="statusTagType(getDisplayStatus(item))" size="small" effect="light">
                {{ getCaseStatusText(getDisplayStatus(item)) }}
              </el-tag>
            </header>
            <div class="case-mobile-request">
              <el-tag size="small" effect="plain">{{ item.method }}</el-tag>
              <span>{{ item.url }}</span>
            </div>
            <p class="case-mobile-result" :class="{ 'is-unavailable': !isCaseRunnable(item) }">
              {{ getCaseResultSummary(item) }}
            </p>
            <footer>
              <el-tooltip :content="getRunUnavailableReason(item)" :disabled="isCaseRunnable(item)" placement="top">
                <span class="case-mobile-run">
                  <el-button
                    :loading="isCaseRunning(item.id)"
                    :disabled="!isCaseRunnable(item) || batchRunning"
                    @click="runCase(item)"
                  >
                    <el-icon><VideoPlay /></el-icon>
                    运行
                  </el-button>
                </span>
              </el-tooltip>
              <el-dropdown trigger="click">
                <el-button aria-label="更多用例操作">
                  <el-icon><MoreFilled /></el-icon>
                  更多
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item :disabled="!item.curl" @click="copyCurl(item)">
                      <el-icon><CopyDocument /></el-icon>
                      复制 cURL
                    </el-dropdown-item>
                    <el-dropdown-item
                      divided
                      :disabled="isCaseRunning(item.id) || batchRunning"
                      @click="deleteCase(item)"
                    >
                      <el-icon><Delete /></el-icon>
                      删除用例
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </footer>
          </article>

          <div v-if="!cases.length" class="case-mobile-empty">
            <el-empty :description="casesLoadError ? '获取失败，请重试或打开系统设置' : '暂无 AI 用例'">
              <template v-if="casesLoadError">
                <el-button type="primary" plain :loading="loading" @click="loadCases">重试</el-button>
                <el-button @click="openSettings">打开系统设置</el-button>
              </template>
              <el-button v-else type="primary" @click="goMonitor">从抓包生成</el-button>
            </el-empty>
          </div>
        </div>
      </div>
    </section>

    <el-drawer v-model="showDetail" size="520px" class="ai-case-drawer">
      <template #header>
        <div v-if="activeCase" class="case-drawer-heading">
          <span>用例 #{{ activeCase.id }}</span>
          <strong>{{ activeCase.name }}</strong>
        </div>
      </template>
      <div v-if="activeCase" class="case-detail">
        <div class="case-detail-meta">
          <el-tag :type="statusTagType(getDisplayStatus(activeCase))" effect="light">{{ getCaseStatusText(getDisplayStatus(activeCase)) }}</el-tag>
          <span>{{ getSourceTypeText(activeCase.source_type) }}</span>
          <span>{{ activeCase.category }}</span>
          <span>{{ activeCase.priority }}</span>
        </div>

        <el-alert
          v-if="!isCaseRunnable(activeCase)"
          title="这条用例还不能运行"
          :description="getRunUnavailableReason(activeCase)"
          type="warning"
          show-icon
          :closable="false"
        />

        <section class="detail-block">
          <div class="detail-heading">
            <h2>请求</h2>
            <el-button size="small" :disabled="!activeCase.curl" @click="copyCurl(activeCase)">
              <el-icon><CopyDocument /></el-icon>
              复制 cURL
            </el-button>
          </div>
          <div class="request-cell request-cell--detail">
            <el-tag size="small" effect="plain">{{ activeCase.method }}</el-tag>
            <span>{{ activeCase.url }}</span>
          </div>
        </section>

        <section class="detail-block">
          <div class="detail-heading"><h2>断言</h2></div>
          <div v-if="activeCase.assertions?.length" class="assertion-list">
            <div v-for="(assertion, index) in activeCase.assertions" :key="index" class="assertion-item">
              <el-icon><CircleCheck /></el-icon>
              <span>{{ assertion }}</span>
            </div>
          </div>
          <p v-else class="detail-empty-copy">未配置断言，执行时只检查请求是否完成。</p>
        </section>

        <section class="detail-block">
          <div class="detail-heading"><h2>期望结果</h2></div>
          <dl v-if="expectedItems.length" class="expected-list">
            <div v-for="item in expectedItems" :key="item.key">
              <dt>{{ item.label }}</dt>
              <dd>{{ item.value }}</dd>
            </div>
          </dl>
          <p v-else class="detail-empty-copy">未配置额外期望值。</p>
        </section>

        <section v-if="activeCase.last_run_result" class="detail-block">
          <div class="detail-heading"><h2>最近执行</h2></div>
          <p v-if="activeCase.last_run_result.error" class="case-run-error">
            {{ activeCase.last_run_result.error }}
          </p>
          <dl class="run-summary-grid">
            <div>
              <dt>结果</dt>
              <dd :class="activeCase.last_run_result.passed ? 'result-pass' : 'result-fail'">
                {{ activeCase.last_run_result.passed ? '通过' : '未通过' }}
              </dd>
            </div>
            <div>
              <dt>状态码</dt>
              <dd>{{ activeCase.last_run_result.status_code || '—' }}</dd>
            </div>
            <div>
              <dt>耗时</dt>
              <dd>{{ activeCase.last_run_result.duration_ms ?? '—' }} ms</dd>
            </div>
            <div>
              <dt>运行时间</dt>
              <dd>{{ formatRunTime(activeCase.last_run_at) }}</dd>
            </div>
          </dl>
        </section>

        <section v-if="activeCase.last_run_result?.checks?.length" class="detail-block">
          <div class="detail-heading"><h2>执行检查</h2></div>
          <div class="run-check-list">
            <div
              v-for="(check, index) in activeCase.last_run_result.checks"
              :key="index"
              class="run-check-item"
              :class="{ passed: check.passed, failed: !check.passed }"
            >
              <el-icon><CircleCheck v-if="check.passed" /><Warning v-else /></el-icon>
              <div>
                <strong>{{ getCheckName(check.name, Number(index) + 1) }}</strong>
                <span>{{ check.detail || '未提供检查详情' }}</span>
              </div>
            </div>
          </div>
        </section>

        <details :open="technicalDetailsOpen" class="case-technical-details" @toggle="handleTechnicalToggle">
          <summary>技术详情</summary>
          <div v-if="technicalDetailsOpen" class="case-technical-details__body">
            <JsonViewer :data="activeCase.expected || {}" title="完整期望数据" :rows="8" />
            <JsonViewer v-if="activeCase.last_run_result" :data="activeCase.last_run_result" title="完整执行数据" :rows="12" />
          </div>
        </details>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  CircleCheck,
  CopyDocument,
  Delete,
  Filter,
  Monitor,
  MoreFilled,
  Refresh,
  Search,
  VideoPlay,
  Warning,
} from '@element-plus/icons-vue'
import JsonViewer from '@/components/JsonViewer.vue'
import { aiApi, getAIErrorMessage, isAIEnvelopeFailure, type AITestCase } from '@/utils/aiApi'
import { copyToClipboard } from '@/utils/requestUtils'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import { realRequestWarning } from '@/utils/aiWorkbench'

interface CaseTableRef {
  clearSelection: () => void
  toggleRowSelection: (row: AITestCase, selected?: boolean) => void
}

const router = useRouter()
const aiWorkbench = useAIWorkbenchStore()
const loading = ref(false)
const batchRunning = ref(false)
const runningIds = ref<Set<number>>(new Set())
const cases = ref<AITestCase[]>([])
const casesLoadError = ref('')
const selectedIds = ref<number[]>([])
const showDetail = ref(false)
const activeCase = ref<AITestCase | null>(null)
const technicalDetailsOpen = ref(false)
const caseTable = ref<CaseTableRef | null>(null)
const filterDisclosure = ref<HTMLDetailsElement | null>(null)

const filters = reactive({
  keyword: '',
  status: '',
  source_type: '',
})

const unresolvedTemplatePattern = /\{\{\s*[^{}\r\n]+\s*\}\}|\$\{\s*[^{}\r\n]+\s*\}/

const hasUnresolvedTemplate = (item: AITestCase) => {
  return unresolvedTemplatePattern.test(JSON.stringify([item.url, item.headers, item.request_body]))
}

const getCaseConfigurationError = (item: AITestCase) => {
  if (!/^https?:\/\//i.test(String(item.url || '').trim())) {
    return 'URL 不完整。请返回实时抓包页，用包含协议和域名的原始请求重新生成。'
  }
  if (hasUnresolvedTemplate(item)) {
    return '请求仍包含未配置的模板变量。请重新生成并提供可执行的请求值。'
  }
  return ''
}

const getDisplayStatus = (item: AITestCase) => getCaseConfigurationError(item) ? 'draft' : item.status

const isCaseRunnable = (item: AITestCase) => {
  return getDisplayStatus(item) !== 'draft'
}

const caseStats = computed(() => {
  const sourceTypes = new Set(cases.value.map(item => item.source_type).filter(Boolean))
  return {
    total: cases.value.length,
    passed: cases.value.filter(item => getDisplayStatus(item) === 'passed').length,
    failed: cases.value.filter(item => getDisplayStatus(item) === 'failed').length,
    ready: cases.value.filter(item => getDisplayStatus(item) === 'ready').length,
    sources: sourceTypes.size,
  }
})

const activeFiltersCount = computed(() => [filters.keyword, filters.status, filters.source_type].filter(Boolean).length)

const runnableSelectedIds = computed(() => {
  const selected = new Set(selectedIds.value)
  return cases.value.filter(item => selected.has(item.id) && isCaseRunnable(item)).map(item => item.id)
})

const EXPECTED_FIELD_LABELS: Record<string, string> = {
  status_code: 'HTTP 状态码',
  headers: '响应头',
  body_contains: '响应体包含',
  json_fields: 'JSON 字段',
  response_time: '响应时间',
}

const CHECK_NAME_LABELS: Record<string, string> = {
  request: '请求发送',
  status_code: 'HTTP 状态码',
  body_contains: '响应体内容',
  content_type: 'Content-Type',
}

const SOURCE_TYPE_LABELS: Record<string, string> = {
  traffic: '抓包流量',
  request: '单请求',
  scenario: '场景录制',
  'ui-smoke': '界面验证',
}

const formatDetailValue = (value: any): string => {
  if (value === null || value === undefined || value === '') return '未设置'
  if (Array.isArray(value)) return value.length ? value.map(formatDetailValue).join('、') : '不限制'
  if (typeof value === 'object') {
    const entries = Object.entries(value)
    if (!entries.length) return '不限制'
    const summary = entries.slice(0, 6).map(([key, item]) => `${key}：${formatDetailValue(item)}`).join('；')
    return entries.length > 6 ? `${summary}；另有 ${entries.length - 6} 项` : summary
  }
  const text = String(value)
  return text.length > 220 ? `${text.slice(0, 220)}…` : text
}

const expectedItems = computed(() => {
  return Object.entries(activeCase.value?.expected || {}).map(([key, value]) => ({
    key,
    label: EXPECTED_FIELD_LABELS[key] || key.replace(/_/g, ' '),
    value: formatDetailValue(value),
  }))
})

const loadCases = async () => {
  loading.value = true
  try {
    const result = await aiApi.listTestCases({
      keyword: filters.keyword || undefined,
      source_type: filters.source_type || undefined,
      limit: 300,
    })
    if (isAIEnvelopeFailure(result)) throw new Error(getAIErrorMessage(result, '加载 AI 用例失败'))
    const loadedCases = result.data || []
    cases.value = filters.status
      ? loadedCases.filter(item => getDisplayStatus(item) === filters.status)
      : loadedCases
    selectedIds.value = selectedIds.value.filter((id) => cases.value.some((item) => item.id === id && isCaseRunnable(item)))
    casesLoadError.value = ''
  } catch (error: any) {
    console.error('加载 AI 用例失败:', error)
    casesLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与 AI 配置。'
    ElMessage.error(getAIErrorMessage(error, '加载 AI 用例失败'))
  } finally {
    loading.value = false
  }
}

const applyFilters = async () => {
  await loadCases()
  if (filterDisclosure.value) filterDisclosure.value.open = false
}

const handleSelectionChange = (rows: AITestCase[]) => {
  selectedIds.value = rows.filter(isCaseRunnable).map(item => item.id)
}

const toggleCaseSelection = (item: AITestCase, selected: boolean) => {
  if (!isCaseRunnable(item)) return
  if (caseTable.value) {
    caseTable.value.toggleRowSelection(item, selected)
    return
  }
  const next = new Set(selectedIds.value)
  if (selected) next.add(item.id)
  else next.delete(item.id)
  selectedIds.value = [...next]
}

const clearSelection = () => {
  caseTable.value?.clearSelection()
  selectedIds.value = []
}

const openCase = (row: AITestCase) => {
  activeCase.value = row
  technicalDetailsOpen.value = false
  showDetail.value = true
}

const handleTechnicalToggle = (event: Event) => {
  technicalDetailsOpen.value = (event.currentTarget as HTMLDetailsElement).open
}

const setCaseRunning = (id: number, running: boolean) => {
  const next = new Set(runningIds.value)
  if (running) next.add(id)
  else next.delete(id)
  runningIds.value = next
}

const isCaseRunning = (id: number) => runningIds.value.has(id)

const getRunUnavailableReason = (item: AITestCase) => {
  if (isCaseRunnable(item)) return ''
  return getCaseConfigurationError(item) || '用例仍是草稿，补齐请求配置后才能运行。'
}

const getCaseResultSummary = (item: AITestCase) => {
  if (!isCaseRunnable(item)) return getRunUnavailableReason(item)
  return item.last_run_summary || '尚未运行'
}

const runCase = async (item: AITestCase) => {
  if (batchRunning.value || isCaseRunning(item.id)) return
  if (!isCaseRunnable(item)) {
    ElMessage.warning(getRunUnavailableReason(item))
    return
  }
  setCaseRunning(item.id, true)
  try {
    try { await ElMessageBox.confirm(realRequestWarning([item]), '确认运行真实请求', { type: 'warning', confirmButtonText: '确认运行', cancelButtonText: '取消', closeOnClickModal: false }) } catch { return }
    const result = await aiApi.runTestCase(item.id, { timeout_seconds: 30 })
    if (isAIEnvelopeFailure(result)) throw new Error(getAIErrorMessage(result, '运行 AI 用例失败'))
    const updated = result.data?.case
    if (updated) {
      cases.value = cases.value.map(row => row.id === updated.id ? updated : row)
      if (activeCase.value?.id === updated.id) activeCase.value = updated
    }
    if (result.data?.result?.passed) ElMessage.success('用例通过')
    else ElMessage.warning(result.data?.result?.summary || '用例未通过')
  } catch (error: any) {
    console.error('运行 AI 用例失败:', error)
    ElMessage.error(getAIErrorMessage(error, '运行 AI 用例失败'))
  } finally {
    setCaseRunning(item.id, false)
  }
}

const runSelectedCases = async () => {
  const runIds = runnableSelectedIds.value.filter(id => !runningIds.value.has(id))
  if (!runIds.length || batchRunning.value) return
  if (runIds.length > 50) { ElMessage.warning('单次最多运行 50 条，请减少选择后再试'); return }
  const targets = cases.value.filter(item => runIds.includes(item.id))
  batchRunning.value = true
  runningIds.value = new Set([...runningIds.value, ...runIds])
  try {
    try { await ElMessageBox.confirm(realRequestWarning(targets), '确认运行真实请求', { type: 'warning', confirmButtonText: '确认批量运行', cancelButtonText: '取消', closeOnClickModal: false }) } catch { return }
    const result = await aiApi.runTestCasesBatch({ ids: runIds, timeout_seconds: 30 })
    if (isAIEnvelopeFailure(result)) throw new Error(getAIErrorMessage(result, '批量运行 AI 用例失败'))
    const summary = result.data?.summary || { total: runIds.length, passed: 0, failed: runIds.length }
    await loadCases()
    const failedId = result.data?.results?.find((item: any) => item.result && !item.result.passed)?.id
    if (failedId) {
      const failedCase = cases.value.find(item => item.id === failedId)
      if (failedCase) openCase(failedCase)
    }
    const message = `已运行 ${summary.total} 条：通过 ${summary.passed}，失败 ${summary.failed}`
    if (summary.failed > 0) ElMessage.warning(message)
    else ElMessage.success(message)
  } catch (error: any) {
    console.error('批量运行 AI 用例失败:', error)
    ElMessage.error(getAIErrorMessage(error, '批量运行 AI 用例失败'))
  } finally {
    const next = new Set(runningIds.value)
    runIds.forEach(id => next.delete(id))
    runningIds.value = next
    batchRunning.value = false
  }
}

const copyCurl = async (item: AITestCase) => {
  if (!item.curl) return
  if (await copyToClipboard(item.curl) === 'copied') ElMessage.success('cURL 已复制')
  else ElMessage.error('复制失败，请手动复制')
}

const deleteCase = async (item: AITestCase) => {
  try {
    await ElMessageBox.confirm(`确认删除「${item.name}」？`, '删除用例', { type: 'warning' })
  } catch {
    return
  }

  try {
    const result = await aiApi.deleteTestCase(item.id)
    if (isAIEnvelopeFailure(result)) throw new Error(getAIErrorMessage(result, '删除 AI 用例失败'))
    cases.value = cases.value.filter(row => row.id !== item.id)
    selectedIds.value = selectedIds.value.filter(id => id !== item.id)
    if (activeCase.value?.id === item.id) showDetail.value = false
    ElMessage.success('用例已删除')
  } catch (error: any) {
    console.error('删除 AI 用例失败:', error)
    ElMessage.error(getAIErrorMessage(error, '删除 AI 用例失败'))
  }
}

const statusTagType = (status: string) => {
  if (status === 'passed') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'ready' || status === 'running') return 'warning'
  return 'info'
}

const getCaseStatusText = (status?: string | null) => {
  const statusText: Record<string, string> = {
    ready: '待运行',
    running: '运行中',
    passed: '已通过',
    failed: '未通过',
    draft: '草稿',
    skipped: '已跳过',
  }
  return status ? statusText[status] || status : '未知'
}

const getSourceTypeText = (sourceType?: string | null) => {
  return sourceType ? SOURCE_TYPE_LABELS[sourceType] || sourceType : '未知来源'
}

const getCheckName = (name: unknown, index: number) => {
  const value = String(name || '')
  return CHECK_NAME_LABELS[value] || value || `检查 ${index}`
}

const formatRunTime = (value?: string | null) => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

const goMonitor = () => {
  aiWorkbench.open('test-cases')
}

const openSettings = () => {
  router.push('/settings')
}

onMounted(loadCases)
</script>

<style scoped>
/* Hallmark · genre: modern-minimal · macrostructure: Index-First · theme: Cobalt · enrichment: none · designed-as-app */
/* Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V5 · contrast: pass (40–41) · nav: existing-app-shell · footer: none · slop: pass (42–45) · honest: pass (46) · chrome: pass (47) · tokens: pass (48) · responsive: pass (49) · mobile: pass (34, 49, 50–57) · icons: pass (30) */
:global(html:has(.ai-cases-page)),
:global(body:has(.ai-cases-page)) {
  overflow-x: clip;
}

.ai-cases-page {
  --np-primary: var(--np-primary-strong);
  min-width: 0;
  padding: 8px;
  overflow-x: clip;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.case-index-shell {
  display: flex;
  min-width: 0;
  min-height: calc(100dvh - 80px);
  flex-direction: column;
  gap: 8px;
}

.case-index-intro {
  display: flex;
  align-items: flex-start;
  flex-direction: column;
  gap: 12px;
  padding: 8px 4px 4px;
}

.case-index-intro__copy {
  min-width: 0;
}

.case-index-intro__copy p {
  margin: 0;
  color: var(--np-text);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.45;
}

.case-index-intro__copy span {
  display: block;
  margin-top: 2px;
  max-width: 66ch;
  color: var(--np-text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.case-index-intro__actions,
.case-batch-bar > div,
.case-row-actions,
.case-mobile-card footer,
.detail-heading {
  display: flex;
  align-items: center;
  gap: 8px;
}

.case-index-intro__actions .el-button,
.case-batch-bar .el-button,
.case-mobile-card footer .el-button,
.detail-heading .el-button {
  min-height: 44px;
  white-space: nowrap;
}

.case-result-summary {
  display: grid;
  grid-template-columns: 1.3fr repeat(4, minmax(0, 1fr));
  margin: 0;
  border-block: 1px solid var(--np-border);
  background: var(--np-surface);
  font-variant-numeric: tabular-nums;
}

.case-result-summary > div {
  display: flex;
  min-width: 0;
  min-height: 52px;
  align-items: flex-start;
  justify-content: center;
  flex-direction: column;
  gap: 1px;
  padding: 6px 8px;
  border-inline-start: 1px solid var(--np-border);
}

.case-result-summary > div:first-child {
  border-inline-start: 0;
}

.case-result-summary dt {
  overflow: hidden;
  width: 100%;
  color: var(--np-text-muted);
  font-size: 11px;
  font-weight: 650;
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-result-summary dd {
  margin: 0;
  color: var(--np-text);
  font-size: 18px;
  font-weight: 760;
  line-height: 1.1;
}

.case-result-summary dd.is-success {
  color: var(--np-success);
}

.case-result-summary dd.is-danger {
  color: var(--np-danger-strong);
}

.case-index-panel {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--np-border);
  border-radius: var(--np-radius);
  background: var(--np-surface);
}

.case-desktop-filters,
.ai-case-table {
  display: none;
}

.case-filter-disclosure {
  border-bottom: 1px solid var(--np-border);
}

.case-filter-disclosure summary {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: space-between;
  padding: 0 12px;
  color: var(--np-text);
  cursor: pointer;
  font-size: 13px;
  font-weight: 700;
  list-style: none;
}

.case-filter-disclosure summary::-webkit-details-marker {
  display: none;
}

.case-filter-disclosure summary span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.case-filter-disclosure summary em {
  display: inline-grid;
  min-width: 20px;
  height: 20px;
  place-items: center;
  border-radius: 10px;
  color: var(--np-primary-strong);
  background: var(--np-primary-soft);
  font-size: 11px;
  font-style: normal;
}

.case-filter-disclosure summary:focus-visible,
.case-name-button:focus-visible,
.case-technical-details summary:focus-visible {
  outline: 2px solid var(--np-primary);
  outline-offset: -2px;
}

.case-filter-disclosure__body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  padding: 0 12px 12px;
}

.case-filter-disclosure__body .el-button {
  width: 100%;
  min-height: 44px;
}

.case-filter-disclosure__body :deep(.el-input__wrapper),
.case-filter-disclosure__body :deep(.el-select__wrapper) {
  min-height: 44px;
}

.case-batch-bar {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--np-border);
  color: var(--np-text);
  background: var(--np-primary-soft);
  font-size: 13px;
}

.case-batch-bar strong {
  color: var(--np-primary-strong);
  font-variant-numeric: tabular-nums;
}

.case-list-heading {
  display: flex;
  min-height: 48px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--np-border);
}

.case-list-heading h2,
.detail-heading h2 {
  margin: 0;
  color: var(--np-text);
  font-size: 14px;
  font-weight: 760;
  line-height: 1.35;
}

.case-list-heading p {
  margin: 1px 0 0;
  color: var(--np-text-muted);
  font-size: 11px;
  line-height: 1.35;
}

.case-list-heading > span {
  flex-shrink: 0;
  color: var(--np-primary-strong);
  font-size: 11px;
  font-weight: 650;
}

.case-mobile-list {
  display: block;
  padding-inline: 12px;
}

.case-mobile-card {
  min-width: 0;
  padding-block: 12px 14px;
  border-bottom: 1px solid var(--np-border);
}

.case-mobile-card:last-child {
  border-bottom: 0;
}

.case-mobile-card header {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) auto;
  align-items: flex-start;
  gap: 8px;
}

.case-mobile-card header > :deep(.el-checkbox) {
  min-width: 44px;
  min-height: 44px;
  align-items: center;
  justify-content: center;
}

.case-mobile-card__title {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.case-name-button {
  display: block;
  overflow: hidden;
  width: 100%;
  min-width: 0;
  padding: 0;
  border: 0;
  color: var(--np-primary-strong);
  background: transparent;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 740;
  line-height: 1.35;
  text-align: start;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-mobile-card__title span,
.case-name-cell > span,
.case-result-cell time {
  color: var(--np-text-muted);
  font-size: 11px;
  line-height: 1.35;
}

.case-mobile-request,
.request-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.case-mobile-request {
  margin-top: 10px;
}

.case-mobile-request > span:last-child,
.request-cell > span:last-child {
  min-width: 0;
  overflow: hidden;
  color: var(--np-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, monospace;
  font-size: 11px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-mobile-result {
  display: -webkit-box;
  overflow: hidden;
  margin: 8px 0 0;
  color: var(--np-text-muted);
  font-size: 12px;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.case-mobile-result.is-unavailable,
.case-result-cell > span.is-unavailable {
  color: var(--np-warning-strong);
}

.case-mobile-card footer {
  justify-content: flex-end;
  margin-top: 10px;
}

.case-mobile-card footer .el-button,
.case-mobile-run,
.case-mobile-run .el-button {
  min-width: 44px;
  min-height: 44px;
}

.case-mobile-empty {
  padding-block: 16px;
}

.case-id {
  color: var(--np-text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, monospace;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.case-name-cell,
.case-result-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.case-result-cell > div {
  display: flex;
  align-items: center;
  gap: 8px;
}

.case-result-cell > span {
  overflow: hidden;
  color: var(--np-text-muted);
  font-size: 11px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-row-actions {
  justify-content: flex-start;
}

.case-row-actions .el-button + .el-button {
  margin-inline-start: 0;
}

.case-drawer-heading {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
  padding-inline-end: 32px;
}

.case-drawer-heading span {
  color: var(--np-text-muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.case-drawer-heading strong {
  overflow: hidden;
  color: var(--np-text);
  font-size: 15px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.case-detail {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 16px;
}

.case-detail-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  color: var(--np-text-muted);
  font-size: 12px;
}

.detail-block {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 10px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--np-border);
}

.detail-heading {
  justify-content: space-between;
}

.request-cell--detail {
  align-items: flex-start;
}

.request-cell--detail > span:last-child {
  overflow: visible;
  font-size: 12px;
  text-overflow: clip;
  white-space: normal;
  overflow-wrap: anywhere;
}

.assertion-list,
.run-check-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.assertion-item {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: flex-start;
  gap: 8px;
  color: var(--np-text);
  font-size: 13px;
  line-height: 1.5;
}

.assertion-item .el-icon {
  margin-top: 2px;
  color: var(--np-success);
}

.detail-empty-copy {
  margin: 0;
  color: var(--np-text-muted);
  font-size: 13px;
  line-height: 1.5;
}

.expected-list,
.run-summary-grid {
  display: grid;
  margin: 0;
  border-block-start: 1px solid var(--np-border);
}

.expected-list > div,
.run-summary-grid > div {
  display: grid;
  grid-template-columns: minmax(96px, 0.35fr) minmax(0, 1fr);
  gap: 12px;
  padding-block: 8px;
  border-bottom: 1px solid var(--np-border);
}

.expected-list > div:last-child,
.run-summary-grid > div:last-child {
  border-bottom: 0;
}

.expected-list dt,
.run-summary-grid dt {
  color: var(--np-text-muted);
  font-size: 12px;
  line-height: 1.45;
}

.expected-list dd,
.run-summary-grid dd {
  min-width: 0;
  margin: 0;
  color: var(--np-text);
  font-size: 12px;
  font-weight: 650;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.run-summary-grid dd.result-pass {
  color: var(--np-success);
}

.run-summary-grid dd.result-fail,
.case-run-error {
  color: var(--np-danger-strong);
}

.case-run-error {
  margin: 0;
  padding: 8px 10px;
  border-radius: var(--np-radius-sm);
  background: var(--np-danger-soft);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.run-check-item {
  display: grid;
  grid-template-columns: 20px minmax(0, 1fr);
  gap: 8px;
  padding: 8px 10px;
  border-radius: var(--np-radius-sm);
}

.run-check-item.passed {
  color: var(--np-success);
  background: var(--np-success-soft);
}

.run-check-item.failed {
  color: var(--np-danger-strong);
  background: var(--np-danger-soft);
}

.run-check-item strong,
.run-check-item span {
  display: block;
  line-height: 1.45;
}

.run-check-item span {
  margin-top: 2px;
  color: inherit;
  font-size: 12px;
  overflow-wrap: anywhere;
}

.case-technical-details {
  border: 0;
}

.case-technical-details summary {
  display: flex;
  min-height: 44px;
  align-items: center;
  color: var(--np-text);
  cursor: pointer;
  font-size: 13px;
  font-weight: 700;
}

.case-technical-details summary::after {
  margin-inline-start: auto;
  color: var(--np-text-muted);
  content: "+";
  font-size: 18px;
  font-weight: 500;
}

.case-technical-details[open] summary::after {
  content: "−";
}

.case-filter-disclosure summary:active,
.case-technical-details summary:active {
  background: var(--np-surface-soft);
}

.case-name-button:active {
  color: var(--np-primary);
}

.case-technical-details__body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-bottom: 12px;
}

:deep(.ai-case-drawer .el-drawer__header) {
  margin-bottom: 0;
  padding: 14px 16px;
  border-bottom: 1px solid var(--np-border);
}

:deep(.ai-case-drawer .el-drawer__body) {
  padding: 16px;
}

:deep(.ai-case-drawer .el-drawer__close-btn),
.detail-heading .el-button {
  min-width: 44px;
}

:deep(.ai-case-drawer .el-drawer__close-btn) {
  min-height: 44px;
}

@media (hover: hover) and (pointer: fine) {
  .case-name-button:hover {
    color: var(--np-primary);
    text-decoration: underline;
    text-underline-offset: 3px;
  }

  .case-filter-disclosure summary:hover {
    background: var(--np-surface-soft);
  }


  .case-technical-details summary:hover {
    background: var(--np-surface-soft);
  }
}

@media (min-width: 48.0625rem) {
  .ai-cases-page {
    padding: 12px;
  }

  .case-index-shell {
    min-height: calc(100dvh - 84px);
  }

  .case-index-intro {
    align-items: center;
    justify-content: space-between;
    flex-direction: row;
    padding: 4px 2px;
  }

  .case-result-summary {
    grid-template-columns: 1.45fr repeat(4, minmax(92px, 0.8fr));
  }

  .case-result-summary > div {
    min-height: 48px;
    padding-inline: 12px;
  }

  .case-desktop-filters {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 10px 12px;
    border-bottom: 1px solid var(--np-border);
  }

  .case-search {
    width: min(360px, 42%);
  }

  .case-select {
    width: 140px;
  }

  .case-filter-disclosure,
  .case-mobile-list {
    display: none;
  }

  .case-batch-bar {
    align-items: center;
    flex-direction: row;
  }

  .ai-case-table {
    display: block;
  }

  :deep(.ai-case-table.el-table) {
    border: 0 !important;
    border-radius: 0 !important;
  }

  :deep(.ai-case-table .el-table__inner-wrapper::before) {
    display: none;
  }

  :deep(.ai-case-table .el-table__fixed-right) {
    box-shadow: none;
  }
}
</style>
