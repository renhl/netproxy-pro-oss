<template>
  <el-dialog
    :model-value="modelValue"
    title="接入指南"
    width="720px"
    class="connection-guide-dialog"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="connection-guide">
      <div class="guide-intro">
        <span class="guide-intro-icon"><el-icon><Connection /></el-icon></span>
        <div><h2>从第一个请求开始</h2><p>连接设备 → 信任证书 → 查看流量。无需配置 AI 即可抓包。</p></div>
      </div>
      <div class="guide-status" role="status">
        <span class="guide-status-dot" :class="{ 'is-running': proxyKnown && proxyRunning }"></span>
        <strong>{{ proxyKnown ? (proxyRunning ? '代理运行中' : '代理已停止') : '代理状态未知' }}</strong>
        <span>{{ connected ? '实时通道已连接' : '实时通道未连接，正在重试' }}</span>
      </div>
      <ol class="guide-steps">
        <li>
          <span class="guide-step-number">01</span>
          <div class="guide-step-body">
            <h3>连接需要抓包的设备</h3>
            <p>电脑：在系统或浏览器中，将 HTTP 与 HTTPS 代理指向下方地址。启用系统代理会影响当前电脑网络。</p>
            <div class="guide-endpoint">
              <span><small>{{ proxyKnown ? '本机代理地址' : '参考地址 · 请先确认端口' }}</small><code>{{ localEndpoint }}</code></span>
              <el-button size="small" :disabled="!proxyKnown" @click="copyEndpoint">复制地址</el-button>
            </div>
            <p>手机：与电脑连接同一 Wi-Fi，使用电脑的局域网 IP，不能填写 127.0.0.1 或 0.0.0.0。在设置页确认局域网可访问。</p>
            <el-button size="small" plain type="primary" @click="navigate('/settings?section=proxy')">打开代理与端口设置 <el-icon><Right /></el-icon></el-button>
          </div>
        </li>
        <li>
          <span class="guide-step-number">02</span>
          <div class="guide-step-body">
            <h3>抓取 HTTPS？安装并信任证书</h3>
            <p>在被抓包设备上安装 NetProxy 根证书，并按系统说明启用信任。仅下载证书不代表已经信任；只抓 HTTP 可跳过此步。</p>
            <el-button size="small" plain type="primary" @click="navigate('/settings?section=certificate')">查看证书安装指引 <el-icon><Right /></el-icon></el-button>
          </div>
        </li>
        <li>
          <span class="guide-step-number">03</span>
          <div class="guide-step-body">
            <h3>发起请求，开始调试</h3>
            <p>从已配置代理的设备访问目标应用。选中请求可查看内容与耗时、重发请求、保存 Mock，或生成 AI 用例。</p>
            <el-button size="small" plain type="primary" @click="navigate('/monitor')">进入实时抓包 <el-icon><Right /></el-icon></el-button>
          </div>
        </li>
      </ol>
      <details class="guide-troubleshooting">
        <summary>没有看到请求？按这个顺序排查</summary>
        <ul>
          <li>状态未知：确认后端服务已启动，检查端口占用和连接状态。</li>
          <li>代理已停止：到「代理与端口 → 代理服务」启动服务，再确认设备代理地址与端口。</li>
          <li>抓包已暂停：在抓包工具栏点击「开始抓包」，或点击列表里的「恢复抓包」。</li>
          <li>列表为空：清除方法、类型和关键词筛选，并检查 IP / 域名过滤规则。</li>
          <li>手机无法连接：检查同一 Wi-Fi、监听地址和防火墙；HTTPS 失败再检查证书信任。部分应用的证书绑定不支持普通代理抓包。</li>
          <li>结束调试：关闭设备代理；不要将根证书和代理端口暴露给不可信网络。</li>
        </ul>
      </details>
      <div class="guide-shortcuts"><strong>少点几次</strong><span><kbd>{{ modifier }} K</kbd> 搜索请求</span><span><kbd>{{ modifier }} ⇧ K</kbd> 快速访问</span><span><kbd>↑ ↓</kbd> 浏览请求列表</span></div>
    </div>
    <template #footer><el-button type="primary" @click="emit('update:modelValue', false)">知道了</el-button></template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Connection, Right } from '@element-plus/icons-vue'

