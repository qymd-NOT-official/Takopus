<script setup lang="ts">
import { computed } from 'vue'
import { useDelegate } from './useDelegate'

const { plan, flower } = useDelegate()
const forecast = computed(() => {
  const f = flower.value
  const runs = plan.value?.estimatedEventRuns
  if (!plan.value?.harvest || !f || f.upcoming || !f.sample || typeof runs !== 'number' || runs < 1
    || (f.current != null && f.current >= f.target)) return null
  return { ...f.sample, count: runs, gain: Math.round(f.sample.average * runs) }
})
</script>

<template>
  <div v-if="forecast" class="estimate">
    <strong>跑满 {{ forecast.count }} 圈约得 {{ forecast.gain.toLocaleString() }} 玉</strong>
    <small>{{ forecast.prior ? '上期' : '本期' }}同难度 {{ forecast.runs }} 圈 · 场均 {{ Math.round(forecast.average).toLocaleString() }} 玉</small>
  </div>
</template>

<style scoped>
.estimate { display:flex; align-items:baseline; gap:2px 12px; flex-wrap:wrap; color:var(--accent) }
</style>
