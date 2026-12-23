<template>
  <div class="domain-filter">
    <!-- 简化的头部控制区 -->
    <div class="filter-header">
      <div class="header-info">
        <el-icon class="filter-icon"><Filter /></el-icon>
        <div class="filter-text">
          <span class="filter-label">域名过滤</span>
          <span class="filter-status">
            {{ enableFilter ? (domainList.length > 0 ? `已配置 ${domainList.length} 个域名` : '未配置') : '已禁用' }}
          </span>
        </div>
      </div>
      <div class="header-actions">
        <!-- 域名过滤开关 -->
        <div class="filter-control">
          <el-switch
            v-model="enableFilter"
            @change="handleFilterToggle"
            :loading="filterLoading"
            size="small"
            active-text="过滤"
            inactive-text="过滤"
          />
          <el-button
            type="success"
            size="small"
            @click="showFilterDialog = true"
            class="manage-btn"
          >
            <el-icon><Setting /></el-icon>
            管理域名
          </el-button>
        </div>
      </div>
    </div>
    
    <!-- 当前过滤域名列表（简化显示） -->
    <div class="current-domains" v-if="enableFilter && domainList.length > 0">
      <el-tag 
        v-for="domain in domainList.slice(0, 5)" 
        :key="domain.id"
        type="success" 
        size="small" 
        effect="plain"
        closable
        @close="quickDeleteDomain(domain.id)"
      >
        {{ domain.domain_pattern }}
      </el-tag>
      <el-tag v-if="domainList.length > 5" type="info" size="small">
        +{{ domainList.length - 5 }} 个
      </el-tag>
    </div>

    <!-- 域名管理弹窗 -->
    <el-dialog
      v-model="showFilterDialog"
      title="域名过滤管理"
      width="700px"
      :close-on-click-modal="false"
      class="filter-dialog"
      append-to-body
    >
      <div class="dialog-content">
        <!-- 操作提示 -->
        <el-alert
          title="提示"
          type="info"
          :closable="false"
          show-icon
          style="margin-bottom: 16px;"
        >
          <p>配置域名后，系统只会抓取匹配的请求；未匹配的请求不会进入列表。支持通配符（*）：</p>
          <ul style="margin: 8px 0 0 20px; padding: 0;">
            <li><strong>精确匹配</strong>：api-health.example.test</li>
            <li><strong>子域名通配符</strong>：*.example.test（匹配所有子域名，如 api.example.test、www.example.test）</li>
            <li><strong>复杂通配符</strong>：api-*.example.test（匹配 api-health.example.test、api-ms.example.test 等）</li>
            <li><strong>多层通配符</strong>：*.*.example.test（匹配二级子域名）</li>
          </ul>
        </el-alert>

        <!-- 快速添加预设域名 -->
        <div class="preset-section">
          <div class="section-title">快速添加</div>
          <div class="preset-grid">
            <el-button
              v-for="preset in presetDomains"
              :key="preset.pattern"
              size="small"
              @click="addPresetDomain(preset)"
              :disabled="isDomainExists(preset.pattern)"
            >
              <el-icon><Plus /></el-icon>
              {{ preset.pattern }}
            </el-button>
          </div>
        </div>

        <!-- 域名列表 -->
        <div class="domain-list">
          <div class="list-header">
            <span class="list-title">已配置域名</span>
            <el-button 
              type="primary" 
              size="small" 
              @click="showAddDialog = true"
              :icon="Plus"
            >
              添加域名
            </el-button>
          </div>

          <div v-if="domainList.length === 0" class="empty-state">
            <el-icon class="empty-icon"><FolderOpened /></el-icon>
            <p>暂无配置域名</p>
          </div>

          <div v-else class="domain-items">
            <div
              v-for="domain in domainList"
              :key="domain.id"
              class="domain-item"
            >
              <div class="domain-info">
                <div class="domain-pattern">
                  <el-icon class="pattern-icon"><Link /></el-icon>
                  {{ domain.domain_pattern }}
                </div>
                <div class="domain-desc" v-if="domain.description">
                  {{ domain.description }}
                </div>
              </div>
              <div class="domain-actions">
                <el-switch
                  v-model="domain.is_enabled"
                  size="small"
                  @change="toggleDomainStatus(domain)"
                />
                <el-tooltip content="删除域名规则" placement="top">
                  <el-button
                    type="danger"
                    size="small"
                    @click="deleteDomain(domain.id)"
                    :icon="Delete"
                    aria-label="删除域名规则"
                    circle
                  />
                </el-tooltip>
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 添加域名弹窗 -->
    <el-dialog
      v-model="showAddDialog"
      title="添加域名"
      width="500px"
      :close-on-click-modal="false"
      class="add-dialog"
      append-to-body
    >
      <el-form
        ref="domainFormRef"
        :model="newDomainForm"
        :rules="domainRules"
        label-width="100px"
      >
        <el-form-item label="域名规则" prop="domain_pattern">
          <el-input
            v-model="newDomainForm.domain_pattern"
            placeholder="例如：*.example.test 或 api-health.example.test"
          />
        </el-form-item>
        
        <el-form-item label="描述">
          <el-input
            v-model="newDomainForm.description"
            placeholder="可选，例如：示例 API"
          />
        </el-form-item>
      </el-form>
      
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="cancelAddDomain">取消</el-button>
          <el-button type="primary" @click="addDomain" :loading="addingDomain">
            添加
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { 
  Filter, Setting, Plus, Delete, Link, FolderOpened
} from '@element-plus/icons-vue'
import request, { getApiErrorMessage } from '@/utils/request'

