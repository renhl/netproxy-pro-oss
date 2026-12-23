<template>
  <div class="environments-page tool-page stack">
    <div class="tool-hero">
      <div class="tool-hero__main">
        <div class="tool-hero__icon">
          <el-icon :size="24"><Coordinate /></el-icon>
        </div>
        <div class="tool-hero__text">
          <span class="tool-hero__eyebrow">环境映射</span>
          <h1 class="tool-hero__title">环境映射与配置</h1>
          <p class="tool-hero__subtitle">管理不同环境的主机映射，并从真实流量中自动发现候选域名。</p>
        </div>
      </div>
      <div class="tool-hero__actions">
        <el-button type="primary" @click="showCreateDialog">
          <el-icon><Plus /></el-icon>
          新增环境
        </el-button>
        <el-button @click="refreshEnvironments">
          <el-icon><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </div>

    <div class="metric-strip">
      <div class="metric-tile">
        <div class="metric-tile__icon">
          <el-icon><Coordinate /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ environmentSummary.total }}</div>
          <div class="metric-tile__label">环境总数</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon success">
          <el-icon><Select /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ environmentSummary.active }}</div>
          <div class="metric-tile__label">当前激活</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon info">
          <el-icon><Cpu /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ environmentSummary.enabled }}</div>
          <div class="metric-tile__label">可用环境</div>
        </div>
      </div>
      <div class="metric-tile">
        <div class="metric-tile__icon warning">
          <el-icon><Refresh /></el-icon>
        </div>
        <div class="metric-tile__body">
          <div class="metric-tile__value">{{ pendingMappings.length }}</div>
          <div class="metric-tile__label">待处理映射</div>
        </div>
      </div>
    </div>

    <!-- Tab 切换 -->
    <el-tabs v-model="activeTab" class="main-tabs plain-tabs" @tab-change="handleTabChange">
      <el-tab-pane label="环境列表" name="environments">
        <template #label>
          <span>
            <el-icon><Coordinate /></el-icon>
            环境列表
          </span>
        </template>
      </el-tab-pane>
      <el-tab-pane label="自动捕获" name="auto-capture">
        <template #label>
          <span>
            <el-icon><Cpu /></el-icon>
            自动捕获
            <el-badge 
              v-if="pendingMappings.length > 0" 
              :value="pendingMappings.length" 
              class="badge-item" 
            />
          </span>
        </template>
      </el-tab-pane>
    </el-tabs>

    <!-- 环境列表页面 -->
    <div v-show="activeTab === 'environments'">
      <el-alert
        v-if="environmentLoadError"
        title="后端服务不可用，无法获取环境列表"
        type="error"
        show-icon
        :closable="false"
        class="page-error-alert"
      >
        <template #default>
          <div class="page-error-alert__content">
            <span>{{ environmentLoadError }}</span>
            <div class="page-error-alert__actions">
              <el-button size="small" type="primary" @click="refreshEnvironments">
                <el-icon><Refresh /></el-icon>
                重试
              </el-button>
              <el-button size="small" @click="openSettings">
                打开系统设置
              </el-button>
            </div>
          </div>
        </template>
      </el-alert>

      <!-- 当前激活环境提示 -->
    <el-alert
      v-if="activeEnvironment"
      :title="`当前激活环境: ${activeEnvironment.name}`"
      type="success"
      :closable="false"
      class="active-env-alert"
    >
      <template #default>
        <div>{{ activeEnvironment.description || '无描述' }}</div>
        <div class="mapping-count">
          映射数量: {{ getMappingCount(activeEnvironment.host_mappings) }} 条
        </div>
      </template>
    </el-alert>

    <!-- 环境列表 -->
    <div class="env-list" v-loading="environmentLoading">
      <el-card
        v-for="env in environments"
          :key="env.id"
        class="env-card"
        :class="{ 'active-env': env.is_active, 'disabled-env': !env.is_enabled }"
      >
        <template #header>
          <div class="card-header">
            <div class="header-left">
                  <el-tag
                v-if="env.is_active"
                    type="success"
                    size="small"
                effect="dark"
                  >
                ✓ 激活中
                  </el-tag>
                  <el-tag
                v-if="!env.is_enabled"
                type="info"
                    size="small"
                  >
                已禁用
                  </el-tag>
              <span class="env-name">{{ env.name }}</span>
                </div>
            <div class="header-right">
              <el-button
                v-if="!env.is_active && env.is_enabled"
                type="success"
                size="small"
                @click="activateEnvironment(env.id)"
              >
                <el-icon><Select /></el-icon>
                激活环境
              </el-button>
              <el-button
                size="small"
                @click="showEditDialog(env)"
              >
                <el-icon><Edit /></el-icon>
                编辑
              </el-button>
              <el-button
                size="small"
                type="danger"
                @click="deleteEnvironment(env.id)"
                :disabled="env.is_active"
              >
                <el-icon><Delete /></el-icon>
                删除
              </el-button>
            </div>
          </div>
        </template>

        <div class="env-content">
          <div v-if="env.description" class="env-description">
            {{ env.description }}
              </div>
          
          <div class="host-mappings-preview">
            <div class="preview-header">
              <span>主机映射配置</span>
              <el-tag size="small">{{ getMappingCount(env.host_mappings) }} 条</el-tag>
              </div>
            <pre class="mappings-pre code-block">{{ env.host_mappings || '暂无配置' }}</pre>
              </div>
            </div>
      </el-card>

      <el-empty v-if="!environmentLoadError && environments.length === 0" description="暂无环境配置">
        <div class="empty-state-actions">
          <el-button type="primary" @click="showCreateDialog">
            <el-icon><Plus /></el-icon>
            新增环境
          </el-button>
        </div>
      </el-empty>
              </div>
            </div>

    <!-- 自动捕获页面 -->
    <div v-show="activeTab === 'auto-capture'" class="auto-capture-page">
      <el-alert
        v-if="autoCaptureLoadError"
        title="后端服务不可用，无法获取自动捕获配置"
        type="error"
        show-icon
        :closable="false"
        class="page-error-alert"
      >
        <template #default>
          <div class="page-error-alert__content">
            <span>{{ autoCaptureLoadError }}</span>
            <div class="page-error-alert__actions">
              <el-button size="small" type="primary" @click="refreshAutoCaptureConfig">
                <el-icon><Refresh /></el-icon>
                重试
              </el-button>
              <el-button size="small" @click="openSettings">
                打开系统设置
              </el-button>
            </div>
          </div>
        </template>
      </el-alert>

      <!-- 配置卡片 -->
      <el-card class="config-card surface-panel">
        <template #header>
          <div class="card-header">
            <span>⚙️ 自动捕获配置</span>
            <el-button 
              type="primary" 
              size="small" 
              @click="saveAutoCaptureConfig"
              :loading="savingConfig"
            >
              保存配置
            </el-button>
          </div>
        </template>

        <el-form label-width="120px">
          <el-form-item label="启用自动捕获">
            <el-switch v-model="autoCaptureConfig.enabled" />
            <span class="form-hint">
              启用后，将自动记录访问频繁的域名和IP
            </span>
          </el-form-item>

          <el-form-item label="访问阈值">
            <el-input-number 
              v-model="autoCaptureConfig.access_threshold" 
              :min="1" 
              :max="10000"
            />
            <span class="form-hint">
              域名访问达到此次数时提示添加到环境配置
            </span>
          </el-form-item>

          <el-form-item label="忽略的域名">
            <el-select
              v-model="autoCaptureConfig.ignored_domains"
              multiple
              filterable
              allow-create
              placeholder="输入域名后按回车添加，支持通配符"
              style="width: 100%"
            >
            </el-select>
            <span class="form-hint">
              这些域名不会被自动捕获（支持通配符如 *.google.com）
            </span>
          </el-form-item>
        </el-form>
      </el-card>

      <!-- 待处理映射列表 -->
      <el-alert
        v-if="pendingMappingsLoadError"
        title="后端服务不可用，无法获取待处理主机映射"
        type="error"
        show-icon
        :closable="false"
        class="page-error-alert"
      >
        <template #default>
          <div class="page-error-alert__content">
            <span>{{ pendingMappingsLoadError }}</span>
            <div class="page-error-alert__actions">
              <el-button size="small" type="primary" @click="refreshPendingMappings">
                <el-icon><Refresh /></el-icon>
                重试
              </el-button>
              <el-button size="small" @click="openSettings">
                打开系统设置
              </el-button>
            </div>
          </div>
        </template>
      </el-alert>

      <el-card class="pending-list-card surface-panel">
        <template #header>
          <div class="card-header">
            <span>📋 待处理的主机映射 ({{ pendingMappings.length }})</span>
            <div>
              <el-button 
                size="small" 
                @click="refreshPendingMappings"
                :icon="Refresh"
              >
                刷新
              </el-button>
              <el-button 
                size="small" 
                type="danger"
                @click="clearAllPending"
                :disabled="pendingMappings.length === 0"
              >
                清空全部
              </el-button>
        </div>
      </div>
        </template>

        <el-table 
          :data="pendingMappings" 
          stripe
          style="width: 100%"
          max-height="600"
          v-loading="pendingMappingsLoading"
          :empty-text="pendingMappingsLoadError ? '获取失败，请重试或打开系统设置' : '暂无待处理的映射'"
        >
          <el-table-column prop="domain" label="域名" min-width="200" />
          <el-table-column label="解析的 IP" min-width="150">
            <template #default="{ row }">
              <el-tag 
                v-for="ip in row.resolved_ips" 
                :key="ip" 
                type="info" 
                size="small"
                style="margin-right: 5px"
              >
                {{ ip }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="access_count" label="访问次数" width="100">
            <template #default="{ row }">
              <el-tag type="warning">{{ row.access_count }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="首次发现" width="180">
            <template #default="{ row }">
              {{ formatDateTime(row.first_seen) }}
            </template>
          </el-table-column>
          <el-table-column label="最后访问" width="180">
            <template #default="{ row }">
              {{ formatDateTime(row.last_seen) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="260" fixed="right">
            <template #default="{ row }">
              <div style="display: flex; gap: 8px; align-items: center;">
                <el-dropdown @command="(cmd: any) => handlePendingAction(cmd, row)">
                  <el-button type="primary" size="small">
                    添加到环境
                    <el-icon class="el-icon--right"><arrow-down /></el-icon>
                  </el-button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item 
                        v-for="env in environments" 
                        :key="env.id"
                        :command="{ action: 'add', envId: env.id }"
                      >
                        {{ env.name }}
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
                <el-button 
                  size="small" 
                  @click="ignorePending(row.id)"
                >
                  忽略
                </el-button>
                <el-button 
                  size="small" 
                  type="danger"
                  @click="deletePending(row.id)"
                >
                  删除
                </el-button>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <div class="table-empty-action">
              <el-empty :description="pendingMappingsLoadError ? '获取失败，请重试或打开系统设置' : '暂无待处理的映射'">
                <div class="empty-state-actions" v-if="pendingMappingsLoadError">
                  <el-button size="small" type="primary" plain :loading="pendingMappingsLoading" @click="refreshPendingMappings">
                    重试
                  </el-button>
                  <el-button size="small" @click="openSettings">
                    打开系统设置
                  </el-button>
                </div>
              </el-empty>
            </div>
          </template>
        </el-table>
      </el-card>
    </div>

    <!-- 创建/编辑环境对话框 -->
    <el-dialog
      v-model="dialogVisible"
      :title="isEdit ? '编辑环境' : '创建环境'"
      width="70%"
      :close-on-click-modal="false"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="120px"
      >
            <el-form-item label="环境名称" prop="name">
          <el-input v-model="form.name" placeholder="如：测试环境、生产环境" />
            </el-form-item>

        <el-form-item label="环境描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="2"
            placeholder="请输入环境描述"
          />
        </el-form-item>
        
        <el-form-item label="是否启用" prop="is_enabled">
          <el-switch v-model="form.is_enabled" />
          <span class="form-hint">禁用后该环境将无法激活</span>
        </el-form-item>

        <el-form-item label="主机映射" prop="host_mappings">
          <el-input
            v-model="form.host_mappings"
            type="textarea"
            :rows="15"
            placeholder="请输入主机映射配置（类似 hosts 文件格式）"
            class="mappings-textarea"
          />
          <div class="form-help">
            <el-alert type="info" :closable="false">
              <template #default>
                <div class="help-content">
                  <div><strong>格式说明：</strong></div>
                  <div>• 每行一个映射配置</div>
                  <div>• 格式：<code>IP 地址 域名1 域名2 ...</code></div>
                  <div>• 以 <code>#</code> 开头的行为注释</div>
                  <div><strong>示例：</strong></div>
                  <pre class="help-example">192.0.2.10 api-health-test.example.test
192.0.2.11 api-ms-test.example.org api-order-test.example.org
# 这是注释行</pre>
                </div>
              </template>
            </el-alert>
          </div>
        </el-form-item>
      </el-form>
      
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitForm" :loading="submitting">
          {{ isEdit ? '更新' : '创建' }}
          </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Plus, Refresh, Edit, Delete, Select, Coordinate, Cpu, ArrowDown } from '@element-plus/icons-vue'

interface Environment {
  id: number
  name: string
  description: string
  host_mappings: string
  is_enabled: boolean
  is_active: boolean
  created_at: string
  updated_at: string
}

interface AutoCaptureConfig {
  id: number
  enabled: boolean
  access_threshold: number
  ignored_domains: string[]
  created_at: string
  updated_at: string
}

interface PendingHostMapping {
  id: number
  domain: string
  resolved_ips: string[]
  access_count: number
  first_seen: string
  last_seen: string
  is_ignored: boolean
  is_added: boolean
}

// 环境列表相关
const router = useRouter()
const environments = ref<Environment[]>([])
const activeEnvironment = ref<Environment | null>(null)
const dialogVisible = ref(false)
const isEdit = ref(false)
const submitting = ref(false)
const environmentLoading = ref(false)
const environmentLoadError = ref('')
const formRef = ref<FormInstance>()

// Tab 切换
const activeTab = ref('environments')

// 自动捕获相关
const autoCaptureConfig = ref<AutoCaptureConfig>({
  id: 0,
  enabled: true,
  access_threshold: 10,
  ignored_domains: [],
  created_at: '',
  updated_at: ''
})

const pendingMappings = ref<PendingHostMapping[]>([])
const savingConfig = ref(false)
const autoCaptureLoadError = ref('')
const pendingMappingsLoading = ref(false)
const pendingMappingsLoadError = ref('')

const environmentSummary = computed(() => ({
  total: environments.value.length,
  active: activeEnvironment.value ? 1 : 0,
  enabled: environments.value.filter((env) => env.is_enabled).length
}))

const form = reactive({
  id: 0,
  name: '',
  description: '',
  host_mappings: '',
  is_enabled: true
})

const rules: FormRules = {
  name: [
    { required: true, message: '请输入环境名称', trigger: 'blur' },
    { min: 2, max: 50, message: '长度在 2 到 50 个字符', trigger: 'blur' }
  ]
}

// 获取环境列表
const openSettings = () => {
  router.push('/settings')
}

const refreshEnvironments = async () => {
  environmentLoading.value = true
  try {
    const response = await fetch('/api/environments/')
    if (!response.ok) throw new Error('获取环境列表失败')
    
    const data = await response.json()
    environments.value = data
    environmentLoadError.value = ''
    
    // 更新激活环境
    activeEnvironment.value = data.find((env: Environment) => env.is_active) || null
    
    ElMessage.success('刷新成功')
  } catch (error: any) {
    console.error('获取环境列表失败:', error)
    environmentLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与代理配置。'
    ElMessage.error(error.message || '获取环境列表失败')
  } finally {
    environmentLoading.value = false
  }
}

// 显示创建对话框
const showCreateDialog = () => {
  isEdit.value = false
  Object.assign(form, {
    id: 0,
    name: '',
    description: '',
    host_mappings: '# 请添加主机映射\n# 格式: IP domain1 domain2 ...\n# 示例:\n# 192.0.2.10 api-health-test.example.test\n',
    is_enabled: true
  })
  dialogVisible.value = true
}

// 显示编辑对话框
const showEditDialog = (env: Environment) => {
  isEdit.value = true
  Object.assign(form, {
    id: env.id,
    name: env.name,
    description: env.description || '',
    host_mappings: env.host_mappings || '',
    is_enabled: env.is_enabled
  })
  dialogVisible.value = true
}

// 提交表单
const submitForm = async () => {
  if (!formRef.value) return
  
  try {
    await formRef.value.validate()
    submitting.value = true
    
    const url = isEdit.value 
      ? `/api/environments/${form.id}` 
      : '/api/environments/'
    
    const method = isEdit.value ? 'PUT' : 'POST'
    
    const response = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: form.name,
        description: form.description,
        host_mappings: form.host_mappings,
        is_enabled: form.is_enabled
      })
    })
    
    if (!response.ok) {
      const error = await response.json()
      throw new Error(error.detail || '操作失败')
    }
    
    ElMessage.success(isEdit.value ? '更新成功' : '创建成功')
    dialogVisible.value = false
    refreshEnvironments()
    
  } catch (error: any) {
    console.error('提交失败:', error)
    ElMessage.error(error.message || '操作失败')
  } finally {
    submitting.value = false
  }
}

