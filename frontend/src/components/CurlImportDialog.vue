<template>
  <el-dialog
    v-model="visible"
    title="cURL 导入"
    width="700px"
    :close-on-click-modal="false"
    @close="handleClose"
  >
    <div class="curl-import-dialog">
      <div class="import-section">
        <h3 class="section-title">粘贴 cURL 命令</h3>
        <p class="section-description">
          支持从浏览器开发者工具、Postman 等工具复制的 cURL 命令
        </p>
        
        <el-input
          v-model="curlCommand"
          type="textarea"
          :rows="8"
          :placeholder="curlPlaceholder"
          class="curl-input"
        />
        
        <div class="parse-actions">
          <el-button 
            type="primary" 
            @click="parseCurl"
            :loading="parsing"
            :disabled="!curlCommand.trim()"
          >
            <el-icon><MagicStick /></el-icon>
            解析 cURL
          </el-button>
          <el-button @click="clearCurl">
            <el-icon><Delete /></el-icon>
            清空
          </el-button>
        </div>
      </div>

      <div v-if="parsedData" class="preview-section">
        <h3 class="section-title">解析结果预览</h3>
        
        <el-form :model="form" label-width="100px" class="preview-form">
          <el-form-item label="规则名称">
            <el-input v-model="form.name" placeholder="自动生成或手动输入" />
          </el-form-item>
          
          <el-form-item label="描述">
            <el-input v-model="form.description" placeholder="可选描述" />
          </el-form-item>
          
          <el-row :gutter="16">
            <el-col :span="12">
              <el-form-item label="请求方法">
                <el-tag :type="getMethodType(parsedData.method)" size="large">
                  {{ parsedData.method }}
                </el-tag>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="URL 路径">
                <code class="url-path">{{ parsedData.path }}</code>
              </el-form-item>
            </el-col>
          </el-row>
          
          <el-form-item label="请求头" v-if="parsedData.headers">
            <div class="json-preview">
              <pre>{{ JSON.stringify(parsedData.headers, null, 2) }}</pre>
            </div>
          </el-form-item>
          
          <el-form-item label="请求体" v-if="parsedData.body">
            <div class="json-preview">
              <pre>{{ parsedData.body }}</pre>
            </div>
          </el-form-item>
        </el-form>
      </div>

      <div v-if="parseError" class="error-section">
        <el-alert
          title="解析失败"
          :description="parseError"
          type="error"
          show-icon
          :closable="false"
        />
        
        <div class="help-section">
          <h4>cURL 命令格式说明：</h4>
          <ul>
            <li>必须以 <code>curl</code> 开头</li>
            <li>URL 必须完整，包含协议（http/https）</li>
            <li>使用 <code>-X</code> 或 <code>--request</code> 指定请求方法</li>
            <li>使用 <code>-H</code> 或 <code>--header</code> 指定请求头</li>
            <li>使用 <code>-d</code> 或 <code>--data</code> 指定请求体</li>
          </ul>
          
          <h4>示例：</h4>
          <div class="example-curl">
            <pre>curl -X POST 'https://api.example.com/users' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer 示例token' \
  -d '{"name": "测试用户", "phone": "00000000000"}'</pre>
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="handleClose">取消</el-button>
        <el-button 
          type="primary" 
          @click="handleImport"
          :loading="importing"
          :disabled="!parsedData"
        >
          导入规则
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { MagicStick, Delete } from '@element-plus/icons-vue'
import { mockApi } from '@/utils/mockApi'

// Props & Emits
const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  success: []
}>()

// 响应式数据
const curlCommand = ref('')
const parsedData = ref(null)
const parseError = ref('')
const parsing = ref(false)
const importing = ref(false)

// cURL 示例文本
const curlPlaceholder = `curl -X POST 'https://api.example.com/users' \\
  -H 'Content-Type: application/json' \\
  -H 'Authorization: Bearer 示例token' \\
  -d '{"name": "测试用户", "phone": "00000000000"}'`

const form = reactive({
  name: '',
  description: ''
})

// 计算属性
const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
})

// 方法
const parseCurl = async () => {
  if (!curlCommand.value.trim()) {
    ElMessage.warning('请输入 cURL 命令')
    return
  }
  
  parsing.value = true
  parseError.value = ''
  parsedData.value = null
  
  try {
    const parsed = parseCurlCommand(curlCommand.value)
    parsedData.value = parsed
    
    // 自动生成规则名称
    form.name = `${parsed.method}-${parsed.path.split('/').pop() || 'api'}`
    form.description = `从 cURL 导入的 ${parsed.method} 请求`
    
  } catch (error) {
    parseError.value = error.message || 'cURL 命令解析失败'
  } finally {
    parsing.value = false
  }
}

