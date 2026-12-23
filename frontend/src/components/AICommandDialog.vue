<template>
  <component
    :is="embedded ? 'section' : ElDialog"
    :model-value="modelValue"
    title="AI 命令中心"
    width="600px"
    class="ai-command-dialog"
    :close-on-click-modal="false"
    :close-on-press-escape="!blockingMutation"
    :show-close="!blockingMutation"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="command-shell">
      <p class="command-intro">先解析，再确认。常用命令在本机识别；分析和 Mock 生成会先进入任务配置，不直接发送数据。</p>
      <el-input
        v-model="aiCommandInput"
        aria-label="输入 AI 命令"
        type="textarea"
        :rows="3"
        resize="none"
        :disabled="executing"
        placeholder="例如：打开设置、清空流量、创建登录 Mock，返回 500"
        @keydown="handleInputKeydown"
      />
      <div class="command-examples" aria-label="命令示例">
        <el-button v-for="example in examples" :key="example" size="small" :disabled="executing" @click="aiCommandInput = example">{{ example }}</el-button>
      </div>
      <p v-if="executing && !blockingMutation" class="command-intro">可关闭等待；已经提交的 AI 请求不保证在服务端停止，但不会在关闭后自动打开新草稿。</p>
      <el-alert v-if="commandError" :title="commandError" type="error" show-icon :closable="false" />
      <section v-if="aiCommandResult" class="command-preview" aria-label="执行预览" aria-live="polite">
        <span class="command-step">{{ aiCommandResult.source === 'local_rule' ? '本地解析' : '解析结果' }} · 尚未执行</span>
        <h3>{{ aiCommandResult.explanation }}</h3>
        <p v-if="aiCommandResult.params.path">目标页面：{{ COMMAND_PATHS[aiCommandResult.params.path] }}</p>
        <p v-if="aiCommandResult.params.requirement">需求描述：{{ aiCommandResult.params.requirement }}</p>
        <el-alert v-if="risk" :title="risk" type="warning" show-icon :closable="false" />
      </section>
    </div>
    <div class="command-actions">
      <el-button :disabled="blockingMutation" @click="emit('update:modelValue', false)">{{ parsing ? '取消解析' : executing ? '关闭等待' : '关闭' }}</el-button>
      <el-button v-if="!aiCommandResult || aiCommandResult.intent === 'CHAT'" type="primary" :loading="parsing" :disabled="!aiCommandInput.trim()" @click="runAICommand">解析命令</el-button>
      <el-button v-else :type="aiCommandResult.intent === 'CLEAR_TRAFFIC' ? 'danger' : 'primary'" :loading="executing" @click="executeAICommand">
        {{ aiCommandResult.intent === 'CLEAR_TRAFFIC' ? '确认清空全部记录' : aiCommandResult.intent === 'CREATE_MOCK' ? '配置 Mock 生成任务' : '确认执行' }}
      </el-button>
    </div>
  </component>
</template>

<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElDialog } from 'element-plus'
import { useProxyStore } from '@/stores/proxy'
import { useWebSocketStore } from '@/stores/websocket'
import { aiApi, getAIErrorMessage } from '@/utils/aiApi'
import { buildLocalAICommand, normalizeAICommandAction, commandRisk, COMMAND_PATHS } from '@/utils/aiCommand'
import type { AICommandAction } from '@/utils/aiCommand'
import { runWorkbenchAction } from '@/utils/workbenchActions'

import { invocationFor, type AIModelChoice } from '@/utils/aiAccess'

const props = withDefaults(defineProps<{ modelValue: boolean; embedded?: boolean; providerId?: number; selection?: AIModelChoice; consent?: boolean }>(), { providerId: 0, consent: false })
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; mock: [requirement: string]; busy: [value: boolean]; dirty: [] }>()
const router = useRouter()
const route = useRoute()
const proxyStore = useProxyStore()
const wsStore = useWebSocketStore()
const aiCommandInput = ref('')
const aiCommandResult = ref<AICommandAction | null>(null)
const parsing = ref(false)
const executing = ref(false)
const commandError = ref('')
const blockingMutation = computed(() => executing.value && ['CLEAR_TRAFFIC', 'TOGGLE_PROXY'].includes(aiCommandResult.value?.intent || ''))
watch(blockingMutation, value => emit('busy', value), { flush: 'sync' })
const risk = computed(() => aiCommandResult.value ? commandRisk(aiCommandResult.value) : '')
const examples = ['打开代理设置', '分析当前抓包', '导出 HAR', '创建登录 Mock，返回 500']
let controller: AbortController | null = null
let generation = 0
const invalidate = () => {
  generation++
  controller?.abort()
  controller = null
  parsing.value = false
  aiCommandResult.value = null
  commandError.value = ''
}
watch(aiCommandInput, () => { invalidate(); emit('dirty') }, { flush: 'sync' })
watch(() => [props.providerId, props.selection], () => { if (!blockingMutation.value) { invalidate(); emit('dirty') } }, { flush: 'sync' })
watch(() => props.modelValue, () => { if (!blockingMutation.value) invalidate() }, { flush: 'sync' })
onUnmounted(invalidate)

