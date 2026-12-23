<template>
  <div class="settings-page tool-page stack">
    <div class="tool-hero">
      <div class="tool-hero__main">
        <div class="tool-hero__icon">
          <el-icon :size="24"><Tools /></el-icon>
        </div>
        <div class="tool-hero__text">
          <span class="tool-hero__eyebrow">系统设置</span>
          <h1 class="tool-hero__title">系统设置</h1>
          <p class="tool-hero__subtitle">配置代理监听端口、系统代理开关和 HTTPS 抓包证书。</p>
        </div>
      </div>
      <div class="tool-hero__actions">
        <el-tag type="info" effect="plain">代理默认 {{ defaultProxyHost }}:{{ defaultProxyPort }}</el-tag>
      </div>
    </div>

    <el-tabs v-model="activeSettingsSection" class="settings-tabs">
      <el-tab-pane name="proxy">
        <template #label>
          <span class="settings-tab-label">
            <el-icon><Connection /></el-icon>
            代理与端口
          </span>
        </template>

        <div class="settings-section-stack">
          <el-alert
            title="系统代理会影响当前电脑网络"
            description="开启前请确认当前网络状态；停止时会优先恢复启动前的系统代理设置。"
            type="warning"
            show-icon
            :closable="false"
            class="settings-tab-alert"
          />

          <ProxyServiceControl />

          <!-- 抓包代理端口配置 -->
          <el-card class="settings-card">
            <template #header>
              <div class="card-header">
                <div class="settings-card-title">
                  <el-icon><Connection /></el-icon>
                  <span>端口配置</span>
                </div>
                <el-tag size="small" type="info">首次启动默认</el-tag>
              </div>
            </template>

            <div class="port-settings">
              <div class="setting-copy">
                <h3>抓包代理监听地址</h3>
                <p>默认允许同一 Wi-Fi / 局域网设备连接；电脑本机系统代理仍使用 127.0.0.1。</p>
              </div>

              <el-form class="port-form" label-position="top">
                <el-form-item label="监听主机">
                  <el-select v-model="proxyConfigForm.host" :disabled="proxyConfigSaving">
                    <el-option label="127.0.0.1（仅本机）" value="127.0.0.1" />
                    <el-option label="localhost（仅本机）" value="localhost" />
                    <el-option label="0.0.0.0（允许局域网设备连接）" value="0.0.0.0" />
                  </el-select>
                </el-form-item>

                <el-form-item label="代理端口">
                  <el-input-number
                    v-model="proxyConfigForm.port"
                    :min="1"
                    :max="65535"
                    :step="1"
                    :disabled="proxyConfigSaving"
                    controls-position="right"
                  />
                </el-form-item>

                <div class="port-preview">
                  <span>{{ proxyPreviewLabel }}</span>
                  <strong>{{ proxyPreviewAddress }}</strong>
                </div>

                <el-alert
                  v-if="proxyPreviewWarning"
                  :title="proxyPreviewWarning"
                  type="warning"
                  show-icon
                  :closable="false"
                  class="settings-inline-alert"
                />

                <div class="port-actions">
                  <el-button @click="resetProxyConfigForm" :disabled="proxyConfigSaving">恢复默认</el-button>
                  <el-button type="primary" :loading="proxyConfigSaving" @click="saveProxyConfig">
                    保存并应用
                  </el-button>
                </div>
              </el-form>
            </div>
          </el-card>

          <!-- 系统代理控制 -->
          <el-card class="settings-card">
            <template #header>
              <div class="card-header">
                <div class="settings-card-title">
                  <el-icon><SwitchButton /></el-icon>
                  <span>系统代理控制</span>
                </div>
              </div>
            </template>

            <SystemProxyControl :key="systemProxyControlKey" />
          </el-card>
        </div>
      </el-tab-pane>

      <el-tab-pane name="ai" lazy>
        <template #label>
          <span class="settings-tab-label">
            <el-icon><MagicStick /></el-icon>
            AI 能力
          </span>
        </template>

        <el-card class="settings-card ai-settings-card">
          <template #header><div class="card-header"><span>AI 能力配置</span></div></template>
          <AISettingsWorkspace ref="aiManager" />
        </el-card>
      </el-tab-pane>

      <el-tab-pane name="certificate">
        <template #label>
          <span class="settings-tab-label">
            <el-icon><Lock /></el-icon>
            HTTPS 证书
          </span>
        </template>

        <!-- 证书管理 -->
        <el-card class="settings-card">
      <template #header>
        <div class="card-header">
          <div class="settings-card-title">
            <el-icon><Lock /></el-icon>
            <span>证书管理</span>
          </div>
        </div>
      </template>
      
      <!-- 证书下载 -->
      <div class="cert-download-section">
        <div class="download-info">
          <p class="info-text">
            <el-icon><InfoFilled /></el-icon>
            本机可直接保存到下载目录并打开安装入口；移动设备请复制证书页面地址后在设备浏览器中打开，证书页面端口和代理端口是两件事。
          </p>
        </div>

        <div class="cert-name-hint">
          <div>
            <span>下载文件名</span>
            <strong>NetProxy-Pro-CA.cer</strong>
          </div>
          <div>
            <span>钥匙串显示</span>
            <strong>mitmproxy</strong>
          </div>
          <div>
            <span>证书页面</span>
            <strong>{{ certificatePageAddress }}</strong>
          </div>
        </div>
        
        <div class="cert-url-display">
          <el-input
            :model-value="certPageUrl"
            readonly
            size="large"
          >
            <template #prepend>
              <el-icon><Link /></el-icon>
            </template>
          </el-input>
        </div>
        
        <div class="download-actions">
          <el-button
            type="primary"
            size="large"
            :loading="certInstallerOpening"
            @click="openCertificateInstaller"
          >
            <el-icon><Guide /></el-icon>
            打开系统证书安装
          </el-button>
          <el-button
            size="large"
            :loading="certDownloading"
            @click="downloadCertificate"
          >
            <el-icon><FolderOpened /></el-icon>
            保存到下载目录
          </el-button>
          <el-button 
            @click="copyCertUrl" 
            :icon="CopyDocument"
            size="large"
          >
            复制移动端地址
          </el-button>
        </div>

        <div class="cert-guide-note">
          <el-icon><InfoFilled /></el-icon>
          <span>NetProxy 只会调起系统证书安装入口，不会静默信任证书；请在 macOS 钥匙串或 Windows 证书向导中手动允许并加入受信任根证书。</span>
        </div>

        <el-alert
          v-if="proxyLanWarning"
          :title="proxyLanWarning"
          type="warning"
          show-icon
          :closable="false"
          class="settings-inline-alert"
        />

        <div v-if="savedCertPath" class="cert-local-path">
          <el-icon><FolderOpened /></el-icon>
          <span>已保存到：</span>
          <code>{{ savedCertPath }}</code>
        </div>
      </div>
      
      <!-- 安装指南 -->
      <div class="install-guide-section">
        <h3 class="section-title">
          <el-icon><Document /></el-icon>
          安装指南
        </h3>
        
        <el-collapse>
          <el-collapse-item title="📱 Android 设备" name="android">
            <ol>
              <li>下载 PEM 证书文件或在手机浏览器访问证书页面</li>
              <li>打开 <strong>设置</strong> → <strong>安全</strong> → <strong>加密与凭据</strong></li>
              <li>点击 <strong>从存储设备安装</strong>，选择证书文件</li>
              <li>为证书命名（如：NetProxy CA），选择 <strong>VPN 和应用</strong> 用途</li>
            </ol>
          </el-collapse-item>
          
          <el-collapse-item title="📱 iOS 设备" name="ios">
            <ol>
              <li>在 Safari 中访问证书页面或下载 PEM 证书</li>
              <li>打开 <strong>设置</strong> → <strong>通用</strong> → <strong>VPN 与设备管理</strong></li>
              <li>安装 NetProxy CA 证书</li>
              <li>在 <strong>证书信任设置</strong> 中启用完全信任</li>
            </ol>
          </el-collapse-item>
          
          <el-collapse-item title="💻 Windows 设备" name="windows">
            <ol>
              <li>点击上方 <strong>打开系统证书安装</strong>，系统会打开证书窗口</li>
              <li>点击 <strong>安装证书</strong>，选择当前用户或本地计算机</li>
              <li>选择 <strong>将所有的证书都放入下列存储</strong></li>
              <li>选择 <strong>受信任的根证书颁发机构</strong> 并确认安装</li>
            </ol>
          </el-collapse-item>
          
          <el-collapse-item title="💻 macOS 设备" name="macos">
            <ol>
              <li>点击上方 <strong>打开系统证书安装</strong>，证书会保存到 <strong>下载</strong> 目录并打开</li>
              <li>在 <strong>钥匙串访问</strong> 中添加证书到登录或系统钥匙串</li>
              <li>找到名为 <strong>mitmproxy</strong> 的证书并双击（文件名是 NetProxy-Pro-CA.cer）</li>
              <li>展开 <strong>信任</strong>，将证书设置为 <strong>始终信任</strong></li>
              <li>关闭证书窗口，并按系统提示输入密码保存</li>
            </ol>
          </el-collapse-item>
        </el-collapse>
      </div>
      
      <!-- 验证说明 -->
      <div class="verify-section">
        <div class="verify-card">
          <div class="verify-header">
            <el-icon class="verify-icon"><CircleCheck /></el-icon>
            <h4 class="verify-title">验证安装成功</h4>
          </div>
          <div class="verify-content">
            <p class="verify-text">
              安装证书后，请按以下步骤验证：
            </p>
            <ol class="verify-steps">
              <li>配置设备代理为：<span class="proxy-address">{{ proxyAddress }}</span></li>
              <li>重启浏览器或应用</li>
              <li>访问任意 HTTPS 网站进行测试</li>
              <li>在 NetProxy Pro 监控页面查看是否能够捕获 HTTPS 请求</li>
              <li>如果看到 HTTPS 请求，说明证书安装成功</li>
            </ol>
          </div>
        </div>
      </div>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useProxyStore } from '@/stores/proxy'
