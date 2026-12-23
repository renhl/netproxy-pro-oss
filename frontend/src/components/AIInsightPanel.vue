<template>
  <section class="ai-insight" data-testid="ai-insight-panel">
    <header class="ai-insight__header">
      <div class="ai-insight__headline">
        <span class="ai-insight__eyebrow">分析结论</span>
        <h3>{{ insight.summary }}</h3>
        <p>{{ insight.providerText }}</p>
      </div>
      <el-tag :type="sourceTagType" effect="plain">
        {{ insight.sourceLabel }}
      </el-tag>
    </header>

    <el-alert
      v-if="insight.providerError"
      :title="insight.providerError"
      :description="providerErrorHint"
      type="warning"
      show-icon
      :closable="false"
    />

    <div v-if="insight.providerDiagnostics.length" class="ai-insight__diagnostics">
      <div v-for="(item, index) in insight.providerDiagnostics" :key="index" class="ai-insight__diagnostic">
        <strong>{{ item.code || 'provider_hint' }}</strong>
        <span>{{ item.message || item.detail || '请检查服务商配置后重试' }}</span>
      </div>
    </div>

    <dl v-if="insight.metrics.length" class="ai-insight__metrics" aria-label="AI 分析指标">
      <div
        v-for="metric in insight.metrics"
        :key="metric.label"
        class="ai-insight__metric"
        :class="`is-${metric.tone}`"
      >
        <dt>{{ metric.label }}</dt>
        <dd>{{ metric.value }}</dd>
      </div>
    </dl>

    <section v-if="insight.findings.length" class="ai-insight__section">
      <div class="ai-insight__section-heading">
        <h4>关键发现</h4>
        <span>{{ insight.findings.length }} 项</span>
      </div>
      <div class="ai-insight__findings">
        <article v-for="(finding, index) in insight.findings" :key="`${finding.group}-${index}`" class="ai-insight__finding">
          <div class="ai-insight__finding-title">
            <span>{{ finding.group }}</span>
            <strong>{{ finding.title }}</strong>
            <small v-if="finding.confidence !== null">置信度 {{ Math.round(finding.confidence * 100) }}%</small>
          </div>
          <p v-if="finding.detail">{{ finding.detail }}</p>
          <dl v-if="finding.evidence || finding.suggestion" class="ai-insight__finding-meta">
            <div v-if="finding.evidence">
              <dt>证据</dt>
              <dd>{{ finding.evidence }}</dd>
            </div>
            <div v-if="finding.suggestion">
              <dt>建议</dt>
              <dd>{{ finding.suggestion }}</dd>
            </div>
          </dl>
        </article>
      </div>
    </section>

    <section v-if="insight.recommendations.length" class="ai-insight__section">
      <div class="ai-insight__section-heading">
        <h4>下一步建议</h4>
      </div>
      <ol class="ai-insight__recommendations">
        <li v-for="(item, index) in insight.recommendations" :key="`${item}-${index}`">{{ item }}</li>
      </ol>
    </section>

    <section v-if="insight.cases.length" class="ai-insight__section">
      <div class="ai-insight__section-heading">
        <h4>{{ casesTitle }}</h4>
        <span>{{ insight.cases.length }} 条</span>
      </div>
      <div class="ai-insight__table">
        <el-table :data="insight.cases" border max-height="260" empty-text="暂无 AI 用例">
          <el-table-column v-if="selectableCases" label="选择" width="64"><template #default="scope"><el-checkbox :model-value="selectedCaseIndexes.includes(scope.$index)" :disabled="selectionDisabled" :aria-label="`选择建议用例：${scope.row.name || scope.$index + 1}`" @update:model-value="toggleCase(scope.$index, Boolean($event))" /></template></el-table-column>
          <el-table-column prop="id" label="ID" width="90" />
          <el-table-column prop="name" label="用例名" min-width="180" show-overflow-tooltip />
          <el-table-column prop="category" label="类型" width="120" />
          <el-table-column prop="priority" label="优先级" width="90" />
          <el-table-column label="断言" min-width="240">
            <template #default="scope">
              <span>{{ formatAssertions(scope.row.assertions ?? scope.row.expected) }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="selectableCases" label="审核" width="76" fixed="right"><template #default="scope"><el-button size="small" text :disabled="selectionDisabled" @click="emit('edit-case', scope.$index)">编辑</el-button></template></el-table-column>
        </el-table>
      </div>
    </section>

    <div v-if="isEmpty" class="ai-insight__empty">
      当前结果没有可展示的发现或用例。请补充分析数据后重试，或展开技术详情检查服务商响应。
    </div>

    <el-collapse v-model="openSections" class="ai-insight__technical">
      <el-collapse-item name="raw">
        <template #title>
          <span class="ai-insight__technical-title">技术详情（原始结果）</span>
        </template>
        <JsonViewer v-if="rawIsOpen" :data="data" title="AI 原始结果" :rows="14" />
      </el-collapse-item>
    </el-collapse>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import JsonViewer from '@/components/JsonViewer.vue'
import type { AIInsight } from '@/utils/aiInsight'

const props = withDefaults(defineProps<{
  data: Record<string, any>
  insight: AIInsight
  providerErrorHint?: string
  casesTitle?: string
  selectableCases?: boolean
  selectionDisabled?: boolean
  selectedCaseIndexes?: number[]
}>(), {
  providerErrorHint: '',
  casesTitle: '建议测试用例',
  selectedCaseIndexes: () => [],
})

const emit = defineEmits<{ 'update:selectedCaseIndexes': [indexes: number[]]; 'edit-case': [index: number] }>()
const toggleCase = (index: number, selected: boolean) => {
  const indexes = new Set(props.selectedCaseIndexes)
  if (selected) indexes.add(index); else indexes.delete(index)
  emit('update:selectedCaseIndexes', [...indexes].sort((a, b) => a - b))
}
const openSections = ref<string[]>([])
const insight = computed(() => props.insight)
const rawIsOpen = computed(() => openSections.value.includes('raw'))
const isEmpty = computed(() => (
  !insight.value.metrics.length
  && !insight.value.findings.length
  && !insight.value.recommendations.length
  && !insight.value.cases.length
))
const sourceTagType = computed(() => insight.value.source === 'ai' ? 'success' : insight.value.source === 'local_rule' ? 'info' : 'warning')

watch(() => props.data, () => {
  openSections.value = []
})

const summarizeAssertion = (value: unknown): string => {
  if (value === null || value === undefined) return '-'
  if (typeof value !== 'object') return String(value)
  if (Array.isArray(value)) return value.slice(0, 4).map(summarizeAssertion).join('、')
  return Object.entries(value as Record<string, unknown>)
    .slice(0, 4)
    .map(([key, item]) => `${key}: ${typeof item === 'object' && item !== null ? '[结构]' : String(item)}`)
    .join('，')
}

const formatAssertions = (assertions: unknown): string => {
  if (!assertions) return '-'
  const summary = summarizeAssertion(assertions)
  return summary.length > 180 ? `${summary.slice(0, 177)}…` : summary
}
</script>

<style scoped>
.ai-insight {
  display: flex;
  flex-direction: column;
  gap: 18px;
  color: #0f172a;
}

.ai-insight__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid #e2e8f0;
}