const props = defineProps<{
  modelValue: boolean
  proxyKnown: boolean
  proxyRunning: boolean
  proxyPort: number
  connected: boolean
  modifier: string
}>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  navigate: [path: string]
}>()
const localEndpoint = computed(() => `127.0.0.1:${props.proxyPort}`)
const navigate = (path: string) => {
  emit('update:modelValue', false)
  emit('navigate', path)
}
const copyEndpoint = async () => {
  try {
    await navigator.clipboard.writeText(localEndpoint.value)
    ElMessage.success('已复制本机代理地址')
  } catch {
    ElMessage.warning('剪贴板不可用，请选中地址手动复制')
  }
}
</script>

<style scoped>
.connection-guide { color: var(--np-text); }
.guide-intro { display: flex; align-items: center; gap: 14px; }
.guide-intro-icon { width: 48px; height: 48px; flex-shrink: 0; display: grid; place-items: center; border: 1px solid #c8dbff; border-radius: 12px; background: var(--np-primary-soft); color: var(--np-primary); font-size: 24px; }
.guide-intro h2 { margin: 0 0 5px; font-size: 22px; letter-spacing: -0.5px; }
.guide-intro p { margin: 0; color: var(--np-text-muted); font-size: 13px; line-height: 1.6; }
.guide-status { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 20px 0 4px; padding: 10px 12px; border: 1px solid var(--np-border); border-radius: 8px; background: var(--np-surface-soft); font-size: 12px; }
.guide-status > span:last-child { margin-left: auto; color: var(--np-text-muted); }
.guide-status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--np-text-faint); }
.guide-status-dot.is-running { background: var(--np-success); }
.guide-steps { list-style: none; padding: 0; margin: 0; }
.guide-steps li { display: flex; gap: 16px; padding: 20px 0; border-bottom: 1px solid var(--np-border); }
.guide-step-number { color: var(--np-primary); font: 600 15px 'SFMono-Regular', Consolas, monospace; padding-top: 3px; }
.guide-step-body { min-width: 0; }
.guide-step-body h3 { margin: 0; font-size: 14px; }
.guide-step-body p { margin: 8px 0 12px; color: var(--np-text-muted); font-size: 13px; line-height: 1.75; }
.guide-endpoint { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding: 12px; border: 1px solid var(--np-border); border-radius: 8px; background: var(--np-surface-soft); }
.guide-endpoint > span { display: grid; gap: 5px; }
.guide-endpoint small { color: var(--np-text-muted); font-size: 11px; }
.guide-endpoint code { font-size: 16px; user-select: all; }
.guide-troubleshooting { margin-top: 16px; padding: 12px 14px; border: 1px solid var(--np-border); border-radius: 8px; }
.guide-troubleshooting summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.guide-troubleshooting summary:focus-visible { outline: 2px solid var(--np-primary); outline-offset: 4px; }
.guide-troubleshooting ul { padding-left: 18px; color: var(--np-text-muted); font-size: 12px; line-height: 1.8; }
.guide-troubleshooting li + li { margin-top: 6px; }
.guide-shortcuts { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 16px; color: var(--np-text-muted); font-size: 11px; }
.guide-shortcuts kbd { padding: 3px 5px; border: 1px solid var(--np-border); border-radius: 4px; font-size: 10px; }
@media (max-width: 520px) { .guide-intro h2 { font-size: 19px; } .guide-steps li { gap: 10px; } .guide-status > span:last-child { width: 100%; margin-left: 15px; } }
</style>
