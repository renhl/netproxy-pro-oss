<template>
  <el-dialog
    v-model="visible"
    :title="isEdit ? '编辑 Mock 规则' : '创建 Mock 规则'"
    width="90%"
    top="5vh"
    :close-on-click-modal="false"
    @close="handleClose"
    class="mock-rule-dialog"
  >
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-width="120px"
      class="mock-rule-form"
    >
      <!-- 基本信息 -->
      <div class="form-section">
        <h3 class="section-title">基本信息</h3>
        
        <el-form-item label="规则名称" prop="name">
          <el-input v-model="form.name" placeholder="请输入规则名称" />
        </el-form-item>
        
        <el-form-item label="描述" prop="description">
          <el-input 
            v-model="form.description" 
            type="textarea" 
            :rows="2"
            placeholder="请输入规则描述（可选）" 
          />
        </el-form-item>
        
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="请求方法" prop="method">
              <el-select v-model="form.method" placeholder="选择请求方法" style="width: 100%">
                <el-option label="GET" value="GET" />
                <el-option label="POST" value="POST" />
                <el-option label="PUT" value="PUT" />
                <el-option label="DELETE" value="DELETE" />
                <el-option label="PATCH" value="PATCH" />
                <el-option label="HEAD" value="HEAD" />
                <el-option label="OPTIONS" value="OPTIONS" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="Mock 类型" prop="mock_type">
              <el-select v-model="form.mock_type" placeholder="Mock 类型" style="width: 100%">
                <el-option label="仅修改请求" value="request">
                  <span>🔄 仅修改请求</span>
                </el-option>
                <el-option label="仅返回响应" value="response">
                  <span>📤 仅返回响应</span>
                </el-option>
                <el-option label="请求 + 响应" value="both">
                  <span>🔀 请求 + 响应</span>
                </el-option>
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        
        <el-form-item prop="url_pattern">
          <template #label>
            <span>URL 模式</span>
            <el-popover
              placement="right"
              :width="500"
              trigger="click"
            >
              <template #reference>
                <el-icon class="help-icon" style="margin-left: 6px; cursor: pointer; color: #409eff;">
                  <QuestionFilled />
                </el-icon>
              </template>
              <div class="url-pattern-help">
                <h4 style="margin: 0 0 12px 0; color: #303133;">📖 URL 模式使用说明</h4>
                
                <div class="help-section">
                  <h5>✨ 基本用法</h5>
                  <p>URL 模式用于匹配需要 Mock 的请求地址，支持精确匹配和通配符匹配。</p>
                </div>
                
                <div class="help-section">
                  <h5>🔹 精确匹配</h5>
                  <p>完全匹配整个 URL：</p>
                  <code>https://api.example.com/users/list</code>
                  <p class="help-note">只会匹配完全相同的 URL</p>
                </div>
                
                <div class="help-section">
                  <h5>🔹 路径参数（推荐）</h5>
                  <p>使用 <code>{参数名}</code> 匹配路径中的变量部分：</p>
                  <code>https://api.example.com/users/{id}</code>
                  <p class="help-note">✅ 可匹配：/users/123、/users/abc、/users/user-001</p>
                  <code>https://api.example.com/{version}/users/{userId}</code>
                  <p class="help-note">✅ 可匹配：/v1/users/123、/v2/users/456</p>
                </div>
                
                <div class="help-section">
                  <h5>🔹 通配符 (*)</h5>
                  <p>使用 <code>*</code> 匹配任意字符（包括 /）：</p>
                  <code>https://api.example.com/users/*</code>
                  <p class="help-note">✅ 可匹配：/users/123、/users/list、/users/123/profile</p>
                  <code>https://*/api/data</code>
                  <p class="help-note">✅ 可匹配任意域名下的 /api/data</p>
                </div>
                
                <div class="help-section">
                  <h5>🔹 查询参数（重要）</h5>
                  <p>URL 模式<strong>只需要写路径部分</strong>，查询参数（? 后面的内容）会被<strong>自动忽略</strong>：</p>
                  <code>https://api.example.com/api/v2/sbp/polling</code>
                  <p class="help-note">✅ 可匹配以下所有 URL：</p>
                  <ul style="margin: 4px 0 0 16px; padding: 0; list-style: none;">
                    <li style="font-size: 12px; color: #059669;">• /polling</li>
                    <li style="font-size: 12px; color: #059669;">• /polling?poll_type=alert</li>
                    <li style="font-size: 12px; color: #059669;">• /polling?since=1760168125346</li>
                    <li style="font-size: 12px; color: #059669;">• /polling?poll_type=alert&since=任意值</li>
                  </ul>
                  <p class="help-note" style="margin-top: 8px;">⚠️ 无需关心查询参数的名称和值，系统会自动匹配</p>
                </div>
                
                <div class="help-section">
                  <h5>💡 最佳实践</h5>
                  <ul style="margin: 8px 0; padding-left: 20px;">
                    <li>优先使用路径参数 <code>{id}</code>，语义更清晰</li>
                    <li>通配符 <code>*</code> 更灵活但可能误匹配</li>
                    <li>精确匹配优先级最高，其次是路径参数，最后是通配符</li>
                  </ul>
                </div>
              </div>
            </el-popover>
          </template>
          <el-input v-model="form.url_pattern" placeholder="https://api.example.com/users/{id}" />
        </el-form-item>
        
        <!-- Mock 类型说明 -->
        <div v-if="form.mock_type" class="mock-type-tip">
          <span v-if="form.mock_type === 'request'">
            🔄 <strong>仅修改请求</strong>：修改请求体后发送给真实服务器，返回真实响应
          </span>
          <span v-else-if="form.mock_type === 'response'">
            📤 <strong>仅返回响应</strong>：直接返回 Mock 响应，不发送真实请求（默认模式）
          </span>
          <span v-else-if="form.mock_type === 'both'">
            🔀 <strong>请求 + 响应</strong>：先修改请求，再返回 Mock 响应（不发送真实请求）
          </span>
        </div>
      </div>

      <!-- 请求 Mock 配置 -->
      <div class="form-section">
        <h3 class="section-title">请求 Mock 配置（可选）</h3>
        
        <el-form-item label="请求头">
          <el-input
            v-model="mockRequestHeadersText"
            type="textarea"
            :rows="4"
            placeholder='{"Content-Type": "application/json"}'
            spellcheck="false"
          />
        </el-form-item>
        
        <el-form-item label="请求体">
          <JsonViewer
            v-model:data="form.mock_request_body"
            title="请求体"
            :rows="8"
            :readonly="false"
            :show-header="true"
            :autoFormat="false"
          />
        </el-form-item>
      </div>

      <!-- 响应 Mock 配置 -->
      <div class="form-section">
        <h3 class="section-title">响应 Mock 配置</h3>
        
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="响应状态码" prop="mock_response_status">
              <el-input-number
                v-model="form.mock_response_status"
                :min="100"
                :max="599"
                :step="1"
                controls-position="right"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="延迟时间（毫秒）" prop="delay_ms">
              <el-input-number v-model="form.delay_ms" :min="0" :max="10000" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="优先级" prop="priority">
              <el-input-number v-model="form.priority" :min="0" :max="100" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        
        <el-form-item label="响应头">
          <el-input
            v-model="mockResponseHeadersText"
            type="textarea"
            :rows="4"
            placeholder='{"Content-Type": "application/json"}'
            spellcheck="false"
          />
        </el-form-item>
        
        <el-form-item label="响应体">
          <JsonViewer
            v-model:data="form.mock_response_body"
            title="响应体"
            :rows="12"
            :readonly="false"
            :show-header="true"
            :autoFormat="false"
          />
        </el-form-item>
      </div>

      <!-- 高级配置 -->
      <div class="form-section">
        <h3 class="section-title">高级配置</h3>
        
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="规则来源">
              <el-select v-model="form.source" disabled style="width: 100%">
                <el-option label="手动创建" value="manual" />
                <el-option label="监控保存" value="monitor" />
                <el-option label="cURL 导入" value="curl" />
                <el-option label="AI 生成" value="ai" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="启用状态">
              <el-switch v-model="form.is_enabled" />
            </el-form-item>
          </el-col>
        </el-row>
      </div>
    </el-form>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="handleClose">取消</el-button>
        <el-button type="primary" @click="handleSubmit" :loading="submitting">
          {{ isEdit ? '更新' : '创建' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { QuestionFilled } from '@element-plus/icons-vue'
import JsonViewer from '@/components/JsonViewer.vue'
import { mockApi } from '@/utils/mockApi'

// Props
const props = defineProps<{
  modelValue: boolean
  rule?: any
}>()

// Emits
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

// 响应式数据
const formRef = ref()
const submitting = ref(false)
const mockRequestHeadersText = ref('')
const mockResponseHeadersText = ref('')

const form = reactive({
  name: '',
  description: '',
  method: 'GET',
  url_pattern: '',
  mock_type: 'response',  // 默认：仅返回响应
  mock_request_headers: null,
  mock_request_body: '',
  mock_response_status: 200,
  mock_response_headers: null,
  mock_response_body: '',
  delay_ms: 0,
  priority: 0,
  source: 'manual',
  is_enabled: true
})

// 表单验证规则
const rules = {
  name: [
    { required: true, message: '请输入规则名称', trigger: 'blur' }
  ],
  method: [
    { required: true, message: '请选择请求方法', trigger: 'change' }
  ],
  url_pattern: [
    { required: true, message: '请输入 URL 模式', trigger: 'blur' }
  ],
  mock_response_status: [
    { required: true, message: '请选择响应状态码', trigger: 'change' }
  ]
}

// 计算属性
const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
})

