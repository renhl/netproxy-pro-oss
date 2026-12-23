<template>
  <section class="ai-connections" aria-label="AI 接入管理">
    <header class="connections-heading"><div><h3>AI 接入与模型</h3><p>设置负责账号、客户端和默认值；助手可以为每次任务单独选择模型。</p></div><el-button :disabled="busy || loading" @click="reload">刷新接入</el-button></header>
    <el-alert v-if="error" :title="error" type="warning" :closable="false" />
    <div class="connections-layout">
      <aside class="connections-list"><h4>我的接入</h4><button v-for="provider in providers" :key="provider.id" type="button" :disabled="busy" :class="{ active: selectedId === provider.id }" @click="select(provider)"><strong>{{ provider.name }}</strong><span>{{ provider.provider_type === 'codex' ? '本机客户端 · 云端模型' : 'API 服务' }}{{ provider.is_default ? ' · 默认' : '' }}</span><small>{{ provider.enabled ? '已保存 · 调用状态见验证结果' : '已停用' }}</small></button><p v-if="!providers.length">尚未添加接入。本地规则仍可使用。</p><div class="connections-add"><el-button :disabled="busy" @click="create('codex')">添加 Codex</el-button><el-button :disabled="busy" @click="create('openai')">添加 API 服务</el-button></div><div class="local-rule-card"><strong>仅本地规则</strong><p>无需安装和登录，不调用模型。始终保留在助手中。</p></div></aside>
      <div class="connections-editor">
        <template v-if="editing">
          <div class="editor-title"><h4>{{ selectedId ? '接入设置' : '新增接入' }}</h4><el-tag :type="dirty ? 'warning' : 'info'">{{ dirty ? '有未保存修改' : '配置已保存' }}</el-tag></div>
          <el-form label-position="top" :disabled="busy">
            <div class="connection-two-cols"><el-form-item label="接入类型"><el-select v-model="form.provider_type" :disabled="Boolean(selectedId)" @change="applyPreset"><el-option v-for="(preset, type) in presets" :key="type" :value="type" :label="preset.label" /></el-select></el-form-item><el-form-item label="配置名称"><el-input v-model="form.name" maxlength="120" /></el-form-item></div>
            <CodexSetupPanel v-if="form.provider_type === 'codex'" v-model="form.runtime_id" :disabled="busy" @busy="setupBusy = $event" @ready="runtimeReady = $event" />
            <template v-else><el-form-item label="接口基础地址"><el-input v-model="form.base_url" placeholder="https://api.openai.com/v1" /></el-form-item><el-form-item label="API 密钥"><el-input v-model="form.api_key" type="password" show-password autocomplete="off" :placeholder="selected?.has_api_key ? '留空保留已保存密钥；不会显示原文' : '填写服务商提供的密钥；本机服务可按需留空'" /><div v-if="selected?.has_api_key" class="key-actions"><span>已保存：{{ selected.api_key_masked || '••••••••' }}</span><el-button text size="small" type="danger" @click="clearKey">清除已保存密钥</el-button></div></el-form-item></template>
            <AIModelPicker :model-value="modelChoice" :provider-id="selectedId || undefined" :provider-type="form.provider_type" :disabled="busy" :bind-runtime="false" label="默认模型" @update:model-value="setModel" />
            <details class="connection-advanced"><summary>高级参数</summary><div class="connection-two-cols"><el-form-item v-if="form.provider_type !== 'codex'" label="温度参数（服务商支持时生效）"><el-input-number v-model="form.temperature" :min="0" :max="2" :step="0.1" /></el-form-item><el-form-item label="请求超时（秒）"><el-input-number v-model="form.timeout_seconds" :min="5" :max="180" :step="5" /></el-form-item></div><p>Codex 不展示未接入的温度参数；推理强度按模型目录提供。更换接入类型请新增配置，避免误用旧密钥。</p></details>
            <div class="connection-switches"><el-checkbox v-model="form.enabled">启用接入</el-checkbox><el-checkbox v-model="form.is_default" :disabled="!form.enabled">设为默认接入</el-checkbox></div>
          </el-form>
          <el-alert v-if="feedback" :title="feedback.message" :type="feedback.type" :closable="false" />
          <p class="connection-disclosure">保存只更新本机配置。测试模型会发送一份内置示例并可能计费，不发送抓包数据；已保存不代表已验证。</p>
          <div class="connection-actions"><el-button v-if="selectedId" :disabled="busy" type="danger" plain @click="remove">删除接入</el-button><el-button :disabled="busy || setupBusy || !canUseRuntime || uncertain || dirty || !selectedId" @click="test">测试模型…</el-button><el-button :disabled="busy || setupBusy || !canUseRuntime || uncertain" @click="save(true)">保存并测试…</el-button><el-button type="primary" :loading="saving" :disabled="uncertain || busy && !saving" @click="save(false)">保存配置</el-button><el-button v-if="taskMode && selectedId" :disabled="busy || setupBusy || !canUseRuntime || uncertain || dirty || !selected?.enabled" type="primary" plain @click="use">用于当前任务</el-button></div>
        </template>
        <div v-else class="connections-empty"><h4>先选择一种接入方式</h4><p>已有 Codex 可以复用本机登录；没有安装，也可以添加 Codex 后下载应用专用版本。API 接入则使用你自己的服务商配置。</p><el-button @click="create('codex')">配置 Codex</el-button><el-button @click="create('openai')">配置 API 服务</el-button></div>
      </div>
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import { aiApi, getAIErrorMessage, type AIProviderConfig, type AIProviderPayload, type AIProviderPreset, type AIProviderType } from '@/utils/aiApi'
import { notifyAIAccessChanged, type AIModelChoice } from '@/utils/aiAccess'
import AIModelPicker from './AIModelPicker.vue'
import CodexSetupPanel from './CodexSetupPanel.vue'
defineProps<{ taskMode?: boolean }>()
const emit = defineEmits<{ use: [provider: AIProviderConfig] }>()
const providers = ref<AIProviderConfig[]>([])
const presets = ref<Record<string, AIProviderPreset>>({ codex: { label: '本机 Codex', model: 'default', base_url: 'local://codex' }, openai: { label: 'OpenAI 原生', model: 'gpt-4.1-mini', base_url: 'https://api.openai.com/v1' }, custom: { label: '自定义兼容服务', model: 'custom-model', base_url: 'http://127.0.0.1:18080/v1' } })
const form = reactive({ name: '', provider_type: 'openai' as AIProviderType, base_url: '', api_key: '', model: '', runtime_id: '', reasoning_effort: '', enabled: true, is_default: false, temperature: 0.2, timeout_seconds: 45 })
const selectedId = ref<number | null>(null)
const selected = computed(() => providers.value.find(item => item.id === selectedId.value))
const editing = ref(false)
const snapshot = ref('')
const dirty = computed(() => editing.value && snapshot.value !== JSON.stringify(form))
const setupBusy = ref(false)
const runtimeReady = ref(false)
const canUseRuntime = computed(() => form.provider_type !== 'codex' || runtimeReady.value)
const uncertain = ref(false)
const saving = ref(false)
const testing = ref(false)
const mutating = ref(false)
const loading = ref(false)
const busy = computed(() => saving.value || testing.value || mutating.value)
const feedback = ref<{ message: string; type: 'success' | 'warning' | 'error' } | null>(null)
const error = ref('')
let alive = true
let version = 0
watch(() => JSON.stringify(form), () => { feedback.value = null }, { flush: 'sync' })
const modelChoice = computed<AIModelChoice>(() => ({ model: form.model, runtime_id: form.runtime_id, reasoning_effort: form.reasoning_effort }))
const setModel = (choice: AIModelChoice) => { form.model = choice.model || ''; form.runtime_id = choice.runtime_id || ''; form.reasoning_effort = choice.reasoning_effort || '' }
const fill = (provider: AIProviderConfig) => {
  selectedId.value = provider.id; editing.value = true; uncertain.value = false
  Object.assign(form, { name: provider.name, provider_type: provider.provider_type, base_url: provider.base_url, api_key: '', model: provider.model, runtime_id: provider.runtime_id || '', reasoning_effort: provider.reasoning_effort || '', enabled: provider.enabled, is_default: provider.is_default, temperature: provider.temperature, timeout_seconds: provider.timeout_seconds })
  snapshot.value = JSON.stringify(form)
}
const canClose = async () => {
  if (busy.value) { ElMessage.info('正在保存或验证，请等待结果'); return false }
  if (!dirty.value) return true
  try { await ElMessageBox.confirm('有未保存的接入修改，离开后这些修改会丢失。', '保留当前修改？', { confirmButtonText: '放弃修改并继续', cancelButtonText: '继续编辑', type: 'warning' }); return true } catch { return false }
}
const select = async (provider: AIProviderConfig) => { if (provider.id !== selectedId.value && await canClose()) fill(provider) }
const applyPreset = () => {
  const preset = presets.value[form.provider_type] || presets.value.custom
  Object.assign(form, { name: preset.label, base_url: preset.base_url, model: preset.model || 'default', runtime_id: '', reasoning_effort: '', api_key: '', timeout_seconds: form.provider_type === 'codex' ? 120 : 45 })
}
const create = async (type: AIProviderType) => {
  if (!await canClose()) return
  selectedId.value = null; editing.value = true; uncertain.value = false; form.provider_type = type; applyPreset(); form.enabled = true; form.is_default = !providers.value.length
  snapshot.value = ''
}
const reload = async (check = true) => {
  if (check && !await canClose()) return
  const token = ++version
  loading.value = true; error.value = ''
  try {
    const result = await aiApi.listProviders()
    if (!result.success || !Array.isArray(result.data)) throw new Error('接入列表格式异常')
    if (!alive || token !== version) return
    providers.value = result.data
    const current = result.data.find(item => item.id === selectedId.value) || result.data.find(item => item.is_default) || result.data[0]
    if (current) fill(current); else { editing.value = false; selectedId.value = null; uncertain.value = false }
  } catch (err) { if (alive && token === version) error.value = getAIErrorMessage(err, '读取接入失败') }
  finally { if (alive && token === version) loading.value = false }
}
const confirmTest = async () => {
  try { await ElMessageBox.confirm(`将使用「${form.name} · ${form.model}」发送一份内置示例，实际调用模型，可能产生费用。不发送你的抓包记录。`, '确认测试模型', { confirmButtonText: '确认调用并测试', cancelButtonText: '取消', closeOnClickModal: false }); return true } catch { return false }
}
const runTest = async (id: number) => {
  const label = `${form.name} · ${form.model}`
  testing.value = true
  try { const result = await aiApi.testProvider(id); feedback.value = { type: result.success ? 'success' : 'warning', message: `${label}：${result.message || '验证结果未知'}（${new Date().toLocaleTimeString('zh-CN', { hour12: false })}）` } }
  catch (err) { feedback.value = { type: 'error', message: `${label}：${getAIErrorMessage(err, '模型验证失败')}` } }
  finally { testing.value = false }
}
const test = async () => { if (busy.value || setupBusy.value || !canUseRuntime.value || uncertain.value || dirty.value || !selectedId.value || !await confirmTest()) return; await runTest(selectedId.value) }
const save = async (testAfter: boolean) => {
  if (busy.value || uncertain.value || testAfter && (setupBusy.value || !canUseRuntime.value)) return
  if (!form.name.trim() || !form.model.trim() || !form.base_url.trim()) { error.value = '请填写配置名称、默认模型和 API 地址'; return }
  if (selected.value?.has_api_key && selected.value.base_url !== form.base_url.trim() && !form.api_key.trim()) {
    try { await ElMessageBox.confirm(`新地址 ${form.base_url.trim()} 将沿用已保存的密钥，刷新目录和模型调用都会把密钥发送到该地址。请确认它属于可信的同一服务商。`, '确认更换密钥发送地址', { confirmButtonText: '确认沿用密钥', cancelButtonText: '返回检查', type: 'warning' }) } catch { return }
  }
  if (testAfter && !await confirmTest()) return
  saving.value = true; error.value = ''
  try {
    const { api_key, ...rest } = form
    const payload: AIProviderPayload = { ...rest, name: form.name.trim(), model: form.model.trim(), base_url: form.base_url.trim(), ...(api_key.trim() ? { api_key: api_key.trim() } : {}) }
    const result = selectedId.value ? await aiApi.updateProvider(selectedId.value, payload) : await aiApi.createProvider(payload)
    if (!result.success || !result.data?.id) throw new Error('保存结果不明确，请先刷新列表检查，不要重复新建')
    providers.value = [...providers.value.filter(item => item.id !== result.data.id).map(item => result.data.is_default ? { ...item, is_default: false } : item), result.data]
    fill(result.data); notifyAIAccessChanged()
    feedback.value = { type: 'success', message: '接入配置已保存；尚不代表模型调用已验证' }
    if (testAfter) await runTest(result.data.id)
  } catch (err: any) { uncertain.value = !err?.response?.status || err.response.status >= 500; error.value = `${getAIErrorMessage(err, '保存失败')}。${uncertain.value ? '结果不确定，已暂停重复保存，请先刷新接入并核对。' : '请修正后手动保存。'}` }
  finally { saving.value = false }
}
const clearKey = async () => {
  if (!selectedId.value || busy.value) return
  try { await ElMessageBox.confirm('清除后需要重新填写密钥才能调用需要鉴权的服务商。此操作立即保存。', '清除已保存密钥', { type: 'warning' }) } catch { return }
  mutating.value = true
  try { const result = await aiApi.updateProvider(selectedId.value, { api_key: '' }); if (!result.success) throw new Error('未确认清除结果'); providers.value = providers.value.map(p => p.id === result.data.id ? result.data : p); form.api_key = ''; notifyAIAccessChanged(); feedback.value = { type: 'success', message: '已清除密钥；其他未保存修改保持不变' } }
  catch (err) { error.value = getAIErrorMessage(err, '清除结果未知，请刷新检查') }
  finally { mutating.value = false }
}
const remove = async () => {
  if (!selectedId.value || busy.value) return
  try { await ElMessageBox.confirm('删除此接入及其保存的 API 密钥。不会卸载 Codex 或退出官方账号。', '删除接入', { type: 'warning' }) } catch { return }
  mutating.value = true
  try { const result = await aiApi.deleteProvider(selectedId.value); if (result.success === false) throw new Error('未确认删除结果'); selectedId.value = null; editing.value = false; await reload(false); notifyAIAccessChanged() }
  catch (err) { error.value = getAIErrorMessage(err, '删除结果未知，请刷新检查') }
  finally { mutating.value = false }
}
const use = () => { if (selected.value && !dirty.value && !busy.value && !setupBusy.value && canUseRuntime.value && !uncertain.value) emit('use', selected.value) }
onMounted(async () => { await reload(false); try { const result = await aiApi.getProviderPresets(); if (alive && result.success) presets.value = { ...presets.value, ...result.data } } catch {} })
onUnmounted(() => { alive = false; version++ })
defineExpose({ canClose })
</script>
<style scoped>
.ai-connections { min-width: 0; }
.connections-heading, .editor-title { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; flex-wrap: wrap; }
.connections-heading h3, .connections-list h4, .editor-title h4 { margin: 0; font-size: 16px; }
.ai-connections p { color: var(--np-text-muted); font-size: 12px; line-height: 1.7; }
.connections-layout { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 22px; }
.connections-list { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.connections-list > button { display: grid; gap: 6px; padding: 14px; text-align: left; background: #fff; border: 1px solid var(--np-border); border-radius: 10px; cursor: pointer; overflow-wrap: anywhere; }
.connections-list > button.active { border-color: var(--np-primary); background: var(--np-primary-light); }
.connections-list span, .connections-list small { font-size: 12px; color: var(--np-text-muted); }
.connections-add { display: flex; flex-wrap: wrap; gap: 8px; }
.connections-add .el-button { margin: 0; }
.connections-editor { min-width: 0; padding: 20px; border: 1px solid var(--np-border); border-radius: 12px; background: #fff; }
.connection-two-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.connection-advanced { margin-top: 18px; font-size: 12px; }
.connection-advanced summary { cursor: pointer; padding: 10px 0; }
.connection-switches, .connection-actions, .key-actions { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.connection-actions { margin-top: 12px; }
.connection-actions .el-button { margin: 0; }
.local-rule-card { background: var(--np-surface-soft); padding: 14px; border-radius: 10px; font-size: 13px; }
.key-actions { width: 100%; justify-content: space-between; font-size: 12px; }
.connections-editor :deep(.el-select) { width: 100%; min-width: 0; }
.connections-editor :deep(.el-form-item__content) { min-width: 0; }
@media (max-width: 900px) { .connections-layout { grid-template-columns: minmax(0, 1fr); } .connections-editor { padding: 14px; } }
@media (max-width: 480px) { .connection-two-cols { grid-template-columns: minmax(0, 1fr); gap: 0; } }
</style>