const tokenizeCurlCommand = (command) => {
  const normalized = command.replace(/\\\s*\n\s*/g, ' ').trim()
  const tokens = []
  let current = ''
  let quote = ''
  let escaped = false

  for (const char of normalized) {
    if (escaped) {
      current += char
      escaped = false
      continue
    }
    if (char === '\\') {
      escaped = true
      continue
    }
    if (quote) {
      if (char === quote) quote = ''
      else current += char
      continue
    }
    if (char === '"' || char === "'") {
      quote = char
      continue
    }
    if (/\s/.test(char)) {
      if (current) {
        tokens.push(current)
        current = ''
      }
      continue
    }
    current += char
  }

  if (escaped) current += '\\'
  if (quote) throw new Error('引号未闭合')
  if (current) tokens.push(current)
  return tokens
}

const encodeDataUrlencodePart = (value) => {
  const encode = (text) => encodeURIComponent(text).replace(/[!'()*]/g, (char) => (
    `%${char.charCodeAt(0).toString(16).toUpperCase()}`
  ))
  if (value.startsWith('=')) return encode(value.slice(1))
  const splitIndex = value.indexOf('=')
  if (splitIndex >= 0) {
    return `${value.slice(0, splitIndex)}=${encode(value.slice(splitIndex + 1))}`
  }
  return encode(value)
}

const getLongOptionValue = (token) => token.slice(token.indexOf('=') + 1)

const curlHeaderValueOptions = new Map([
  ['-b', 'Cookie'],
  ['--cookie', 'Cookie'],
  ['-A', 'User-Agent'],
  ['--user-agent', 'User-Agent'],
  ['-e', 'Referer'],
  ['--referer', 'Referer'],
  ['--referrer', 'Referer']
])

