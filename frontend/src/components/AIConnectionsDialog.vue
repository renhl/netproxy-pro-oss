<template>
  <el-dialog :model-value="modelValue" title="AI 能力管理" width="min(980px, calc(100vw - 24px))" class="ai-connections-dialog" align-center :close-on-click-modal="false" :before-close="beforeClose" append-to-body destroy-on-close @update:model-value="value => { if (value) emit('update:modelValue', true) }">
    <AISettingsWorkspace ref="manager" task-mode :initial-tab="initialTab" :initial-draft="initialDraft" @use="use" @analyzed="emit('update:modelValue', false)" />
    <template #footer><el-button @click="close">返回原任务</el-button></template>
  </el-dialog>
</template>
<script setup lang="ts">
import { ref } from 'vue'
import AISettingsWorkspace from './AISettingsWorkspace.vue'
import type { AIProviderConfig } from '@/utils/aiApi'
defineProps<{ modelValue: boolean; initialTab?: string; initialDraft?: any }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; use: [provider: AIProviderConfig] }>()
const manager = ref<InstanceType<typeof AISettingsWorkspace>>()
const close = async () => { if (await manager.value?.canClose()) emit('update:modelValue', false) }
const beforeClose = async (done: () => void) => { if (await manager.value?.canClose()) { emit('update:modelValue', false); done() } }
const use = (provider: AIProviderConfig) => { emit('use', provider); emit('update:modelValue', false) }
</script>
<style>
.ai-connections-dialog .el-dialog__body { max-height: calc(100dvh - 190px); overflow: auto; padding: 18px; }
@media (max-width: 480px) { .ai-connections-dialog .el-dialog__body { padding: 12px; } }
</style>
