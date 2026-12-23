<template>
  <section class="ai-result-review" aria-label="审核 AI 结果">
    <div class="result-boundary"><el-icon><CircleCheck /></el-icon><span>生成已完成 · {{ record.saveState === 'saved' ? '已保存到用例库' : '没有自动保存或运行' }}</span></div>
    <template v-if="record.task === 'mock'">
      <header class="mock-preview-head"><el-tag>{{ insight.sourceLabel }}</el-tag><h3>{{ mockDraft.name }}</h3><p>{{ insight.providerText }}</p></header>
      <el-alert v-if="insight.providerError" :title="insight.providerError" type="warning" :closable="false" />
      <dl class="mock-preview-fields"><div><dt>匹配请求</dt><dd>{{ mockDraft.method }} {{ mockDraft.url_pattern }}</dd></div><div><dt>响应状态</dt><dd>{{ mockDraft.mock_response_status }}</dd></div><div><dt>规则状态</dt><dd>未保存 · 未启用</dd></div></dl>
      <JsonViewer :data="mockDraft.mock_response_body || '{}'" title="响应体草稿" :rows="10" />
      <p class="review-hint">下一步会打开完整规则编辑器。请检查匹配范围、响应内容和启用状态，再决定是否保存。</p>
      <el-button type="primary" :loading="acting" @click="openMockDraft">打开规则编辑器</el-button>
    </template>
    <AIRootCauseResult v-else-if="record.task === 'root-cause'" :data="record.data" />
    <template v-else>
      <AIInsightPanel :data="record.data" :insight="insight" :selectable-cases="record.saveState === 'idle'" :selection-disabled="acting" :selected-case-indexes="selected" @edit-case="editingIndex = $event; showEditor = true" @update:selected-case-indexes="selected = $event" cases-title="建议用例 · 请审核" provider-error-hint="模型调用未成功，当前展示本地兜底，不等同于模型分析。可调整配置后手动重试。" />
      <div v-if="insight.cases.length" class="case-review-actions">
        <p>已选择 {{ selected.length }} / {{ insight.cases.length }} 条。请核对请求地址、参数和断言；含脱敏占位符的用例需要补齐配置。</p>
        <el-alert v-if="record.saveState === 'uncertain'" title="保存结果尚未确认" description="请求可能已经在后端完成。请先到用例库检查，避免重复保存或重复发送真实请求。" type="warning" :closable="false" />
        <div class="review-button-row">
          <el-button v-if="record.saveState === 'idle'" type="primary" :loading="acting && !running" :disabled="!selected.length || acting" @click="save(false)">保存选中用例</el-button>
          <el-button v-if="record.saveState === 'idle'" :disabled="!selected.length || selected.length > 50 || acting" :loading="acting && running" @click="save(true)">保存并运行…</el-button>
          <el-button :disabled="acting" @click="goCases">查看用例库</el-button>
        </div>
        <small v-if="selected.length > 50">单次运行最多 50 条；可先保存全部，再分批运行。</small>
      </div>
    </template>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div class="review-button-row secondary"><el-button v-if="record.task === 'root-cause'" :disabled="acting" @click="emit('create-skill', resultSkillDraft(record.data))">从结果创建 Skill 草稿</el-button><el-button v-if="['error', 'traffic', 'scenario'].includes(record.task)" :disabled="acting" @click="deepen">使用 Skill / MCP 深挖</el-button><el-button :disabled="acting" @click="copySummary">复制摘要</el-button><el-button :disabled="acting" @click="emit('settings')">AI 设置</el-button></div>
    <AICaseEditor v-model="showEditor" :data="insight.cases[editingIndex] || {}" @apply="emit('edit-case', editingIndex, $event)" />
    <el-input v-if="manualCopy" :model-value="manualCopy" type="textarea" :rows="6" readonly aria-label="手动复制 AI 摘要" />
  </section>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CircleCheck } from '@element-plus/icons-vue'
