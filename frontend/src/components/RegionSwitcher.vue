<template>
  <div class="region-switcher">
    <!-- 简化的头部控制区 -->
    <div class="switcher-header">
      <div class="header-info">
        <el-icon class="region-icon"><Location /></el-icon>
        <div class="region-text">
          <span class="region-label">地区配置</span>
          <span class="region-status">
            {{ enableRegionSwitch ? (currentRegion?.display_name || '未选择') : '已禁用' }}
          </span>
        </div>
      </div>
      <div class="header-actions">
        <!-- 网络延迟开关 -->
        <div class="delay-control">
          <el-switch
            v-model="delayEnabled"
            @change="handleDelayToggle"
            :loading="delayLoading"
            size="small"
            active-text="延迟"
            inactive-text="延迟"
          />
          <el-button
            type="warning"
            size="small"
            @click="showDelayDialog = true"
            class="delay-btn"
          >
            <el-icon><Timer /></el-icon>
            {{ delayButtonLabel }}
          </el-button>
        </div>
        
        <!-- 地区配置开关 -->
        <div class="region-control">
          <el-switch
            v-model="enableRegionSwitch"
            @change="handleSwitchToggle"
            :loading="switchLoading"
            size="small"
            active-text="地区"
            inactive-text="地区"
          />
          <el-button
            type="primary"
            size="small"
            @click="showRegionDialog = true"
            class="manage-btn"
          >
            <el-icon><Setting /></el-icon>
            管理地区
          </el-button>
        </div>
      </div>
    </div>
    
    <!-- 当前 IP 信息 -->
    <div class="current-ip" v-if="currentRegion && enableRegionSwitch">
      <el-tag type="success" size="small" effect="dark">
        <el-icon><Position /></el-icon>
        当前 IP: {{ currentRegion.ip_address }}
      </el-tag>
      <el-tag type="info" size="small" v-if="currentRegion.description">
        {{ currentRegion.description }}
      </el-tag>
    </div>

    <!-- 地区管理弹窗 -->
    <el-dialog
      v-model="showRegionDialog"
      title="地区管理"
      width="800px"
      :close-on-click-modal="false"
      class="region-dialog"
      append-to-body
    >
      <div class="dialog-content">
        <!-- 操作栏 -->
        <div class="dialog-header">
          <el-input
            v-model="searchKeyword"
            placeholder="搜索地区..."
            :prefix-icon="Search"
            clearable
            class="search-input"
            size="default"
          />
          <el-button
            type="primary"
            @click="showAddDialog = true"
            class="add-btn"
          >
            <el-icon><Plus /></el-icon>
            添加地区
          </el-button>
        </div>

        <!-- 地区列表 -->
        <div class="region-list">
          <div
            v-for="region in filteredRegions"
            :key="region.id"
            class="region-item"
            :class="{ active: region.id === currentRegion?.id }"
          >
            <div class="region-info">
              <div class="region-name">
                {{ region.display_name }}
                <el-tag v-if="region.id === currentRegion?.id" type="success" size="small">
                  当前
                </el-tag>
              </div>
              <div class="region-details">
                <span class="region-ip">{{ region.ip_address }}</span>
                <span class="region-desc" v-if="region.description">{{ region.description }}</span>
              </div>
            </div>
            <div class="region-actions">
              <el-button
                v-if="region.id !== currentRegion?.id"
                type="primary"
                size="small"
                @click="switchToRegion(region)"
                :loading="switchingRegion && selectedRegionId === region.id"
              >
                切换
              </el-button>
              <el-button
                v-if="region.id !== currentRegion?.id"
                type="danger"
                size="small"
                @click="deleteRegion(region)"
              >
                删除
              </el-button>
            </div>
          </div>
        </div>

        <!-- 自定义请求头 -->
        <div class="custom-headers">
          <h4>自定义请求头</h4>
          <el-input
            v-model="customHeadersText"
            type="textarea"
            :rows="4"
            placeholder='{"User-Agent": "NetProxy 测试客户端", "X-Test-Region": "华东"}'
          />
          <div class="headers-actions">
            <el-button type="primary" @click="saveCustomHeaders" :loading="savingHeaders">
              保存请求头
            </el-button>
            <el-button @click="resetHeaders">重置</el-button>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 添加地区弹窗 -->
    <el-dialog
      v-model="showAddDialog"
      title="添加新地区"
      width="500px"
      :close-on-click-modal="false"
      class="add-region-dialog"
      append-to-body
    >
      <el-form 
        :model="newRegionForm" 
        :rules="regionRules" 
        ref="regionFormRef" 
        label-width="80px"
        @submit.prevent="addRegion"
      >
        <el-form-item label="城市名称">
          <div class="city-query-group">
            <el-input 
              v-model="cityQuery" 
              placeholder="输入城市名称，如：长沙"
              clearable
            />
            <el-button 
              type="primary" 
              @click="queryCityIP"
              :loading="queryingCity"
            >
              <el-icon><Search /></el-icon>
              查询 IP
            </el-button>
          </div>
          <div v-if="availableCities.length > 0" class="city-hints">
            <span class="hint-label">可用城市：</span>
            <el-tag 
              v-for="city in availableCities.slice(0, 8)" 
              :key="city"
              size="small"
              @click="selectCity(city)"
              class="city-tag"
            >
              {{ city }}
            </el-tag>
            <span v-if="availableCities.length > 8" class="more-cities">
              等{{ availableCities.length }}个城市
            </span>
          </div>
        </el-form-item>
        
        <el-form-item label="地区名称" prop="display_name">
          <el-input 
            v-model="newRegionForm.display_name" 
            placeholder="如：北京"
            @keyup.enter="addRegion"
            autocomplete="off"
          />
        </el-form-item>
        
        <el-form-item label="标识名称" prop="name">
          <el-input 
            v-model="newRegionForm.name" 
            placeholder="如：beijing（小写字母、数字、下划线）"
            @keyup.enter="addRegion"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
          />
        </el-form-item>
        
        <el-form-item label="IP 地址" prop="ip_address">
          <el-input 
            v-model="newRegionForm.ip_address" 
            placeholder="192.0.2.20"
            @keyup.enter="addRegion"
            autocomplete="off"
          >
            <template #append>
              <el-button 
                @click="queryCityIP"
                :loading="queryingCity"
                :disabled="!cityQuery"
              >
                从城市获取
              </el-button>
            </template>
          </el-input>
        </el-form-item>
        
        <el-form-item label="描述">
          <el-input 
            v-model="newRegionForm.description" 
            placeholder="如：北京联通 IP（可选）"
            @keyup.enter="addRegion"
            autocomplete="off"
          />
        </el-form-item>
      </el-form>
      
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="cancelAddRegion">取消</el-button>
          <el-button @click="resetAddForm">重置</el-button>
          <el-button type="primary" @click="addRegion" :loading="addingRegion">
            添加地区
          </el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 网络延迟设置弹窗 -->
    <el-dialog
      v-model="showDelayDialog"
      title="网络延迟配置"
      width="720px"
      :close-on-click-modal="false"
      class="delay-dialog"
      append-to-body
    >
      <div class="delay-dialog-content">
        
        <!-- 快速预设配置 -->
        <div class="delay-presets">
          <div class="presets-header">
            <el-icon class="preset-icon"><MagicStick /></el-icon>
            <span class="presets-title">快速预设</span>
          </div>
          <div class="presets-grid">
            <div 
              v-for="preset in delayPresets" 
              :key="preset.name"
              class="preset-card"
              :class="{ active: isPresetActive(preset) }"
              @click="applyPreset(preset)"
            >
              <div class="preset-icon-wrapper" :style="{ background: preset.color }">
                {{ preset.icon }}
              </div>
              <div class="preset-info">
                <div class="preset-name">{{ preset.name }}</div>
                <div class="preset-desc">{{ preset.description }}</div>
              </div>
            </div>
          </div>
        </div>
        
        <!-- 全局延迟配置 -->
        <div class="delay-section">
          <div class="section-header">
            <div class="section-title">
              <el-icon class="section-icon"><Timer /></el-icon>
              <span>全局延迟</span>
            </div>
            <el-switch
              v-model="delayForm.global_delay_enabled"
              size="default"
              active-color="#10b981"
              inactive-color="#e5e7eb"
            />
          </div>
          <div class="section-content">
            <div class="delay-config-item">
              <label class="config-label">延迟时间</label>
              <div class="input-group">
                <el-input-number
                  v-model="delayForm.global_delay_ms"
                  :min="0"
                  :max="30000"
                  :step="100"
                  size="default"
                  class="delay-number-input"
                />
                <span class="input-suffix">毫秒</span>
              </div>
            </div>
            <div class="config-description">
              <el-icon><InfoFilled /></el-icon>
              <span>为所有网络请求添加统一的延迟时间</span>
            </div>
          </div>
        </div>

        <!-- 域名特定延迟 -->
        <div class="delay-section">
          <div class="section-header">
            <div class="section-title">
              <el-icon class="section-icon"><Connection /></el-icon>
              <span>域名延迟</span>
            </div>
            <el-switch
              v-model="delayForm.domain_delay_enabled"
              size="default"
              active-color="#10b981"
              inactive-color="#e5e7eb"
            />
          </div>
          <div class="section-content">
            <!-- 快速添加常用域名 -->
            <div class="quick-add-section" v-if="domainDelays.length === 0">
              <div class="quick-add-title">快速添加</div>
              <div class="quick-add-grid">
                <el-button
                  v-for="preset in presetDelayDomains"
                  :key="preset.domain"
                  size="small"
                  @click="addPresetDelayDomain(preset)"
                >
                  <el-icon><Plus /></el-icon>
                  {{ preset.domain }}
                </el-button>
              </div>
            </div>

            <div class="domain-delay-list">
              <div
                v-for="(domain, index) in domainDelays"
                :key="index"
                class="domain-delay-card"
              >
                <div class="domain-input-group">
                  <label class="config-label">域名</label>
                  <el-input
                    v-model="domain.domain"
                    placeholder="例如: api.example.com"
                    size="default"
                    class="domain-input"
                  />
                </div>
                <div class="delay-input-group">
                  <label class="config-label">延迟</label>
                  <div class="input-group">
                    <el-input-number
                      v-model="domain.delay_ms"
                      :min="0"
                      :max="30000"
                      :step="100"
                      size="default"
                      class="delay-number-input"
                    />
                    <span class="input-suffix">毫秒</span>
                  </div>
                </div>
                <el-tooltip content="删除域名延迟" placement="top">
                  <el-button
                    type="danger"
                    size="small"
                    @click="removeDomainDelay(index)"
                    class="remove-btn"
                    :icon="Delete"
                    aria-label="删除域名延迟"
                    circle
                  />
                </el-tooltip>
              </div>
              <el-button
                type="primary"
                @click="addDomainDelay"
                class="add-domain-btn"
                :icon="Plus"
              >
                添加域名配置
              </el-button>
            </div>
            <div class="config-description">
              <el-icon><InfoFilled /></el-icon>
              <span>为特定域名设置独立的延迟时间，优先级高于全局延迟</span>
            </div>
          </div>
        </div>

        <!-- 随机延迟配置 -->
        <div class="delay-section">
          <div class="section-header">
            <div class="section-title">
              <el-icon class="section-icon"><Timer /></el-icon>
              <span>随机延迟</span>
            </div>
            <el-switch
              v-model="delayForm.random_delay_enabled"
              size="default"
              active-color="#10b981"
              inactive-color="#e5e7eb"
            />
          </div>
          <div class="section-content">
            <div class="random-delay-config">
              <div class="range-config">
                <div class="range-item">
                  <label class="config-label">最小延迟</label>
                  <div class="input-group">
                    <el-input-number
                      v-model="delayForm.random_delay_min"
                      :min="0"
                      :max="delayForm.random_delay_max || 10000"
                      :step="50"
                      size="default"
                      class="delay-number-input"
                    />
                    <span class="input-suffix">毫秒</span>
                  </div>
                </div>
                <div class="range-separator">
                  <el-icon><Minus /></el-icon>
                </div>
                <div class="range-item">
                  <label class="config-label">最大延迟</label>
                  <div class="input-group">
                    <el-input-number
                      v-model="delayForm.random_delay_max"
                      :min="delayForm.random_delay_min || 0"
                      :max="30000"
                      :step="50"
                      size="default"
                      class="delay-number-input"
                    />
                    <span class="input-suffix">毫秒</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="config-description">
              <el-icon><InfoFilled /></el-icon>
              <span>在指定范围内随机添加延迟，模拟真实网络环境</span>
            </div>
          </div>
        </div>

      </div>

      <template #footer>
        <el-button @click="showDelayDialog = false">
          取消
        </el-button>
        <el-button 
          type="primary" 
          @click="saveDelayConfig" 
          :loading="delayLoading"
        >
          <el-icon><Check /></el-icon>
          保存配置
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { 
  Location, Position, Search, Plus, Setting, Timer, Delete, 
  InfoFilled, Connection, Minus, Check, MagicStick
} from '@element-plus/icons-vue'
import request, { apiFetch, getApiErrorMessage } from '@/utils/request'

