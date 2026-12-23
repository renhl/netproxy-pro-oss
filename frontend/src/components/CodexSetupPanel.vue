<template>
  <section class="codex-setup" aria-label="Codex 安装与登录">
    <div class="setup-heading"><strong>Codex 客户端</strong><el-button text size="small" :loading="loading" :disabled="busy" @click="load">重新检测</el-button></div>
    <p v-if="error" class="setup-warning" role="status">{{ error }}</p>
    <template v-if="state">
      <el-select :empty-values="[null, undefined]" :model-value="modelValue || ''" aria-label="Codex 运行版本" :disabled="disabled || busy" @update:model-value="value => emit('update:modelValue', value)"><el-option value="" label="自动选择兼容版本（显示实际来源）" /><el-option v-for="row in state.runtimes" :key="row.id" :value="row.id" :disabled="!row.compatible" :label="`${row.source} · ${row.version}${row.compatible ? '' : ' · 不兼容'}`" /><el-option v-if="modelValue && !state.runtimes.some(row => row.id === modelValue)" :value="modelValue" label="原版本已不存在 · 请重新选择" disabled /></el-select>
      <p>{{ state.current.message }}</p><details v-if="state.current.path"><summary>实际版本与位置</summary><code>{{ state.current.version }} · {{ state.current.path }}</code><p>仅复用 CLI 的登录状态，不复制登录令牌。NetProxy 的模型任务禁用工具执行，不继承用户工具配置。自定义模型通道请通过 API 接入。</p><template v-if="state.current.login_command"><p>设备授权不可用时，可复制此命令到终端，使用该版本的官方浏览器登录，再重新检测：</p><code>{{ state.current.login_command }}</code></template></details>
      <div class="setup-actions"><el-button :disabled="disabled || busy || !state.install.supported" @click="install">{{ state.current.installed ? '安装 NetProxy 专用版本' : '安装 Codex' }}</el-button><el-button :disabled="disabled || busy || !state.current.compatible" @click="login">{{ state.current.logged_in ? '重新授权登录…' : '登录 Codex' }}</el-button></div>
      <p v-if="!state.install.supported">{{ state.install.message }} <a href="https://github.com/openai/codex#quickstart" target="_blank" rel="noopener noreferrer">官方安装说明</a></p>
      <p>CLI 安装免费不代表模型免费。需要自己的账号与使用权限；保存配置、安装和登录均不会发起模型测试。</p>
    </template>
    <section v-if="job" class="setup-job" aria-live="polite"><strong>{{ job.kind === 'install' ? '专用版本安装' : '官方账号授权' }} · {{ statusLabel }}</strong><p>{{ job.message }}</p><el-progress v-if="job.phase === 'downloading' && job.size_bytes" :percentage="Math.min(100, Math.floor(job.bytes_downloaded / job.size_bytes * 100))" /><div v-if="job.status === 'running' && job.verification_url && job.user_code" class="device-auth"><code>{{ job.user_code }}</code><a :href="job.verification_url" target="_blank" rel="noopener noreferrer">打开官方授权页</a><p>请自行登录并输入设备码；不要向他人分享。若账号不支持设备授权，请在官方 CLI 中登录后重新检测。</p></div><el-button v-if="job.status === 'running'" :disabled="!job.cancellable || cancelling" @click="cancel">{{ cancelling ? '正在取消…' : '取消操作' }}</el-button><p v-if="job.status === 'running'">关闭设置不会取消此任务；可再次打开查看进度，或点击取消操作。</p></section>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { aiAccessApi, notifyAIAccessChanged, type CodexState, type SetupJob } from '@/utils/aiAccess'