// 激活环境
const activateEnvironment = async (id: number) => {
  try {
    const response = await fetch(`/api/environments/${id}/activate`, {
      method: 'POST'
    })
    
    if (!response.ok) {
      const error = await response.json()
      throw new Error(error.detail || '激活失败')
    }
    
    const data = await response.json()
    ElMessage.success(data.message || '环境已激活')
    refreshEnvironments()
    
  } catch (error: any) {
    console.error('激活环境失败:', error)
    ElMessage.error(error.message || '激活环境失败')
  }
}

// 删除环境
const deleteEnvironment = async (id: number) => {
  try {
    await ElMessageBox.confirm(
      '确定要删除此环境配置吗？',
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
      type: 'warning'
      }
    )
    
    const response = await fetch(`/api/environments/${id}`, {
      method: 'DELETE'
    })
    
    if (!response.ok) {
      const error = await response.json()
      throw new Error(error.detail || '删除失败')
    }
    
    ElMessage.success('删除成功')
    refreshEnvironments()
    
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('删除环境失败:', error)
      ElMessage.error(error.message || '删除环境失败')
    }
  }
}

// 获取映射数量
const getMappingCount = (hostMappings: string): number => {
  if (!hostMappings) return 0
  
  let count = 0
  for (const line of hostMappings.split('\n')) {
    const trimmed = line.trim()
    if (trimmed && !trimmed.startsWith('#')) {
      const parts = trimmed.split(/\s+/)
      if (parts.length >= 2) {
        // 第一个是 IP，其余是域名
        count += parts.length - 1
      }
    }
  }
  return count
}