// 接口定义
interface RegionConfig {
  id: number
  name: string
  display_name: string
  ip_address: string
  description?: string
  is_active: boolean
  created_at?: string
  updated_at?: string
}

interface DelayConfig {
  global_delay_enabled: boolean
  global_delay_ms: number
  domain_delay_enabled: boolean
  domain_delay_config: string
  random_delay_enabled: boolean
  random_delay_min: number
  random_delay_max: number
}

interface DomainDelay {
  domain: string
  delay_ms: number
}

interface DelayPreset {
  name: string
  description: string
  icon: string
  color: string
  config: {
    global_delay_enabled: boolean
    global_delay_ms: number
    domain_delay_enabled: boolean
    random_delay_enabled: boolean
    random_delay_min: number
    random_delay_max: number
  }
}

// 延迟预设配置
const delayPresets: DelayPreset[] = [
  {
    name: '无延迟',
    description: '正常网速',
    icon: '0',
    color: '#eaf3ff',
    config: {
      global_delay_enabled: false,
      global_delay_ms: 0,
      domain_delay_enabled: false,
      random_delay_enabled: false,
      random_delay_min: 0,
      random_delay_max: 0
    }
  },
  {
    name: '快速网络',
    description: '50-100ms',
    icon: '快',
    color: '#eaf8f1',
    config: {
      global_delay_enabled: false,
      global_delay_ms: 0,
      domain_delay_enabled: false,
      random_delay_enabled: true,
      random_delay_min: 50,
      random_delay_max: 100
    }
  },
  {
    name: '普通网络',
    description: '200-500ms',
    icon: '中',
    color: '#eaf3ff',
    config: {
      global_delay_enabled: false,
      global_delay_ms: 0,
      domain_delay_enabled: false,
      random_delay_enabled: true,
      random_delay_min: 200,
      random_delay_max: 500
    }
  },
  {
    name: '慢速网络',
    description: '500-1000ms',
    icon: '慢',
    color: '#fff7df',
    config: {
      global_delay_enabled: false,
      global_delay_ms: 0,
      domain_delay_enabled: false,
      random_delay_enabled: true,
      random_delay_min: 500,
      random_delay_max: 1000
    }
  },
  {
    name: '移动网络',
    description: '1-3秒',
    icon: '移',
    color: '#fff1f1',
    config: {
      global_delay_enabled: false,
      global_delay_ms: 0,
      domain_delay_enabled: false,
      random_delay_enabled: true,
      random_delay_min: 1000,
      random_delay_max: 3000
    }
  },
  {
    name: '固定延迟',
    description: '500ms',
    icon: '固',
    color: '#eef3f8',
    config: {
      global_delay_enabled: true,
      global_delay_ms: 500,
      domain_delay_enabled: false,
      random_delay_enabled: false,
      random_delay_min: 0,
      random_delay_max: 0
    }
  }
]