import AIInsightPanel from './AIInsightPanel.vue'
import AICaseEditor from './AICaseEditor.vue'
import AIRootCauseResult from './AIRootCauseResult.vue'
import JsonViewer from './JsonViewer.vue'
import { aiApi, getAIErrorMessage } from '@/utils/aiApi'
import { normalizeAIInsight, buildAIInsightText } from '@/utils/aiInsight'
import { normalizeGeneratedMockRule, buildMockRuleFromRequirement } from '@/utils/aiCommand'
import { realRequestWarning } from '@/utils/aiWorkbench'
import type { AITask } from '@/utils/aiWorkbench'
import { resultSkillDraft } from '@/utils/aiAnalysisPlans'
import { runWorkbenchAction } from '@/utils/workbenchActions'
import { copyToClipboard } from '@/utils/requestUtils'
export interface AIReviewRecord {
  id: number; task: AITask; title: string; data: Record<string, any>; source: { type: string; id?: string }; requirement: string
  saveState: 'idle' | 'saved' | 'uncertain'
  input: Record<string, any>; contextLabel: string; includeBodies: boolean; createdLabel: string
  caseOverrides: Record<number, Record<string, any>>
}
const props = defineProps<{ record: AIReviewRecord }>()
const emit = defineEmits<{ close: []; settings: []; 'create-skill': [draft: any]; busy: [value: boolean]; saved: [state: AIReviewRecord['saveState']]; 'edit-case': [index: number, data: Record<string, any>] }>()
const router = useRouter()
const insight = computed(() => {
  const original = normalizeAIInsight(props.record.data)
  return { ...original, cases: original.cases.map((item, index) => props.record.caseOverrides[index] || item) }
})
const showEditor = ref(false)
const editingIndex = ref(0)
const selected = ref(insight.value.cases.map((_, index) => index))
const acting = ref(false)
const running = ref(false)
const error = ref('')
const manualCopy = ref('')
const mockDraft = computed(() => normalizeGeneratedMockRule(props.record.data, buildMockRuleFromRequirement(props.record.requirement)))
const setBusy = (value: boolean) => { acting.value = value; emit('busy', value) }
const goCases = async () => { await router.push('/ai-cases'); emit('close') }
const save = async (run: boolean) => {
  if (acting.value || props.record.saveState !== 'idle' || !selected.value.length) return
  const cases = selected.value.map(index => insight.value.cases[index]).filter(Boolean)
  if (!cases.length || (run && cases.length > 50)) return
  setBusy(true); running.value = run; error.value = ''
  let submitted = false
  try {
    if (run) {
      try { await ElMessageBox.confirm(realRequestWarning(cases), '确认运行真实请求', { type: 'warning', confirmButtonText: '确认保存并运行', cancelButtonText: '返回审核', closeOnClickModal: false }) } catch { return }
    }
    const payload = { cases, source_type: props.record.source.type, source_id: props.record.source.id, provider: props.record.data.provider }
    submitted = true
    const result = run ? await aiApi.saveAndRunTestCases({ ...payload, timeout_seconds: 30 }) : await aiApi.saveTestCases(payload)
    if (result?.success === false || !result?.data || (!run && (!Array.isArray(result.data) || !result.data.length)) || (run && !(result.data as any).summary)) throw new Error(getAIErrorMessage(result, '保存结果格式异常'))
    emit('saved', 'saved')
    if (run) {
      const summary = (result.data as any).summary
      ElMessage[summary?.failed ? 'warning' : 'success'](`运行完成：通过 ${summary?.passed || 0}，未通过 ${summary?.failed || 0}`)
      await goCases()
    } else ElMessage.success(`已保存 ${(result.data as any[]).length} 条用例，尚未运行`)
  } catch (err) {
    if (submitted) emit('saved', 'uncertain')
    error.value = getAIErrorMessage(err, '操作未完成，请检查用例库')
  } finally { setBusy(false); running.value = false }
}
const openMockDraft = async () => {
  if (acting.value) return
  setBusy(true)
  try {
    await router.push('/mock')
    await runWorkbenchAction('mock-draft', mockDraft.value)
    emit('close')
  } catch (err) { error.value = getAIErrorMessage(err, '无法打开规则编辑器') }
  finally { setBusy(false) }
}
const deepen = () => { if (!acting.value) useAIWorkbenchStore().open('root-cause', { requests: props.record.input.requests || props.record.input.context?.requests || (props.record.input.request ? [props.record.input.request] : []), requirement: props.record.data.summary || '', label: '从分析结果继续深挖 · 输入快照保留，发送前重新确认' }) }
const copySummary = async () => {
  const text = props.record.task === 'root-cause' ? JSON.stringify(props.record.data, null, 2) : props.record.task === 'mock' ? `${mockDraft.value.name}\n${mockDraft.value.method} ${mockDraft.value.url_pattern}\n${mockDraft.value.mock_response_body}` : buildAIInsightText(insight.value)
  try { if (await copyToClipboard(text) === 'copied') ElMessage.success('摘要已复制'); else manualCopy.value = text }
  catch { manualCopy.value = text }
}
</script>
<style scoped>
.ai-result-review { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; gap: 16px; }
.ai-result-review > * { min-width: 0; }
.result-boundary { display: flex; align-items: center; gap: 8px; padding: 12px; background: #edf8f4; color: #16634a; border-radius: 8px; font-size: 12px; }
.case-review-actions { display: grid; gap: 12px; padding: 16px; background: var(--np-surface-soft); border: 1px solid var(--np-border); border-radius: 10px; }
.case-review-actions p, .review-hint, .mock-preview-head p { margin: 0; color: var(--np-text-muted); font-size: 12px; line-height: 1.7; }
.review-button-row { display: flex; flex-wrap: wrap; gap: 8px; }
.review-button-row .el-button { margin: 0; }
.secondary { padding-top: 12px; border-top: 1px solid var(--np-border); }
.mock-preview-head h3 { font-size: 18px; margin: 12px 0 8px; }
.mock-preview-fields { display: grid; gap: 12px; margin: 0; padding: 16px; border: 1px solid var(--np-border); border-radius: 10px; }
.mock-preview-fields dt { color: var(--np-text-muted); font-size: 12px; }
.mock-preview-fields dd { margin: 4px 0 0; font-size: 13px; overflow-wrap: anywhere; }
</style>