// Tab 切换处理
const handleTabChange = (tab: string) => {
  if (tab === 'auto-capture') {
    refreshAutoCaptureConfig()
    refreshPendingMappings()
  }
}

// 格式化日期时间
const formatDateTime = (dateStr: string): string => {
  if (!dateStr) return '-'
  try {
    // 如果时间字符串没有时区信息，添加 'Z' 表示 UTC 时间
    const timeStr = dateStr.includes('Z') || dateStr.includes('+') ? dateStr : `${dateStr}Z`
    const date = new Date(timeStr)
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    })
  } catch {
    return dateStr
  }
}

// ==================== 自动捕获功能 ====================

// 获取自动捕获配置
const refreshAutoCaptureConfig = async () => {
  try {
    const response = await fetch('/api/environments/auto-capture/config')
    if (!response.ok) throw new Error('获取配置失败')
    
    const data = await response.json()
    autoCaptureConfig.value = data
    autoCaptureLoadError.value = ''
  } catch (error: any) {
    console.error('获取自动捕获配置失败:', error)
    autoCaptureLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与代理配置。'
    ElMessage.error(error.message || '获取配置失败')
  }
}

// 保存自动捕获配置
const saveAutoCaptureConfig = async () => {
  try {
    savingConfig.value = true
    
    const response = await fetch('/api/environments/auto-capture/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        enabled: autoCaptureConfig.value.enabled,
        access_threshold: autoCaptureConfig.value.access_threshold,
        ignored_domains: autoCaptureConfig.value.ignored_domains
      })
    })
    
    if (!response.ok) {
      const error = await response.json()
      throw new Error(error.detail || '保存失败')
    }
    
    ElMessage.success('配置已保存')
  } catch (error: any) {
    console.error('保存配置失败:', error)
    ElMessage.error(error.message || '保存失败')
  } finally {
    savingConfig.value = false
  }
}