// 响应式数据
const regions = ref<RegionConfig[]>([])
const currentRegion = ref<RegionConfig | null>(null)
const enableRegionSwitch = ref(true)
const customHeadersText = ref('{}')
const selectedRegionId = ref<number | null>(null)
const showRegionDialog = ref(false)
const showAddDialog = ref(false)

// 加载状态
const switchLoading = ref(false)
const switchingRegion = ref(false)
const addingRegion = ref(false)
const savingHeaders = ref(false)
const queryingCity = ref(false)

// 城市查询
const cityQuery = ref('')
const availableCities = ref<string[]>([])

// 延迟相关状态
const delayLoading = ref(false)
const delayEnabled = ref(false)
const showDelayDialog = ref(false)
const currentDelayMs = ref(0)
const delayButtonLabel = computed(() => delayEnabled.value ? `${currentDelayMs.value} 毫秒` : '设置')

// 搜索
const searchKeyword = ref('')

// 新地区表单
const newRegionForm = reactive({
  name: '',
  display_name: '',
  ip_address: '',
  description: ''
})

const regionFormRef = ref()

// 延迟配置表单
const delayForm = reactive<DelayConfig>({
  global_delay_enabled: false,
  global_delay_ms: 0,
  domain_delay_enabled: false,
  domain_delay_config: '{}',
  random_delay_enabled: false,
  random_delay_min: 100,
  random_delay_max: 500
})

// 域名延迟列表
const domainDelays = ref<DomainDelay[]>([])

