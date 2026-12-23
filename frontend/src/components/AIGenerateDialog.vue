<template>
  <el-dialog :model-value="modelValue" title="AI 填充 Mock 数据" width="min(720px, calc(100vw - 24px))" class="ai-generate-dialog" :close-on-click-modal="false" :close-on-press-escape="!applying" :show-close="!applying" @update:model-value="close">
    <div class="generate-workspace">
      <p class="generate-intro">生成只产生预览，关闭不会修改规则。确认应用后，才会覆盖所选类型的数据字段。</p>
      <div class="generate-rule"><el-tag>{{ rule?.method }}</el-tag><strong>{{ rule?.name }}</strong><el-tag :type="rule?.is_enabled ? 'warning' : 'info'">{{ rule?.is_enabled ? '已启用 · 应用后立即影响流量' : '未启用' }}</el-tag><code>{{ rule?.url_pattern }}</code></div>
      <el-form label-position="top" :disabled="generating || applying">
        <el-form-item label="需要填充哪些数据？"><el-radio-group v-model="generateType"><el-radio-button label="request_params">请求数据</el-radio-button><el-radio-button label="response_params">响应数据</el-radio-button><el-radio-button label="both">请求与响应</el-radio-button></el-radio-group></el-form-item>
        <el-form-item label="功能与数据要求"><el-input v-model="description" type="textarea" :rows="3" maxlength="1200" show-word-limit placeholder="例如：分页返回用户列表，每项包含 id、name 和角色；不要使用真实个人信息" /></el-form-item>
      </el-form>
      <p class="generate-intro">本次会提交上方的功能描述、请求方法和匹配地址，不提交规则现有正文。请检查地址中是否包含敏感内容。</p>
      <AIProviderPicker v-model="providerId" v-model:selection="modelChoice" v-model:consent="consent" :active="modelValue" :disabled="generating || applying" @settings="settings" />
      <div v-if="generating" class="generate-wait" role="status"><el-icon class="is-loading"><Loading /></el-icon>正在生成预览，可取消等待；取消后迟到的结果不会应用。</div>
      <section v-if="preview" class="generate-preview" aria-label="Mock 数据预览"><h3>预览 · 尚未应用</h3><p>{{ generationLabel }}</p><el-alert v-if="generationError" :title="generationError" type="warning" :closable="false" /><JsonViewer :data="proposal" title="将覆盖的字段" :rows="12" /></section>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
    </div>
    <template #footer><div class="generate-footer"><el-button :disabled="applying" @click="close(false)">{{ generating ? '取消等待并关闭' : '关闭' }}</el-button><el-button :disabled="!canGenerate" :loading="generating" @click="generate">{{ preview ? '重新生成预览' : '生成预览' }}</el-button><el-button v-if="preview" type="primary" :loading="applying" :disabled="generating || uncertain" @click="apply">确认应用到规则</el-button></div></template>
  </el-dialog>
  <AIConnectionsDialog v-model="showConnections" @use="useConnection" />
