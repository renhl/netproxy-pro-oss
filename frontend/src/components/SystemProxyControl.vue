<template>
  <div class="system-proxy-control">
    <div class="control-header">
      <div class="header-info">
        <h3>系统代理控制</h3>
        <p>配置当前电脑的系统代理设置</p>
      </div>
    </div>

    <div class="control-content">
      <div class="proxy-info">
        <div class="info-item">
          <label>代理服务器</label>
          <span class="proxy-address">{{ proxyConfig.host }}:{{ proxyConfig.port }}</span>
        </div>
        <div class="info-item">
          <label>系统状态</label>
          <el-tag 
            :type="getStatusTagType()"
            class="status-tag"
          >
            <el-icon>
              <component :is="getStatusIcon()" />
            </el-icon>
            {{ getStatusText() }}
          </el-tag>
          <span v-if="systemProxyStatus.isActive && !systemProxyStatus.isCurrentApp" class="status-hint">
            当前代理：{{ systemProxyStatus.currentProxy }}
          </span>
        </div>
        <div class="info-item">
          <label>网络服务</label>
          <span class="system-info">{{ systemProxyStatus.networkService || systemProxyStatus.system || 'Darwin' }}</span>
        </div>
      </div>

      <div class="control-actions">
        <el-button 
          v-if="!systemProxyStatus.isCurrentApp"
          type="success" 
          size="large"
          :loading="isStarting"
          @click="startSystemProxy"
          class="action-btn start-btn"
        >
          <el-icon><Connection /></el-icon>
          {{ systemProxyStatus.isActive && !systemProxyStatus.isCurrentApp ? '切换为当前代理' : '启动系统代理' }}
        </el-button>
        
        <el-button 
          v-else
          type="danger" 
          size="large"
          :loading="isStopping"
          @click="stopSystemProxy"
          class="action-btn stop-btn"
        >
          <el-icon><Close /></el-icon>
          停止系统代理
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, Close, Check } from '@element-plus/icons-vue'
import request, { getApiErrorMessage } from '@/utils/request'

interface ProxyConfig {
  host: string
  port: number
}

interface SystemProxyStatus {
  isActive: boolean
  isCurrentApp?: boolean  // 是否指向当前应用的代理端口
  lastUpdate?: string
  currentProxy?: string
  system?: string
  networkService?: string
}

const proxyConfig = reactive<ProxyConfig>({
  host: '127.0.0.1',
  port: 8889
})

const systemProxyStatus = reactive<SystemProxyStatus>({
  isActive: false,
  currentProxy: undefined,
  system: undefined
})

const isStarting = ref(false)
const isStopping = ref(false)
const refreshInterval = ref<NodeJS.Timeout | null>(null)

const normalizeProxyPayload = (payload: any) => {
  if (payload?.success && payload?.data) {
    return payload.data
  }
  return payload || {}
}

const silentRequestConfig = { netproxySilentError: true } as any

const getStartConfirmMessage = () => {
  if (systemProxyStatus.isActive && !systemProxyStatus.isCurrentApp && systemProxyStatus.currentProxy) {
    return `当前系统代理为 ${systemProxyStatus.currentProxy}。切换后会覆盖当前电脑的系统代理设置，所有网络请求将通过 ${proxyConfig.host}:${proxyConfig.port}。确定要继续吗？`
  }
  return '启动系统代理后，当前电脑的所有网络请求将通过代理服务器。确定要继续吗？'
}

// 获取代理配置 - 从正在运行的代理服务获取
const fetchProxyConfig = async () => {
  try {
    // 首先尝试获取代理状态，包含实际运行的配置
    const statusResponse = await request.get('/proxy/status', silentRequestConfig)
    const statusData = normalizeProxyPayload(statusResponse.data)
    if (statusData.host && statusData.port) {
      proxyConfig.host = statusData.host || '127.0.0.1'
      proxyConfig.port = statusData.port || 8889
      return
    }

    const configResponse = await request.get('/proxy/config', silentRequestConfig)
    const configData = normalizeProxyPayload(configResponse.data)
    if (configData.host && configData.port) {
      proxyConfig.host = configData.host || '127.0.0.1'
      proxyConfig.port = configData.port || 8889
    }
  } catch (error) {
    console.error('获取代理配置失败:', error)
    proxyConfig.host = '127.0.0.1'
    proxyConfig.port = 8889
  }
}