import AISettingsWorkspace from '@/components/AISettingsWorkspace.vue'
import { apiFetch, resolveApiBaseURL } from '@/utils/request'
import { copyToClipboard } from '@/utils/requestUtils'
import { escapeHtml as escapeHtmlText } from '@/utils/jsonDisplay'
import { isUsableLanHost } from '@/utils/network'
import SystemProxyControl from '@/components/SystemProxyControl.vue'
import ProxyServiceControl from '@/components/ProxyServiceControl.vue'
import { 
  CopyDocument, 
  Link,
  InfoFilled,
  Document,
  CircleCheck,
  Connection,
  SwitchButton,
  Tools,
  Lock,
  Guide,
  FolderOpened,
  MagicStick
} from '@element-plus/icons-vue'

const aiManager = ref<InstanceType<typeof AISettingsWorkspace>>()
onBeforeRouteLeave(async () => await aiManager.value?.canClose() ?? true)
const proxyStore = useProxyStore()
const route = useRoute()
const router = useRouter()

type SettingsSection = 'proxy' | 'ai' | 'certificate'
const settingsSectionNames: SettingsSection[] = ['proxy', 'ai', 'certificate']

const normalizeSettingsSection = (value: unknown): SettingsSection => {
  const rawValue = Array.isArray(value) ? value[0] : value
  if (typeof rawValue === 'string' && settingsSectionNames.includes(rawValue as SettingsSection)) {
    return rawValue as SettingsSection
  }
  return 'proxy'
}

