<template>
  <div class="json-viewer" ref="viewerRef">
    <div class="json-viewer-header" v-if="showHeader">
      <div class="json-viewer-title">
        <slot name="title">
          <span>{{ title }}</span>
        </slot>
      </div>
      <div class="json-viewer-actions">
        <el-button 
          size="small" 
          @click="toggleView"
          :icon="isFormatted ? View : Document"
          class="action-btn"
        >
          {{ isFormatted ? '原始' : '格式化' }}
        </el-button>
        <el-button 
          size="small" 
          @click="copyToClipboard"
          :icon="CopyDocument"
          class="action-btn"
        >
          复制
        </el-button>
        <el-button 
          size="small" 
          @click="downloadJson"
          :icon="Download"
          class="action-btn"
        >
          下载
        </el-button>
        <el-button 
          size="small" 
          @click="openFullscreen"
          :icon="FullScreen"
          class="action-btn"
        >
          全屏
        </el-button>
      </div>
    </div>
    
    <div class="json-viewer-content">
      <div v-if="isFormatted && formattedJson" class="json-formatted">
        <pre><code v-html="formattedJson"></code></pre>
      </div>
      <div v-else class="json-raw">
        <el-input
          :model-value="rawJson"
          type="textarea"
          :rows="rows"
          :readonly="readonly"
          class="json-textarea"
          placeholder="无内容"
          @input="handleInput"
        />
      </div>
    </div>
    
    <!-- 全屏模态框 -->
    <el-dialog
      v-model="fullscreenVisible"
      :title="title + ' - 全屏查看'"
      width="95%"
      top="2vh"
      :close-on-click-modal="false"
      :close-on-press-escape="true"
      :modal="true"
      :append-to-body="true"
      :destroy-on-close="false"
      class="fullscreen-dialog"
      :z-index="3000"
    >
      <!-- 搜索栏 -->
      <div class="fullscreen-search-bar">
        <div class="search-input-wrap">
          <el-icon class="search-icon"><Search /></el-icon>
          <input
            ref="searchInputRef"
            v-model="searchQuery"
            class="search-input"
            placeholder="搜索内容... Enter 下一个 / Shift+Enter 上一个"
            @keydown.enter.prevent="handleSearchEnter"
          />
          <span v-if="searchQuery" class="search-count-badge" :class="{ 'no-match': totalMatches === 0 }">
            {{ totalMatches === 0 ? '无匹配' : `${currentMatchIndex + 1} / ${totalMatches}` }}
          </span>
          <button v-if="searchQuery" type="button" class="search-clear-btn" aria-label="清除搜索" @click="clearSearch">✕</button>
        </div>
        <div class="search-nav-btns" v-if="totalMatches > 0">
          <button type="button" class="nav-btn" aria-label="上一个匹配" @click="prevMatch" title="上一个 (Shift+Enter)">
            <el-icon><ArrowUp /></el-icon>
          </button>
          <button type="button" class="nav-btn" aria-label="下一个匹配" @click="nextMatch" title="下一个 (Enter)">
            <el-icon><ArrowDown /></el-icon>
          </button>
        </div>
      </div>

      <div class="fullscreen-content" ref="fullscreenContentRef">
        <div v-if="isFormatted" class="json-formatted-fullscreen">
          <pre><code v-html="fullscreenDisplayJson"></code></pre>
        </div>
        <div v-else class="json-formatted-fullscreen">
          <pre><code v-html="fullscreenDisplayRaw"></code></pre>
        </div>
      </div>
      <template #footer>
        <div class="fullscreen-footer">
          <el-button @click="toggleView" class="action-btn">
            {{ isFormatted ? '原始' : '格式化' }}
          </el-button>
          <el-button @click="copyToClipboard" class="action-btn">
            复制
          </el-button>
          <el-button @click="downloadJson" class="action-btn">
            下载
          </el-button>
          <el-button @click="closeFullscreen" class="action-btn primary">
            关闭
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, ArrowUp, ArrowDown, View, Document, CopyDocument, Download, FullScreen } from '@element-plus/icons-vue'
import { copyToClipboard as copyTextToClipboard } from '@/utils/requestUtils'
import { decodeHtmlEntities, escapeHtml, highlightJson } from '@/utils/jsonDisplay'
import { buildJsonViewerFileName } from '@/utils/fileNames'