// 获取系统代理状态
const fetchSystemProxyStatus = async () => {
  try {
    await fetchProxyConfig()
    const response = await request.get('/system-proxy/status', {
      params: {
        expected_host: proxyConfig.host,
        expected_port: proxyConfig.port
      },
      netproxySilentError: true
    } as any)
    
    if (response.data.success && response.data.data) {
      const data = response.data.data
      systemProxyStatus.isActive = data.isActive || false
      systemProxyStatus.isCurrentApp = data.isCurrentApp || false
      systemProxyStatus.currentProxy = data.currentProxy || null
      systemProxyStatus.system = data.system || null
      systemProxyStatus.networkService = data.networkService || null
      systemProxyStatus.lastUpdate = new Date().toISOString()
    } else {
      console.error('获取系统代理状态失败: 响应格式错误', response.data)
    }
  } catch (error) {
    console.error('获取系统代理状态失败:', error)
  }
}

// 启动系统代理
const startSystemProxy = async () => {
  try {
    await ElMessageBox.confirm(
      getStartConfirmMessage(),
      '确认启动系统代理',
      {
        confirmButtonText: '确定启动',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )

    isStarting.value = true
    
    const response = await request.post('/system-proxy/start', {
      host: proxyConfig.host,
      port: proxyConfig.port
    }, silentRequestConfig)
    
    if (response.data.success) {
      ElMessage.success('系统代理启动成功')
      // 立即刷新状态以确保数据同步
      await fetchSystemProxyStatus()
    } else {
      ElMessage.error(response.data.message || '启动系统代理失败')
    }
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('启动系统代理失败:', error)
      ElMessage.error(getApiErrorMessage(error, '启动系统代理失败，请检查权限或网络连接'))
    }
  } finally {
    isStarting.value = false
  }
}

// 停止系统代理
const stopSystemProxy = async () => {
  try {
    await ElMessageBox.confirm(
      '停止系统代理后，将优先恢复启动前的系统代理设置；如果启动前未设置代理，则恢复为未设置状态。确定要继续吗？',
      '确认停止系统代理',
      {
        confirmButtonText: '确定停止',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )

    isStopping.value = true
    
    const response = await request.post('/system-proxy/stop', undefined, silentRequestConfig)
    
    if (response.data.success) {
      ElMessage.success('系统代理已停止')
      // 立即刷新状态以确保数据同步
      await fetchSystemProxyStatus()
    } else {
      ElMessage.error(response.data.message || '停止系统代理失败')
    }
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('停止系统代理失败:', error)
      ElMessage.error(getApiErrorMessage(error, '停止系统代理失败，请检查权限或网络连接'))
    }
  } finally {
    isStopping.value = false
  }
}

// 启动自动刷新
const startAutoRefresh = () => {
  if (refreshInterval.value) {
    clearInterval(refreshInterval.value)
  }
  
  // 每30秒自动刷新一次状态
  refreshInterval.value = setInterval(() => {
    fetchSystemProxyStatus()
  }, 30000)
}

// 停止自动刷新
const stopAutoRefresh = () => {
  if (refreshInterval.value) {
    clearInterval(refreshInterval.value)
    refreshInterval.value = null
  }
}

// 获取状态标签类型
const getStatusTagType = () => {
  if (!systemProxyStatus.isActive) {
    return 'info'  // 未设置代理
  }
  
  if (systemProxyStatus.isCurrentApp) {
    return 'success'  // 已设置为当前应用的代理
  }
  
  return 'warning'  // 已设置代理，但不是当前应用
}

// 获取状态图标
const getStatusIcon = () => {
  if (!systemProxyStatus.isActive) {
    return Close  // 未设置代理
  }
  
  if (systemProxyStatus.isCurrentApp) {
    return Check  // 已设置为当前应用的代理
  }
  
  return Connection  // 已设置代理，但不是当前应用
}

// 获取状态文本
const getStatusText = () => {
  if (!systemProxyStatus.isActive) {
    return '未设置系统代理'
  }
  
  if (systemProxyStatus.isCurrentApp) {
    return '已设置为系统代理'
  }
  
  return '系统代理指向其他端口'
}