// 响应式数据
const activeSettingsSection = ref<SettingsSection>(normalizeSettingsSection(route.query.section))
const localIP = ref('localhost')
const certPageUrlFromApi = ref('')
const mobileProxyAddress = ref('')
const localProxyAddress = ref('127.0.0.1:8889')
const proxyLanAccessible = ref(false)
const proxyLanWarning = ref('')
const defaultProxyHost = '0.0.0.0'
const defaultProxyPort = 8889
const proxyConfigSaving = ref(false)
const certInstallerOpening = ref(false)
const certDownloading = ref(false)
const savedCertPath = ref('')
const systemProxyControlKey = ref(0)
const proxyConfigForm = reactive({
  host: defaultProxyHost,
  port: defaultProxyPort
})
const getApiBasePort = () => {
  try {
    const apiBase = resolveApiBaseURL()
    if (!/^https?:\/\//i.test(apiBase)) return '8090'
    const parsedUrl = new URL(apiBase)
    return parsedUrl.port || (parsedUrl.protocol === 'https:' ? '443' : '80')
  } catch {
    return '8090'
  }
}

const getUrlHost = (url: string, fallback: string) => {
  try {
    return new URL(url).host || fallback
  } catch {
    return fallback
  }
}

// 计算属性
const certPageUrl = computed(() => {
  if (certPageUrlFromApi.value) {
    return certPageUrlFromApi.value
  }
  const ip = localIP.value || 'localhost'
  return `http://${ip}:${getApiBasePort()}/api/cert/mitm.it`
})

const certificatePageAddress = computed(() => {
  return getUrlHost(certPageUrl.value, `${localIP.value || 'localhost'}:${getApiBasePort()}`)
})

const proxyFormAllowsLan = computed(() => {
  const host = proxyConfigForm.host
  if (host === '0.0.0.0') return isUsableLanHost(localIP.value)
  return isUsableLanHost(host)
})

const proxyPreviewAddress = computed(() => {
  const port = proxyConfigForm.port || defaultProxyPort
  if (proxyConfigForm.host === '0.0.0.0' && isUsableLanHost(localIP.value)) {
    return `${localIP.value}:${port}`
  }
  if (isUsableLanHost(proxyConfigForm.host)) {
    return `${proxyConfigForm.host}:${port}`
  }
  return `127.0.0.1:${port}`
})

const proxyPreviewLabel = computed(() => (
  proxyFormAllowsLan.value ? '设备 Wi-Fi 代理使用' : '仅当前电脑可用'
))

const proxyPreviewWarning = computed(() => {
  if (proxyFormAllowsLan.value) return ''
  if (proxyConfigForm.host === '0.0.0.0') {
    return '暂未识别到可给手机访问的局域网 IP，请确认电脑和手机在同一 Wi-Fi。'
  }
  return '当前监听主机仅本机可用，手机无法通过局域网连接；移动抓包请改为 0.0.0.0。'
})

const proxyAddress = computed(() => {
  return proxyLanAccessible.value && mobileProxyAddress.value
    ? mobileProxyAddress.value
    : localProxyAddress.value || `127.0.0.1:${proxyStore.port || 8889}`
})

// 获取本机 IP 地址
const getLocalIP = async () => {
  try {
    const response = await apiFetch('/proxy/local-ip')
    const result = await response.json()
    if (result.success) {
      localIP.value = result.data.local_ip
      certPageUrlFromApi.value = result.data.certificate_url || ''
      mobileProxyAddress.value = result.data.mobile_proxy_address || ''
      localProxyAddress.value = result.data.local_proxy_address || `127.0.0.1:${proxyStore.port || defaultProxyPort}`
      proxyLanAccessible.value = Boolean(result.data.lan_accessible)
      proxyLanWarning.value = result.data.lan_warning || ''
    } else {
      localIP.value = 'localhost'
      certPageUrlFromApi.value = ''
      mobileProxyAddress.value = ''
      localProxyAddress.value = `127.0.0.1:${proxyStore.port || defaultProxyPort}`
      proxyLanAccessible.value = false
      proxyLanWarning.value = result.data?.lan_warning || '暂未识别可给手机访问的代理地址。'
    }
  } catch (error) {
    console.error('获取本机IP失败:', error)
    localIP.value = 'localhost'
    certPageUrlFromApi.value = ''
    mobileProxyAddress.value = ''
    localProxyAddress.value = `127.0.0.1:${proxyStore.port || defaultProxyPort}`
    proxyLanAccessible.value = false
    proxyLanWarning.value = '暂未识别可给手机访问的代理地址。'
  }
}

const loadProxyConfig = async () => {
  const config = await proxyStore.getProxyConfig()
  proxyConfigForm.host = config?.host || defaultProxyHost
  proxyConfigForm.port = Number(config?.port || defaultProxyPort)
}

const resetProxyConfigForm = () => {
  proxyConfigForm.host = defaultProxyHost
  proxyConfigForm.port = defaultProxyPort
}

const saveProxyConfig = async () => {
  const port = Number(proxyConfigForm.port)
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    ElMessage.error('端口号必须在 1-65535 之间')
    return
  }

  if (port === 8090) {
    ElMessage.error('代理端口不能和应用服务端口 8090 相同')
    return
  }

  try {
    if (proxyStore.isRunning) {
      await ElMessageBox.confirm(
        '保存后会重启抓包代理，已连接设备需要改为新端口。确定继续吗？',
        '确认修改端口',
        {
          confirmButtonText: '保存并重启',
          cancelButtonText: '取消',
          type: 'warning',
        }
      )
    }

    proxyConfigSaving.value = true
    const result = await proxyStore.updateProxyConfig(proxyConfigForm.host, port)
    if (result.success) {
      await proxyStore.fetchStatus()
      await getLocalIP()
      systemProxyControlKey.value += 1
      ElMessage.success('端口配置已保存并应用')
    } else {
      ElMessage.error(result.message || '端口配置保存失败')
    }
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('保存端口配置失败:', error)
      ElMessage.error('端口配置保存失败')
    }
  } finally {
    proxyConfigSaving.value = false
  }
}