const isEdit = computed(() => {
  return props.rule && props.rule.id
})

// 方法
const resetForm = () => {
  Object.assign(form, {
    name: '',
    description: '',
    method: 'GET',
    url_pattern: '',
    mock_type: 'response',  // 默认：仅返回响应
    mock_request_headers: null,
    mock_request_body: '',
    mock_response_status: 200,
    mock_response_headers: null,
    mock_response_body: '',
    delay_ms: 0,
    priority: 0,
    source: 'manual',
    is_enabled: true
  })
  mockRequestHeadersText.value = ''
  mockResponseHeadersText.value = ''
}

const formatJsonObjectText = (value: any) => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return ''
  return JSON.stringify(value, null, 2)
}

// 监听规则变化
watch(() => props.rule, (newRule) => {
  if (newRule) {
    Object.assign(form, {
      ...newRule,
      mock_type: newRule.mock_type || 'response',  // 兼容旧数据
      mock_request_headers: newRule.mock_request_headers || null,
      mock_response_headers: newRule.mock_response_headers || null
    })
    mockRequestHeadersText.value = formatJsonObjectText(newRule.mock_request_headers)
    mockResponseHeadersText.value = formatJsonObjectText(newRule.mock_response_headers)
  } else {
    resetForm()
  }
}, { immediate: true })

