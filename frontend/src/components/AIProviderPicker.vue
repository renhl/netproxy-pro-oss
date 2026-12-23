<template>
  <section class="ai-provider-picker" aria-label="本次任务的模型">
    <div class="provider-label"><strong>接入方式</strong><el-button v-if="!configurationOnly" text size="small" :disabled="disabled" @click="emit('settings')">管理接入与模型</el-button></div>
    <el-select :model-value="modelValue" aria-label="本次任务的接入" :disabled="disabled || selectionLocked" :loading="loading" @update:model-value="selectProvider">
      <el-option :value="0" label="仅本地规则 · 不调用模型" />
      <el-option v-for="provider in providers.filter(item => item.enabled)" :key="provider.id" :value="provider.id" :label="`${provider.name}${provider.is_default ? '（默认接入）' : ''}`" />
      <el-option v-if="modelValue && !selected" :value="modelValue" label="原接入已失效 · 请重新选择" disabled />
    </el-select>
    <p v-if="configurationOnly">仅保存模型偏好，不测试接入或调用模型。选择本地规则表示不绑定接入。</p><p v-else-if="modelValue === 0">不发送给模型服务；本地规则能力有限，结果会明确标注来源。</p>
    <template v-if="modelValue !== 0 && selected"><AIModelPicker :model-value="effectiveChoice" :provider-id="selected.id" :provider-type="selected.provider_type" :disabled="disabled || selectionLocked" @update:model-value="changeChoice" /><p>只使用本次选择，不修改接入的默认模型。本机 Codex 是云端模型客户端，不代表离线或免费。</p></template>
    <p v-else-if="modelValue !== 0" class="provider-error">接入配置已失效，不会自动换账号。请选择其他接入或仅本地规则。</p>
    <p v-if="error" class="provider-error">{{ error }} <el-button text size="small" @click="load">重试读取</el-button></p>
    <el-checkbox v-if="modelValue !== 0 && !configurationOnly" :model-value="consent" :disabled="disabled || !selected" @update:model-value="emit('update:consent', Boolean($event))">我已检查发送内容，同意交给此模型处理</el-checkbox>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { aiApi, type AIProviderConfig, getAIErrorMessage } from '@/utils/aiApi'
import { aiAccessRevision, choiceForProvider, type AIModelChoice } from '@/utils/aiAccess'
import AIModelPicker from './AIModelPicker.vue'
const props = defineProps<{ modelValue: number; selection?: AIModelChoice; consent: boolean; disabled?: boolean; active?: boolean; configurationOnly?: boolean; selectionLocked?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [id: number]; 'update:selection': [choice: AIModelChoice]; 'update:consent': [value: boolean]; settings: [] }>()
const providers = ref<AIProviderConfig[]>([])
const loading = ref(false)
const error = ref('')
const selected = computed(() => providers.value.find(item => item.enabled && item.id === props.modelValue))
const effectiveChoice = computed(() => props.selection?.provider_id === props.modelValue ? props.selection : selected.value ? choiceForProvider(selected.value) : {})
let alive = true
let version = 0
const changeChoice = (value: AIModelChoice) => { emit('update:selection', { ...value, provider_id: props.modelValue }); emit('update:consent', false) }
const load = async () => {
  const token = ++version
  loading.value = true; error.value = ''
  try {
    const result = await aiApi.listProviders()
    if (!result.success || !Array.isArray(result.data)) throw new Error('接入列表格式异常')
    if (alive && token === version) {
      providers.value = result.data
      if (props.modelValue && !selected.value) emit('update:consent', false)
      if (selected.value && props.selection?.provider_id !== props.modelValue) changeChoice(choiceForProvider(selected.value))
    }
  } catch (err) { if (alive && token === version) error.value = getAIErrorMessage(err, '暂时无法读取接入；仍可使用本地规则') }
  finally { if (alive && token === version) loading.value = false }
}
const selectProvider = (id: number) => {
  const provider = providers.value.find(item => item.id === id)
  emit('update:modelValue', id)
  emit('update:selection', provider ? choiceForProvider(provider) : {})
  emit('update:consent', false)
}
onMounted(load)
watch(() => props.active, value => { if (value) void load() })
watch(aiAccessRevision, () => { emit('update:consent', false); void load() })
onUnmounted(() => { alive = false; version++ })
</script>
<style scoped>
.ai-provider-picker { display: grid; gap: 12px; padding: 16px; border: 1px solid var(--np-border); border-radius: 10px; background: #fff; min-width: 0; }
.provider-label { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; font-size: 13px; }
.ai-provider-picker p { margin: 0; font-size: 12px; line-height: 1.6; color: var(--np-text-muted); }
.ai-provider-picker .provider-error { color: #b45309; }
.ai-provider-picker :deep(.el-checkbox) { height: auto; white-space: normal; }
.ai-provider-picker :deep(.el-checkbox__label) { white-space: normal; line-height: 1.6; font-size: 12px; }
</style>