// 复制证书地址
const copyCertUrl = async () => {
  const certUrl = certPageUrl.value
  if (await copyToClipboard(certUrl) === 'copied') {
    ElMessage.success('证书页面地址已复制到剪贴板')
  } else {
    ElMessage.error('复制失败，请手动复制')
  }
}

const downloadCertificate = async () => {
  certDownloading.value = true
  try {
    const response = await apiFetch('/cert/save-local', { method: 'POST' })
    const result = await response.json().catch(() => ({}))

    if (!response.ok || !result.success) {
      throw new Error(result.detail || result.message || '保存证书失败')
    }

    savedCertPath.value = result.data?.certificate_path || ''
    ElMessage.success(savedCertPath.value ? `证书已保存到：${savedCertPath.value}` : '证书已保存到下载目录')
  } catch (error: any) {
    console.error('保存证书失败:', error)
    ElMessage.error(error.message || '保存证书失败')
  } finally {
    certDownloading.value = false
  }
}

const escapeHtml = (value: unknown) => {
  return escapeHtmlText(String(value ?? ''))
}

const openCertificateInstaller = async () => {
  certInstallerOpening.value = true
  try {
    const response = await apiFetch('/cert/open-installer', { method: 'POST' })
    const result = await response.json().catch(() => ({}))

    if (!response.ok || !result.success) {
      throw new Error(result.detail || result.message || '打开证书安装入口失败')
    }

    savedCertPath.value = result.data?.certificate_path || ''
    const certificateFilename = escapeHtml(result.data?.filename || 'NetProxy-Pro-CA.cer')
    const platformName = escapeHtml(result.data?.platform || '当前系统')
    const installerName = escapeHtml(result.data?.installer || '系统证书安装器')
    const trustStoreName = escapeHtml(result.data?.trust_store || '受信任的根证书')
    const rawSteps = Array.isArray(result.data?.steps) ? result.data.steps : []
    const stepsHtml = rawSteps
      .map((step: unknown) => `<li>${escapeHtml(step)}</li>`)
      .join('')

    await ElMessageBox.alert(
      `
        <div class="cert-guide-message">
          <p>证书已保存到下载目录并交给 <strong>${platformName}</strong> 的 <strong>${installerName}</strong> 打开：<strong>${certificateFilename}</strong></p>
          <p>请按系统提示手动允许，并把证书放入 <strong>${trustStoreName}</strong>。</p>
          <ol>${stepsHtml}</ol>
        </div>
      `,
      '系统证书安装',
      {
        confirmButtonText: '知道了',
        dangerouslyUseHTMLString: true,
        type: 'success',
      }
    )
  } catch (error: any) {
    console.error('打开证书安装入口失败:', error)
    ElMessage.error(error.message || '打开证书安装入口失败，请先下载证书后手动打开')
  } finally {
    certInstallerOpening.value = false
  }
}

