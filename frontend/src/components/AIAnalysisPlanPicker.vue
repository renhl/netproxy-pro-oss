<template>
  <section class="plan-picker" aria-label="复用分析方案">
    <div class="plan-actions"><strong>分析方案</strong><el-button text :disabled="busy || disabled" @click="emit('manage')">管理方案</el-button><el-button text :disabled="busy || disabled" @click="emit('save')">当前配置另存为方案</el-button></div>
    <div class="plan-actions"><el-select v-model="selectedId" :disabled="busy || disabled" clearable placeholder="选择已启用的方案" aria-label="选择分析方案"><el-option v-for="row in plans" :key="row.id" :value="row.id" :label="`${row.name} · v${row.revision}`" /></el-select><el-button :disabled="busy || disabled || !selected" @click="apply">审核并应用方案…</el-button></div>
    <p v-if="active">已应用 {{ active.name }} · v{{ active.revision }}，模型与技能按方案绑定，工具仍逐次确认。<el-button text :disabled="busy || disabled" @click="emit('clear')">解除方案</el-button></p>
    <p v-else>方案不保存本次问题、正文或证据，也不继承发送同意。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { extensionApi, extensionRevision, type AIExtension } from '@/utils/aiExtensions'
import { getAIErrorMessage } from '@/utils/aiApi'
const props = defineProps<{ active?: AIExtension | null; disabled?: boolean; initialId?: string }>()
const emit = defineEmits<{ apply: [plan: AIExtension]; clear: []; save: []; manage: []; busy: [value: boolean] }>()
const plans = ref<AIExtension[]>([]), selectedId = ref(props.active?.id || props.initialId || ''), error = ref(''), busy = ref(false)
const selected = computed(() => plans.value.find(row => row.id === selectedId.value))
let alive = true, version = 0
const load = async () => { const token = ++version; try { const rows = await extensionApi.list(); if (alive && token === version) plans.value = rows.filter(row => row.kind === 'plan' && row.enabled) } catch (e) { if (alive && token === version) error.value = getAIErrorMessage(e, '无法读取方案') } }
const apply = async () => {
  if (busy.value || props.disabled || !selected.value) return
  busy.value = true; emit('busy', true); error.value = ''
  try {
    const resolved = await extensionApi.resolvePlan(selected.value)
    if (!alive) return
    const details = resolved.dependencies.map((row: AIExtension) => `${row.name} · v${row.revision}`).join('、') || '无技能或 MCP 绑定'
    try { await ElMessageBox.confirm(`方案：${resolved.plan.name} · v${resolved.plan.revision}\n依赖：${details}\n模型选择：${JSON.stringify(resolved.plan.model_choice)}\n工具白名单：${JSON.stringify(resolved.plan.mcps)}\n\n将替换技能、模型和工具范围，清除已取证内容；保留问题、预期和备注。不会连接工具或调用模型。`, '确认应用分析方案', { type: 'warning', confirmButtonText: '应用并重新审核', cancelButtonText: '保留当前配置', closeOnClickModal: false }) } catch { return }
    if (alive) emit('apply', resolved.plan)
  } catch (e) { if (alive) error.value = getAIErrorMessage(e, '无法应用方案') }
  finally { if (alive) { busy.value = false; emit('busy', false) } }
}
watch(extensionRevision, load)
onMounted(load)
onUnmounted(() => { alive = false; version++; emit('busy', false) })
</script>
<style scoped>
.plan-picker { display: grid; gap: 12px; min-width: 0; padding: 16px; border: 1px solid var(--np-border); border-radius: 12px; }.plan-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }.plan-actions .el-select { flex: 1 1 180px; min-width: 0; }.plan-actions .el-button { margin: 0; }.plan-picker p { font-size: 12px; line-height: 1.7; color: var(--np-text-muted); margin: 0; }
</style>