// 接口定义
interface DomainWhitelist {
  id: number
  domain_pattern: string
  description: string
  is_enabled: boolean
  created_at?: string
}

interface PresetDomain {
  pattern: string
  description: string
}

// 预设域名
const presetDomains: PresetDomain[] = [
  { pattern: 'api-health.example.test', description: '示例 API' },
  { pattern: 'api-ms.example.org', description: '订单 API' },
  { pattern: '*.example.test', description: '示例域名' },
  { pattern: '*.example.org', description: '订单域名' },
  { pattern: '*.example.net', description: '示例域名' },
  { pattern: 'api-*.example.test', description: 'API子域名' }
]

// 响应式数据
const enableFilter = ref(false)
const filterLoading = ref(false)
const showFilterDialog = ref(false)
const showAddDialog = ref(false)
const addingDomain = ref(false)
const domainList = ref<DomainWhitelist[]>([])
const domainFormRef = ref()

// 新增域名表单
const newDomainForm = reactive({
  domain_pattern: '',
  description: ''
})

// 自定义域名验证函数
const validateDomainPattern = (_rule: any, value: string, callback: any) => {
  if (!value) {
    callback(new Error('请输入域名规则'))
    return
  }
  
  // 支持通配符的域名格式验证
  // 允许：*.example.test, api-*.example.test, *.*.example.test, api-health.example.test 等
  const domainPattern = /^([a-zA-Z0-9*]([a-zA-Z0-9*-]*[a-zA-Z0-9*])?\.)*[a-zA-Z0-9*]([a-zA-Z0-9*-]*[a-zA-Z0-9*])?$/
  
  if (!domainPattern.test(value)) {
    callback(new Error('请输入有效的域名格式（支持通配符*）'))
    return
  }
  
  // 检查是否有连续的点
  if (value.includes('..')) {
    callback(new Error('域名不能包含连续的点'))
    return
  }
  
  // 检查是否以点开头或结尾
  if (value.startsWith('.') || value.endsWith('.')) {
    callback(new Error('域名不能以点开头或结尾'))
    return
  }
  
  callback()
}

// 表单验证规则
const domainRules = {
  domain_pattern: [
    { required: true, message: '请输入域名规则', trigger: 'blur' },
    { validator: validateDomainPattern, trigger: 'blur' }
  ]
}

const silentRequestConfig = { netproxySilentError: true } as any