watch(
  () => route.query.section,
  (section) => {
    const nextSection = normalizeSettingsSection(section)
    if (activeSettingsSection.value !== nextSection) {
      activeSettingsSection.value = nextSection
    }
  }
)

watch(activeSettingsSection, (section) => {
  if (route.path !== '/settings') return

  const rawRouteSection = Array.isArray(route.query.section) ? route.query.section[0] : route.query.section
  if ((section === 'proxy' && rawRouteSection === undefined) || rawRouteSection === section) {
    return
  }

  const nextQuery = { ...route.query }
  if (section === 'proxy') {
    delete nextQuery.section
  } else {
    nextQuery.section = section
  }
  router.replace({ path: '/settings', query: nextQuery })
})


// 组件挂载
onMounted(async () => {
  // 获取本机 IP 地址
  await getLocalIP()
  
  // 加载代理配置
  await loadProxyConfig()

})
</script>

<style scoped>
.settings-page {
  padding: 0;
}

.settings-tabs {
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #ffffff;
  overflow: hidden;
}

.settings-tabs :deep(.el-tabs__header) {
  margin: 0;
  padding: 6px 16px 0;
  background: #f9fbfd;
  border-bottom: 1px solid var(--np-border, #dfe6ee);
}

.settings-tabs :deep(.el-tabs__nav-wrap::after) {
  display: none;
}

.settings-tabs :deep(.el-tabs__nav) {
  gap: 4px;
}

.settings-tabs :deep(.el-tabs__item) {
  height: 36px;
  padding: 0 14px;
  border-radius: 6px 6px 0 0;
  color: var(--np-text-muted, #5d6b7c);
  font-weight: 650;
}

.settings-tabs :deep(.el-tabs__item:hover) {
  color: var(--np-primary, #1677ff);
}

.settings-tabs :deep(.el-tabs__item.is-active) {
  color: var(--np-primary, #1677ff);
  background: var(--np-primary-soft, #eaf3ff);
}

.settings-tabs :deep(.el-tabs__content) {
  padding: 16px;
}

.settings-tab-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 650;
}

.settings-section-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.settings-tab-alert {
  border-radius: 8px;
}

.settings-inline-alert {
  margin: 10px 0 14px;
  border-radius: 8px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 8px;
}

.settings-card {
  margin-bottom: 0;
  border-radius: 8px;
  border: 1px solid #dbe3ea;
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.055);
  overflow: hidden;
}

.settings-card :deep(.el-card__header) {
  padding: 14px 16px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.settings-card-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #0f172a;
  font-size: 15px;
  font-weight: 740;
}

.port-settings {
  display: grid;
  grid-template-columns: minmax(240px, 0.8fr) minmax(340px, 1.2fr);
  gap: 20px;
  align-items: start;
}

.setting-copy h3 {
  margin: 0 0 8px;
  color: #0f172a;
  font-size: 16px;
  font-weight: 700;
}

.setting-copy p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.7;
}

.port-form {
  padding: 16px;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #f8fafc;
}

.port-form :deep(.el-input-number) {
  width: 100%;
}

.port-preview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  margin: 4px 0 16px;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #ffffff;
  color: #64748b;
  font-size: 13px;
}

.port-preview strong {
  color: #0f6b7e;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
}

.port-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

/* 证书下载区域 */
.cert-download-section {
  margin-bottom: 24px;
  padding: 16px;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #f8fafc;
}

.download-info {
  margin-bottom: 20px;
}

.info-text {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: #666;
  font-size: 14px;
}

.cert-name-hint {
  display: grid;
  grid-template-columns: repeat(2, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.cert-name-hint > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  background: #ffffff;
  color: #64748b;
  font-size: 13px;
}

.cert-name-hint strong {
  color: #0f6b7e;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
  text-align: right;
}

.download-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
  flex-wrap: wrap;
}

.download-actions .el-button {
  margin-left: 0;
}

.cert-guide-note {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  gap: 8px;
  margin-top: 14px;
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
}

.cert-local-path {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 12px;
  padding: 10px 12px;
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  background: #eff6ff;
  color: #1e3a8a;
  font-size: 13px;
}

.cert-local-path code {
  color: #0f6b7e;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  word-break: break-all;
}

/* 证书URL显示区域 */
.cert-url-display {
  margin: 20px 0;
}

.cert-url-display .el-input {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
}

.cert-url-display .el-input__inner {
  font-size: 14px;
  color: #409eff;
  font-weight: 500;
}

/* 安装指南区域 */
.install-guide-section {
  margin-bottom: 24px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 16px 0;
  font-size: 16px;
  font-weight: 600;
  color: #333;
}

.el-collapse {
  margin-top: 10px;
}

/* 验证区域 */
.verify-section {
  margin-top: 20px;
}

.verify-card {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: 8px;
  padding: 20px;
  box-shadow: none;
}

.verify-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.verify-icon {
  font-size: 24px;
  color: #059669;
}

.verify-title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: #065f46;
}