// 获取待处理映射列表
const refreshPendingMappings = async () => {
  pendingMappingsLoading.value = true
  try {
    const response = await fetch('/api/environments/pending-mappings/')
    if (!response.ok) throw new Error('获取列表失败')
    
    const data = await response.json()
    pendingMappings.value = data
    pendingMappingsLoadError.value = ''
  } catch (error: any) {
    console.error('获取待处理映射失败:', error)
    pendingMappingsLoadError.value = '请确认应用后端已启动，或到系统设置检查后端端口与代理配置。'
    ElMessage.error(error.message || '获取列表失败')
  } finally {
    pendingMappingsLoading.value = false
  }
}

// 处理待处理映射的操作
const handlePendingAction = async (command: any, row: PendingHostMapping) => {
  if (command.action === 'add') {
    try {
      const response = await fetch(
        `/api/environments/pending-mappings/${row.id}/add-to-environment?environment_id=${command.envId}`,
        { method: 'POST' }
      )
      
      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.detail || '添加失败')
      }
      
      ElMessage.success('已添加到环境配置')
      refreshPendingMappings()
      refreshEnvironments()
    } catch (error: any) {
      console.error('添加到环境失败:', error)
      ElMessage.error(error.message || '添加失败')
    }
  }
}

// 忽略待处理映射
const ignorePending = async (id: number) => {
  try {
    const response = await fetch(`/api/environments/pending-mappings/${id}/ignore`, {
      method: 'POST'
    })
    
    if (!response.ok) throw new Error('操作失败')
    
    const result = await response.json()
    ElMessage.success(`已忽略域名：${result.domain}，并添加到忽略列表`)
    
    // 刷新待处理映射列表和自动捕获配置
    await Promise.all([
      refreshPendingMappings(),
      refreshAutoCaptureConfig()
    ])
  } catch (error: any) {
    console.error('忽略失败:', error)
    ElMessage.error(error.message || '操作失败')
  }
}