.ai-insight__headline {
  min-width: 0;
}

.ai-insight__eyebrow {
  display: block;
  margin-bottom: 5px;
  color: #0f6b7e;
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.ai-insight__headline h3,
.ai-insight__section-heading h4 {
  margin: 0;
  color: #0f172a;
}

.ai-insight__headline h3 {
  font-size: 18px;
  line-height: 1.4;
}

.ai-insight__headline p {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.ai-insight__diagnostics {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border-left: 3px solid #f59e0b;
  background: #fffbeb;
}

.ai-insight__diagnostic {
  display: grid;
  grid-template-columns: minmax(120px, 160px) minmax(0, 1fr);
  gap: 10px;
  color: #92400e;
  font-size: 12px;
  line-height: 1.5;
}

.ai-insight__diagnostic span {
  overflow-wrap: anywhere;
}

.ai-insight__metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  border-block: 1px solid #e2e8f0;
}

.ai-insight__metric {
  padding: 11px 14px;
  border-left: 3px solid #94a3b8;
}

.ai-insight__metric.is-success { border-left-color: #10b981; }
.ai-insight__metric.is-warning { border-left-color: #f59e0b; }
.ai-insight__metric.is-danger { border-left-color: #ef4444; }
.ai-insight__metric.is-info { border-left-color: #0f6b7e; }

.ai-insight__metric dt {
  color: #64748b;
  font-size: 11px;
}

.ai-insight__metric dd {
  margin: 3px 0 0;
  font-size: 17px;
  font-weight: 750;
}

.ai-insight__section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ai-insight__section-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.ai-insight__section-heading h4 {
  font-size: 14px;
}

.ai-insight__section-heading span {
  color: #94a3b8;
  font-size: 12px;
}

.ai-insight__findings {
  border-top: 1px solid #e2e8f0;
}

.ai-insight__finding {
  padding: 12px 2px 12px 14px;
  border-bottom: 1px solid #e2e8f0;
  border-left: 3px solid #cbd5e1;
}

.ai-insight__finding-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.ai-insight__finding-title > span {
  flex: 0 0 auto;
  color: #0f6b7e;
  font-size: 11px;
  font-weight: 700;
}

.ai-insight__finding-title strong {
  min-width: 0;
  font-size: 13px;
  overflow-wrap: anywhere;
}

.ai-insight__finding-title small {
  margin-left: auto;
  color: #64748b;
  white-space: nowrap;
}

.ai-insight__finding > p {
  margin: 7px 0 0;
  color: #475569;
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.ai-insight__finding-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 9px 0 0;
}

.ai-insight__finding-meta > div {
  min-width: 0;
}

.ai-insight__finding-meta dt {
  color: #94a3b8;
  font-size: 11px;
  font-weight: 700;
}

.ai-insight__finding-meta dd {
  margin: 3px 0 0;
  color: #475569;
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.ai-insight__recommendations {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 24px;
  color: #334155;
  font-size: 13px;
  line-height: 1.55;
}

.ai-insight__table {
  max-width: 100%;
  overflow-x: auto;
}

.ai-insight__empty {
  padding: 14px 0;
  border-block: 1px solid #e2e8f0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
}

.ai-insight__technical {
  border-top: 1px solid #e2e8f0;
}

.ai-insight__technical-title {
  color: #475569;
  font-size: 13px;
  font-weight: 650;
}

@media (max-width: 768px) {
  .ai-insight__metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .ai-insight__finding-meta {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 480px) {
  .ai-insight__header {
    align-items: stretch;
    flex-direction: column;
    gap: 10px;
  }

  .ai-insight__header :deep(.el-tag) {
    align-self: flex-start;
  }

  .ai-insight__metrics {
    grid-template-columns: 1fr;
  }

  .ai-insight__diagnostic {
    grid-template-columns: 1fr;
    gap: 2px;
  }

  .ai-insight__finding-title {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .ai-insight__finding-title small {
    width: 100%;
    margin-left: 0;
  }
}
</style>
