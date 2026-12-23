<template>
  <section class="evidence-picker" aria-label="技能与取证">
    <div class="evidence-heading"><strong>技能与证据</strong><el-button text :disabled="busy" @click="emit('manage')">管理 Skills / MCP</el-button></div>
    <label for="analysis-skill">分析技能</label><el-select id="analysis-skill" v-model="skillId" :disabled="busy || Boolean(plan)" clearable aria-label="分析技能" @change="invalidate"><el-option v-for="row in skills" :key="row.id" :label="`${row.name} · v${row.revision}`" :value="row.id" /></el-select>
    <small>不选技能时使用基础根因分析。仅本地规则不执行 Skill；需要主动选择模型。</small>
    <label for="analysis-evidence-notes">补充证据或代码片段</label><el-input id="analysis-evidence-notes" v-model="notes" type="textarea" :rows="4" maxlength="20000" :disabled="busy" placeholder="可粘贴脱敏日志、代码及行号；不要粘贴密钥。不会自动读取描述中的路径。" @input="invalidate" />
    <details><summary>通过 MCP 获取更多证据（可选，逐次确认）</summary>
      <div class="evidence-tool-form"><el-select v-model="serverId" :disabled="busy" placeholder="选择已启用的 MCP" aria-label="取证 MCP 服务" @change="catalog = null; toolName = ''"><el-option v-for="row in servers" :key="row.id" :label="row.name" :value="row.id" /></el-select><el-button :disabled="busy || !server" @click="connect">连接并发现工具…</el-button>
        <template v-if="catalog"><el-select v-model="toolName" :disabled="busy" aria-label="取证工具" @change="fillArguments"><el-option v-for="tool in allowedTools" :key="tool.name" :label="tool.name" :value="tool.name" /></el-select><p>{{ chosenTool?.description }}</p><details><summary>工具参数定义</summary><JsonViewer :data="chosenTool?.inputSchema || {}" :rows="4" /></details><el-input v-model="argumentsText" type="textarea" :rows="4" :disabled="busy" aria-label="取证参数 JSON" /><el-button :disabled="busy || !toolName || evidenceRows.length >= 8" @click="takeEvidence">确认参数并取证…</el-button></template>
      </div>
    </details>
    <div v-for="(row,index) in evidenceRows" :key="row.evidence_id" class="evidence-row"><strong>{{ row.server }} · {{ row.tool }}</strong><small>已取证 {{ row.duration_ms }} ms · 请审核后再交给模型</small><el-input v-model="row.text" type="textarea" :rows="5" :disabled="busy" :aria-label="`审核证据 ${index + 1}`" @input="invalidate" /><el-button :disabled="busy" text @click="evidenceRows.splice(index, 1); invalidate()">移除此证据</el-button></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div class="evidence-actions"><el-button :disabled="busy" @click="prepare">生成技能与证据发送预览</el-button><el-button v-if="busy && controller" @click="controller.abort()">停止等待取证</el-button></div>
    <template v-if="modelValue?.snapshot_id"><el-alert title="扩展快照已准备，请检查下面的完整内容" description="不会执行技能中的脚本、Jira、知识库写入或自动调用 MCP。开始分析前还需确认模型发送。" type="info" :closable="false" /><details open><summary>查看将发送的 Skill 与证据</summary><JsonViewer :data="modelValue.preview" :rows="8" title="扩展内容预览" /></details></template>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { extensionApi, extensionRevision, mcpWarning, type AIExtension } from '@/utils/aiExtensions'
