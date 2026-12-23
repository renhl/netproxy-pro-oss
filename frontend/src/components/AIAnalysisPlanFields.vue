<template>
  <div class="plan-fields">
    <el-form-item label="方案说明"><el-input :model-value="modelValue.description" type="textarea" :rows="2" maxlength="1000" @update:model-value="patch({ description: $event })" /></el-form-item>
    <el-form-item label="固定版本的分析技能"><el-select :model-value="skillBinding" clearable aria-label="方案技能版本" @update:model-value="selectSkill"><el-option v-for="row in skills" :key="binding(row)" :value="binding(row)" :label="`${row.name} · v${row.revision}`" /><el-option v-if="skillBinding && !skills.some(row => binding(row) === skillBinding)" :value="skillBinding" label="原技能版本失效 · 请重新绑定" disabled /></el-select></el-form-item>
    <AIProviderPicker :model-value="modelValue.model_choice?.provider_id || 0" :selection="modelValue.model_choice" :consent="false" :disabled="disabled" configuration-only @update:model-value="patch({ model_choice: { provider_id: $event } })" @update:selection="patch({ model_choice: $event })" />
    <p>不绑定接入时，使用方案后仍须主动选择模型。默认模型/运行时项遵循接入当前默认配置，调用前重新确认。</p>
    <el-form-item label="固定版本的 MCP 服务"><el-select :model-value="mcpBindings" multiple aria-label="方案 MCP 版本" @update:model-value="selectServers"><el-option v-for="row in servers" :key="binding(row)" :value="binding(row)" :label="`${row.name} · v${row.revision}`" /><el-option v-for="pin in missingServers" :key="binding(pin)" :value="binding(pin)" :label="`原服务 ${pin.id} · v${pin.revision} 已失效`" disabled /></el-select></el-form-item>
    <el-form-item v-for="pin in modelValue.mcps || []" :key="pin.id" :label="`${resources.find(row => row.id === pin.id)?.name || pin.id} · 工具白名单`"><el-input :model-value="pin.tools.join('\n')" type="textarea" :rows="2" :aria-label="`方案工具白名单 ${pin.id}`" placeholder="每行一个工具名称，例如 read_file；留空禁止工具调用" @update:model-value="setTools(pin.id, $event)" /></el-form-item>
    <el-alert title="方案不是永久授权" description="这里只保存配置与版本引用，不保存请求、正文、取证参数、证据或发送同意。每次连接、取证和模型发送仍须确认；依赖变化时阻止使用，不自动改绑。" type="info" :closable="false" />
  </div>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import AIProviderPicker from './AIProviderPicker.vue'
import type { AIExtension } from '@/utils/aiExtensions'
const props = defineProps<{ modelValue: any; resources: AIExtension[]; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: any] }>()
const patch = (value: any) => emit('update:modelValue', { ...props.modelValue, ...value })
const binding = (row: {id: string; revision: number}) => `${row.id}@${row.revision}`
const pinFor = (value: string) => { const [id, revision] = value.split('@'); return { id, revision: Number(revision) } }
const skills = computed(() => props.resources.filter(row => row.kind === 'skill' && row.enabled))
const servers = computed(() => props.resources.filter(row => row.kind === 'mcp' && row.enabled))
const skillBinding = computed(() => props.modelValue.skill ? binding(props.modelValue.skill) : '')
const mcpBindings = computed(() => (props.modelValue.mcps || []).map(binding))
const missingServers = computed(() => (props.modelValue.mcps || []).filter((pin: any) => !servers.value.some(row => binding(row) === binding(pin))))
const selectSkill = (value: string) => patch({ skill: value ? pinFor(value) : null })
const selectServers = (values: string[]) => patch({ mcps: values.map(value => { const pin = pinFor(value); return { ...pin, tools: props.modelValue.mcps?.find((old: any) => old.id === pin.id)?.tools || [] } }) })
const setTools = (id: string, value: string) => patch({ mcps: props.modelValue.mcps.map((pin: any) => pin.id === id ? { ...pin, tools: value.split('\n') } : pin) })
</script>
<style scoped>
.plan-fields { display: grid; gap: 12px; min-width: 0; }.plan-fields p { color: var(--np-text-muted); font-size: 12px; line-height: 1.7; }
</style>