// 预设常用域名（用于快速添加）
interface PresetDelayDomain {
  domain: string
  delay_ms: number
  description: string
}

const presetDelayDomains: PresetDelayDomain[] = [
  { domain: 'api-health.example.test', delay_ms: 1000, description: '示例 API' },
  { domain: 'api-ms.example.org', delay_ms: 1000, description: '订单 API' },
  { domain: '*.example.test', delay_ms: 1000, description: '所有示例域名' },
  { domain: '*.example.org', delay_ms: 1000, description: '所有订单域名' }
]

// 表单验证规则
const regionRules = {
  display_name: [
    { required: true, message: '请输入地区名称', trigger: 'blur' }
  ],
  name: [
    { required: true, message: '请输入标识名称', trigger: 'blur' },
    { 
      pattern: /^[a-z0-9_-]+$/, 
      message: '标识名称只能包含小写字母、数字、下划线和连字符', 
      trigger: 'blur' 
    },
    {
      min: 2,
      max: 50,
      message: '标识名称长度应在2-50个字符之间',
      trigger: 'blur'
    }
  ],
  ip_address: [
    { required: true, message: '请输入 IP 地址', trigger: 'blur' },
    { 
      pattern: /^(\d{1,3}\.){3}\d{1,3}$/, 
      message: '请输入有效的 IP 地址（如: 192.168.1.1）',
      trigger: 'blur' 
    },
    {
      validator: (rule: any, value: string, callback: any) => {
        if (!value) {
          callback()
          return
        }
        const parts = value.split('.')
        const valid = parts.every(part => {
          const num = parseInt(part, 10)
          return num >= 0 && num <= 255
        })
        if (!valid) {
          callback(new Error('IP 地址每段应在0-255之间'))
        } else {
          callback()
        }
      },
      trigger: 'blur'
    }
  ]
}

// 计算属性
const filteredRegions = computed(() => {
  if (!searchKeyword.value) return regions.value
  const keyword = searchKeyword.value.toLowerCase()
  return regions.value.filter(region =>
    region.display_name.toLowerCase().includes(keyword) ||
    region.name.toLowerCase().includes(keyword) ||
    region.ip_address.includes(keyword) ||
    (region.description && region.description.toLowerCase().includes(keyword))
  )
})

const silentRequestConfig = { netproxySilentError: true } as any

// 方法
const loadRegions = async () => {
  try {
    const response = await request.get('/region/configs', silentRequestConfig)
    if (response.data) {
      regions.value = response.data
    }
  } catch (error) {
    console.error('加载地区列表失败:', error)
    ElMessage.error(getApiErrorMessage(error, '加载地区列表失败'))
  }
}

const loadCurrentSettings = async () => {
  try {
    const response = await request.get('/region/current', silentRequestConfig)
    if (response.data) {
      currentRegion.value = response.data.region
      enableRegionSwitch.value = response.data.enable_region_switch
      customHeadersText.value = response.data.custom_headers || '{}'
    }
  } catch (error) {
    console.error('加载当前设置失败:', error)
    ElMessage.error(getApiErrorMessage(error, '加载当前设置失败'))
  }
}

const handleSwitchToggle = async (value: boolean) => {
  switchLoading.value = true
  try {
    await request.put('/region/settings', {
      enable_region_switch: value
    }, silentRequestConfig)
    ElMessage.success(value ? '已启用地区切换' : '已禁用地区切换')
  } catch (error) {
    console.error('切换失败:', error)
    ElMessage.error(getApiErrorMessage(error, '切换失败'))
    enableRegionSwitch.value = !value // 回滚
  } finally {
    switchLoading.value = false
  }
}

const switchToRegion = async (region: RegionConfig) => {
  selectedRegionId.value = region.id
  switchingRegion.value = true
  
  try {
    const response = await request.post('/region/switch', null, {
      params: { region_id: region.id },
      netproxySilentError: true
    } as any)
    
    if (response.data) {
      currentRegion.value = response.data.region
      ElMessage.success(`已切换到 ${response.data.region.display_name}`)
    }
  } catch (error) {
    console.error('切换地区失败:', error)
    ElMessage.error(getApiErrorMessage(error, '切换地区失败'))
  } finally {
    switchingRegion.value = false
    selectedRegionId.value = null
  }
}

const addRegion = async () => {
  if (!regionFormRef.value) return
  
  try {
    await regionFormRef.value.validate()
  } catch {
    return
  }
  
  addingRegion.value = true
  try {
    const response = await request.post('/region/configs', newRegionForm, silentRequestConfig)
    if (response.data) {
      regions.value.push(response.data)
      
      // 如果这是手动输入的城市IP，尝试添加到动态缓存
      if (newRegionForm.display_name && newRegionForm.ip_address) {
        try {
          await request.post('/region/add-city-ip', null, {
            params: {
              city: newRegionForm.display_name,
              ip_address: newRegionForm.ip_address
            },
            netproxySilentError: true
          } as any)
        } catch (e) {
          console.warn('添加到动态缓存失败:', e)
        }
      }
      
      ElMessage.success('添加地区成功')
      showAddDialog.value = false
      resetAddForm()
    }
  } catch (error) {
    console.error('添加地区失败:', error)
    ElMessage.error(getApiErrorMessage(error, '添加地区失败'))
  } finally {
    addingRegion.value = false
  }
}