interface Props {
  data: string | object | null | undefined
  title?: string
  rows?: number
  showHeader?: boolean
  autoFormat?: boolean
  readonly?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  title: 'JSON 数据',
  rows: 8,
  showHeader: true,
  autoFormat: true,
  readonly: true
})

const emit = defineEmits<{
  'update:data': [value: string]
}>()

const isFormatted = ref(props.autoFormat)
const fullscreenVisible = ref(false)
const viewerRef = ref<HTMLElement | null>(null)

// 搜索相关状态
const searchQuery = ref('')
const currentMatchIndex = ref(0)
const totalMatches = ref(0)
const fullscreenContentRef = ref<HTMLElement | null>(null)
const searchInputRef = ref<HTMLInputElement | null>(null)

// 原始 JSON 字符串
const rawJson = computed(() => {
  if (!props.data) return ''
  
  let result = ''
  
  if (typeof props.data === 'string') {
    result = props.data
  } else {
  try {
      result = JSON.stringify(props.data, null, 2)
  } catch (error) {
      result = String(props.data)
  }
  }
  
  // 检查是否包含 HTML 实体（如 &amp;），如果有则解码
  if (/&amp;|&lt;|&gt;|&quot;|&#39;/.test(result)) {
    result = decodeHtmlEntities(result)
  }
  
  return result
})

// 格式化的JSON HTML
const formattedJson = computed(() => {
  if (!rawJson.value) return ''
  
  try {
    // 尝试解析JSON
    const parsed = JSON.parse(rawJson.value)
    const formatted = JSON.stringify(parsed, null, 2)
    return highlightJson(formatted)
  } catch (error) {
    // 如果不是有效JSON，返回原始文本
    return escapeHtml(rawJson.value)
  }
})

// 在 HTML 文本节点中应用搜索高亮（跳过 HTML 标签）
const applySearchHighlight = (html: string): string => {
  if (!searchQuery.value || !html) return html
  // 将查询词转义为正则表达式安全字符串，再转义 HTML 特殊字符（因为内容已 HTML 编码）
  const regexEscaped = searchQuery.value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const htmlEncoded = regexEscaped
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  const regex = new RegExp(`(${htmlEncoded})`, 'gi')
  return html.replace(/(<[^>]+>)|([^<]+)/g, (match, tag, text) => {
    if (tag !== undefined) return tag
    return text.replace(regex, '<mark class="search-match">$1</mark>')
  })
}

// 全屏展示内容（格式化 + 搜索高亮）
const fullscreenDisplayJson = computed(() => {
  return applySearchHighlight(formattedJson.value)
})

// 全屏展示内容（原始 + 搜索高亮）
const fullscreenDisplayRaw = computed(() => {
  const base = escapeHtml(rawJson.value)
  return applySearchHighlight(base)
})

// 更新当前高亮项并滚动到视图
const updateCurrentHighlight = () => {
  if (!fullscreenContentRef.value) return
  const marks = fullscreenContentRef.value.querySelectorAll<HTMLElement>('.search-match')
  marks.forEach((mark, index) => {
    mark.classList.toggle('search-match-current', index === currentMatchIndex.value)
  })
  const current = marks[currentMatchIndex.value]
  if (current) {
    current.scrollIntoView({ behavior: 'auto', block: 'center' })
  }
}

