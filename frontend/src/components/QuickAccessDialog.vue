<template>
  <el-dialog
    :model-value="modelValue"
    title="快速访问"
    width="600px"
    class="quick-access-dialog"
    @update:model-value="emit('update:modelValue', $event)"
    @open="resetSearch"
    @opened="searchInput?.focus()"
  >
    <div class="quick-access-search">
      <el-icon><Search /></el-icon>
      <input
        ref="searchInput"
        v-model="query"
        aria-label="搜索功能或设置"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded="true"
        aria-controls="quick-access-results"
        :aria-activedescendant="filteredItems.length ? `quick-access-${filteredItems[activeIndex]?.key}` : undefined"
        placeholder="想做什么？搜索抓包、Mock、证书、AI…"
        @keydown="handleKeydown"
      />
      <kbd>ESC</kbd>
    </div>
    <div class="quick-access-caption" aria-live="polite">
      {{ query.trim() ? `${filteredItems.length} 个匹配入口` : '直接前往 · 不调用 AI，不执行数据操作' }}
    </div>
    <div id="quick-access-results" ref="resultsList" class="quick-access-results" role="listbox" aria-label="功能入口">
      <button
        v-for="(item, index) in filteredItems"
        :id="`quick-access-${item.key}`"
        :key="item.key"
        type="button"
        role="option"
        :aria-selected="index === activeIndex"
        class="quick-access-result"
        :class="{ 'is-highlighted': index === activeIndex }"
        @focus="activeIndex = index"
        @click="selectItem(item)"
      >
        <span class="quick-access-icon"><el-icon><component :is="item.icon" /></el-icon></span>
        <span class="quick-access-copy"><strong>{{ item.label }}</strong><small>{{ item.description }}</small></span>
        <el-icon class="quick-access-arrow"><Right /></el-icon>
      </button>
    </div>
    <div v-if="!filteredItems.length" class="quick-access-empty">
      <strong>没有找到相关功能</strong>
      <p>试试「代理」「回放」「环境」或清空搜索，查看全部入口。</p>
      <el-button @click="resetSearch">查看全部功能</el-button>
    </div>
    <template #footer>
      <div class="quick-access-footer"><span><kbd>↑</kbd> <kbd>↓</kbd> 选择</span><span><kbd>Enter</kbd> 打开</span><span><kbd>Esc</kbd> 关闭</span></div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Component } from 'vue'
import { Search, Right } from '@element-plus/icons-vue'

interface AccessItem {
  key: string
  label: string
  description: string
  path: string
  icon: Component
  keywords?: string
}

const props = defineProps<{ modelValue: boolean; items: AccessItem[] }>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  select: [item: AccessItem]
}>()
const query = ref('')
const activeIndex = ref(0)
const searchInput = ref<HTMLInputElement | null>(null)
const resultsList = ref<HTMLElement | null>(null)
const filteredItems = computed(() => {
  const tokens = query.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
  return props.items.filter(item => {
    const text = `${item.label} ${item.description} ${item.path} ${item.keywords || ''}`.toLocaleLowerCase()
    return tokens.every(token => text.includes(token))
  })
})
watch(filteredItems, () => { activeIndex.value = 0 })

const resetSearch = () => {
  query.value = ''
  activeIndex.value = 0
  void nextTick(() => searchInput.value?.focus())
}
const selectItem = (item: AccessItem) => {
  emit('update:modelValue', false)
  emit('select', item)
}
const handleKeydown = (event: KeyboardEvent) => {
  if (event.isComposing || !filteredItems.value.length) return
  const count = filteredItems.value.length
  if (event.key === 'Enter') {
    event.preventDefault()
    selectItem(filteredItems.value[activeIndex.value])
    return
  }
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  if (event.key === 'Home') activeIndex.value = 0
  else if (event.key === 'End') activeIndex.value = count - 1
  else activeIndex.value = (activeIndex.value + (event.key === 'ArrowDown' ? 1 : -1) + count) % count
  void nextTick(() => resultsList.value?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' }))
}
</script>

<style scoped>
.quick-access-search { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid var(--np-border-strong); border-radius: 10px; background: var(--np-surface-soft); color: var(--np-text-muted); }
.quick-access-search:focus-within { border-color: var(--np-primary); box-shadow: 0 0 0 3px var(--np-primary-soft); }
.quick-access-search input { flex: 1; min-width: 0; border: 0; outline: 0; color: var(--np-text); background: transparent; font: inherit; font-size: 14px; }
kbd { padding: 2px 5px; border: 1px solid var(--np-border); border-radius: 4px; background: var(--np-surface); color: var(--np-text-muted); font-size: 10px; }
.quick-access-caption { padding: 16px 4px 8px; color: var(--np-text-muted); font-size: 12px; }
.quick-access-results { display: grid; gap: 4px; max-height: min(420px, 48vh); overflow-y: auto; }
.quick-access-result { width: 100%; display: flex; align-items: center; gap: 12px; padding: 10px; border: 1px solid transparent; border-radius: 8px; background: transparent; text-align: left; color: var(--np-text); cursor: pointer; }
.quick-access-result:hover, .quick-access-result.is-highlighted { background: var(--np-primary-soft); border-color: #c8dbff; }
.quick-access-result:focus-visible { outline: 2px solid var(--np-primary); outline-offset: -2px; }
.quick-access-icon { width: 34px; height: 34px; display: grid; place-items: center; background: var(--np-surface); border: 1px solid var(--np-border); border-radius: 8px; color: var(--np-primary); flex-shrink: 0; }
.quick-access-copy { display: grid; gap: 3px; min-width: 0; }
.quick-access-copy strong { font-size: 13px; font-weight: 650; }
.quick-access-copy small { color: var(--np-text-muted); font-size: 12px; line-height: 1.5; }
.quick-access-arrow { margin-left: auto; flex-shrink: 0; color: var(--np-text-muted); }
.quick-access-empty { padding: 28px 12px; text-align: center; }
.quick-access-empty p { margin: 10px 0 18px; color: var(--np-text-muted); font-size: 13px; line-height: 1.6; }
.quick-access-footer { display: flex; gap: 16px; color: var(--np-text-muted); font-size: 12px; }
@media (max-width: 520px) { .quick-access-search { gap: 8px; padding: 10px; } .quick-access-search > kbd { display: none; } .quick-access-search input { font-size: 13px; } }
</style>
