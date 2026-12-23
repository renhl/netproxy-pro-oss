<template>
  <el-config-provider :locale="elementLocale">
    <div class="netproxy-app-root">
      <el-container class="app-container workbench-shell">
        <aside class="workbench-sidebar" :class="{ 'is-collapsed': sidebarCollapsed }" aria-label="工作台页面导航">
          <div class="workbench-brand">
            <button type="button" class="workbench-brand-main" aria-label="返回实时抓包" @click="router.push('/monitor')">
              <AppLogo :size="32" type="svg" :show-text="false" /><strong>NetProxy Pro</strong>
            </button>
            <el-tooltip :content="sidebarToggleLabel" placement="right">
              <button type="button" class="workbench-sidebar-toggle" :aria-label="sidebarToggleLabel" :aria-expanded="!sidebarCollapsed" @click="toggleSidebarCollapsed">
                <el-icon><Expand v-if="sidebarCollapsed" /><Fold v-else /></el-icon>
              </button>
            </el-tooltip>
          </div>
          <button type="button" class="workbench-launcher" aria-label="快速访问" :title="`快速访问 (${shortcutModifier} Shift K)`" @click="showQuickAccess = true">
            <el-icon><Search /></el-icon><span>快速访问</span><kbd>{{ shortcutModifier }} ⇧ K</kbd>
          </button>
          <nav class="workbench-nav" aria-label="功能分区">
            <template v-for="item in allNavigationItems" :key="item.key">
              <p v-if="item.key === 'monitor' || item.key === 'environments'" class="workbench-nav-section">{{ item.key === 'monitor' ? '调试工作台' : '配置与连接' }}</p>
              <button type="button" class="workbench-nav-item" :class="{ active: isNavigationItemActive(item) }" :aria-label="item.label" :aria-current="isNavigationItemActive(item) ? 'page' : undefined" :title="item.label" @click="navigateToWorkspaceItem(item)">
                <el-icon><component :is="item.icon" /></el-icon><span>{{ item.label }}</span>
                <em v-if="item.key === 'monitor' && wsStore.requests.length">{{ wsStore.requests.length }}</em>
              </button>
            </template>
          </nav>
          <div class="workbench-sidebar-footer">
            <button type="button" class="workbench-connection" aria-label="查看代理连接设置" @click="router.push('/settings?section=proxy')">
              <span class="workbench-connection-dot" :class="{ 'is-connected': proxyStore.statusKnown && proxyStore.isRunning }"></span>
              <span><strong>{{ proxyStore.statusKnown ? (proxyStore.isRunning ? '代理运行中' : '代理已停止') : '代理状态未知' }}</strong><small>{{ wsStore.connected ? '实时通道已连接' : '实时通道未连接' }}</small></span>
              <el-icon><ArrowRight /></el-icon>
            </button>
            <button type="button" class="workbench-guide-link" @click="showConnectionGuide = true"><el-icon><QuestionFilled /></el-icon>初次使用？查看接入指南</button>
            <small>NetProxy Pro <span>v1.3.1</span></small>
          </div>
        </aside>
        <el-container class="workbench-main">
          <el-header class="app-header workbench-topbar">
            <div class="workbench-page-title">
              <span class="workbench-page-icon"><el-icon><component :is="activeNavigationItem.icon" /></el-icon></span>
              <span class="workbench-page-copy"><strong>{{ activeNavigationItem.label }}</strong><small>{{ activeNavigationItem.description }}</small></span>
            </div>
            <div id="workbench-primary-slot" class="workbench-primary-slot"></div>
            <div class="workbench-top-actions">
              <el-button class="workbench-quick-action workbench-ai-command" aria-label="AI 助手" @click="openAICommand"><el-icon><MagicStick /></el-icon><span>AI 助手</span></el-button>
              <el-button class="workbench-quick-action workbench-certificate-action" aria-label="安装证书" @click="router.push('/settings?section=certificate')"><el-icon><Lock /></el-icon><span>安装证书</span></el-button>
              <el-button class="workbench-quick-action workbench-help-action" aria-label="接入指南" title="接入指南与快捷键" @click="showConnectionGuide = true"><el-icon><QuestionFilled /></el-icon></el-button>
            </div>
          </el-header>
          <div id="workbench-context-slot" class="workbench-context-slot"></div>
          <el-main id="workbench-content" class="app-main" :aria-label="activeNavigationItem.label"><router-view /></el-main>
        </el-container>
      </el-container>
      <QuickAccessDialog v-model="showQuickAccess" :items="quickAccessItems" @select="handleQuickAccessSelect" />
      <ConnectionGuideDialog v-model="showConnectionGuide" :proxy-known="proxyStore.statusKnown" :proxy-running="proxyStore.isRunning" :proxy-port="proxyStore.port" :connected="wsStore.connected" :modifier="shortcutModifier" @navigate="router.push($event)" />
      <AIWorkbenchDrawer />
    </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import type { Component } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useWebSocketStore } from '@/stores/websocket'