import { getAIErrorMessage } from '@/utils/aiApi'
import JsonViewer from './JsonViewer.vue'
import { planBinding } from '@/utils/aiAnalysisPlans'
const props = defineProps<{ modelValue: any; initialSkillId?: string; initialDraft?: any; plan?: AIExtension | null }>()
const emit = defineEmits<{ 'update:modelValue': [value: any]; busy: [value: boolean]; manage: []; draft: [value: any] }>()
const resources = ref<AIExtension[]>([]), skillId = ref(props.initialDraft?.skillId ?? props.modelValue?.preview?.skill?.id ?? props.initialSkillId ?? ''), serverId = ref('')
const notes = ref(props.initialDraft?.notes ?? props.modelValue?.preview?.notes ?? ''), evidenceRows = ref<any[]>(JSON.parse(JSON.stringify(props.initialDraft?.evidenceRows ?? props.modelValue?.evidenceRows ?? [])))
const catalog = ref<any>(null), toolName = ref(''), argumentsText = ref('{}'), busy = ref(false), error = ref('')
const controller = ref<AbortController | null>(null)
let mounted = true
const skills = computed(() => resources.value.filter(row => row.kind === 'skill' && row.enabled))
const servers = computed(() => resources.value.filter(row => row.kind === 'mcp' && row.enabled && (!props.plan || props.plan.mcps.some((pin: any) => pin.id === row.id && pin.revision === row.revision))))
const server = computed(() => servers.value.find(row => row.id === serverId.value))
const allowedTools = computed(() => (catalog.value?.tools || []).filter((tool: any) => !props.plan || props.plan.mcps.find((pin: any) => pin.id === serverId.value)?.tools.includes(tool.name)))
const chosenTool = computed(() => allowedTools.value.find((tool: any) => tool.name === toolName.value))
const invalidate = () => emit('update:modelValue', null)
const run = async (action: () => Promise<void>, cancellable = false) => { if (busy.value) return; busy.value = true; emit('busy', true); error.value = ''; if (cancellable) controller.value = new AbortController(); try { await action() } catch (e) { if (mounted) error.value = getAIErrorMessage(e, '操作未完成；外部工具可能已执行，请核对，不自动重试') } finally { if (mounted) { busy.value = false; emit('busy', false); controller.value = null } } }
const load = async () => { const result = await extensionApi.list(); if (mounted) resources.value = result }
const confirm = async (text: string, title: string) => { try { await ElMessageBox.confirm(text, title, { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消', closeOnClickModal: false }); return true } catch { return false } }
const connect = () => run(async () => { const row = server.value!; if (!await confirm(mcpWarning(row), '确认连接取证服务')) return; const result = await extensionApi.discover(row, controller.value!.signal, planBinding(props.plan)); if (mounted) { catalog.value = result; toolName.value = '' } }, true)
const fillArguments = () => { const schema = chosenTool.value?.inputSchema || {}; argumentsText.value = JSON.stringify(Object.fromEntries((schema.required || []).map((key: string) => [key, schema.properties?.[key]?.type === 'integer' ? 1 : ''])), null, 2) }
const takeEvidence = () => run(async () => { const row = server.value!; const args = JSON.parse(argumentsText.value); if (!await confirm(`${mcpWarning(row)}\n\n工具：${toolName.value}\n参数：${JSON.stringify(args, null, 2)}\n只确认本次调用，返回内容还需审核后才能发送模型。`, '确认工具调用')) return; const result = await extensionApi.collect(row, catalog.value.catalog_id, toolName.value, args, controller.value!.signal, planBinding(props.plan)); if (mounted) { evidenceRows.value.push(result); invalidate() } }, true)
const prepare = () => run(async () => { const skill = skills.value.find(row => row.id === skillId.value); if (skillId.value && !skill) throw new Error('技能未启用或已删除，请重新选择'); const result = await extensionApi.prepare({ ...planBinding(props.plan), skill_id: skill?.id, revision: skill?.revision, notes: notes.value, evidence: evidenceRows.value.map(row => ({ evidence_id: row.evidence_id, text: row.text })) }); if (mounted) emit('update:modelValue', { ...result, evidenceRows: JSON.parse(JSON.stringify(evidenceRows.value)) }) })
watch([skillId, notes, evidenceRows, resources, serverId, toolName], () => {
  const mcps = new Map<string, any>()
  const add = (id: string, revision: number, tool: string) => { if (!id || !revision || !tool) return; const pin = mcps.get(id) || { id, revision, tools: [] }; if (pin.revision === revision && !pin.tools.includes(tool)) pin.tools.push(tool); mcps.set(id, pin) }
  for (const row of evidenceRows.value) add(row.resource_id, row.resource_revision, row.tool)
  if (server.value && chosenTool.value) add(server.value.id, server.value.revision, toolName.value)
  const skill = skills.value.find(row => row.id === skillId.value)
  emit('draft', JSON.parse(JSON.stringify({ skillId: skillId.value, skill: skill ? { id: skill.id, revision: skill.revision } : null, notes: notes.value, evidenceRows: evidenceRows.value, mcps: [...mcps.values()] })))
}, { deep: true, immediate: true, flush: 'sync' })
watch(extensionRevision, () => { invalidate(); catalog.value = null; void run(load) })
onMounted(() => run(load))
onUnmounted(() => { mounted = false; controller.value?.abort(); emit('busy', false) })
</script>
<style scoped>
.evidence-picker { display: grid; gap: 12px; padding: 18px; border: 1px solid var(--np-border); border-radius: 12px; min-width: 0; }.evidence-picker > * { min-width: 0; }.evidence-heading,.evidence-actions { display: flex; gap: 8px; justify-content: space-between; flex-wrap: wrap; align-items: center; }.evidence-picker label { font-weight: 600; font-size: 13px; }.evidence-picker small,.evidence-picker p { font-size: 12px; color: var(--np-text-muted); line-height: 1.7; }.evidence-tool-form,.evidence-row { display: grid; gap: 10px; margin-top: 12px; min-width: 0; }.evidence-picker summary { cursor: pointer; font-size: 13px; }.evidence-row { padding-top: 12px; border-top: 1px solid var(--np-border); }
</style>