// 加载域名过滤配置
const loadFilterConfig = async () => {
  try {
    const response = await request.get('/domain-whitelist/config', silentRequestConfig)
    if (response.data.success) {
      enableFilter.value = response.data.data.enable_whitelist || false
    }
  } catch (error) {
    console.error('加载域名过滤配置失败:', error)
  }
}

// 加载域名列表
const loadDomainList = async () => {
  try {
    const response = await request.get('/domain-whitelist/list', silentRequestConfig)
    if (response.data.success) {
      domainList.value = response.data.data || []
    }
  } catch (error) {
    console.error('加载域名列表失败:', error)
    ElMessage.error(getApiErrorMessage(error, '加载域名列表失败'))
  }
}

// 域名过滤开关切换
const handleFilterToggle = async (enabled: boolean) => {
  filterLoading.value = true
  try {
    const response = await request.put('/domain-whitelist/config', {
      enable_whitelist: enabled
    }, silentRequestConfig)
    
    if (response.data.success) {
      enableFilter.value = enabled
      ElMessage.success(enabled ? '域名过滤已启用' : '域名过滤已禁用')
    } else {
      throw new Error('切换失败')
    }
  } catch (error) {
    console.error('切换域名过滤状态失败:', error)
    ElMessage.error(getApiErrorMessage(error, '切换域名过滤状态失败'))
    enableFilter.value = !enabled // 回滚状态
  } finally {
    filterLoading.value = false
  }
}

// 检查域名是否已存在
const isDomainExists = (pattern: string): boolean => {
  return domainList.value.some(d => d.domain_pattern === pattern)
}

// 添加预设域名
const addPresetDomain = async (preset: PresetDomain) => {
  if (isDomainExists(preset.pattern)) {
    ElMessage.warning('该域名已存在')
    return
  }

  try {
    const response = await request.post('/domain-whitelist/add', {
      domain_pattern: preset.pattern,
      description: preset.description,
      is_enabled: true
    }, silentRequestConfig)
    
    if (response.data.success) {
      domainList.value.push(response.data.data)
      ElMessage.success('添加成功')
    }
  } catch (error) {
    console.error('添加域名失败:', error)
    ElMessage.error(getApiErrorMessage(error, '添加域名失败'))
  }
}

// 添加域名
const addDomain = async () => {
  if (!domainFormRef.value) return
  
  try {
    await domainFormRef.value.validate()
  } catch {
    return
  }
  
  if (isDomainExists(newDomainForm.domain_pattern)) {
    ElMessage.warning('该域名已存在')
    return
  }
  
  addingDomain.value = true
  try {
    const response = await request.post('/domain-whitelist/add', {
      domain_pattern: newDomainForm.domain_pattern,
      description: newDomainForm.description,
      is_enabled: true
    }, silentRequestConfig)
    
    if (response.data.success) {
      domainList.value.push(response.data.data)
      ElMessage.success('添加成功')
      showAddDialog.value = false
      resetAddForm()
    }
  } catch (error) {
    console.error('添加域名失败:', error)
    ElMessage.error(getApiErrorMessage(error, '添加域名失败'))
  } finally {
    addingDomain.value = false
  }
}

// 切换域名状态
const toggleDomainStatus = async (domain: DomainWhitelist) => {
  try {
    await request.put(`/domain-whitelist/${domain.id}`, {
      is_enabled: domain.is_enabled
    }, silentRequestConfig)
    ElMessage.success(domain.is_enabled ? '已启用' : '已禁用')
  } catch (error) {
    console.error('切换域名状态失败:', error)
    ElMessage.error(getApiErrorMessage(error, '切换域名状态失败'))
    domain.is_enabled = !domain.is_enabled // 回滚
  }
}

// 删除域名
const deleteDomain = async (id: number) => {
  try {
    await ElMessageBox.confirm(
      '确定要删除该域名吗？',
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    
    await request.delete(`/domain-whitelist/${id}`, silentRequestConfig)
    
    // 从列表中移除
    const index = domainList.value.findIndex(d => d.id === id)
    if (index > -1) {
      domainList.value.splice(index, 1)
    }
    
    ElMessage.success('删除成功')
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除域名失败:', error)
      ElMessage.error(getApiErrorMessage(error, '删除域名失败'))
    }
  }
}