// 搜索输入变化后更新匹配数
const updateSearchMatches = async () => {
  await nextTick()
  if (!fullscreenContentRef.value) {
    totalMatches.value = 0
    return
  }
  const marks = fullscreenContentRef.value.querySelectorAll<HTMLElement>('.search-match')
  totalMatches.value = marks.length
  if (currentMatchIndex.value >= marks.length) {
    currentMatchIndex.value = 0
  }
  updateCurrentHighlight()
}

const handleSearchEnter = (e: KeyboardEvent) => {
  if (e.shiftKey) {
    prevMatch()
  } else {
    nextMatch()
  }
}

const nextMatch = () => {
  if (totalMatches.value === 0) return
  currentMatchIndex.value = (currentMatchIndex.value + 1) % totalMatches.value
  updateCurrentHighlight()
}

const prevMatch = () => {
  if (totalMatches.value === 0) return
  currentMatchIndex.value = (currentMatchIndex.value - 1 + totalMatches.value) % totalMatches.value
  updateCurrentHighlight()
}

const clearSearch = () => {
  searchQuery.value = ''
  totalMatches.value = 0
  currentMatchIndex.value = 0
}

// 切换视图
const toggleView = () => {
  isFormatted.value = !isFormatted.value
}

// 复制到剪贴板
const copyToClipboard = async () => {
  const manualCopyTarget = fullscreenVisible.value
    ? fullscreenContentRef.value
    : viewerRef.value?.querySelector<HTMLElement>('.json-raw textarea, .json-formatted pre')
  const copyResult = await copyTextToClipboard(rawJson.value, { manualCopyTarget })

  if (copyResult === 'copied') {
    ElMessage.success('已复制到剪贴板')
  } else if (copyResult === 'selected') {
    ElMessage.info('内容已选中，请按 Ctrl/Cmd+C 复制')
  } else {
    ElMessage.error('复制失败，请手动复制')
  }
}

