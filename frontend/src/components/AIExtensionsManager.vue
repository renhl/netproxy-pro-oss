<template>
  <section class="extension-manager" :aria-label="planMode ? '分析方案管理' : 'Skills 与 MCP 管理'">
    <header><h3>{{ planMode ? '分析方案' : 'Skills 与 MCP' }}</h3><p>{{ planMode ? '复用模型、技能版本与工具白名单，不复用正文、证据或授权。' : '技能定义分析方法，工具提供证据。导入和保存不会启动程序或调用模型。' }}</p></header>
    <div class="extension-actions"><el-button :disabled="busy" @click="reload">刷新扩展</el-button><el-button v-if="planMode" :disabled="busy" @click="create('plan')">创建分析方案</el-button><template v-else><el-button :disabled="busy" @click="create('skill')">创建 Skill</el-button><el-button :disabled="busy" @click="create('mcp')">添加 MCP</el-button></template><el-button :disabled="busy" @click="openImport">{{ planMode ? '导入方案 JSON' : '导入技能或 MCP' }}</el-button></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <p v-if="notice" role="status">{{ notice }}</p><el-alert v-if="initialDraft && !selected" title="仅创建内存草稿，尚未保存" description="请检查并编辑后再保存。结果沉淀仅摘录结论和验证建议，不包含原始请求或取证全文；仍须移除业务标识和敏感内容。" type="info" :closable="false" />
    <div class="extension-columns">
      <aside class="extension-list"><p v-if="!visibleRows.length">{{ planMode ? '尚未创建方案。可创建新方案，或从根因任务另存当前配置。' : '尚未添加扩展。可以创建分析技能，或导入本地 Markdown。' }}</p><button v-for="row in visibleRows" :key="row.id" type="button" :disabled="busy" :class="{selected: selected?.id === row.id}" @click="select(row)"><strong>{{ row.name }}</strong><small>{{ row.kind === 'skill' ? 'Skill' : row.kind === 'plan' ? '方案' : 'MCP' }} · v{{ row.revision }} · {{ row.enabled ? '已启用' : '未启用' }}</small></button></aside>
      <div v-if="importing" class="extension-editor">
        <h4>先预览，再导入</h4><el-select v-model="importType" aria-label="扩展导入方式" :disabled="busy" @change="preview = null"><el-option v-if="planMode" label="粘贴导出的方案 JSON" value="plan_config" /><template v-else><el-option label="本地 Markdown / 技能目录 / ZIP 路径" value="path" /><el-option label="粘贴 Skill Markdown" value="document" /><el-option label="粘贴 MCP JSON 配置" value="mcp_config" /></template></el-select>
        <el-input v-model="importText" type="textarea" :rows="5" :disabled="busy" aria-label="扩展导入内容" placeholder="例如：/path/to/skills/BUG_ANALYZER.md" @input="preview = null" />
        <input v-if="!planMode" type="file" accept=".md" aria-label="选择 Skill Markdown 文件" :disabled="busy" @change="readFile" />
        <el-button :disabled="busy || !importText.trim()" @click="previewImport">预览导入</el-button>
        <template v-if="preview"><el-alert :title="preview.notice" type="info" :closable="false" /><div v-for="(entry, index) in preview.resources" :key="index"><strong>{{ entry.value.name }}</strong><p v-for="warning in entry.value.warnings || []" :key="warning">{{ warning }}</p><p v-if="entry.value.ignored?.length">未导入执行：{{ entry.value.ignored.join('、') }}</p></div><JsonViewer :data="preview.resources" title="将保存的完整内容" :rows="10" /><el-button type="primary" :disabled="busy || uncertain" @click="commitImport">确认导入为未启用草稿</el-button></template>
      </div>
      <div v-else-if="editing" class="extension-editor">
        <el-form label-position="top" :disabled="busy"><el-form-item label="扩展名称"><el-input v-model="form.name" maxlength="100" /></el-form-item><el-form-item label="启用状态"><el-checkbox v-model="form.enabled">允许在任务中选择（不自动运行）</el-checkbox></el-form-item>
          <template v-if="kind === 'skill'"><el-form-item label="Skill Markdown"><el-input v-model="form.document" type="textarea" :rows="14" resize="vertical" maxlength="180000" /></el-form-item><details v-if="form.references?.length"><summary>参考资料（{{ form.references.length }} 份，随技能发送）</summary><JsonViewer :data="form.references" :rows="5" /></details><p v-for="warning in selected?.warnings || []" :key="warning">{{ warning }}</p></template>
          <AIAnalysisPlanFields v-else-if="kind === 'plan'" v-model="form" :resources="rows" :disabled="busy" />
          <template v-else><el-form-item label="MCP 连接方式"><el-select v-model="form.transport"><el-option label="内置只读项目取证（标准 MCP）" value="workspace" /><el-option label="本机 stdio" value="stdio" /><el-option label="远程 Streamable HTTP" value="http" /></el-select></el-form-item>
            <el-form-item v-if="form.transport === 'workspace'" label="授权项目目录"><el-input v-model="form.root" placeholder="具体项目路径，不允许整个用户主目录" /></el-form-item>
            <template v-else-if="form.transport === 'stdio'"><el-form-item label="程序绝对路径"><el-input v-model="form.command" placeholder="/path/to/venv/bin/python3" /></el-form-item><el-form-item label="参数 JSON 数组"><el-input v-model="argsText" type="textarea" :rows="3" /></el-form-item><el-form-item label="凭据环境变量名称（逗号分隔，不填值）"><el-input v-model="envText" placeholder="NETPROXY_MCP_TOKEN" /></el-form-item></template>
            <template v-else><el-form-item label="MCP 地址"><el-input v-model="form.url" placeholder="https://…/mcp" /></el-form-item><el-form-item label="Bearer 环境变量名称（可选，不填密钥）"><el-input v-model="form.bearer_env" placeholder="NETPROXY_MCP_TOKEN" /></el-form-item></template>
            <el-alert title="只连接可信服务" description="第三方 stdio 程序不是只读沙箱。应用不自动下载依赖，不继承账号环境；工具取证逐次确认。旧 SSE/OAuth 自动授权暂不支持。" type="warning" :closable="false" />
          </template>
        </el-form>
        <el-alert v-if="uncertain" title="保存结果不确定，已阻止重复提交；请刷新扩展核对" type="warning" :closable="false" />
        <div class="extension-actions"><el-button type="primary" :disabled="busy || uncertain || !form.name?.trim()" @click="save">保存扩展</el-button><el-button v-if="selected?.kind === 'skill' || selected?.kind === 'plan'" :disabled="busy || dirty || !selected.enabled" @click="emit('analyze', selected)">用于根因分析</el-button><el-button v-if="selected?.kind === 'mcp'" :disabled="busy || dirty || !selected.enabled" @click="inspectTools">连接并发现工具…</el-button><el-button v-if="selected" :disabled="busy || dirty" @click="exportResource">导出扩展</el-button><el-button v-if="selected" :disabled="busy" @click="remove">删除扩展</el-button></div>
        <details v-if="selected"><summary @click="loadVersions">历史版本与恢复</summary><div class="extension-actions" v-for="version in versions" :key="version.revision"><span>v{{ version.revision }}</span><el-button size="small" :disabled="busy || dirty || version.revision === selected.revision" @click="restore(version.revision)">恢复为未启用版本</el-button></div></details>
        <JsonViewer v-if="tools" :data="tools" title="已发现工具（尚未调用）" :rows="8" />
      </div>
      <div v-else class="extension-empty">选择一个扩展查看内容，或从模板创建。</div>
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import { extensionApi, extensionChanged, mcpWarning, type AIExtension } from '@/utils/aiExtensions'
import { getAIErrorMessage } from '@/utils/aiApi'
import JsonViewer from './JsonViewer.vue'
import AIAnalysisPlanFields from './AIAnalysisPlanFields.vue'
import { newPlanDraft, planValue } from '@/utils/aiAnalysisPlans'
const props = defineProps<{ mode?: string; initialDraft?: any }>()
const planMode = computed(() => props.mode === 'plan')
const emit = defineEmits<{ analyze: [skill: AIExtension] }>()
const rows = ref<AIExtension[]>([]), selected = ref<AIExtension | null>(null)
const form = ref<any>({}), argsText = ref('[]'), envText = ref(''), kind = ref('skill')
const editing = ref(false), importing = ref(false), importType = ref('path'), importText = ref(''), preview = ref<any>(null)
const error = ref(''), notice = ref(''), busy = ref(false), uncertain = ref(false), versions = ref<any[]>([]), tools = ref<any>(null)
const serialized = computed(() => JSON.stringify([form.value, argsText.value, envText.value]))
const saved = ref('')
const visibleRows = computed(() => rows.value.filter(row => planMode.value ? row.kind === 'plan' : row.kind !== 'plan'))
const dirty = computed(() => editing.value && serialized.value !== saved.value || importing.value && Boolean(importText.value))
const canClose = async () => { if (busy.value) return false; if (!dirty.value) return true; try { await ElMessageBox.confirm('尚有未保存的扩展草稿，是否放弃？', '保留扩展修改？', { confirmButtonText: '放弃修改', cancelButtonText: '继续编辑', type: 'warning' }); return true } catch { return false } }
defineExpose({ canClose })
const run = async (action: () => Promise<void>) => { if (busy.value) return; busy.value = true; error.value = ''; try { await action() } catch (e) { error.value = getAIErrorMessage(e, '扩展操作未完成') } finally { busy.value = false } }
const fill = (row: AIExtension) => { selected.value = row; kind.value = row.kind; form.value = JSON.parse(JSON.stringify(row)); argsText.value = JSON.stringify(row.args || [], null, 2); envText.value = (row.env_names || []).join(','); importing.value = false; editing.value = true; saved.value = serialized.value; tools.value = null; uncertain.value = false; versions.value = [] }
const load = async () => { rows.value = await extensionApi.list() }
const reload = async () => { if (!await canClose()) return; await run(async () => { await load(); if (selected.value && rows.value.some(r => r.id === selected.value?.id)) fill(rows.value.find(r => r.id === selected.value?.id)!); else { editing.value = false; importing.value = false; selected.value = null }; uncertain.value = false }) }
const select = async (row: AIExtension) => { if (await canClose()) fill(row) }
const create = async (type: string) => { if (!await canClose()) return; selected.value = null; kind.value = type; importing.value = false; editing.value = true; tools.value = null; uncertain.value = false; form.value = type === 'plan' ? newPlanDraft() : type === 'skill' ? { name: '新的根因分析技能', enabled: false, document: '---\nname: root-cause-analysis\ndescription: 基于证据定位根因\n---\n\n1. 确认预期与实际。\n2. 列出已读证据及缺失项。\n3. 追溯触发条件和数据来源。\n4. 给出最小修复和验证步骤。\n5. 证据不足时明确说明，不猜测。', references: [] } : { name: '项目代码取证', enabled: false, transport: 'workspace', root: '', command: '', url: '', bearer_env: '' }; argsText.value = '[]'; envText.value = ''; saved.value = '' }
const openImport = async () => { if (!await canClose()) return; importing.value = true; editing.value = false; importType.value = planMode.value ? 'plan_config' : 'path'; importText.value = ''; preview.value = null; uncertain.value = false }
const readFile = async (event: Event) => { const file = (event.target as HTMLInputElement).files?.[0]; if (!file) return; if (file.size > 180000) { error.value = '文件超过 180 KB'; return }; importText.value = await file.text(); importType.value = 'document'; preview.value = null }
const previewImport = () => run(async () => { preview.value = await extensionApi.preview({ [importType.value]: importText.value }); notice.value = '预览完成，尚未导入' })
const commitImport = () => run(async () => { try { const imported = await extensionApi.import(preview.value.preview_id); await load(); fill(imported[0]); extensionChanged(); notice.value = imported.every((row: AIExtension) => !row.enabled) ? '已导入为未启用草稿；未运行脚本或工具' : '相同扩展已存在，保留现有启用状态；未运行脚本或工具' } catch (e) { uncertain.value = true; throw e } })
const save = () => run(async () => { const value = kind.value === 'plan' ? planValue(form.value) : { ...form.value }; if (kind.value === 'mcp' && value.transport === 'stdio') { value.args = JSON.parse(argsText.value); value.env_names = envText.value.split(',').map(x => x.trim()).filter(Boolean) }; try { const row = await extensionApi.save(kind.value, value, selected.value?.id, selected.value?.revision); await load(); fill(row); extensionChanged(); notice.value = '扩展已保存；未调用模型或启动 MCP' } catch (e) { uncertain.value = true; throw e } })
const inspectTools = () => run(async () => { try { await ElMessageBox.confirm(mcpWarning(selected.value!), '确认连接 MCP', { confirmButtonText: '确认连接', cancelButtonText: '取消', type: 'warning', closeOnClickModal: false }) } catch { return }; tools.value = await extensionApi.discover(selected.value!); notice.value = '工具发现成功；没有调用工具或模型' })
const remove = () => run(async () => { try { await ElMessageBox.confirm('删除此扩展及其历史版本？不会删除原始文件或外部服务。', '删除扩展', { confirmButtonText: '确认删除', cancelButtonText: '取消', type: 'warning' }) } catch { return }; await extensionApi.remove(selected.value!); selected.value = null; editing.value = false; await load(); extensionChanged() })
const loadVersions = () => run(async () => { versions.value = await extensionApi.versions(selected.value!.id) })
const restore = (version: number) => run(async () => { try { await ElMessageBox.confirm(`将 v${version} 内容恢复为新的未启用版本？`, '恢复扩展版本', { type: 'warning' }) } catch { return }; fill(await extensionApi.restore(selected.value!, version)); await load(); extensionChanged() })
const exportResource = () => run(async () => { const exported = await extensionApi.export(selected.value!.id); const content = Uint8Array.from(atob(exported.base64), ch => ch.charCodeAt(0)); const url = URL.createObjectURL(new Blob([content])); const a = document.createElement('a'); a.href = url; a.download = exported.filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); notice.value = '已导出完整扩展（含参考资料），不含凭据值；共享前请检查文档和项目路径' })
onMounted(() => run(async () => { await load(); if (props.initialDraft) { form.value = JSON.parse(JSON.stringify(props.initialDraft)); kind.value = planMode.value ? 'plan' : 'skill'; editing.value = true; selected.value = null; saved.value = '' } }))
</script>
<style scoped>
.extension-manager { display: grid; gap: 16px; min-width: 0; color: var(--np-text); }.extension-manager p { font-size: 12px; line-height: 1.7; color: var(--np-text-muted); overflow-wrap: anywhere; }.extension-manager h3,.extension-manager h4 { margin: 0 0 8px; }.extension-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }.extension-actions .el-button { margin: 0; }.extension-columns { display: grid; grid-template-columns: 210px minmax(0,1fr); gap: 20px; }.extension-list { display: grid; gap: 8px; align-content: start; min-width: 0; }.extension-list button { display: grid; text-align: left; gap: 8px; padding: 14px; border: 1px solid var(--np-border); border-radius: 9px; background: var(--np-surface); color: inherit; overflow-wrap: anywhere; cursor: pointer; }.extension-list button.selected { border-color: var(--el-color-primary); background: var(--np-surface-soft); }.extension-list small { color: var(--np-text-muted); }.extension-editor { min-width: 0; display: grid; gap: 14px; align-content: start; }.extension-editor :deep(.el-select) { width: 100%; }.extension-editor input[type=file] { max-width: 100%; }.extension-empty { padding: 20px; color: var(--np-text-muted); font-size: 13px; }@media(max-width:700px){.extension-columns { grid-template-columns: minmax(0,1fr); }.extension-list { max-height: 190px; overflow: auto; }}
</style>