import { getAIErrorMessage } from '@/utils/aiApi'
const props = defineProps<{ modelValue?: string; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [id: string]; busy: [value: boolean]; ready: [value: boolean] }>()
const state = ref<CodexState | null>(null)
const job = ref<SetupJob | null>(null)
const loading = ref(false)
const starting = ref(false)
const cancelling = ref(false)
const error = ref('')
const busy = computed(() => starting.value || job.value?.status === 'running')
watch(busy, value => emit('busy', value), { flush: 'sync' })
watch(() => Boolean(state.value?.current.ready), value => emit('ready', value), { immediate: true })
const statusLabel = computed(() => ({ running: '进行中', done: '已完成', cancelled: '已取消', error: '未完成' }[job.value?.status || ''] || ''))
let alive = true
let version = 0
let timer: ReturnType<typeof setTimeout> | undefined
const schedule = () => { clearTimeout(timer); if (alive && job.value?.status === 'running') timer = setTimeout(poll, 1200) }
const poll = async () => {
  try {
    const result = await aiAccessApi.job()
    if (!alive) return
    const previous = job.value?.status
    job.value = result
    if (previous === 'running' && result?.status !== 'running') { cancelling.value = false; notifyAIAccessChanged(); await load() }
  } catch (err) { if (alive) error.value = `${getAIErrorMessage(err, '读取任务状态失败')}；结果不确定，不要重复安装或登录，可重新检测。` }
  finally { schedule() }
}
const load = async () => {
  const token = ++version
  loading.value = true; error.value = ''
  try { const result = await aiAccessApi.codex(props.modelValue); if (alive && token === version) { state.value = result; job.value = result.job || null; schedule() } }
  catch (err) { if (alive && token === version) error.value = getAIErrorMessage(err, '无法检测 Codex；请重试或检查后端版本') }
  finally { if (alive && token === version) loading.value = false }
}
const begin = async (kind: 'install' | 'login') => {
  if (busy.value || props.disabled) return
  starting.value = true; cancelling.value = false; error.value = ''
  try { job.value = await aiAccessApi.start(kind, props.modelValue || state.value?.current.id); schedule() }
  catch (err) { error.value = `${getAIErrorMessage(err, '操作结果不确定')}；请先重新检测任务状态，不会自动重试。`; await load() }
  finally { starting.value = false }
}
const install = async () => {
  if (!state.value?.install.supported || busy.value) return
  const plan = state.value.install
  try { await ElMessageBox.confirm(`下载官方 Codex ${plan.version}（约 ${Math.ceil((plan.size_bytes || 0) / 1024 / 1024)} MB），校验 SHA-256 后安装至：${plan.directory}。不修改全局 PATH，不覆盖系统版本，不自动登录或调用模型。来源：${plan.url}`, '确认安装专用 Codex', { confirmButtonText: '确认下载并安装', cancelButtonText: '取消', closeOnClickModal: false }) } catch { return }
  await begin('install')
}
const login = async () => {
  if (busy.value) return
  try { await ElMessageBox.confirm('将通过所选 Codex 发起官方设备授权，需要你在浏览器中完成登录。这可能更新同一 Codex 用户目录的登录账号，其他使用该登录的客户端也会受影响。NetProxy 不读取或复制登录令牌。', '确认官方登录授权', { confirmButtonText: '获取官方授权码', cancelButtonText: '取消', closeOnClickModal: false }) } catch { return }
  await begin('login')
}
const cancel = async () => {
  if (!job.value || cancelling.value) return
  cancelling.value = true
  try { job.value = await aiAccessApi.cancel(job.value.id); cancelling.value = job.value.status === 'running'; if (!cancelling.value) { notifyAIAccessChanged(); void load() }; schedule() } catch (err) { error.value = getAIErrorMessage(err, '取消结果未知，请重新检测'); cancelling.value = false }
}
onMounted(load)
watch(() => props.modelValue, load)
onUnmounted(() => { alive = false; version++; clearTimeout(timer); emit('busy', false); emit('ready', false) })
</script>
<style scoped>
.codex-setup { display: grid; gap: 12px; padding: 16px; background: var(--np-surface-soft); border: 1px solid var(--np-border); border-radius: 10px; min-width: 0; }
.setup-heading, .setup-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.codex-setup p, .codex-setup summary { margin: 0; font-size: 12px; line-height: 1.7; color: var(--np-text-muted); }
.codex-setup code { overflow-wrap: anywhere; font-size: 12px; }
.codex-setup .setup-warning { color: #b45309; }
.setup-job { display: grid; gap: 10px; border-top: 1px solid var(--np-border); padding-top: 12px; }
.device-auth { display: grid; gap: 8px; }
.device-auth > code { font-size: 24px; letter-spacing: 3px; font-weight: 700; }
.codex-setup a { color: var(--np-primary-strong); }
</style>