const handleClose = () => {
  visible.value = false
  resetForm()
}

// 修复 JSON 字符串中的中文引号
const fixJsonQuotes = (jsonStr: string): string => {
  if (!jsonStr || typeof jsonStr !== 'string') return jsonStr
  
  // 替换中文引号为英文引号
  return jsonStr
    .replace(/"/g, '"')  // 中文左引号 → 英文引号
    .replace(/"/g, '"')  // 中文右引号 → 英文引号
    .replace(/'/g, "'")  // 中文左单引号 → 英文单引号
    .replace(/'/g, "'")  // 中文右单引号 → 英文单引号
}

const parseHeaderJson = (jsonStr: string, fieldName: string) => {
  if (!jsonStr || jsonStr.trim() === '') return undefined
  
  try {
    const parsed = JSON.parse(jsonStr)
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
      throw new Error('必须是 JSON 对象')
    }
    return parsed
  } catch (e: any) {
    ElMessage.error(`${fieldName}格式错误：${e.message}`)
    throw e
  }
}

const handleSubmit = async () => {
  try {
    await formRef.value.validate()
    
    submitting.value = true
    
    const data = { ...form }
    
    // 请求体/响应体允许 JSON、HTML、XML 和纯文本；只对 Headers 做 JSON 对象校验。
    if (data.mock_request_body) {
      data.mock_request_body = fixJsonQuotes(data.mock_request_body)
    }
    
    if (data.mock_response_body) {
      data.mock_response_body = fixJsonQuotes(data.mock_response_body)
    }

    data.mock_request_headers = parseHeaderJson(mockRequestHeadersText.value, '请求头') || null
    data.mock_response_headers = parseHeaderJson(mockResponseHeadersText.value, '响应头') || null
    
    // 将 null 转换为 undefined 以满足类型要求
    const cleanData = {
      ...data,
      mock_request_headers: data.mock_request_headers || undefined,
      mock_response_headers: data.mock_response_headers || undefined
    }
    
    if (isEdit.value) {
      await mockApi.updateRule(props.rule.id, cleanData as any)
      ElMessage.success('更新成功')
    } else {
      await mockApi.createRule(cleanData as any)
      ElMessage.success('创建成功')
    }
    
    emit('success')
    
  } catch (error: any) {
    if (error.errors) {
      // 表单验证错误
      return
    }
    ElMessage.error(error?.message || (isEdit.value ? '更新失败' : '创建失败'))
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
/* 对话框整体样式 */
.mock-rule-dialog :deep(.el-dialog) {
  max-width: 1200px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  border-radius: var(--np-radius, 8px);
  border: 1px solid var(--np-border, #d8e2e6);
}

.mock-rule-dialog :deep(.el-dialog__header) {
  background: linear-gradient(180deg, #ffffff, var(--np-surface-soft, #f7fafb));
  border-bottom: 1px solid var(--np-border, #d8e2e6);
  padding: 16px 20px;
  flex-shrink: 0;
}

.mock-rule-dialog :deep(.el-dialog__body) {
  flex: 1;
  overflow-y: auto;
  padding: 18px 20px;
  max-height: calc(90vh - 140px);
  background: var(--np-bg-warm, #fbfaf7);
}

.mock-rule-dialog :deep(.el-dialog__footer) {
  flex-shrink: 0;
  padding: 0;
  background: var(--np-surface-soft, #f7fafb);
  border-top: 1px solid var(--np-border, #d8e2e6);
}

.mock-rule-form {
  padding-right: 8px;
}

.form-section {
  margin-bottom: 14px;
  padding: 16px;
  background: var(--np-surface, #fffffc);
  border-radius: var(--np-radius, 8px);
  border: 1px solid var(--np-border, #d8e2e6);
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.04));
}

.section-title {
  font-size: 14px;
  font-weight: 780;
  color: var(--np-text, #102033);
  margin: 0 0 16px 0;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--np-border, #d8e2e6);
}

/* Mock 类型提示样式 - 统一简洁风格 */
.mock-type-tip {
  padding: 12px 16px;
  background: var(--np-accent-soft, #e8f7f8);
  border: 1px solid #b6d7df;
  border-left: 3px solid var(--np-accent, #0d7a86);
  border-radius: var(--np-radius-sm, 6px);
  font-size: 13px;
  color: var(--np-text-muted, #5d6b7c);
  line-height: 1.6;
  margin-top: 12px;
}

.mock-type-tip strong {
  color: var(--np-text, #102033);
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 12px 20px;
  background: var(--np-surface-soft, #f7fafb);
}

:deep(.el-form-item__label) {
  font-weight: 700;
  color: var(--np-text-muted, #5d6b7c);
}

:deep(.el-textarea__inner) {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
  line-height: 1.6;
}

/* URL 模式帮助说明样式 */
.url-pattern-help {
  max-height: 600px;
  overflow-y: auto;
}

.url-pattern-help h4 {
  font-size: 16px;
  font-weight: 600;
  border-bottom: 1px solid var(--np-border, #d8e2e6);
  padding-bottom: 8px;
}

.url-pattern-help h5 {
  font-size: 14px;
  font-weight: 600;
  color: var(--np-text, #102033);
  margin: 12px 0 8px 0;
}

.url-pattern-help p {
  margin: 4px 0;
  color: var(--np-text-muted, #5d6b7c);
  font-size: 13px;
  line-height: 1.6;
}

.url-pattern-help code {
  background: var(--np-code-panel, #f9fbfb);
  padding: 2px 8px;
  border-radius: 4px;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  color: var(--np-accent-strong, #075e6a);
  display: inline-block;
  margin: 4px 0;
}

.url-pattern-help .help-section {
  margin-bottom: 16px;
  padding: 12px;
  background: var(--np-surface-soft, #f7fafb);
  border-radius: var(--np-radius-sm, 6px);
  border: 1px solid var(--np-border, #d8e2e6);
  border-left: 3px solid var(--np-primary, #2563eb);
}

.url-pattern-help .help-note {
  color: #059669;
  font-size: 12px;
  margin: 4px 0 8px 0;
  padding-left: 12px;
  font-style: italic;
}

.url-pattern-help ul {
  color: #6b7280;
  font-size: 13px;
  line-height: 1.8;
}

.url-pattern-help ul li {
  margin: 4px 0;
}

.url-pattern-help ul li code {
  margin: 0 2px;
}

.help-icon {
  transition: transform var(--np-duration-press, 120ms) var(--np-ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}

@media (hover: hover) and (pointer: fine) {
  .help-icon:hover {
    transform: scale(1.05);
  }
}

/* 响应式适配 */
@media (max-width: 1200px) {
  .mock-rule-dialog :deep(.el-dialog) {
    width: 95% !important;
  }
}
</style>