const handleInputKeydown = (event: KeyboardEvent) => {
  if (!event.isComposing && !event.repeat && event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    void runAICommand() // Keyboard shortcuts only parse; execution always needs confirmation.
  }
}
const runAICommand = async () => {
  if (!aiCommandInput.value.trim() || parsing.value || executing.value) return
  const command = aiCommandInput.value.trim()
  const token = ++generation
  controller?.abort()
  controller = new AbortController()
  const signal = controller.signal
  parsing.value = true
  commandError.value = ''
  try {
    const local = buildLocalAICommand(command)
    if (local.intent !== 'CHAT' || local.source === 'local_guard' || props.providerId === 0 || !props.consent) aiCommandResult.value = local
    else {
      // No traffic payload, headers or keys are sent for command routing.
      const result = await aiApi.routeCommand({ command, app_context: { route: route.path }, provider_id: props.providerId, ...invocationFor(props.providerId, props.selection || {}) }, signal)
      if (token !== generation || !props.modelValue) return
      if (result?.success === false) throw new Error(getAIErrorMessage(result, '命令解析失败'))
      aiCommandResult.value = normalizeAICommandAction(result?.data)
    }
  } catch (error) {
    if (token === generation && !signal.aborted) commandError.value = getAIErrorMessage(error, '命令解析失败，请重试或使用快速访问')
  } finally {
    if (token === generation) parsing.value = false
  }
}

const executeAICommand = async () => {
  const action = aiCommandResult.value
  if (!action || executing.value || parsing.value || !props.modelValue) return
  executing.value = true
  commandError.value = ''
  controller = new AbortController()
  const signal = controller.signal
  try {
    if (action.intent === 'NAVIGATE') {
      await router.push(action.params.path)
    } else if (action.intent === 'CLEAR_TRAFFIC') {
      await wsStore.clearRequests()
      ElMessage.success('已清空全部抓包记录')
    } else if (action.intent === 'TOGGLE_PROXY') {
      const status = await proxyStore.fetchStatus()
      if (!status.success) throw new Error('无法确认代理状态，请检查服务连接后重试')
      const target = action.params.action === 'start'
      if (proxyStore.isRunning !== target) {
        const result = await (target ? proxyStore.startProxy() : proxyStore.stopProxy())
        if (!result.success) throw new Error(result.message || '代理操作失败')
      }
      ElMessage.success(target ? '代理已启动' : '代理已停止')
    } else if (action.intent === 'CREATE_MOCK') {
      emit('mock', action.params.requirement)
      return
    } else if (action.intent === 'ANALYZE_TRAFFIC' || action.intent === 'EXPORT_HAR') {
      await router.push('/monitor')
      if (action.intent === 'ANALYZE_TRAFFIC') {
        await runWorkbenchAction('analyze-traffic', action.params.scope, signal)
        return // The analysis handoff opens task setup; do not close the new workspace.
      } else await runWorkbenchAction('export-requests', 'har', signal)
    } else return
    executing.value = false // Release mutation-close guard before reporting successful completion.
    emit('update:modelValue', false)
  } catch (error) {
    // Never fall back to re-executing a command after execution has started.
    if (!signal.aborted) commandError.value = getAIErrorMessage(error, '操作未完成，请检查结果后再决定是否重试')
  } finally {
    executing.value = false
  }
}
</script>

<style scoped>
.command-shell { display: grid; gap: 16px; }
.command-actions { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; margin-top: 20px; }
.command-actions .el-button { margin: 0; }
.command-intro { margin: 0; color: var(--np-text-muted); font-size: 13px; line-height: 1.7; }
.command-examples { display: flex; flex-wrap: wrap; gap: 8px; }
.command-examples .el-button { margin: 0; }
.command-preview { padding: 16px; border: 1px solid var(--np-border); border-radius: 10px; background: var(--np-surface-soft); }
.command-step { color: var(--np-primary-strong); font-size: 12px; }
.command-preview h3 { margin: 10px 0; font-size: 15px; line-height: 1.6; }
.command-preview p { margin: 10px 0; overflow-wrap: anywhere; color: var(--np-text-muted); font-size: 13px; }
</style>
