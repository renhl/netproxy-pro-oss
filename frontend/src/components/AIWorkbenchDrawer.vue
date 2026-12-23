<template>
  <el-drawer :model-value="store.visible" title="AI 助手" size="min(780px, 100vw)" class="ai-workbench-drawer" :close-on-click-modal="false" :close-on-press-escape="!mutationBusy" :show-close="!mutationBusy" @update:model-value="close">
    <template #header="{ titleId }"><div class="assistant-heading"><span class="assistant-mark"><el-icon><MagicStick /></el-icon></span><div><strong :id="titleId">AI 助手</strong><p>先明确任务，再审核结果</p></div></div></template>
    <div class="assistant-shell">
      <div class="assistant-toolbar"><el-button text :disabled="busy" @click="chooseTask('home')"><el-icon><ArrowLeft /></el-icon>任务首页</el-button><el-button text :disabled="busy" @click="settings">AI 设置</el-button></div>
      <template v-if="store.task === 'home'">
        <header class="assistant-welcome"><span>你的调试搭档</span><h2>这次想解决什么？</h2><p>从当前抓包开始，也可以只描述需求。生成内容不会自动保存、启用或发送真实测试请求。</p></header>
        <div class="assistant-task-grid"><button v-for="task in AI_TASKS" :key="task.id" type="button" class="assistant-task-card" @click="chooseTask(task.id)"><span>{{ task.icon }}</span><strong>{{ task.title }}</strong><p>{{ task.description }}</p><el-icon><ArrowRight /></el-icon></button></div>
        <section class="assistant-how"><h3>三个步骤，把结果变成可用成果</h3><ol><li><b>01</b>确认数据与模型</li><li><b>02</b>生成并审核</li><li><b>03</b>选择保存或应用</li></ol></section>
      </template>
      <template v-else>
        <header class="assistant-task-heading"><span>{{ store.task === 'command' ? '本机操作 · 执行前确认' : '任务工作区' }}</span><h2>{{ taskTitle }}</h2><p>{{ contextLabel }}</p></header>
        <nav v-if="store.task !== 'command'" class="assistant-steps" aria-label="AI 任务进度"><span :class="{ active: phase === 'setup' || phase === 'error' }">1 确认输入</span><span :class="{ active: phase === 'running' }">2 生成中</span><span :class="{ active: phase === 'result' }">3 审核结果</span></nav>
        <template v-if="store.task === 'command'">
          <AIProviderPicker v-model="providerId" v-model:selection="modelChoice" v-model:consent="consent" :active="store.visible" :disabled="busy" @settings="settings" />
          <AICommandDialog embedded :model-value="store.visible" :provider-id="providerId" :selection="modelChoice" :consent="consent" @update:model-value="close" @busy="commandBusy = $event" @mock="startMockFromCommand" @dirty="consent = false" />
        </template>
        <template v-else-if="phase === 'setup' || phase === 'error'">
          <AIAnalysisPlanPicker v-if="store.task === 'root-cause'" :active="activePlan" :disabled="extensionBusy" :initial-id="store.context.planId" @busy="planBusy = $event" @apply="applyPlan" @clear="clearPlan" @save="savePlan" @manage="settings('plans')" />
          <section class="assistant-input-card" aria-label="本次任务输入">
            <template v-if="store.task === 'root-cause'"><label for="root-cause-problem">问题与实际表现</label><el-input id="root-cause-problem" v-model="requirement" type="textarea" :rows="4" maxlength="12000" placeholder="描述异常、错误日志或堆栈。不自动读取路径或连接业务系统。" /><label for="root-cause-expected">预期行为</label><el-input id="root-cause-expected" v-model="expected" type="textarea" :rows="2" maxlength="4000" placeholder="正常情况下应该发生什么？" /><el-checkbox v-if="rawRequests.length" v-model="attachRequest">附带当前选中请求的审核快照</el-checkbox></template>
            <template v-if="store.task === 'mock' || store.task === 'test-cases'">
              <label :for="inputId">{{ store.task === 'mock' ? '你希望接口如何响应？' : '你想重点验证什么？' }}</label>
              <el-input :id="inputId" v-model="requirement" type="textarea" :rows="3" :maxlength="1200" show-word-limit resize="vertical" :placeholder="store.task === 'mock' ? '例如：GET /api/users 返回分页用户列表，包含 id、name 和 total' : '例如：检查参数边界、登录过期和响应结构'" />
              <div class="assistant-suggestions"><el-button v-for="example in suggestions" :key="example" size="small" @click="requirement = example">{{ example }}</el-button></div>
            </template>
            <template v-if="store.task === 'error' || store.task === 'test-cases'">
              <label>选择一条请求</label><el-select v-model="requestIndex" aria-label="选择分析请求" :disabled="!rawRequests.length"><el-option v-for="(request, index) in rawRequests" :key="index" :value="index" :label="`${request.method || 'GET'} ${redactAIUrl(request.url)}`" /></el-select>
            </template>
            <template v-if="store.task === 'traffic'"><label>数据范围</label><strong>{{ rawRequests.length }} 条快照 · {{ contextLabel }}</strong><p>最多使用最近 80 条。开始后不会把新抓到的流量加入本次任务。</p></template>
            <el-checkbox v-if="store.task === 'mock' && rawRequests.length" v-model="attachRequest">参考当前选中请求：{{ rawRequests[requestIndex]?.method }} {{ redactAIUrl(rawRequests[requestIndex]?.url) }}</el-checkbox>
            <template v-if="!['mock', 'root-cause'].includes(store.task) || attachRequest"><el-checkbox v-model="includeBodies">包含请求与响应正文（最多各 6000 字符，非二进制）</el-checkbox><p>默认不发送正文。会隐藏常见凭据字段，但无法保证完整脱敏；业务字段和自由文本请自行检查。</p></template>
            <p v-if="hasTruncatedData" class="assistant-warning">快照中含截断正文，结论可能不完整。可从请求详情打开本助手以读取完整记录。</p>
            <p v-if="preparing">正在读取场景快照，不会调用模型…</p>
            <div v-if="missingContext" class="assistant-empty-input"><p>{{ missingContext }}</p><el-button @click="goMonitor">去抓包并选择请求</el-button></div>
          </section>
          <details class="assistant-payload"><summary>查看本次发送内容 <small>{{ payloadSize }} KB · {{ providerId === 0 ? '仅交给本机规则' : '确认后交给所选模型' }}</small></summary><JsonViewer :data="payload" title="提交到本机 AI 接口的数据" :rows="10" /></details>
          <AIExtensionPicker v-if="store.task === 'root-cause'" :key="extensionEpoch" v-model="extensionSetup" :initial-skill-id="store.context.skillId" :initial-draft="extensionDraft" :plan="activePlan" @draft="extensionDraft = $event" @busy="extensionBusy = $event" @manage="settings('extensions')" />
          <AIProviderPicker v-model="providerId" v-model:selection="modelChoice" v-model:consent="consent" :active="store.visible" :selection-locked="Boolean(activePlan?.model_choice?.provider_id)" @settings="settings" />
          <p v-if="store.task === 'root-cause' && providerId === 0" class="assistant-notice">技能分析需要主动选择模型，并生成技能与证据发送预览。本地规则不解释 Skill。</p>
          <el-alert v-if="error" :title="error" type="error" :closable="false" />
          <p v-if="notice" class="assistant-notice" role="status">{{ notice }}</p>
          <div class="assistant-start"><span>只生成结果，不修改业务数据</span><el-button type="primary" :disabled="!canStart" @click="start">{{ phase === 'error' ? '重新生成' : providerId === 0 ? '使用本地规则生成' : '发送并生成' }}</el-button></div>
        </template>
        <section v-else-if="phase === 'running'" class="assistant-progress" aria-live="polite"><el-icon class="is-loading"><Loading /></el-icon><h3>{{ providerId === 0 ? '正在整理本地结果' : '模型正在处理已确认的内容' }}</h3><p>已等待 {{ elapsed }} 秒 · {{ taskTitle }}</p><p>不会显示虚假的进度百分比。你可以取消等待；已提交的模型请求可能仍在服务端完成。</p><el-button @click="cancel">取消等待</el-button></section>
        <template v-else-if="phase === 'result' && activeRecord"><AIResultReview :key="activeRecord.id" :record="activeRecord" @busy="actionBusy = $event" @saved="activeRecord.saveState = $event" @edit-case="editCase" @close="store.visible = false" @settings="settings" @create-skill="settings('extensions', $event)" /><el-button class="assistant-reconfigure" :disabled="busy" @click="reconfigure">调整输入，再生成一次</el-button></template>
      </template>
      <section v-if="history.length" class="assistant-history"><h3>本次打开应用的结果 <small>仅保留最近 5 项，不写入磁盘</small></h3><button v-for="record in history" :key="record.id" type="button" :disabled="busy" :class="{ active: record.id === activeId && phase === 'result' }" @click="showRecord(record)"><span>{{ record.title }}<em>{{ record.contextLabel }}</em></span><small>{{ record.createdLabel }} · {{ record.data.source === 'ai' ? '模型结果' : '本地结果' }} · {{ record.saveState === 'saved' ? '已保存' : record.saveState === 'uncertain' ? '保存待确认' : '未保存' }}</small><el-icon><ArrowRight /></el-icon></button></section>
    </div>
  </el-drawer>
  <AIConnectionsDialog v-model="showConnections" :initial-tab="settingsTab" :initial-draft="settingsDraft" @use="useConnection" />
