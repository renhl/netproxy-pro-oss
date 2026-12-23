<template>
  <section class="ai-model-picker" aria-label="模型与参数">
    <div class="model-field"><label :for="modelInputId">{{ label || '使用模型' }}</label><el-select :id="modelInputId" :model-value="modelValue.model || ''" filterable allow-create default-first-option placeholder="选择或输入模型 ID" :disabled="disabled" :loading="loading" @update:model-value="changeModel"><el-option v-for="item in visibleModels" :key="item.id" :value="item.id" :label="`${item.name}${item.is_default ? ' · 推荐默认' : ''}${item.hidden ? ' · 隐藏' : ''}`" /></el-select></div>
    <div class="model-tools"><el-button text size="small" :disabled="disabled || loading || !canDiscover" @click="load(true)">刷新模型目录</el-button><el-checkbox v-model="includeHidden" :disabled="disabled">显示隐藏模型</el-checkbox><span v-if="catalog?.runtime_version">Codex {{ catalog.runtime_version }}</span><span v-if="catalog?.fetched_at">{{ catalog.cached ? '缓存' : '更新于' }} {{ new Date(catalog.fetched_at * 1000).toLocaleTimeString('zh-CN', { hour12: false }) }}</span></div>
    <p v-if="!canDiscover">保存接入后可获取目录；也可以先输入服务商提供的模型 ID。</p>
    <p v-if="error" role="status" class="model-warning">{{ error }} 当前选择不会被自动替换，可重试或手动填写。</p>
    <p v-else-if="catalog?.warning" :class="{ 'model-warning': catalog.stale }">{{ catalog.warning }}</p>
    <p v-if="selected?.description">{{ selected.description }}</p>
    <div v-if="providerType === 'codex'" class="model-field"><label :for="effortInputId">推理强度</label><el-select :id="effortInputId" :empty-values="[null, undefined]" :model-value="modelValue.reasoning_effort || ''" :disabled="disabled" @update:model-value="value => change({ reasoning_effort: value })"><el-option value="" label="使用模型默认强度" /><el-option v-for="effort in efforts" :key="effort" :value="effort" :label="effort" /></el-select><p v-if="modelValue.reasoning_effort && !selected?.reasoning_efforts.includes(modelValue.reasoning_effort)" class="model-warning">当前目录未确认此推理强度，请刷新目录或改用默认强度。</p></div>
    <p class="model-hint">切换模型不会自动调用。目录项不代表账号一定有权限或可用额度。</p>
  </section>
</template>
<script setup lang="ts">
import { computed, ref, watch, onUnmounted, getCurrentInstance } from 'vue'
import { aiAccessApi, aiAccessRevision, type AIModelChoice, type AICatalog } from '@/utils/aiAccess'
import { getAIErrorMessage } from '@/utils/aiApi'
const props = defineProps<{ modelValue: AIModelChoice; providerId?: number; providerType: string; disabled?: boolean; label?: string; bindRuntime?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: AIModelChoice] }>()
const catalog = ref<AICatalog | null>(null)
const loading = ref(false)
const includeHidden = ref(false)
const error = ref('')
const modelInputId = `ai-model-${getCurrentInstance()?.uid}`
const effortInputId = `${modelInputId}-effort`
const canDiscover = computed(() => props.providerType === 'codex' || Boolean(props.providerId))
const selected = computed(() => catalog.value?.models.find(item => item.id === props.modelValue.model || props.modelValue.model === 'default' && item.is_default))
const efforts = computed(() => [...new Set([...(selected.value?.reasoning_efforts || []), ...(props.modelValue.reasoning_effort ? [props.modelValue.reasoning_effort] : [])])])
const visibleModels = computed(() => {
  const rows = (catalog.value?.models || []).filter(item => includeHidden.value || !item.hidden || item.id === props.modelValue.model)
  const id = props.modelValue.model
  return id && !rows.some(item => item.id === id) ? [{ id, name: props.providerType === 'codex' && id === 'default' ? 'Codex 默认模型（安全调用模式）' : `${id} · 手动 / 未验证`, reasoning_efforts: [], hidden: false, is_default: false }, ...rows] : rows
})
const change = (value: Partial<AIModelChoice>) => emit('update:modelValue', { ...props.modelValue, ...value })
const changeModel = (model: string) => change({ model: model.trim(), reasoning_effort: '' })
let version = 0
let alive = true
const load = async (refresh = false) => {
  const token = ++version
  if (!canDiscover.value) { catalog.value = null; loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const result = await aiAccessApi.models(props.providerId, props.modelValue.runtime_id, refresh)
    if (!alive || token !== version) return
    if (!Array.isArray(result?.models)) throw new Error('模型目录格式不完整')
    catalog.value = result
    // Freeze the auto-discovered runtime for this task instead of silently changing executables later.
    if (props.bindRuntime !== false && props.providerType === 'codex' && !props.modelValue.runtime_id && result.runtime_id) change({ runtime_id: result.runtime_id })
  } catch (err) { if (alive && token === version) error.value = getAIErrorMessage(err, '模型目录读取失败') }
  finally { if (alive && token === version) loading.value = false }
}
watch(() => [props.providerId, props.providerType, props.modelValue.runtime_id, aiAccessRevision.value], () => { catalog.value = null; void load() }, { immediate: true })
onUnmounted(() => { alive = false; version++ })
</script>
<style scoped>
.ai-model-picker { display: grid; gap: 10px; min-width: 0; }
.model-field { display: grid; gap: 6px; min-width: 0; }
.model-field label { font-size: 12px; font-weight: 600; }
.model-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.model-tools span, .ai-model-picker p { font-size: 12px; color: var(--np-text-muted); margin: 0; line-height: 1.6; overflow-wrap: anywhere; }
.ai-model-picker .model-warning { color: #b45309; }
.ai-model-picker :deep(.el-select) { width: 100%; min-width: 0; }
.model-tools :deep(.el-checkbox__label) { font-size: 12px; }
</style>