import { useProxyStore } from '@/stores/proxy'
import AppLogo from '@/components/AppLogo.vue'
import QuickAccessDialog from '@/components/QuickAccessDialog.vue'
import ConnectionGuideDialog from '@/components/ConnectionGuideDialog.vue'
import AIWorkbenchDrawer from '@/components/AIWorkbenchDrawer.vue'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import { Monitor, Setting, VideoCamera, Tools, Coordinate, MagicStick, Document, Lock, DocumentChecked, Fold, Expand, Search, QuestionFilled, ArrowRight } from '@element-plus/icons-vue'

const elementLocale = zhCn
const router = useRouter()
const route = useRoute()
const wsStore = useWebSocketStore()
const proxyStore = useProxyStore()
const aiWorkbench = useAIWorkbenchStore()
const showQuickAccess = ref(false)
const showConnectionGuide = ref(false)
const shortcutModifier = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
const SIDEBAR_COLLAPSED_STORAGE_KEY = 'netproxy.workbench.sidebarCollapsed'
const getStoredSidebarCollapsed = () => {
  try { return window.localStorage.getItem(SIDEBAR_COLLAPSED_STORAGE_KEY) === '1' } catch { return false }
}
const sidebarCollapsed = ref(getStoredSidebarCollapsed())
const sidebarToggleLabel = computed(() => sidebarCollapsed.value ? '展开侧边栏' : '收起侧边栏')
const toggleSidebarCollapsed = () => {
  sidebarCollapsed.value = !sidebarCollapsed.value
  try { window.localStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, sidebarCollapsed.value ? '1' : '0') } catch { /* storage is optional */ }
}
interface NavigationItem { key: string; label: string; path: string; description: string; icon: Component }
const allNavigationItems: NavigationItem[] = [
  { key: 'monitor', label: '实时抓包', path: '/monitor', description: '查看与调试请求', icon: Monitor },
  { key: 'mock', label: 'Mock 规则', path: '/mock', description: '规则管理、AI 生成和命中验证', icon: Setting },
  { key: 'scenario-test', label: '场景回放', path: '/scenario-test', description: '录制、回放和执行详情', icon: VideoCamera },
  { key: 'ai-cases', label: 'AI 用例库', path: '/ai-cases', description: '从抓包生成并管理测试用例', icon: Document },
  { key: 'environments', label: '环境配置', path: '/environments', description: '地区、域名和环境映射', icon: Coordinate },
  { key: 'certificate', label: '证书管理', path: '/settings?section=certificate', description: 'HTTPS 根证书与信任引导', icon: DocumentChecked },
  { key: 'settings', label: '系统设置', path: '/settings', description: '代理端口、证书和 AI 能力', icon: Tools },
]
const isNavigationItemActive = (item: NavigationItem) => {
  if (item.key === 'certificate') return route.path === '/settings' && route.query.section === 'certificate'
  if (item.key === 'settings') return route.path === '/settings' && route.query.section !== 'certificate'
  return route.path === item.path
}
const activeNavigationItem = computed(() => allNavigationItems.find(isNavigationItemActive) || allNavigationItems[0])
const navigateToWorkspaceItem = (item: NavigationItem) => router.push(item.path)
const quickAccessItems = [
  ...allNavigationItems,
  { key: 'proxy-settings', label: '代理与端口', description: '连接电脑或手机，配置系统代理', path: '/settings?section=proxy', icon: Tools, keywords: 'proxy port 手机 wifi' },
  { key: 'ai-settings', label: 'AI 能力设置', description: '配置模型、服务商和 API 密钥', path: '/settings?section=ai', icon: MagicStick, keywords: 'provider model openai deepseek' },
  { key: 'guide', label: '接入指南', description: '首次抓包、证书信任、连接排查与快捷键', path: '', icon: QuestionFilled, keywords: 'help 帮助 入门 快捷键' },
]
const handleQuickAccessSelect = (item: { key: string; path: string }) => {
  if (item.key === 'guide') showConnectionGuide.value = true
  else void router.push(item.path)
}
const openConnectionGuide = () => { showConnectionGuide.value = true }
const openAICommand = () => { aiWorkbench.open() }
const isEditableShortcutTarget = (target: EventTarget | null) => {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || Boolean(target.closest('input, textarea, select, [contenteditable="true"], .el-input, .el-textarea, .json-viewer'))
}
const focusMonitorSearchInput = async () => {
  if (route.path !== '/monitor') await router.push('/monitor')
  await nextTick()
  const input = document.querySelector<HTMLInputElement>('.monitor-top-search input')
  input?.focus()
  input?.select()
}
const handleGlobalKeydown = (event: KeyboardEvent) => {
  if (event.isComposing || event.repeat || event.defaultPrevented || event.altKey) return
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return
  if (isEditableShortcutTarget(event.target)) return
  if (Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"], [role="alertdialog"]')).some(dialog => dialog.getClientRects().length > 0)) return
  event.preventDefault()
  if (event.shiftKey) showQuickAccess.value = true
  else void focusMonitorSearchInput()
}
watch(() => route.fullPath, async () => {
  // Do not globally unlock another component's dialog when navigating.
  if (window.matchMedia('(max-width: 860px)').matches) {
    await nextTick()
    document.querySelector<HTMLElement>('.workbench-nav-item.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }
}, { immediate: true })
let statusTimer: ReturnType<typeof setTimeout> | undefined
let disposed = false
const pollProxyStatus = async () => {
  if (disposed) return
  await proxyStore.fetchStatus()
  if (!disposed) statusTimer = setTimeout(pollProxyStatus, 3000)
}
onMounted(() => {
  window.addEventListener('keydown', handleGlobalKeydown)
  window.addEventListener('netproxy:open-connection-guide', openConnectionGuide)
  wsStore.connect()
  void pollProxyStatus()
})
onUnmounted(() => {
  disposed = true
  clearTimeout(statusTimer)
  wsStore.disconnect()
  window.removeEventListener('keydown', handleGlobalKeydown)
  window.removeEventListener('netproxy:open-connection-guide', openConnectionGuide)
})
</script>

<style scoped>
.workbench-shell.app-container { height: 100vh; height: 100dvh; min-height: 0; display: flex; overflow: hidden; background: var(--np-bg); }
.workbench-sidebar { flex: 0 0 224px; width: 224px; min-width: 224px; display: flex; flex-direction: column; border-right: 1px solid #263246; background: #111c2e; color: #d5deeb; overflow: hidden; }
.workbench-brand { flex: 0 0 56px; display: grid; grid-template-columns: minmax(0, 1fr) 30px; align-items: center; gap: 8px; padding: 0 10px 0 18px; border-bottom: 1px solid #263246; }
.workbench-brand-main { display: flex; align-items: center; gap: 10px; min-width: 0; padding: 0; border: 0; background: transparent; color: #f8fafc; font: inherit; font-size: 15px; cursor: pointer; }
.workbench-brand-main strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workbench-sidebar-toggle { display: grid; place-items: center; width: 30px; height: 30px; border: 1px solid #344258; border-radius: 7px; background: #1c293d; color: #b7c5d9; cursor: pointer; }
.workbench-launcher { display: flex; align-items: center; gap: 8px; flex-shrink: 0; min-height: 36px; margin: 16px 12px 0; padding: 0 10px; border: 1px solid #344258; border-radius: 7px; background: #1c293d; color: #b7c5d9; font: inherit; font-size: 12px; cursor: pointer; }
.workbench-launcher kbd { margin-left: auto; color: #a8b7ca; font-size: 10px; white-space: nowrap; }
.workbench-nav { display: grid; gap: 4px; padding: 0 12px 12px; overflow-y: auto; }
.workbench-nav-section { margin: 18px 10px 8px; color: #a8b7ca; font-size: 10px; font-weight: 600; letter-spacing: 1px; }
.workbench-nav-item { width: 100%; min-height: 42px; display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; align-items: center; gap: 9px; padding: 0 10px; border: 1px solid transparent; border-radius: 7px; background: transparent; color: #b7c5d9; text-align: left; font: inherit; font-size: 13px; cursor: pointer; }
.workbench-nav-item:hover, .workbench-launcher:hover, .workbench-sidebar-toggle:hover { background: #26364e; color: #fff; }
.workbench-nav-item.active { border-color: #344d70; background: #223958; color: #b7d7ff; box-shadow: inset 3px 0 0 #6eaaff; }
.workbench-nav-item span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workbench-nav-item em { padding: 2px 7px; border-radius: 6px; background: #304b6f; color: #d5e8ff; font-size: 11px; font-style: normal; }
.workbench-sidebar-footer { display: grid; gap: 10px; margin-top: auto; padding: 12px; }
.workbench-connection { display: flex; align-items: center; gap: 10px; padding: 12px 10px; border: 1px solid #344258; border-radius: 9px; background: #1a273b; color: #d5deeb; cursor: pointer; text-align: left; }
.workbench-connection > span:nth-child(2) { flex: 1; display: grid; gap: 5px; }
.workbench-connection strong { font-size: 12px; font-weight: 600; }
.workbench-connection small { color: #a8b7ca; font-size: 11px; }
.workbench-connection-dot { width: 7px; height: 7px; border-radius: 50%; background: #a8b7ca; }
.workbench-connection-dot.is-connected { background: #52d6a2; box-shadow: 0 0 0 3px #203f40; }
.workbench-guide-link { display: flex; align-items: center; justify-content: center; gap: 6px; padding: 8px 0; border: 0; background: transparent; color: #a8b7ca; font-size: 11px; cursor: pointer; }
.workbench-sidebar-footer > small { display: flex; justify-content: space-between; padding-top: 10px; border-top: 1px solid #263246; color: #a8b7ca; font-size: 11px; }
.workbench-sidebar button:focus-visible { outline: 2px solid #7cb5ff; outline-offset: -2px; }
.workbench-sidebar button { transition: var(--np-transition-colors); }
.workbench-sidebar.is-collapsed { flex-basis: 72px; width: 72px; min-width: 72px; }
.workbench-sidebar.is-collapsed .workbench-brand { flex-basis: 80px; grid-template-columns: 1fr; justify-items: center; gap: 4px; padding: 6px; }
.workbench-sidebar.is-collapsed .workbench-brand-main strong,
.workbench-sidebar.is-collapsed .workbench-nav-item span,
.workbench-sidebar.is-collapsed .workbench-nav-item em,
.workbench-sidebar.is-collapsed .workbench-launcher span,
.workbench-sidebar.is-collapsed .workbench-launcher kbd,
.workbench-sidebar.is-collapsed .workbench-nav-section,
.workbench-sidebar.is-collapsed .workbench-sidebar-footer { display: none; }
.workbench-sidebar.is-collapsed .workbench-launcher { justify-content: center; padding: 0; }
.workbench-sidebar.is-collapsed .workbench-nav { padding: 10px; }
.workbench-sidebar.is-collapsed .workbench-nav-item { grid-template-columns: 1fr; justify-items: center; padding: 0; }
.workbench-main { flex: 1 1 auto; min-width: 0; min-height: 0; display: flex; flex-direction: column; background: var(--np-bg); }
.workbench-topbar.app-header { flex: 0 0 56px; height: 56px; min-height: 56px; display: flex; align-items: center; gap: 14px; padding: 0 12px; border-bottom: 1px solid var(--np-border); background: #fff; }
.workbench-page-title { flex: 0 0 auto; display: flex; align-items: center; gap: 8px; }
.workbench-page-icon { width: 28px; height: 28px; display: grid; place-items: center; border: 1px solid var(--np-border); border-radius: 7px; background: var(--np-surface-muted); color: var(--np-text-muted); }
.workbench-page-copy strong { color: var(--np-text); font-size: 13px; white-space: nowrap; }
.workbench-page-copy small { display: none; }
.workbench-primary-slot { flex: 1 1 auto; min-width: 0; display: flex; align-items: center; }
.workbench-top-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.workbench-quick-action { height: 32px; min-height: 32px; margin-left: 0; padding: 0 10px; border-color: var(--np-border); border-radius: 7px; font-size: 12px; font-weight: 600; }
.workbench-quick-action .el-icon { margin-right: 5px; }
.workbench-ai-command { background: var(--np-primary-soft); border-color: #c8dbff; color: var(--np-primary-strong); }
.workbench-help-action { width: 32px; padding: 0; }
.workbench-help-action .el-icon { margin: 0; }
.workbench-context-slot { flex: 0 0 auto; min-width: 0; background: #fff; }
.workbench-context-slot:empty { display: none; }
.workbench-shell .app-main { flex: 1 1 auto; height: auto; min-height: 0; margin: 0; padding: 0; overflow: auto; background: var(--np-bg); }
@media (max-width: 900px) and (min-width: 861px) {
  .workbench-sidebar { flex-basis: 72px; width: 72px; min-width: 72px; }
  .workbench-brand { grid-template-columns: 1fr; padding: 0; justify-items: center; }
  .workbench-brand strong, .workbench-sidebar-toggle, .workbench-launcher span, .workbench-launcher kbd, .workbench-nav-section, .workbench-nav-item span, .workbench-nav-item em, .workbench-sidebar-footer { display: none; }
  .workbench-launcher { justify-content: center; padding: 0; }
  .workbench-nav-item { grid-template-columns: 1fr; justify-items: center; padding: 0; }
}
@media (max-width: 860px) {
  .workbench-shell.app-container { flex-direction: column; }
  .workbench-sidebar, .workbench-sidebar.is-collapsed { flex: 0 0 60px; width: 100%; min-width: 0; flex-direction: row; align-items: center; border: 0; }
  .workbench-brand, .workbench-sidebar.is-collapsed .workbench-brand { flex: 0 0 60px; display: flex; justify-content: center; height: 60px; padding: 0; border: 0; }
  .workbench-brand strong, .workbench-sidebar-toggle, .workbench-launcher span, .workbench-launcher kbd, .workbench-nav-section, .workbench-sidebar-footer { display: none; }
  .workbench-launcher, .workbench-sidebar.is-collapsed .workbench-launcher { flex: 0 0 36px; justify-content: center; padding: 0; margin: 0 4px 0 0; }
  .workbench-nav, .workbench-sidebar.is-collapsed .workbench-nav { display: flex; flex: 1 1 auto; padding: 8px; gap: 6px; overflow-x: auto; }
  .workbench-nav-item, .workbench-sidebar.is-collapsed .workbench-nav-item { flex: 0 0 126px; grid-template-columns: 22px minmax(0, 1fr); min-height: 44px; padding: 0 10px; justify-items: start; }
  .workbench-nav-item span, .workbench-sidebar.is-collapsed .workbench-nav-item span { display: block; }
  .workbench-nav-item em { display: none; }
  .workbench-topbar.app-header { gap: 8px; padding: 0 10px; }
}
@media (max-width: 520px) {
  .workbench-page-copy { display: none; }
  .workbench-quick-action { width: 36px; min-width: 36px; padding: 0; height: 40px; }
  .workbench-quick-action .el-icon { margin: 0; }
  .workbench-quick-action span { display: none; }
  .workbench-top-actions { gap: 6px; }
}
</style>