</template>
<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, MagicStick, Loading } from '@element-plus/icons-vue'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import { useWebSocketStore } from '@/stores/websocket'
import { AI_TASKS, AI_OBJECTIVES, prepareAIRequests, redactAIUrl, type AITask } from '@/utils/aiWorkbench'
import { aiApi, getAIErrorMessage, type AIProviderConfig } from '@/utils/aiApi'
import { invocationFor, choiceForProvider, type AIModelChoice } from '@/utils/aiAccess'
import AIConnectionsDialog from './AIConnectionsDialog.vue'
import AIExtensionPicker from './AIExtensionPicker.vue'
import { extensionApi, extensionRevision, type AIExtension } from '@/utils/aiExtensions'
import { newPlanDraft } from '@/utils/aiAnalysisPlans'
import AIAnalysisPlanPicker from './AIAnalysisPlanPicker.vue'
import AIProviderPicker from './AIProviderPicker.vue'
import AICommandDialog from './AICommandDialog.vue'
import AIResultReview, { type AIReviewRecord } from './AIResultReview.vue'
import JsonViewer from './JsonViewer.vue'
const store = useAIWorkbenchStore()
const ws = useWebSocketStore()
const router = useRouter()
const phase = ref<'setup' | 'running' | 'result' | 'error'>('setup')
const providerId = ref(0)
const modelChoice = ref<AIModelChoice>({})
const showConnections = ref(false)
const settingsTab = ref('connections')
const extensionSetup = ref<any>(null)
const extensionBusy = ref(false)
const extensionDraft = ref<any>(null)
const extensionEpoch = ref(0)
const activePlan = ref<AIExtension | null>(null)
const planBusy = ref(false)
const planInvalid = ref(false)
const settingsDraft = ref<any>(undefined)
const expected = ref('')
const consent = ref(false)
const includeBodies = ref(false)
const attachRequest = ref(false)
const requestIndex = ref(0)
const requirement = ref('')
const rawRequests = ref<Record<string, any>[]>([])
const scenario = ref<Record<string, any> | null>(null)
const preparing = ref(false)
const actionBusy = ref(false)
const commandBusy = ref(false)
const mutationBusy = computed(() => actionBusy.value || commandBusy.value || extensionBusy.value || planBusy.value)
const busy = computed(() => mutationBusy.value || phase.value === 'running')
watch(busy, value => { store.busy = value }, { flush: 'sync' })
const error = ref('')
const notice = ref('')
const elapsed = ref(0)
const history = ref<AIReviewRecord[]>([])
const activeId = ref(0)
const activeRecord = computed(() => history.value.find(record => record.id === activeId.value))
const inputId = 'ai-task-requirement'
const taskTitle = computed(() => store.task === 'scenario' ? '分析场景' : AI_TASKS.find(task => task.id === store.task)?.title || 'AI 助手')
const contextLabel = computed(() => phase.value === 'result' && activeRecord.value ? activeRecord.value.contextLabel : store.context.label || (store.task === 'command' ? '只解析指令文本，不附带抓包内容' : store.task === 'mock' ? '从需求描述生成未启用草稿' : store.task === 'root-cause' ? '问题描述与已审核证据，不自动读取本机文件' : '最近已加载的抓包流量'))
const suggestions = computed(() => store.task === 'mock' ? ['GET /api/users 返回分页列表', 'POST /api/login 返回 401', '模拟服务异常，返回 500'] : AI_OBJECTIVES)
const chosenRequests = computed(() => ['error', 'test-cases', 'mock', 'root-cause'].includes(store.task) ? (rawRequests.value[requestIndex.value] ? [rawRequests.value[requestIndex.value]] : []) : rawRequests.value)
const prepared = computed(() => prepareAIRequests(chosenRequests.value, includeBodies.value))
const hasTruncatedData = computed(() => includeBodies.value && chosenRequests.value.some(row => row.request_body_truncated || row.response_body_truncated))
const payload = computed<any>(() => {
  const base = { provider_id: providerId.value, ...invocationFor(providerId.value, modelChoice.value) }
  if (store.task === 'root-cause') return { ...base, snapshot_id: extensionSetup.value?.snapshot_id, problem: requirement.value.trim(), expected: expected.value.trim(), requests: attachRequest.value ? prepared.value : [] }
  if (store.task === 'mock') return { ...base, requirement: requirement.value.trim(), ...(attachRequest.value && prepared.value[0] ? { request: prepared.value[0] } : {}) }
  if (store.task === 'test-cases') return { ...base, objective: requirement.value.trim(), request: prepared.value[0] }
  if (store.task === 'error') return { ...base, request: prepared.value[0] }
  if (store.task === 'scenario') return { ...base, scenario_id: store.context.scenarioId, context: scenario.value ? { scenario: { id: scenario.value.scenario?.id, name: scenario.value.scenario?.name, description: scenario.value.scenario?.description }, recording: scenario.value.recording ? { id: scenario.value.recording.id, name: scenario.value.recording.name, total_requests: scenario.value.recording.total_requests, status: scenario.value.recording.status } : null, executions: scenario.value.executions, requests: prepared.value } : undefined }
  return { ...base, scope: store.context.scope || 'monitor_all', requests: prepared.value }
})
const payloadSize = computed(() => (new TextEncoder().encode(JSON.stringify(payload.value)).length / 1024).toFixed(1))
const missingContext = computed(() => {
  if (store.task === 'scenario') return scenario.value || preparing.value ? '' : '场景快照不可用，请从场景列表重新打开。'
  if (!['mock', 'command', 'home', 'root-cause'].includes(store.task) && !rawRequests.value.length) return '当前没有可分析的请求。请先抓包，或在请求详情中打开 AI 助手。'
  return ''
})
const canStart = computed(() => !busy.value && !preparing.value && !missingContext.value && (!['mock', 'root-cause'].includes(store.task) || Boolean(requirement.value.trim())) && (store.task !== 'root-cause' || Boolean(extensionSetup.value?.snapshot_id) && !planInvalid.value && providerId.value > 0) && (providerId.value === 0 || consent.value))
let controller: AbortController | null = null
let version = 0
let recordId = 0
let timer: ReturnType<typeof setInterval> | undefined
const invalidate = () => { version++; controller?.abort(); controller = null; clearInterval(timer); preparing.value = false }
watch([providerId, modelChoice, includeBodies, attachRequest, requestIndex, requirement, expected, extensionSetup], () => { consent.value = false }, { flush: 'sync' })
const reset = async () => {
  invalidate(); phase.value = 'setup'; error.value = ''; notice.value = ''; consent.value = false; includeBodies.value = false; attachRequest.value = false; requestIndex.value = 0; scenario.value = null
  extensionSetup.value = null; extensionDraft.value = null; extensionEpoch.value++; activePlan.value = null; planInvalid.value = false; expected.value = ''
  requirement.value = store.context.requirement || (store.task === 'test-cases' ? '成功、异常、边界、鉴权和响应断言' : '')
  rawRequests.value = JSON.parse(JSON.stringify((store.context.requests || ws.requests).slice(-80)))
  if (!store.context.requests && ws.selectedRequest) {
    const index = rawRequests.value.findIndex(item => item.id === ws.selectedRequest?.id)
    if (index >= 0) requestIndex.value = index
  }
  if (store.task === 'scenario' && store.context.scenarioId) {
    preparing.value = true; const token = version; controller = new AbortController()
    try {
      const result = await aiApi.getScenarioContext(store.context.scenarioId, controller.signal)
      if (token !== version) return
      if (!result.success || !result.data?.scenario || !Array.isArray(result.data.requests)) throw new Error(getAIErrorMessage(result, '无法读取场景'))
      scenario.value = result.data; rawRequests.value = (result.data.requests || []).slice(-80)
    } catch (err) { if (token === version) error.value = getAIErrorMessage(err, '无法读取场景快照') }
    finally { if (token === version) preparing.value = false }
  }
}
watch(() => store.revision, reset)
const chooseTask = (task: AITask) => { if (!busy.value) store.open(task, task === 'home' ? {} : store.context) }
const startMockFromCommand = (text: string) => store.open('mock', { requirement: text })
const cancel = () => { invalidate(); phase.value = 'setup'; notice.value = '已取消等待，迟到的结果不会自动应用。服务端请求可能仍在处理。' }
const close = (value = false) => { if (value || mutationBusy.value) return; if (phase.value === 'running' || preparing.value) cancel(); store.visible = false }
const settings = (tab: any = 'connections', draft?: any) => { if (!busy.value) { settingsTab.value = ['extensions', 'plans'].includes(tab) ? tab : 'connections'; settingsDraft.value = draft; consent.value = false; showConnections.value = true } }
const applyPlan = (plan: AIExtension) => {
  activePlan.value = plan; planInvalid.value = false; extensionSetup.value = null
  extensionDraft.value = { skillId: plan.skill?.id || '', notes: extensionDraft.value?.notes || '', evidenceRows: [] }; extensionEpoch.value++
  providerId.value = plan.model_choice.provider_id || 0; modelChoice.value = { ...plan.model_choice }
  includeBodies.value = false; attachRequest.value = false; consent.value = false; error.value = ''; notice.value = '方案已应用；未连接工具或发送模型，请重新取证并审核。'
}
const clearPlan = () => { activePlan.value = null; planInvalid.value = false; extensionSetup.value = null; consent.value = false; extensionEpoch.value++; notice.value = '已解除方案，仅保留当前输入；工具与模型仍需确认。' }
const savePlan = () => settings('plans', newPlanDraft(providerId.value, modelChoice.value, extensionDraft.value?.skill, activePlan.value?.mcps || extensionDraft.value?.mcps || []))
watch(extensionRevision, () => { if (activePlan.value) { planInvalid.value = true; extensionSetup.value = null; consent.value = false; notice.value = '扩展配置发生变化，请重新应用方案或解除绑定。' } })
const useConnection = (provider: AIProviderConfig) => {
  if (phase.value === 'result') reconfigure()
  if (activePlan.value) clearPlan()
  providerId.value = provider.id; modelChoice.value = choiceForProvider(provider); consent.value = false
}
const goMonitor = async () => { close(); await router.push('/monitor') }
const start = async () => {
  if (!canStart.value) return
  invalidate(); const token = version; controller = new AbortController(); const signal = controller.signal
  const task = store.task; const input = JSON.parse(JSON.stringify(payload.value)); const title = taskTitle.value
  phase.value = 'running'; error.value = ''; notice.value = ''; elapsed.value = 0
  const started = Date.now(); timer = setInterval(() => { elapsed.value = Math.floor((Date.now() - started) / 1000) }, 1000)
  try {
    await aiApi.assertWorkbenchSupport(signal, Boolean(input.model || input.runtime_id || input.reasoning_effort))
    if (token !== version || signal.aborted || !store.visible) return
    const response = task === 'root-cause' ? { success: true, data: await extensionApi.analyze(input, signal) } : task === 'test-cases' ? await aiApi.generateTestCases(input, signal) : task === 'error' ? await aiApi.analyzeRequestError(input, signal) : task === 'mock' ? await aiApi.generateMockRule(input, signal) : task === 'scenario' ? await aiApi.analyzeScenario(input, signal) : await aiApi.analyzeTraffic(input, signal)
    if (token !== version || !store.visible) return
    if (response?.success === false || !response?.data || typeof response.data !== 'object' || Array.isArray(response.data)) throw new Error(getAIErrorMessage(response, '结果格式不完整，请检查模型设置'))
    const data = { ...response.data, source: response.data.provider_source || response.data.source }
    const source = task === 'scenario' ? { type: 'scenario', id: String(store.context.scenarioId) } : ['error', 'test-cases'].includes(task) ? { type: 'request', id: String(input.request?.id || '') } : store.context.source || { type: 'traffic', id: input.scope }
    if (task === 'root-cause') { input.extension_setup = JSON.parse(JSON.stringify(extensionSetup.value)); input.analysis_plan = activePlan.value ? JSON.parse(JSON.stringify(activePlan.value)) : null }
    const record: AIReviewRecord = { id: ++recordId, task, title, data, source, requirement: requirement.value, saveState: 'idle', input, contextLabel: contextLabel.value, includeBodies: includeBodies.value, caseOverrides: {}, createdLabel: new Date().toLocaleTimeString('zh-CN', { hour12: false }) }
    history.value = [record, ...history.value].slice(0, 5); activeId.value = record.id; phase.value = 'result'
  } catch (err) { if (token === version && !signal.aborted) { error.value = getAIErrorMessage(err, '生成失败，请检查设置后手动重试'); if (task === 'root-cause' && extensionSetup.value) extensionSetup.value = { ...extensionSetup.value, snapshot_id: undefined }; phase.value = 'error' } }
  finally { if (token === version) clearInterval(timer) }
}
const editCase = (index: number, data: Record<string, any>) => { if (activeRecord.value && !busy.value) activeRecord.value.caseOverrides[index] = data }
const reconfigure = () => {
  const record = activeRecord.value
  if (!record || busy.value) return
  const input = JSON.parse(JSON.stringify(record.input))
  store.context = { label: `${record.contextLabel} · 历史输入快照`, scope: input.scope, scenarioId: input.scenario_id, source: record.source }
  rawRequests.value = input.context?.requests || input.requests || (input.request ? [input.request] : [])
  scenario.value = input.context || null; requestIndex.value = 0
  requirement.value = record.requirement; providerId.value = input.provider_id; modelChoice.value = { provider_id: input.provider_id, model: input.model, runtime_id: input.runtime_id, reasoning_effort: input.reasoning_effort }; includeBodies.value = record.includeBodies
  expected.value = input.expected || ''; extensionSetup.value = input.extension_setup || null
  activePlan.value = input.analysis_plan || null; planInvalid.value = false; extensionDraft.value = null; extensionEpoch.value++
  attachRequest.value = Boolean(input.request || input.requests?.length); consent.value = false; error.value = ''; notice.value = ''; phase.value = 'setup'
}
const showRecord = (record: AIReviewRecord) => {
  if (busy.value) return
  invalidate(); store.task = record.task; activeId.value = record.id; phase.value = 'result'
}
watch(() => store.visible, value => { if (!value && phase.value === 'running') cancel() })
onUnmounted(() => { invalidate(); store.busy = false })
</script>
<style src="@/styles/ai-workbench.css"></style>