// 删除待处理映射
const deletePending = async (id: number) => {
  try {
    await ElMessageBox.confirm(
      '确定要删除此待处理映射吗？',
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    
    const response = await fetch(`/api/environments/pending-mappings/${id}`, {
      method: 'DELETE'
    })
    
    if (!response.ok) throw new Error('删除失败')
    
    ElMessage.success('已删除')
    refreshPendingMappings()
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('删除失败:', error)
      ElMessage.error(error.message || '删除失败')
    }
  }
}

// 清空所有待处理映射
const clearAllPending = async () => {
  try {
    await ElMessageBox.confirm(
      '确定要清空所有待处理的映射吗？此操作不可恢复。',
      '确认清空',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    
    const response = await fetch('/api/environments/pending-mappings/clear-all', {
      method: 'POST'
    })
    
    if (!response.ok) throw new Error('清空失败')
    
    ElMessage.success('已清空')
    refreshPendingMappings()
  } catch (error: any) {
    if (error !== 'cancel') {
      console.error('清空失败:', error)
      ElMessage.error(error.message || '清空失败')
    }
  }
}

onMounted(() => {
  refreshEnvironments()
})
</script>

<style scoped>
.environments-page {
  padding: 0;
  background: transparent;
  min-height: calc(100vh - 96px);
}

.active-env-alert {
  margin: 0 0 12px;
  border-radius: 8px;
}

.mapping-count {
  margin-top: 8px;
  font-size: 13px;
  color: #059669;
}

.env-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(420px, 1fr));
  gap: 12px;
}