.verify-content {
  margin: 0;
}

.verify-text {
  margin: 0 0 12px 0;
  color: #047857;
  font-size: 14px;
  font-weight: 500;
}

.verify-steps {
  margin: 0;
  padding-left: 20px;
  color: #064e3b;
}

.verify-steps li {
  margin-bottom: 8px;
  line-height: 1.6;
  font-size: 14px;
}

.proxy-address {
  background: #ecfdf5;
  color: #047857;
  padding: 2px 8px;
  border-radius: 6px;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid #a7f3d0;
}

/* 列表样式 */
ol {
  padding-left: 20px;
}

li {
  margin-bottom: 8px;
  line-height: 1.6;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .settings-page {
    padding: 0;
  }

  .settings-tabs :deep(.el-tabs__header) {
    padding: 0 10px;
  }

  .settings-tabs :deep(.el-tabs__content) {
    padding: 10px;
  }
  
  .card-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
  
  .header-actions {
    width: 100%;
  }
  
  .download-actions {
    flex-direction: column;
    align-items: stretch;
  }
  
  .download-actions .el-button {
    width: 100%;
  }

  .cert-name-hint {
    grid-template-columns: 1fr;
  }

  .cert-local-path {
    align-items: flex-start;
    justify-content: flex-start;
    flex-wrap: wrap;
  }
  
  .settings-card {
    margin-bottom: 0;
  }

  .port-settings {
    grid-template-columns: 1fr;
  }

  .port-actions {
    flex-direction: column;
  }

  .port-actions .el-button {
    width: 100%;
    margin-left: 0;
  }
  
  ol {
    padding-left: 15px;
    font-size: 14px;
  }
}

@media (max-width: 480px) {
  .settings-page {
    padding: 0;
  }
  
  .header-actions .el-button {
    width: 100%;
  }
  
  ol {
    padding-left: 12px;
    font-size: 13px;
  }
  
  .section-title {
    font-size: 14px;
  }
}
</style>