const parseCurlCommand = (curl) => {
  try {
    let tokens = tokenizeCurlCommand(curl)
  if (!tokens.length) throw new Error('cURL 命令为空')
    if (tokens[0].toLowerCase() === 'curl') tokens = tokens.slice(1)
    else {
      throw new Error('命令必须以 curl 开头')
    }

    let method = ''
    let url = ''
    const headers = {}
    const bodyParts = []
    const valueOptions = new Set(['--url', '--connect-to', '--resolve', '--user', '-u', '--proxy', '-x', '--cookie-jar', '-c'])
    const bodyOptions = new Set(['-d', '--data', '--data-raw', '--data-binary', '--data-ascii', '--data-urlencode'])

    const nextValue = (index, option) => {
      if (index + 1 >= tokens.length) throw new Error(`${option} 缺少参数`)
      return [tokens[index + 1], index + 2]
    }

    for (let i = 0; i < tokens.length;) {
      const token = tokens[i]

      if (token === '-X' || token === '--request') {
        const [value, nextIndex] = nextValue(i, token)
        method = value.toUpperCase()
        i = nextIndex
        continue
      }
      if (token.startsWith('--request=')) {
        method = getLongOptionValue(token).toUpperCase()
        i += 1
        continue
      }
      if (token.startsWith('-X') && token !== '-X') {
        method = token.slice(2).toUpperCase()
        i += 1
        continue
      }

      if (token === '-H' || token === '--header') {
        const [value, nextIndex] = nextValue(i, token)
        const splitIndex = value.indexOf(':')
        if (splitIndex >= 0) headers[value.slice(0, splitIndex).trim()] = value.slice(splitIndex + 1).trim()
        i = nextIndex
        continue
      }
      if (token.startsWith('--header=')) {
        const value = getLongOptionValue(token)
        const splitIndex = value.indexOf(':')
        if (splitIndex >= 0) headers[value.slice(0, splitIndex).trim()] = value.slice(splitIndex + 1).trim()
        i += 1
        continue
      }
      if (token.startsWith('-H') && token !== '-H') {
        const value = token.slice(2)
        const splitIndex = value.indexOf(':')
        if (splitIndex >= 0) headers[value.slice(0, splitIndex).trim()] = value.slice(splitIndex + 1).trim()
        i += 1
        continue
      }

      if (bodyOptions.has(token)) {
        const [value, nextIndex] = nextValue(i, token)
        bodyParts.push(token === '--data-urlencode' ? encodeDataUrlencodePart(value) : value)
        i = nextIndex
        continue
      }
      if (['--data', '--data-raw', '--data-binary', '--data-ascii'].some((prefix) => token.startsWith(`${prefix}=`))) {
        bodyParts.push(getLongOptionValue(token))
        i += 1
        continue
      }
      if (token.startsWith('--data-urlencode=')) {
        bodyParts.push(encodeDataUrlencodePart(getLongOptionValue(token)))
        i += 1
        continue
      }
      if (token.startsWith('-d') && token !== '-d') {
        bodyParts.push(token.slice(2))
        i += 1
        continue
      }

      if (token.startsWith('--url=')) {
        if (!url) url = getLongOptionValue(token)
        i += 1
        continue
      }

      if (curlHeaderValueOptions.has(token)) {
        const [value, nextIndex] = nextValue(i, token)
        headers[curlHeaderValueOptions.get(token)] = value
        i = nextIndex
        continue
      }
      const matchedHeaderOption = ['--cookie', '--user-agent', '--referer', '--referrer']
        .find((option) => token.startsWith(`${option}=`))
      if (matchedHeaderOption) {
        headers[curlHeaderValueOptions.get(matchedHeaderOption)] = getLongOptionValue(token)
        i += 1
        continue
      }
      if (token.startsWith('-b') && token !== '-b' && !token.startsWith('--')) {
        headers['Cookie'] = token.slice(2)
        i += 1
        continue
      }
      if (token.startsWith('-A') && token !== '-A' && !token.startsWith('--')) {
        headers['User-Agent'] = token.slice(2)
        i += 1
        continue
      }
      if (token.startsWith('-e') && token !== '-e' && !token.startsWith('--')) {
        headers['Referer'] = token.slice(2)
        i += 1
        continue
      }

      if (token.startsWith('-')) {
        if (valueOptions.has(token)) {
          const [value, nextIndex] = nextValue(i, token)
          if (token === '--url' && !url) url = value
          i = nextIndex
          continue
        }
        i += 1
        continue
      }

      if (!url) url = token
      i += 1
    }

    if (!url) throw new Error('无法解析URL')
    if (!/^https?:\/\//i.test(url)) url = `https://${url}`

    let parsedUrl
    try {
      parsedUrl = new URL(url)
    } catch (error) {
      throw new Error('URL格式不正确')
    }

    const body = bodyParts.length > 1 ? bodyParts.join('&') : (bodyParts[0] || null)
    if (!method) method = body ? 'POST' : 'GET'
    
    return {
      method,
      url: `${parsedUrl.protocol}//${parsedUrl.host}${parsedUrl.pathname}`,
      path: parsedUrl.pathname,
      headers: Object.keys(headers).length > 0 ? headers : null,
      body
    }
    
  } catch (error) {
    throw new Error(error.message || 'cURL 命令解析失败')
  }
}

const clearCurl = () => {
  curlCommand.value = ''
  parsedData.value = null
  parseError.value = ''
  form.name = ''
  form.description = ''
}

const handleImport = async () => {
  if (!parsedData.value) {
    ElMessage.warning('请先解析 cURL 命令')
    return
  }
  
  importing.value = true
  
  try {
    await mockApi.createRuleFromCurl({
      curl_command: curlCommand.value,
      name: form.name,
      description: form.description
    })
    
    ElMessage.success('cURL 导入成功')
    emit('success')
    
  } catch (error) {
    ElMessage.error('导入失败：' + (error.message || '未知错误'))
  } finally {
    importing.value = false
  }
}

const handleClose = () => {
  visible.value = false
  clearCurl()
}

const getMethodType = (method) => {
  const types = {
    'GET': 'success',
    'POST': 'primary',
    'PUT': 'warning',
    'DELETE': 'danger',
    'PATCH': 'info'
  }
  return types[method] || 'info'
}
</script>

<style scoped>
.curl-import-dialog {
  max-height: 70vh;
  overflow-y: auto;
}

.import-section,
.preview-section,
.error-section {
  margin-bottom: 24px;
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  color: #374151;
  margin: 0 0 8px 0;
}

.section-description {
  font-size: 14px;
  color: #6b7280;
  margin: 0 0 16px 0;
}

.curl-input {
  margin-bottom: 16px;
}

.curl-input :deep(.el-textarea__inner) {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  line-height: 1.5;
}

.parse-actions {
  display: flex;
  gap: 12px;
}

.preview-form {
  background: #f9fafb;
  padding: 16px;
  border-radius: 8px;
  border: 1px solid #e5e7eb;
}

.url-path {
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  background: #f3f4f6;
  padding: 4px 8px;
  border-radius: 4px;
  color: #374151;
}

.json-preview {
  background: #1f2937;
  border-radius: 6px;
  padding: 12px;
  max-height: 200px;
  overflow-y: auto;
}

.json-preview pre {
  color: #e5e7eb;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  line-height: 1.5;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
}

.help-section {
  margin-top: 16px;
  padding: 16px;
  background: #f9fafb;
  border-radius: 8px;
}

.help-section h4 {
  font-size: 14px;
  font-weight: 600;
  color: #374151;
  margin: 0 0 8px 0;
}

.help-section ul {
  margin: 0 0 16px 0;
  padding-left: 20px;
}

.help-section li {
  font-size: 13px;
  color: #6b7280;
  margin-bottom: 4px;
}

.help-section code {
  background: #e5e7eb;
  padding: 2px 4px;
  border-radius: 3px;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 11px;
}

.example-curl {
  background: #1f2937;
  border-radius: 6px;
  padding: 12px;
}

.example-curl pre {
  color: #e5e7eb;
  font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 12px;
  line-height: 1.5;
  margin: 0;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}
</style>
