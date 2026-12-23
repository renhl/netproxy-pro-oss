import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { AITask, AIContext } from '@/utils/aiWorkbench'

export const useAIWorkbenchStore = defineStore('ai-workbench', () => {
  const visible = ref(false)
  const busy = ref(false)
  const task = ref<AITask>('home')
  const context = ref<AIContext>({})
  const revision = ref(0)
  const open = (nextTask?: AITask, nextContext?: AIContext) => {
    if (busy.value) { visible.value = true; return false }
    if (nextTask) {
      task.value = nextTask
      // A task owns its input snapshot; live capture and page navigation cannot replace it.
      context.value = JSON.parse(JSON.stringify(nextContext || {}))
      revision.value++
    }
    visible.value = true
    return true
  }
  return { visible, busy, task, context, revision, open }
})