// 监听页面可见性变化，页面重新可见时刷新状态
const handleVisibilityChange = () => {
  if (!document.hidden) {
    fetchSystemProxyStatus()
    fetchProxyConfig() // 同时刷新代理配置
  }
}

// 组件挂载时获取数据
onMounted(() => {
  fetchProxyConfig()
  fetchSystemProxyStatus()
  startAutoRefresh()
  document.addEventListener('visibilitychange', handleVisibilityChange)
})

// 组件卸载时清理
onUnmounted(() => {
  stopAutoRefresh()
  document.removeEventListener('visibilitychange', handleVisibilityChange)
})
</script>

<style scoped>
.system-proxy-control {
  background: var(--np-surface, #ffffff);
  border-radius: var(--np-radius, 8px);
  padding: 16px;
  box-shadow: none;
  border: 1px solid var(--np-border, #dfe6ee);
}

.control-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 16px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--np-border, #dfe6ee);
}

.header-info h3 {
  margin: 0 0 8px 0;
  font-size: 16px;
  font-weight: 760;
  color: var(--np-text, #102033);
}

.header-info p {
  margin: 0;
  font-size: 14px;
  color: var(--np-text-muted, #5d6b7c);
}

.status-tag {
  font-size: 12px;
  font-weight: 600;
  padding: 5px 10px;
  border-radius: 6px;
}

.control-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.proxy-info {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 12px;
  padding: 12px;
  background: var(--np-surface-soft, #f8fafc);
  border-radius: var(--np-radius, 8px);
  border: 1px solid var(--np-border, #dfe6ee);
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.info-item label {
  font-size: 12px;
  font-weight: 600;
  color: var(--np-text-muted, #5d6b7c);
  text-transform: uppercase;
  letter-spacing: 0;
}

.proxy-address {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
  background: white;
  padding: 8px 12px;
  border-radius: 6px;
  border: 1px solid var(--np-border, #dfe6ee);
}

.current-status {
  font-size: 14px;
  color: var(--np-text, #102033);
  font-weight: 500;
}


.system-info {
  font-size: 14px;
  color: var(--np-primary, #1677ff);
  font-weight: 600;
  background: var(--np-primary-soft, #eaf3ff);
  padding: 4px 8px;
  border-radius: 6px;
  border: 1px solid #c8dbff;
}

.status-hint {
  font-size: 12px;
  color: #f59e0b;
  margin-top: 4px;
  padding: 4px 8px;
  background: var(--np-warning-soft, #fff7df);
  border-radius: 6px;
  border: 1px solid #f1d188;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
}

.control-actions {
  display: flex;
  gap: 10px;
  justify-content: center;
}

.action-btn {
  min-width: 160px;
  height: 38px;
  font-size: 14px;
  font-weight: 600;
  border-radius: var(--np-radius-sm, 6px);
  transition: all 0.18s ease;
}

.start-btn {
  background: var(--np-success, #12845d);
  border: 1px solid var(--np-success, #12845d);
  box-shadow: none;
}

.start-btn:hover:not(:disabled) {
  background: #0f6f50;
  border-color: #0f6f50;
}

.stop-btn {
  background: var(--np-danger, #dc3b3b);
  border: 1px solid var(--np-danger, #dc3b3b);
  box-shadow: none;
}

.stop-btn:hover:not(:disabled) {
  background: #b91c1c;
  border-color: #b91c1c;
}


/* 响应式设计 */
@media (max-width: 768px) {
  .system-proxy-control {
    padding: 20px;
  }
  
  .control-header {
    flex-direction: column;
    gap: 16px;
    align-items: stretch;
  }
  
  .proxy-info {
    grid-template-columns: 1fr;
    gap: 16px;
  }
  
  .control-actions {
    flex-direction: column;
    align-items: stretch;
  }
  
  .action-btn {
    min-width: auto;
    width: 100%;
  }
}

@media (max-width: 480px) {
  .system-proxy-control {
    padding: 16px;
  }
  
  .header-info h3 {
    font-size: 18px;
  }
  
  .proxy-address {
    font-size: 14px;
  }
  
  .action-btn {
    height: 44px;
    font-size: 14px;
  }
  
  .instruction-item {
    padding: 12px;
  }
  
  .instruction-icon {
    font-size: 18px;
  }
}
</style>