// 快速删除域名
const quickDeleteDomain = async (id: number) => {
  await deleteDomain(id)
}

// 重置添加表单
const resetAddForm = () => {
  newDomainForm.domain_pattern = ''
  newDomainForm.description = ''
  if (domainFormRef.value) {
    domainFormRef.value.clearValidate()
  }
}

// 取消添加
const cancelAddDomain = () => {
  showAddDialog.value = false
  resetAddForm()
}

// 生命周期
onMounted(() => {
  loadFilterConfig()
  loadDomainList()
})

// 暴露方法和状态给父组件
defineExpose({
  openFilterDialog: () => showFilterDialog.value = true,
  enableFilter,
  domainList,
  handleFilterToggle
})
</script>

<style scoped>
.domain-filter {
  background: var(--np-surface, #ffffff);
  border-radius: 8px;
  padding: 10px 12px;
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.035));
  border: 1px solid var(--np-border, #dfe6ee);
  margin-bottom: 0;
  min-width: 320px;
  flex-shrink: 0;
}

.filter-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.filter-icon {
  font-size: 18px;
  color: var(--np-success, #12845d);
}

.filter-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.filter-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--np-text, #102033);
  line-height: 1.2;
}

.filter-status {
  font-size: 12px;
  color: var(--np-text-muted, #5d6b7c);
  line-height: 1.2;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.filter-control {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: 6px;
  background: var(--np-surface-soft, #f8fafc);
  border: 1px solid var(--np-border, #dfe6ee);
}

.manage-btn {
  background: var(--np-success, #12845d);
  border: 1px solid var(--np-success, #12845d);
  color: white;
  font-weight: 600;
  transition: all 0.18s ease;
}

.manage-btn:hover {
  background: #0f6f50;
  border-color: #0f6f50;
}

.current-domains {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 8px;
}

/* 弹窗样式 */
.filter-dialog :deep(.el-dialog__header) {
  background: #f9fbfd;
  border-bottom: 1px solid var(--np-border, #dfe6ee);
  padding: 16px 20px;
}

.filter-dialog :deep(.el-dialog__title) {
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.filter-dialog :deep(.el-dialog__body) {
  padding: 20px;
  max-height: 70vh;
  overflow-y: auto;
}

.dialog-content {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* 预设域名区域 */
.preset-section {
  padding: 16px;
  background: var(--np-success-soft, #eaf8f1);
  border: 1px solid #b8e4cf;
  border-radius: 8px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--np-success, #12845d);
  margin-bottom: 12px;
}

.preset-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

@media (min-width: 769px) {
  .preset-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}

/* 域名列表 */
.domain-list {
  border-top: 1px solid var(--np-border, #dfe6ee);
  padding-top: 16px;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.list-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
}

.empty-state {
  text-align: center;
  padding: 40px 20px;
  color: #94a3b8;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.domain-items {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.domain-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  transition: all 0.3s ease;
}

.domain-item:hover {
  border-color: #10b981;
  background: #f0fdf4;
}

.domain-info {
  flex: 1;
}

.domain-pattern {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 500;
  color: #1e293b;
  margin-bottom: 4px;
}

.pattern-icon {
  color: #10b981;
}

.domain-desc {
  font-size: 13px;
  color: #64748b;
}

.domain-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

/* 添加弹窗 */
.add-dialog :deep(.el-dialog__header) {
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  padding: 16px 20px;
}

.add-dialog :deep(.el-dialog__title) {
  font-size: 16px;
  font-weight: 600;
  color: #1e293b;
}

.add-dialog :deep(.el-dialog__body) {
  padding: 20px;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .filter-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  
  .header-actions {
    width: 100%;
  }
  
  .filter-control {
    width: 100%;
    justify-content: space-between;
  }
  
  .preset-grid {
    grid-template-columns: 1fr;
  }
}
</style>
