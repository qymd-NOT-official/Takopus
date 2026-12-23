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
</script>

<template>
  <section v-if="result && lines" class="sheet receipt" aria-label="委托回报" role="status">
    <header>
      <h3>上次委托 · {{ runStatusLabel(result) }}</h3>
      <small>{{ result.report?.finished_at }}</small>
    </header>
    <p v-if="result.status === 'waiting'">这里只汇总已执行的部分，后续安排见今日时间表。</p>
    <p v-if="!result.report">暂时没有这次委托的详细记录。</p>
    <div v-for="(item, i) in lines.unfinished" :key="i" class="issue">{{ item.name }} · {{ item.status }}</div>
    <p v-if="lines.formation && returnLabel(lines.formation)" :class="{ issue: !['restored', 'kept', 'taken_over'].includes(lines.formation.status) }">
      {{ returnLabel(lines.formation) }}
    </p>
    <p v-if="lines.completed.length">已完成　{{ lines.completed.join('、') }}</p>
    <div v-if="lines.changes.length" class="changes">
      <span>资源净变化</span>
      <b v-for="row in lines.changes" :key="row.resource" :class="{ cost: row.delta < 0 }">
        {{ resourceLabel(row.resource) }} {{ signed(row.delta) }}
      </b>
    </div>
    <details v-if="lines.skipped.length">
      <summary>跳过 {{ lines.skipped.length }} 项</summary>
      <small v-for="(item, i) in lines.skipped" :key="i">{{ item.name }} · {{ item.status }}</small>
    </details>
    <details v-if="result.report?.steps?.length">
      <summary>查看逐项记录</summary>
      <small v-for="(row, i) in result.report.steps" :key="i">{{ row.name }}　{{ row.status }}</small>
    </details>
  </section>
</template>

<style scoped>
.receipt { grid-column:1/-1; display:grid; gap:6px }
header,.changes { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 16px }
header small { margin-left:auto }
p { margin:0 }
.changes b { color:var(--accent) }
.changes .cost,.issue { color:#91441b }
summary { cursor:pointer; color:var(--quiet) }
</style>