// 下载JSON文件
const downloadJson = () => {
  const blob = new Blob([rawJson.value], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = buildJsonViewerFileName(props.title || 'JSON 数据')
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
  ElMessage.success('文件已下载')
}

// 处理输入事件
const handleInput = (value: string) => {
  if (!props.readonly) {
    emit('update:data', value)
  }
}

// 全屏相关方法
const openFullscreen = () => {
  fullscreenVisible.value = true
  nextTick(() => {
    searchInputRef.value?.focus()
  })
}

const closeFullscreen = () => {
  fullscreenVisible.value = false
}

// 关闭全屏时清空搜索
watch(fullscreenVisible, (visible) => {
  if (!visible) {
    clearSearch()
  }
})

// 搜索词或显示模式变化时重新计算匹配
watch([searchQuery, isFormatted], () => {
  if (fullscreenVisible.value) {
    currentMatchIndex.value = 0
    updateSearchMatches()
  }
})

// 监听数据变化，自动检测是否为JSON
watch(() => props.data, (newData) => {
  if (props.autoFormat && newData) {
    try {
      if (typeof newData === 'string') {
        JSON.parse(newData)
      }
      isFormatted.value = true
    } catch (error) {
      isFormatted.value = false
    }
  }
}, { immediate: true })
</script>

<style scoped>
.json-viewer {
  border: 1px solid var(--np-border, var(--el-border-color));
  border-radius: var(--np-radius, 8px);
  overflow: hidden;
  background: var(--np-surface, #fffffc);
  box-shadow: var(--np-shadow-xs, 0 1px 2px rgba(16, 32, 51, 0.04));
}

.json-viewer-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 7px 10px;
  background-color: var(--np-surface-soft, var(--el-fill-color-light));
  border-bottom: 1px solid var(--np-border, var(--el-border-color));
}

.json-viewer-title {
  font-weight: 760;
  color: var(--np-text, var(--el-text-color-primary));
  font-size: 13px;
}

.json-viewer-actions {
  display: flex;
  gap: 6px;
}

/* 按钮样式 - 符合主页面风格 */
.action-btn {
  background: #ffffff !important;
  border: 1px solid var(--np-border, #e5e7eb) !important;
  color: var(--np-text-muted, #374151) !important;
  font-size: 12px !important;
  padding: 4px 8px !important;
  border-radius: 6px !important;
  transition:
    color var(--np-duration-ui, 160ms) ease,
    background-color var(--np-duration-ui, 160ms) ease,
    border-color var(--np-duration-ui, 160ms) ease,
    transform var(--np-duration-press, 120ms) var(--np-ease-out, cubic-bezier(0.23, 1, 0.32, 1)) !important;
}

.action-btn:hover {
  background: var(--np-accent-soft, #e8f7f8) !important;
  border-color: var(--np-border-strong, #b8cbd2) !important;
  color: var(--np-accent-strong, #075e6a) !important;
}

.action-btn.primary {
  background: var(--np-primary, #2563eb) !important;
  border-color: var(--np-primary, #2563eb) !important;
  color: #fff !important;
}

.action-btn.primary:hover {
  background: var(--np-primary-strong, #1d4ed8) !important;
  border-color: var(--np-primary-strong, #1d4ed8) !important;
}

.json-viewer-content {
  position: relative;
}

.json-formatted {
  padding: 12px;
  background:
    linear-gradient(90deg, rgba(13, 122, 134, 0.06) 0 3px, transparent 3px),
    var(--np-code-panel, var(--el-bg-color));
  overflow: auto;
  max-height: 500px;
}

.json-formatted pre {
  margin: 0;
  font-family: 'SFMono-Regular', 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
  line-height: 1.56;
  white-space: pre-wrap;
  word-wrap: break-word;
}

.json-raw {
  padding: 0;
}

.json-textarea {
  border: none;
}

.json-textarea :deep(.el-textarea__inner) {
  border: none;
  border-radius: 0;
  font-family: 'SFMono-Regular', 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 13px;
  line-height: 1.65;
  background-color: var(--np-code-panel, var(--el-bg-color));
  color: var(--np-text, var(--el-text-color-primary));
  resize: none;
}

/* JSON语法高亮样式 */
.json-formatted :deep(.json-key) {
  color: #b93854;
  font-weight: 720;
}

.json-formatted :deep(.json-string) {
  color: #0f6b7e;
}

.json-formatted :deep(.json-number) {
  color: #2563eb;
}

.json-formatted :deep(.json-boolean) {
  color: #b7791f;
  font-weight: 720;
}

.json-formatted :deep(.json-null) {
  color: #7c3aed;
  font-weight: 720;
}

/* 全屏相关样式 */
.fullscreen-dialog {
  z-index: 3000 !important;
}

.fullscreen-dialog:deep(.el-dialog),
:deep(.el-dialog.fullscreen-dialog) {
  height: 92vh;
  max-width: 95vw;
  max-height: 92vh;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

.fullscreen-dialog :deep(.el-dialog) {
  max-width: 95vw;
  max-height: 92vh;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

.fullscreen-dialog :deep(.el-dialog__header) {
  background: linear-gradient(180deg, #fff, var(--np-surface-soft, #f7fafb));
  border-bottom: 1px solid var(--np-border, #e5e7eb);
  padding: 16px 20px;
  flex-shrink: 0;
}

.fullscreen-dialog :deep(.el-dialog__body) {
  flex: 1;
  padding: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.fullscreen-dialog :deep(.el-dialog__footer) {
  background: var(--np-surface-soft, #f7fafb);
  border-top: 1px solid var(--np-border, #e5e7eb);
  padding: 16px 20px;
  flex-shrink: 0;
}

:global(.el-dialog.fullscreen-dialog) {
  height: 92vh;
  max-width: 95vw;
  max-height: 92vh;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

:global(.el-dialog.fullscreen-dialog .el-dialog__header),
:global(.el-dialog.fullscreen-dialog .el-dialog__footer) {
  flex-shrink: 0;
}

:global(.el-dialog.fullscreen-dialog .el-dialog__body) {
  flex: 1 1 auto;
  min-height: 0;
  padding: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* 搜索栏 */
.fullscreen-search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: var(--np-surface-soft, #f7fafb);
  border-bottom: 1px solid var(--np-border, #e5e7eb);
  flex-shrink: 0;
}

.search-input-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  background: #fff;
  border: 1px solid var(--np-border, #d1d5db);
  border-radius: 6px;
  padding: 0 10px;
  height: 32px;
  gap: 6px;
  transition: border-color 0.2s;
}

.search-input-wrap:focus-within {
  border-color: var(--np-accent, #0d7a86);
  box-shadow: 0 0 0 3px rgba(13, 122, 134, 0.12);
}

.search-icon {
  color: #9ca3af;
  font-size: 14px;
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  border: none;
  outline: none;
  font-size: 13px;
  color: #374151;
  background: transparent;
  min-width: 0;
}

.search-input::placeholder {
  color: #9ca3af;
}

.search-count-badge {
  flex-shrink: 0;
  font-size: 12px;
  color: #6b7280;
  white-space: nowrap;
  padding: 2px 6px;
  background: #f3f4f6;
  border-radius: 4px;
}

.search-count-badge.no-match {
  color: #ef4444;
  background: #fef2f2;
}

.search-clear-btn {
  flex-shrink: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  color: #9ca3af;
  font-size: 13px;
  padding: 0;
  line-height: 1;
  display: flex;
  align-items: center;
}

.search-clear-btn:hover {
  color: #374151;
}

.search-nav-btns {
  display: flex;
  gap: 2px;
}

.nav-btn {
  width: 28px;
  height: 28px;
  border: 1px solid #d1d5db;
  background: #fff;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #374151;
  transition:
    color var(--np-duration-ui, 160ms) ease,
    background-color var(--np-duration-ui, 160ms) ease,
    border-color var(--np-duration-ui, 160ms) ease,
    transform var(--np-duration-press, 120ms) var(--np-ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}

.nav-btn:hover {
  background: #f3f4f6;
  border-color: #9ca3af;
}

.nav-btn:active {
  background: #e5e7eb;
  transform: scale(0.97);
}

.fullscreen-content {
  flex: 1;
  overflow: auto;
  background: var(--np-surface, #fffffc);
}

.json-formatted-fullscreen {
  padding: 20px;
  background-color: var(--np-code-panel, #f9fbfb);
  min-height: 100%;
}

.json-formatted-fullscreen pre {
  margin: 0;
  font-family: 'SFMono-Regular', 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-wrap: break-word;
  color: var(--np-text, #102033);
}

/* 全屏模式的JSON语法高亮样式 */
.json-formatted-fullscreen :deep(.json-key) {
  color: #b93854;
  font-weight: 720;
}

.json-formatted-fullscreen :deep(.json-string) {
  color: #0f6b7e;
}

.json-formatted-fullscreen :deep(.json-number) {
  color: #2563eb;
}

.json-formatted-fullscreen :deep(.json-boolean) {
  color: #b7791f;
  font-weight: 720;
}

.json-formatted-fullscreen :deep(.json-null) {
  color: #7c3aed;
  font-weight: 720;
}

/* 搜索匹配高亮 */
.json-formatted-fullscreen :deep(mark.search-match) {
  background-color: #fef08a;
  color: inherit;
  border-radius: 2px;
  padding: 0 1px;
}

.json-formatted-fullscreen :deep(mark.search-match-current) {
  background-color: #f97316;
  color: #fff;
  border-radius: 2px;
  padding: 0 1px;
}

.fullscreen-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 0;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .json-viewer-header {
    flex-direction: column;
    gap: 8px;
    align-items: flex-start;
  }
  
  .json-viewer-actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
