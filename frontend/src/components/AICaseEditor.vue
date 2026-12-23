<template>
  <el-dialog :model-value="modelValue" title="审核并编辑用例草稿" width="min(700px, calc(100vw - 24px))" append-to-body :close-on-click-modal="false" @update:model-value="emit('update:modelValue', $event)">
    <div class="case-editor-content"><p>仅修改这份待保存草稿，不会重新发送给模型。可在这里补齐被脱敏的测试凭据；请勿填写生产环境密钥。</p>
      <el-form label-position="top">
        <el-form-item label="用例名称"><el-input v-model="draft.name" /></el-form-item>
        <el-form-item label="请求方法与完整 URL"><div class="case-editor-url"><el-select v-model="draft.method" aria-label="草稿请求方法"><el-option v-for="method in methods" :key="method" :label="method" :value="method" /></el-select><el-input v-model="draft.url" aria-label="草稿请求 URL" placeholder="https://test.example.com/api/users" /></div></el-form-item>
        <el-form-item label="请求头（JSON 对象）"><el-input v-model="headers" type="textarea" :rows="3" spellcheck="false" /></el-form-item>
        <el-form-item label="请求正文"><el-input v-model="draft.request_body" type="textarea" :rows="3" spellcheck="false" /></el-form-item>
        <el-form-item label="断言（JSON 数组）"><el-input v-model="assertions" type="textarea" :rows="3" spellcheck="false" /></el-form-item>
        <el-form-item label="期望结果（JSON 对象）"><el-input v-model="expected" type="textarea" :rows="3" spellcheck="false" /></el-form-item>
      </el-form><el-alert v-if="error" :title="error" type="error" :closable="false" />
    </div>
    <template #footer><el-button @click="emit('update:modelValue', false)">放弃修改</el-button><el-button type="primary" @click="apply">更新草稿（不入库）</el-button></template>
  </el-dialog>
</template>
<script setup lang="ts">
import { ref, watch } from 'vue'
const props = defineProps<{ modelValue: boolean; data: Record<string, any> }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; apply: [data: Record<string, any>] }>()
const draft = ref<Record<string, any>>({})
const headers = ref('{}'); const assertions = ref('[]'); const expected = ref('{}'); const error = ref('')
const methods = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']
watch(() => props.modelValue, visible => {
  if (!visible) return
  draft.value = JSON.parse(JSON.stringify(props.data))
  draft.value.method ||= 'GET'
  headers.value = JSON.stringify(draft.value.headers || {}, null, 2)
  assertions.value = JSON.stringify(draft.value.assertions || [], null, 2)
  expected.value = JSON.stringify(draft.value.expected || {}, null, 2)
  error.value = ''
}, { immediate: true })
const object = (text: string, label: string) => {
  const value = JSON.parse(text || '{}')
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`${label}必须是 JSON 对象`)
  return value
}
const apply = () => {
  try {
    if (!String(draft.value.name || '').trim()) throw new Error('请填写用例名称')
    if (!/^https?:\/\//i.test(String(draft.value.url || '').trim())) throw new Error('请填写包含 http:// 或 https:// 的完整 URL')
    const checks = JSON.parse(assertions.value || '[]')
    if (!Array.isArray(checks)) throw new Error('断言必须是 JSON 数组')
    emit('apply', { ...draft.value, url: draft.value.url.trim(), headers: object(headers.value, '请求头'), assertions: checks, expected: object(expected.value, '期望结果') })
    emit('update:modelValue', false)
  } catch (err: any) { error.value = err?.message || 'JSON 格式无效，请检查后重试' }
}
</script>
<style scoped>
.case-editor-content { max-height: 66vh; overflow-y: auto; padding: 0 4px; }
.case-editor-content > p { margin: 0 0 16px; color: var(--np-text-muted); font-size: 12px; line-height: 1.7; }
.case-editor-url { display: flex; gap: 8px; width: 100%; }
.case-editor-url .el-select { flex: 0 0 108px; }
</style>
