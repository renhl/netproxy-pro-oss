<template>
  <el-card class="settings-card">
    <template #header><div class="service-header"><strong>代理服务</strong><el-tag :type="proxy.statusKnown && proxy.isRunning ? 'success' : 'info'">{{ proxy.statusKnown ? (proxy.isRunning ? '运行中' : '已停止') : '状态未知' }}</el-tag></div></template>
    <div class="service-control">
      <div><h3>先启动服务，再连接设备</h3><p>服务启停与系统代理开关是两件事。这里不会修改电脑系统代理；停止服务可能使已连接设备断网。</p><small v-if="!proxy.statusKnown" role="status">{{ proxy.statusError }}</small></div>
      <div class="service-actions">
        <el-button :loading="refreshing" :disabled="busy || proxy.operationPending" @click="refresh">刷新状态</el-button>
        <el-button :type="proxy.isRunning ? 'warning' : 'primary'" :loading="busy || proxy.operationPending" :disabled="!proxy.statusKnown" @click="changeState">{{ proxy.isRunning ? '停止代理服务' : '启动代理服务' }}</el-button>
      </div>
    </div>
  </el-card>
</template>
<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useProxyStore } from '@/stores/proxy'
const proxy = useProxyStore()
const busy = ref(false)
const refreshing = ref(false)
const refresh = async () => {
  if (refreshing.value) return
  refreshing.value = true
  try {
    const result = await proxy.fetchStatus()
    if (!result.success) ElMessage.error(result.message || '获取状态失败')
  } finally { refreshing.value = false }
}
const changeState = async () => {
  if (busy.value || proxy.operationPending || !proxy.statusKnown) return
  const stop = proxy.isRunning
  busy.value = true
  try {
    if (stop) await ElMessageBox.confirm('停止后，仍使用此代理的设备可能无法联网。请先关闭设备代理或确认可以中断连接。', '停止代理服务', { type: 'warning', confirmButtonText: '确认停止', cancelButtonText: '取消', distinguishCancelAndClose: true })
    const result = await (stop ? proxy.stopProxy() : proxy.startProxy())
    if (!result.success) throw new Error(result.message || '操作失败，请刷新确认状态')
    ElMessage.success(stop ? '代理服务已停止' : '代理服务已启动')
  } catch (error: any) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error?.message || '代理操作失败')
  } finally { busy.value = false }
}
</script>
<style scoped>
.service-header, .service-control { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.service-header { font-size: 14px; }
.service-control h3 { margin: 0 0 8px; font-size: 15px; }
.service-control p { margin: 0; color: var(--np-text-muted); line-height: 1.7; font-size: 13px; }
.service-control small { display: block; margin-top: 8px; color: var(--np-danger-strong); overflow-wrap: anywhere; }
.service-actions { display: flex; flex-shrink: 0; gap: 8px; }
.service-actions .el-button { margin: 0; }
@media (max-width: 900px) { .service-control { flex-direction: column; align-items: flex-start; } .service-actions { flex-wrap: wrap; } }
</style>