</template>
<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import AIConnectionsDialog from './AIConnectionsDialog.vue'
import { invocationFor, choiceForProvider, type AIModelChoice } from '@/utils/aiAccess'
import type { AIProviderConfig } from '@/utils/aiApi'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import AIProviderPicker from './AIProviderPicker.vue'
import JsonViewer from './JsonViewer.vue'
import { mockApi, type AIGenerate, type MockRule } from '@/utils/mockApi'
import { getAIErrorMessage } from '@/utils/aiApi'
const props = defineProps<{ modelValue: boolean; rule?: any }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; success: [] }>()
const showConnections = ref(false)
const modelChoice = ref<AIModelChoice>({})
const description = ref('')
const generateType = ref<AIGenerate['generate_type']>('response_params')
const providerId = ref(0)
const consent = ref(false)
const generating = ref(false)
const applying = ref(false)
const uncertain = ref(false)
const error = ref('')
const preview = ref<Record<string, any> | null>(null)
let controller: AbortController | null = null
let version = 0
const fields = ['mock_request_headers', 'mock_request_params', 'mock_response_status', 'mock_response_headers', 'mock_response_params', 'mock_response_body']
const proposal = computed<Partial<MockRule>>(() => Object.fromEntries(Object.entries(preview.value || {}).filter(([key]) => fields.includes(key))))
const generationLabel = computed(() => {
  const sources = (preview.value?.generations || []).map((item: any) => item.source)
  if (sources.length && sources.every((source: string) => source === 'ai')) return '模型生成 · 请审核后应用'
  if (sources.length && sources.every((source: string) => source === 'local_rule')) return '本地规则 · 未调用模型'
  return '包含本地兜底或来源未确认的结果，不代表模型生成成功'
})
const generationError = computed(() => (preview.value?.generations || []).map((item: any) => item.provider_error).filter(Boolean).join('；'))
const canGenerate = computed(() => Boolean(props.rule?.id && description.value.trim()) && !generating.value && !applying.value && !uncertain.value && (providerId.value === 0 || consent.value))
const invalidate = () => { version++; controller?.abort(); controller = null; generating.value = false; preview.value = null; error.value = '' }
watch([description, generateType, providerId, modelChoice], () => { invalidate(); consent.value = false }, { flush: 'sync' })
watch(() => [props.modelValue, props.rule?.id], () => { if (!applying.value) { invalidate(); description.value = ''; consent.value = false; uncertain.value = false } }, { flush: 'sync' })
onUnmounted(invalidate)
const close = (value: boolean) => { if (!value && !applying.value) { invalidate(); emit('update:modelValue', false) } }
const settings = () => { if (!generating.value && !applying.value) { consent.value = false; showConnections.value = true } }
const useConnection = (provider: AIProviderConfig) => { providerId.value = provider.id; modelChoice.value = choiceForProvider(provider); consent.value = false }
const generate = async () => {
  if (!canGenerate.value) return
  invalidate(); const token = version; const id = props.rule.id
  controller = new AbortController(); const signal = controller.signal
  generating.value = true
  try {
    const result = await mockApi.aiGenerate(id, { description: description.value.trim(), generate_type: generateType.value, provider_id: providerId.value, ...invocationFor(providerId.value, modelChoice.value), preview_only: true }, signal)
    if (token !== version || signal.aborted || !props.modelValue || props.rule?.id !== id) return
    if (result?.success === false || result?.preview_only !== true || result?.id !== id) throw new Error('后端未返回安全预览，请更新后端后重试；请检查旧版后端是否已修改规则')
    preview.value = result
  } catch (err) { if (token === version && !signal.aborted) error.value = getAIErrorMessage(err, '生成预览失败') }
  finally { if (token === version) generating.value = false }
}
const apply = async () => {
  if (!preview.value || applying.value || generating.value || uncertain.value || !Object.keys(proposal.value).length) return
  const id = props.rule.id; const changes = { ...proposal.value }
  applying.value = true
  let submitted = false
  try {
    try { await ElMessageBox.confirm(`将覆盖「${props.rule.name}」的预览字段。若规则已启用，会立即影响后续匹配流量。启用状态和其他配置保持不变。`, '确认修改 Mock 规则', { type: 'warning', confirmButtonText: '确认应用', cancelButtonText: '继续审核', closeOnClickModal: false }) } catch { return }
    submitted = true
    await mockApi.updateRule(id, changes, { silentError: true })
    ElMessage.success('预览数据已应用到规则')
    emit('success'); emit('update:modelValue', false)
  } catch (err) {
    uncertain.value = submitted
    error.value = `${getAIErrorMessage(err, '应用未完成')}。请刷新规则检查实际结果，不会自动重试。`
  } finally { applying.value = false }
}
</script>
<style scoped>
.generate-workspace { display: grid; gap: 16px; }
.generate-intro, .generate-preview > p { margin: 0; font-size: 12px; line-height: 1.7; color: var(--np-text-muted); }
.generate-rule { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 14px; border: 1px solid var(--np-border); background: var(--np-surface-soft); border-radius: 8px; }
.generate-rule code { width: 100%; overflow-wrap: anywhere; font-size: 12px; }
.generate-preview { display: grid; gap: 12px; border-top: 1px solid var(--np-border); padding-top: 16px; }
.generate-preview h3 { margin: 0; font-size: 15px; }
.generate-wait { display: flex; align-items: center; gap: 8px; color: var(--np-primary-strong); font-size: 12px; line-height: 1.7; }
.generate-footer { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.generate-footer .el-button { margin: 0; }
</style>