const deleteRegion = async (region: RegionConfig) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除地区 "${region.display_name}" 吗？`,
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    
    await request.delete(`/region/configs/${region.id}`, silentRequestConfig)
    
    // 从列表中移除
    const index = regions.value.findIndex(r => r.id === region.id)
    if (index > -1) {
      regions.value.splice(index, 1)
    }
    
    ElMessage.success('删除成功')
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除地区失败:', error)
      ElMessage.error(getApiErrorMessage(error, '删除地区失败'))
    }
  }
}

// 查询城市IP
const queryCityIP = async () => {
  if (!cityQuery.value.trim()) {
    ElMessage.warning('请输入城市名称')
    return
  }
  
  queryingCity.value = true
  try {
    const response = await request.get('/region/query-city-ip', {
      params: { city: cityQuery.value.trim() },
      netproxySilentError: true
    } as any)
    
    if (response.data.success) {
      // 查询成功，自动填充表单
      newRegionForm.display_name = response.data.city
      newRegionForm.name = cityToPinyin(response.data.city)
      newRegionForm.ip_address = response.data.ip_address
      newRegionForm.description = `${response.data.city}IP`
      
      // 根据来源显示不同的提示
      const sourceMsg = response.data.source === 'local_database' 
        ? '本地数据库' 
        : response.data.source === 'dynamic_cache'
        ? '动态缓存'
        : '在线查询'
      
      ElMessage.success(`已从${sourceMsg}查询到 ${response.data.city} 的 IP 地址: ${response.data.ip_address}`)
      availableCities.value = []
    } else {
      // 查询失败，显示提示信息
      const message = response.data.message || '未找到该城市的 IP 地址'
      
      // 显示相似城市
      if (response.data.similar_cities && response.data.similar_cities.length > 0) {
        availableCities.value = response.data.similar_cities
        ElMessage.info(`未找到 "${cityQuery.value.trim()}"，但找到了 ${response.data.similar_cities.length} 个相似城市，请从列表中选择`)
      } else {
        availableCities.value = response.data.available_cities?.slice(0, 30) || []
        ElMessage.warning(message)
      }
      
      // 后端 hint 只作为 UI 文案来源，不在生产控制台输出。
    }
  } catch (error) {
    console.error('查询城市IP失败:', error)
    ElMessage.error(getApiErrorMessage(error, '查询城市IP失败'))
  } finally {
    queryingCity.value = false
  }
}

// 选择城市
const selectCity = (city: string) => {
  cityQuery.value = city
  queryCityIP()
}

// 简单的城市名转拼音（仅用于生成标识名称）
const cityToPinyin = (city: string): string => {
  const pinyinMap: Record<string, string> = {
    '北京': 'beijing',
    '上海': 'shanghai',
    '广州': 'guangzhou',
    '深圳': 'shenzhen',
    '杭州': 'hangzhou',
    '成都': 'chengdu',
    '武汉': 'wuhan',
    '西安': 'xian',
    '重庆': 'chongqing',
    '天津': 'tianjin',
    '南京': 'nanjing',
    '长沙': 'changsha',
    '郑州': 'zhengzhou',
    '济南': 'jinan',
    '青岛': 'qingdao',
    '大连': 'dalian',
    '沈阳': 'shenyang',
    '哈尔滨': 'haerbin',
    '长春': 'changchun',
    '福州': 'fuzhou',
    '厦门': 'xiamen',
    '昆明': 'kunming',
    '贵阳': 'guiyang',
    '南宁': 'nanning',
    '兰州': 'lanzhou',
    '银川': 'yinchuan',
    '呼和浩特': 'huhehaote',
    '乌鲁木齐': 'wulumuqi',
    '拉萨': 'lasa',
    '石家庄': 'shijiazhuang',
    '太原': 'taiyuan',
    '合肥': 'hefei',
    '南昌': 'nanchang',
    '海口': 'haikou',
    '苏州': 'suzhou',
    '无锡': 'wuxi',
    '宁波': 'ningbo',
    '温州': 'wenzhou',
    '珠海': 'zhuhai',
    '东莞': 'dongguan',
    '佛山': 'foshan',
    '中山': 'zhongshan',
    '惠州': 'huizhou',
    '江门': 'jiangmen',
    '汕头': 'shantou',
    '湛江': 'zhanjiang',
    '茂名': 'maoming',
    '肇庆': 'zhaoqing',
    '韶关': 'shaoguan',
    '梅州': 'meizhou',
    '清远': 'qingyuan',
    '潮州': 'chaozhou',
    '揭阳': 'jieyang',
    '云浮': 'yunfu',
    '阳江': 'yangjiang',
    '河源': 'heyuan',
    '汕尾': 'shanwei',
    '烟台': 'yantai',
    '威海': 'weihai',
    '临沂': 'linyi',
    '徐州': 'xuzhou',
    '常州': 'changzhou',
    '南通': 'nantong',
    '扬州': 'yangzhou',
    '泰州': 'taizhou',
    '镇江': 'zhenjiang',
    '绍兴': 'shaoxing',
    '嘉兴': 'jiaxing',
    '湖州': 'huzhou',
    '台州': 'taizhou2',
    '金华': 'jinhua',
    '衢州': 'quzhou',
    '丽水': 'lishui',
    '保定': 'baoding',
    '唐山': 'tangshan',
    '秦皇岛': 'qinhuangdao',
    '邯郸': 'handan',
    '邢台': 'xingtai',
    '洛阳': 'luoyang',
    '开封': 'kaifeng',
    '安阳': 'anyang',
    '新乡': 'xinxiang',
    '南阳': 'nanyang'
  }
  return pinyinMap[city] || city.toLowerCase().replace(/\s+/g, '_')
}

const resetAddForm = () => {
  Object.assign(newRegionForm, {
    name: '',
    display_name: '',
    ip_address: '',
    description: ''
  })
  cityQuery.value = ''
  availableCities.value = []
  // 重置表单验证
  if (regionFormRef.value) {
    regionFormRef.value.clearValidate()
  }
}

const cancelAddRegion = () => {
  showAddDialog.value = false
  resetAddForm()
}

const parseCustomHeadersText = (value: string) => {
  try {
    const parsed = JSON.parse(value)
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
      throw new Error('请求头必须是 JSON 对象')
    }
    return parsed as Record<string, unknown>
  } catch (error) {
    if (error instanceof Error && error.message === '请求头必须是 JSON 对象') {
      throw error
    }
    throw new Error('请求头格式错误，请输入有效的 JSON')
  }
}

const saveCustomHeaders = async () => {
  try {
    parseCustomHeadersText(customHeadersText.value)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '请求头格式错误，请输入有效的 JSON')
    return
  }
  
  savingHeaders.value = true
  try {
    await request.put('/region/settings', {
      custom_headers: customHeadersText.value
    }, silentRequestConfig)
    ElMessage.success('自定义请求头保存成功')
  } catch (error) {
    console.error('保存请求头失败:', error)
    ElMessage.error(getApiErrorMessage(error, '保存请求头失败'))
  } finally {
    savingHeaders.value = false
  }
}

const resetHeaders = () => {
  customHeadersText.value = '{}'
}

// ==================== 延迟相关方法 ====================

// 加载延迟配置
const loadDelayConfig = async () => {
  try {
    const response = await apiFetch('/delay/status')
    if (response.ok) {
      const data = await response.json()
      
      delayEnabled.value = data.enabled
      delayForm.global_delay_enabled = data.global_delay_enabled
      delayForm.global_delay_ms = data.global_delay_ms
      delayForm.domain_delay_enabled = data.domain_delay_enabled
      delayForm.random_delay_enabled = data.random_delay_enabled
      delayForm.random_delay_min = data.random_delay_min
      delayForm.random_delay_max = data.random_delay_max
      
      // 解析域名延迟配置
      domainDelays.value = Object.entries(data.domain_delays || {}).map(([domain, config]: [string, any]) => ({
        domain,
        delay_ms: config.delay_ms || 0
      }))
      
      // 计算当前延迟显示值
      updateCurrentDelayMs()
    }
  } catch (error) {
    console.error('加载延迟配置失败:', error)
  }
}

// 更新当前延迟显示值
const updateCurrentDelayMs = () => {
  if (delayForm.global_delay_enabled) {
    currentDelayMs.value = delayForm.global_delay_ms
  } else if (delayForm.domain_delay_enabled && domainDelays.value.length > 0) {
    // 显示第一个域名的延迟
    currentDelayMs.value = domainDelays.value[0].delay_ms
  } else if (delayForm.random_delay_enabled) {
    currentDelayMs.value = Math.round((delayForm.random_delay_min + delayForm.random_delay_max) / 2)
  } else {
    currentDelayMs.value = 0
  }
}

// 延迟开关切换
const handleDelayToggle = async (enabled: boolean) => {
  delayLoading.value = true
  try {
    const response = await apiFetch('/delay/configs/1', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        is_enabled: enabled
      })
    })
    
    if (response.ok) {
      delayEnabled.value = enabled
      ElMessage.success(enabled ? '网络延迟已启用' : '网络延迟已禁用')
    } else {
      throw new Error('切换失败')
    }
  } catch (error) {
    console.error('切换延迟状态失败:', error)
    ElMessage.error('切换延迟状态失败')
    delayEnabled.value = !enabled // 回滚状态
  } finally {
    delayLoading.value = false
  }
}

// 应用预设配置
const applyPreset = (preset: DelayPreset) => {
  Object.assign(delayForm, preset.config)
  ElMessage.success(`已应用 ${preset.name} 预设配置`)
}

// 判断当前配置是否匹配预设
const isPresetActive = (preset: DelayPreset): boolean => {
  return (
    delayForm.global_delay_enabled === preset.config.global_delay_enabled &&
    delayForm.global_delay_ms === preset.config.global_delay_ms &&
    delayForm.domain_delay_enabled === preset.config.domain_delay_enabled &&
    delayForm.random_delay_enabled === preset.config.random_delay_enabled &&
    delayForm.random_delay_min === preset.config.random_delay_min &&
    delayForm.random_delay_max === preset.config.random_delay_max
  )
}

// 添加域名延迟
const addDomainDelay = () => {
  domainDelays.value.push({
    domain: '',
    delay_ms: 1000
  })
}

// 快速添加预设域名延迟
const addPresetDelayDomain = (preset: PresetDelayDomain) => {
  // 检查是否已存在
  const exists = domainDelays.value.some(d => d.domain === preset.domain)
  if (exists) {
    ElMessage.warning(`域名 ${preset.domain} 已存在`)
    return
  }
  
  domainDelays.value.push({
    domain: preset.domain,
    delay_ms: preset.delay_ms
  })
  
  ElMessage.success(`已添加 ${preset.domain}`)
}

// 移除域名延迟
const removeDomainDelay = (index: number) => {
  domainDelays.value.splice(index, 1)
}

// 保存延迟配置
const saveDelayConfig = async () => {
  delayLoading.value = true
  try {
    // 构建域名延迟配置
    const domainDelayConfig: Record<string, any> = {}
    domainDelays.value.forEach(item => {
      if (item.domain.trim()) {
        domainDelayConfig[item.domain.trim()] = {
          enabled: true,
          delay_ms: item.delay_ms
        }
      }
    })
    
    const config = {
      ...delayForm,
      domain_delay_config: JSON.stringify(domainDelayConfig),
      is_enabled: delayEnabled.value
    }
    
    const response = await apiFetch('/delay/configs/1', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(config)
    })
    
    if (response.ok) {
      ElMessage.success('延迟配置保存成功')
      showDelayDialog.value = false
      updateCurrentDelayMs()
      
      // 刷新代理服务的延迟缓存
      try {
        await apiFetch('/delay/refresh-cache', { method: 'POST' })
      } catch (e) {
        console.warn('刷新延迟缓存失败:', e)
      }
    } else {
      const errorText = await response.text()
      console.error('❌ 保存失败详情:', response.status, errorText)
      
      let errorMessage = '保存延迟配置失败'
      try {
        const errorData = JSON.parse(errorText)
        errorMessage = errorData.detail || errorMessage
      } catch {
        errorMessage = errorText || errorMessage
      }
      
      ElMessage.error(errorMessage)
    }
  } catch (error) {
    console.error('❌ 保存延迟配置异常:', error)
    ElMessage.error(`保存延迟配置失败: ${error instanceof Error ? error.message : '未知错误'}`)
  } finally {
    delayLoading.value = false
  }
}

// 生命周期
onMounted(() => {
  loadRegions()
  loadCurrentSettings()
  loadDelayConfig()
})

// 暴露方法和状态给父组件
defineExpose({
  openRegionDialog: () => showRegionDialog.value = true,
  openDelayDialog: () => showDelayDialog.value = true,
  currentRegion,
  enableRegionSwitch,
  delayEnabled,
  currentDelayMs,
  regions, // 暴露地区列表，如果需要
  handleSwitchToggle, // 暴露开关切换方法
  handleDelayToggle   // 暴露延迟开关切换方法
})
</script>

<style scoped>
.region-switcher {
  background: var(--np-surface, #ffffff);
  border-radius: 8px;
  padding: 10px 12px;
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.035));
  border: 1px solid var(--np-border, #dfe6ee);
  margin-bottom: 0;
  min-width: 320px;
  flex-shrink: 0;
}

.switcher-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.region-icon {
  font-size: 18px;
  color: var(--np-primary, #1677ff);
}

.region-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.region-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--np-text, #102033);
  line-height: 1.2;
}

.region-status {
  font-size: 12px;
  color: var(--np-text-muted, #5d6b7c);
  line-height: 1.2;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.delay-control,
.region-control {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: 6px;
  background: var(--np-surface-soft, #f8fafc);
  border: 1px solid var(--np-border, #dfe6ee);
}

.delay-btn {
  min-width: 80px;
  font-size: 12px;
}

.manage-btn {
  background: var(--np-primary, #1677ff);
  border: 1px solid var(--np-primary, #1677ff);
  color: white;
  font-weight: 600;
  transition: all 0.18s ease;
}

.manage-btn:hover {
  background: var(--np-primary-strong, #0b5ed7);
  border-color: var(--np-primary-strong, #0b5ed7);
}

.manage-btn:disabled {
  background: #94a3b8;
  transform: none;
}

.current-ip {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 8px;
}

/* 弹窗样式 */
.region-dialog :deep(.el-dialog__header) {
  background: #f9fbfd;
  border-bottom: 1px solid var(--np-border, #dfe6ee);
  padding: 16px 20px;
}

.region-dialog :deep(.el-dialog__title) {
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.region-dialog :deep(.el-dialog__body) {
  padding: 20px;
  max-height: 70vh;
  overflow-y: auto;
}

.dialog-content {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.dialog-header {
  display: flex;
  gap: 12px;
  align-items: center;
}

.search-input {
  flex: 1;
}

.add-btn {
  background: var(--np-success, #12845d);
  border: 1px solid var(--np-success, #12845d);
  color: white;
}

.add-btn:hover {
  background: #0f6f50;
  border-color: #0f6f50;
}

.region-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 300px;
  overflow-y: auto;
}

.region-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  border: 1px solid var(--np-border, #dfe6ee);
  border-radius: 8px;
  transition: all 0.18s ease;
}

.region-item:hover {
  border-color: #b8d2ff;
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.035));
}

.region-item.active {
  border-color: #b8e4cf;
  background: var(--np-success-soft, #eaf8f1);
}

.region-info {
  flex: 1;
}

.region-name {
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
  margin-bottom: 4px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.region-details {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.region-ip {
  font-size: 14px;
  color: var(--np-primary, #1677ff);
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
}

.region-desc {
  font-size: 13px;
  color: var(--np-text-muted, #5d6b7c);
}

.region-actions {
  display: flex;
  gap: 8px;
}

.custom-headers {
  border-top: 1px solid var(--np-border, #dfe6ee);
  padding-top: 20px;
}

.custom-headers h4 {
  margin: 0 0 12px 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.headers-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

/* 添加地区弹窗样式 */
.add-region-dialog :deep(.el-dialog__header) {
  background: #f9fbfd;
  border-bottom: 1px solid var(--np-border, #dfe6ee);
  padding: 16px 20px;
}

.add-region-dialog :deep(.el-dialog__title) {
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.add-region-dialog :deep(.el-dialog__body) {
  padding: 20px;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.add-region-dialog :deep(.el-form-item__label) {
  font-weight: 500;
  color: var(--np-text-muted, #5d6b7c);
}

.add-region-dialog :deep(.el-input__wrapper) {
  border-radius: 6px;
}

/* 城市查询样式 */
.city-query-group {
  display: flex;
  gap: 8px;
}

.city-query-group .el-input {
  flex: 1;
}

.city-hints {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  padding: 8px 12px;
  background: var(--np-surface-soft, #f8fafc);
  border-radius: 6px;
  border: 1px solid var(--np-border, #dfe6ee);
}

.hint-label {
  font-size: 13px;
  color: var(--np-text-muted, #5d6b7c);
  font-weight: 500;
}

.city-tag {
  cursor: pointer;
  transition: all 0.2s ease;
}

.city-tag:hover {
  background: var(--np-primary, #1677ff);
  color: white;
}

.more-cities {
  font-size: 12px;
  color: #94a3b8;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .switcher-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  
  .header-actions {
    width: 100%;
    justify-content: space-between;
  }
  
  .dialog-header {
    flex-direction: column;
    align-items: stretch;
  }
  
  .region-item {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  
  .region-actions {
    width: 100%;
    justify-content: flex-end;
  }
}

/* 延迟弹窗样式 */
/* Header 样式使用全局统一样式，保持一致性 */
.delay-dialog :deep(.el-dialog__title)::before {
  content: '';
  display: none;
  font-size: 0;
  margin-right: 4px;
}

.delay-dialog :deep(.el-dialog__body) {
  padding: 0;
  background: var(--np-surface-soft, #f8fafc);
}

.delay-dialog-content {
  padding: 24px;
  max-height: 70vh;
  overflow-y: auto;
}

/* 预设配置样式 */
.delay-presets {
  background: var(--np-surface, #ffffff);
  border-radius: var(--np-radius, 8px);
  padding: 16px;
  margin-bottom: 20px;
  box-shadow: var(--np-shadow-sm, 0 8px 22px rgba(16, 32, 51, 0.045));
  border: 1px solid var(--np-border, #dfe6ee);
}

.presets-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.preset-icon {
  font-size: 18px;
  color: var(--np-primary, #1677ff);
}

.presets-title {
  font-size: 16px;
}

.presets-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}

.preset-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 16px 12px;
  border: 1px solid var(--np-border, #dfe6ee);
  border-radius: var(--np-radius, 8px);
  cursor: pointer;
  transition: all 0.18s ease;
  background: var(--np-surface, #ffffff);
}

.preset-card:hover {
  border-color: #b8d2ff;
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.035));
}

.preset-card.active {
  border-color: var(--np-primary, #1677ff);
  background: var(--np-primary-soft, #eaf3ff);
  box-shadow: inset 0 0 0 1px var(--np-primary, #1677ff);
}

.preset-icon-wrapper {
  width: 48px;
  height: 48px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  transition: all 0.18s ease;
}

.preset-card:hover .preset-icon-wrapper {
  transform: none;
}

.preset-info {
  text-align: center;
}

.preset-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--np-text, #102033);
  margin-bottom: 2px;
}

.preset-desc {
  font-size: 12px;
  color: var(--np-text-muted, #5d6b7c);
}

.delay-section {
  background: var(--np-surface, #ffffff);
  border-radius: var(--np-radius, 8px);
  padding: 16px;
  margin-bottom: 16px;
  box-shadow: var(--np-shadow-sm, 0 8px 22px rgba(16, 32, 51, 0.045));
  border: 1px solid var(--np-border, #dfe6ee);
  transition: all 0.18s ease;
}

.delay-section:hover {
  box-shadow: var(--np-shadow-sm, 0 8px 22px rgba(16, 32, 51, 0.045));
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  color: var(--np-text, #102033);
}

.section-icon {
  font-size: 18px;
  color: var(--np-primary, #1677ff);
}

.section-content {
  padding-top: 16px;
  border-top: 1px solid var(--np-border, #dfe6ee);
}

.delay-config-item {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 12px;
}

.config-label {
  font-size: 14px;
  font-weight: 500;
  color: var(--np-text-muted, #5d6b7c);
  min-width: 80px;
}

.input-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.delay-number-input {
  width: 120px;
}

.input-suffix {
  color: #6b7280;
  font-size: 14px;
  font-weight: 500;
}

.config-description {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background: var(--np-primary-soft, #eaf3ff);
  border: 1px solid #c8dbff;
  border-radius: 8px;
  color: var(--np-primary-strong, #0b5ed7);
  font-size: 13px;
  margin-top: 12px;
}

.config-description .el-icon {
  color: var(--np-primary, #1677ff);
}

/* 快速添加样式 */
.quick-add-section {
  margin-bottom: 20px;
  padding: 16px;
  background: var(--np-primary-soft, #eaf3ff);
  border: 1px solid #c8dbff;
  border-radius: 8px;
}

.quick-add-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--np-primary-strong, #0b5ed7);
  margin-bottom: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.quick-add-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}

.quick-add-grid .el-button {
  justify-content: flex-start;
  font-size: 13px;
  color: #0369a1;
  border-color: #7dd3fc;
  background: white;
}

.quick-add-grid .el-button:hover {
  color: #0284c7;
  border-color: #0284c7;
  background: #f0f9ff;
}

/* 域名延迟样式 */
.domain-delay-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.domain-delay-card {
  display: flex;
  align-items: end;
  gap: 12px;
  padding: 16px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  transition: all 0.2s ease;
}

.domain-delay-card:hover {
  background: #f1f5f9;
  border-color: #cbd5e1;
}

.domain-input-group,
.delay-input-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.domain-input-group {
  flex: 1;
}

.delay-input-group {
  min-width: 140px;
}

.domain-input {
  width: 100%;
}

.remove-btn {
  margin-top: 20px;
  width: 32px;
  height: 32px;
}

.add-domain-btn {
  background: var(--np-success, #12845d);
  border: 1px solid var(--np-success, #12845d);
  color: white;
  padding: 9px 14px;
  border-radius: var(--np-radius-sm, 6px);
  font-weight: 500;
  transition: all 0.18s ease;
}

.add-domain-btn:hover {
  background: #0f6f50;
  border-color: #0f6f50;
}

/* 随机延迟样式 */
.random-delay-config {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.range-config {
  display: flex;
  align-items: end;
  gap: 16px;
}

.range-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.range-separator {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background: #f3f4f6;
  border-radius: 50%;
  color: #6b7280;
  margin-top: 20px;
}

/* 弹窗底部 */
/* Footer 样式使用全局统一样式，无需自定义 */

/* 响应式设计 */
@media (max-width: 768px) {
  .delay-dialog :deep(.el-dialog) {
    width: 95% !important;
    margin: 0 auto;
  }
  
  .presets-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  
  .delay-control,
  .region-control {
    flex-direction: column;
    gap: 4px;
    padding: 6px 8px;
  }
  
  .delay-btn {
    min-width: 60px;
    font-size: 11px;
  }
  
  .domain-delay-card {
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
  }
  
  .range-config {
    flex-direction: column;
    gap: 12px;
  }
  
  .range-separator {
    transform: rotate(90deg);
    margin: 8px auto;
  }
  
  .delay-config-item {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  
  .config-label {
    min-width: auto;
  }
}

@media (max-width: 480px) {
  .presets-grid {
    grid-template-columns: 1fr;
  }
}
</style>
