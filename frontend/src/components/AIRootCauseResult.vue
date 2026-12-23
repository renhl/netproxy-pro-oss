<template>
  <section class="root-cause-result" aria-label="根因分析报告">
    <header><el-tag :type="data.source === 'ai' ? 'success' : 'warning'">{{ data.source === 'ai' ? '模型分析' : '模型未完成 · 非分析结论' }}</el-tag><h3>{{ text(data.summary) }}</h3><p v-if="data.provider">{{ data.provider.name }} · {{ data.provider.model }}</p></header>
    <el-alert v-if="data.provider_error" :title="text(data.provider_error)" type="warning" :closable="false" />
    <dl><div v-if="data.extensions?.plan"><dt>分析方案</dt><dd>{{ data.extensions.plan.name }} · v{{ data.extensions.plan.revision }} <small>使用固定配置版本，未继承永久授权</small></dd></div><div><dt>分析技能</dt><dd>{{ data.extensions?.skill?.name || '基础根因分析' }} <small v-if="data.extensions?.skill">v{{ data.extensions.skill.revision }} · {{ data.extensions.skill_applied ? '已提交模型' : '未完成模型分析' }}</small></dd></div><div><dt>根因结论</dt><dd>{{ text(data.root_cause) }}</dd></div><div><dt>状态与置信度</dt><dd>{{ data.status }} · {{ data.confidence }} <small>置信度不是修复或复现通过的证明</small></dd></div></dl>
    <section v-for="item in sections" :key="item.key"><h4>{{ item.label }}</h4><ul v-if="Array.isArray(data[item.key])"><li v-for="(entry,index) in data[item.key]" :key="index">{{ text(entry) }}</li></ul><p v-else>{{ text(data[item.key]) || '未提供' }}</p></section>
    <details><summary>实际取证记录（{{ data.extensions?.evidence?.length || 0 }} 次）</summary><JsonViewer :data="data.extensions || {}" :rows="6" /></details>
    <el-alert title="仅生成分析报告" :description="data.extensions?.post_actions || '未运行修复、写入业务数据或创建外部工单。'" type="info" :closable="false" />
    <details><summary>完整结构化结果</summary><JsonViewer :data="data" :rows="10" /></details>
  </section>
</template>
<script setup lang="ts">
import JsonViewer from './JsonViewer.vue'
defineProps<{ data: Record<string, any> }>()
const text = (value: any) => typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value)
const sections = [{key:'evidence_summary',label:'证据摘要'}, {key:'code_locations',label:'代码位置（请对照证据核查）'}, {key:'missing_evidence',label:'缺失或未执行的取证'}, {key:'fix_suggestion',label:'最小修复建议'}, {key:'verification_plan',label:'验证与回归建议'}]
</script>
<style scoped>
.root-cause-result { display:grid; gap:16px; min-width:0; }.root-cause-result h3 { margin:12px 0; }.root-cause-result h4 { margin:0 0 8px; font-size:14px; }.root-cause-result p,.root-cause-result li,.root-cause-result dd { white-space:pre-wrap; overflow-wrap:anywhere; font-size:13px; line-height:1.8; }.root-cause-result dl { margin:0; display:grid; gap:12px; padding:16px; background:var(--np-surface-soft); border-radius:10px; }.root-cause-result dt,.root-cause-result small { color:var(--np-text-muted); font-size:12px; }.root-cause-result dd { margin:4px 0 0; }.root-cause-result summary { cursor:pointer; font-size:13px; }
</style>