.env-card {
  transition: all 0.18s ease;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.045);
  overflow: hidden;
}

.env-card:hover {
  border-color: #b6d7df;
}

.env-card :deep(.el-card__header) {
  padding: 14px 16px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.env-card :deep(.el-card__body) {
  padding: 16px;
}

.env-card.active-env {
  border-color: #10b981;
  box-shadow: inset 0 0 0 1px rgba(16, 185, 129, 0.24), 0 10px 24px rgba(15, 23, 42, 0.045);
}

.env-card.disabled-env {
  opacity: 0.6;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header .header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.env-name {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
}

.card-header .header-right {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.env-content {
  margin-top: 12px;
}

.env-description {
  color: #6b7280;
  font-size: 14px;
  margin-bottom: 16px;
  line-height: 1.6;
}

.host-mappings-preview {
  background: #ffffff;
  border-radius: 8px;
  padding: 12px;
  border: 1px solid #e5e7eb;
}

.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 500;
  color: #374151;
}

.mappings-pre {
  margin: 0;
  max-height: 200px;
}

.mappings-textarea {
  font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
}

.mappings-textarea :deep(.el-textarea__inner) {
  font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
    font-size: 13px;
  line-height: 1.6;
}

.form-hint {
  margin-left: 12px;
    font-size: 12px;
  color: #6b7280;
}

.form-help {
  margin-top: 8px;
}

.help-content {
    font-size: 13px;
  line-height: 1.8;
}

.help-content code {
  background: #f3f4f6;
  padding: 2px 6px;
  border-radius: 3px;
  font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
  font-size: 12px;
  color: #dc2626;
}

.help-example {
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  border-radius: 4px;
  padding: 8px;
  margin: 8px 0 0 0;
  font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
    font-size: 12px;
  line-height: 1.6;
  color: #374151;
}

/* 自动捕获页面样式 */
.auto-capture-page {
  margin-top: 20px;
}

.main-tabs {
  margin: 0;
}

.main-tabs :deep(.el-tabs__item) {
  font-size: 15px;
  padding: 0 24px;
}

.badge-item {
  margin-left: 8px;
}

.config-card {
  margin-bottom: 12px;
}

.pending-list-card {
  margin-top: 12px;
}

.config-card :deep(.el-card__header),
.pending-list-card :deep(.el-card__header) {
  background: #f8fafc;
  border-bottom: 1px solid #e5e7eb;
}

.config-card .el-form-item {
  margin-bottom: 24px;
}

/* 响应式适配 */
@media (max-width: 1200px) {
  .env-list {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .card-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .env-list {
    gap: 10px;
  }
}
</style>
