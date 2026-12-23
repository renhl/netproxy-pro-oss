<template>
  <el-tabs v-model="tab" :before-leave="beforeLeave">
    <el-tab-pane label="接入与模型" name="connections" lazy><AIConnectionsManager ref="connections" :task-mode="taskMode" @use="emit('use', $event)" /></el-tab-pane>
    <el-tab-pane label="Skills 与 MCP" name="extensions" lazy><AIExtensionsManager ref="extensions" :initial-draft="initialTab === 'extensions' ? initialDraft : undefined" @analyze="analyze" /></el-tab-pane>
    <el-tab-pane label="分析方案" name="plans" lazy><AIExtensionsManager ref="plans" mode="plan" :initial-draft="initialTab === 'plans' ? initialDraft : undefined" @analyze="analyze" /></el-tab-pane>
  </el-tabs>
</template>
<script setup lang="ts">
import { ref } from 'vue'
import AIConnectionsManager from './AIConnectionsManager.vue'
import AIExtensionsManager from './AIExtensionsManager.vue'
import { useAIWorkbenchStore } from '@/stores/aiWorkbench'
import type { AIProviderConfig } from '@/utils/aiApi'
import type { AIExtension } from '@/utils/aiExtensions'
const props = defineProps<{ taskMode?: boolean; initialTab?: string; initialDraft?: any }>()
const emit = defineEmits<{ use: [provider: AIProviderConfig]; analyzed: [] }>()
const tab = ref(props.initialTab || 'connections')
const connections = ref<InstanceType<typeof AIConnectionsManager>>()
const extensions = ref<InstanceType<typeof AIExtensionsManager>>()
const plans = ref<InstanceType<typeof AIExtensionsManager>>()
const canClose = async () => await (tab.value === 'connections' ? connections.value?.canClose() : tab.value === 'plans' ? plans.value?.canClose() : extensions.value?.canClose()) ?? true
const beforeLeave = async () => canClose()
const analyze = (skill: AIExtension) => { useAIWorkbenchStore().open('root-cause', { ...(skill.kind === 'plan' ? { planId: skill.id } : { skillId: skill.id }), label: `${skill.name} · 基于审核证据分析` }); emit('analyzed') }
defineExpose({ canClose })
</script>
