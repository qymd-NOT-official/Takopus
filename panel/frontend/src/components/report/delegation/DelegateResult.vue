<script setup lang="ts">
import { computed } from 'vue'
import { resourceLabel, runStatusLabel, signed } from '../reportModel'
import { resultLines, returnLabel } from './resultModel'
import { useDelegate } from './useDelegate'

const { host } = useDelegate()
const result = computed(() => {
  const row = host.lastResult.value
  return row && row.run_id === host.submitted.value ? row : null
})
const lines = computed(() => result.value && resultLines(result.value))
const returned = computed(() => lines.value?.formation && returnLabel(lines.value.formation))
const needsCheck = computed(() => !!returned.value && !['restored', 'kept', 'taken_over'].includes(lines.value?.formation?.status ?? ''))
</script>

<template>
  <section v-if="result && lines" class="sheet receipt" aria-label="委托回报" role="status">
    <header>
      <h3>上次委托</h3>
      <b class="stamp" :class="{ issue: lines.unfinished.length || needsCheck || ['failed', 'partial', 'watchdog', 'interrupted'].includes(result.status) }">{{ runStatusLabel(result) }}</b>
      <small>{{ result.report?.finished_at }}</small>
    </header>
    <p v-if="result.status === 'waiting'">这里只汇总已执行的部分，后续安排见今日时间表。</p>
    <p v-if="!result.report">暂时没有这次委托的详细记录。</p>
    <div v-if="lines.unfinished.length || needsCheck" class="attention issue">
      <b>还需留意</b>
      <div>
        <div v-for="(item, i) in lines.unfinished" :key="i">{{ item.name }} · {{ item.status || '结果未确认' }}</div>
        <p v-if="needsCheck">{{ returned }}</p>
      </div>
    </div>
    <p v-if="returned && !needsCheck">{{ returned }}</p>
    <div v-if="lines.highlights.length" class="highlights">
      <div v-for="(row, i) in lines.highlights" :key="i">
        <b>{{ row.name }}</b><span>{{ row.detail }}</span>
      </div>
    </div>
    <div v-if="lines.changes.length" class="changes">
      <span>资源净变化</span>
      <b v-for="row in lines.changes" :key="row.resource" :class="{ cost: row.delta < 0 }">
        {{ resourceLabel(row.resource) }} {{ signed(row.delta) }}
      </b>
    </div>
    <details v-if="result.report?.steps?.length">
      <summary>逐项记录
        <span>完成 {{ lines.completed.length }}</span>
        <span v-if="lines.skipped.length">跳过 {{ lines.skipped.length }}</span>
        <span v-if="lines.unfinished.length">未完成 {{ lines.unfinished.length }}</span>
      </summary>
      <small v-for="(row, i) in result.report.steps" :key="i">{{ row.name }}　{{ row.status || '结果未确认' }}</small>
    </details>
  </section>
</template>

<style scoped>
.receipt { grid-column:1/-1; display:grid; grid-template-columns:minmax(0,1fr); gap:10px; overflow-wrap:anywhere }
header,.changes { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 16px }
header { border-bottom:2px solid var(--accent); padding-bottom:8px }
.stamp { border:1px solid currentColor; color:var(--accent); padding:0 6px; font-size:13px }
.attention,.highlights>div { display:grid; grid-template-columns:7em minmax(0,1fr); gap:2px 14px; padding:4px 0 }
.attention { background:#fff3df; padding:8px 10px; border-left:3px solid currentColor }
.highlights b { color:var(--accent) }
.highlights>div+div { border-top:1px dotted var(--rule) }
.changes { background:var(--wash); padding:8px 10px }
header small { margin-left:auto }
p { margin:0 }
.changes b { color:var(--accent) }
.changes .cost,.issue { color:#91441b }
summary { cursor:pointer; color:var(--quiet) }
summary span { display:inline-block; margin-left:10px; font-size:13px }
details small { margin-top:5px }
@media (max-width: 600px) {
  .attention,.highlights>div { grid-template-columns:1fr }
  header small { width:100% }
}
</style>
