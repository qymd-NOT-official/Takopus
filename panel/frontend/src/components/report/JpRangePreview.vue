<script setup lang="ts">
import { ref } from 'vue'
import { api, type JpRange } from '../../api'

const team = ref(1), target = ref(0), opposing = ref('方阵')
const data = ref<JpRange>(), busy = ref(false), error = ref(false)
let generation = 0
async function load() {
  const id = ++generation
  busy.value = true
  error.value = false
  try {
    const result = await api.jpRange(team.value, target.value, opposing.value)
    if (generation === id) data.value = result
  } catch {
    if (generation === id) error.value = true
  } finally {
    if (generation === id) busy.value = false
  }
}
function toggle(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) load()
}
</script>

<template>
  <details class="range-preview" @toggle="toggle">
    <summary>远战试算 <small>日服 · 晴天屋外昼战</small></summary>
    <div class="controls">
      <label>我方 <select v-model="team" @change="load"><option v-for="n in 5" :key="n" :value="n">部队{{ n }}</option></select></label>
      <template v-if="data">
        <label>无甲敌刀 <select v-model="target" @change="load">
          <option v-for="([lv, guard], i) in data.targets" :key="i" :value="i">{{ data.enemies?.[i]?.name }} {{ lv }} 级 · 统率 {{ guard }}</option>
        </select></label>
        <label>敌阵 <select v-model="opposing" @change="load">
          <option v-for="f in data.formations" :key="f">{{ f }}</option>
        </select></label>
      </template>
      <button type="button" class="secondary" :disabled="busy" @click="load">刷新记录</button>
    </div>
    <p v-if="busy" role="status">正在试算…</p>
    <p v-else-if="error" role="alert">暂时读不到编队，请稍后刷新。</p>
    <template v-else-if="data">
      <small v-if="data.observed_at">编队记录于 {{ new Date(data.observed_at * 1000).toLocaleString() }}</small>
      <p v-if="!data.members.length">还没有这支部队的记录。日服连接后打开「结成」，再刷新记录。</p>
      <template v-else>
        <p>按所选敌情比较我方阵形。每格为命中一发的普通伤害，不计剩余生存。会心翻倍仅为推测。</p>
        <article v-for="m in data.members" :key="m.position">
          <strong>{{ m.position }} · {{ m.name }} <span v-if="m.level">{{ m.level }} 级</span></strong>
          <small>{{ m.shots.join('、') }}</small>
          <small v-if="m.reason">{{ m.reason }}</small>
          <div v-else class="bands">
            <div v-for="f in data.formations" :key="f">
              <span>{{ f }}</span>
              <template v-for="e in m.estimates.filter(x => x.formation === f)" :key="e.formation">
                <b>{{ e.normal[0] }}～{{ e.normal[1] }}</b>
                <small>若翻倍 ≤{{ e.double_ceiling }}</small>
              </template>
              <small v-if="!m.estimates.some(x => x.formation === f)">暂不估算</small>
            </div>
          </div>
        </article>
      </template>
    </template>
  </details>
</template>

<style scoped>
.range-preview { padding: 14px 16px; border: 1px solid var(--paper-line); background: var(--paper-card); margin-bottom: 14px; }
summary { cursor: pointer; font-weight: 700; }
small, p { font-size: 12px; color: var(--ink-dim); font-weight: 400; line-height: 1.65; }
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 14px 0; }
select { background: var(--paper); color: inherit; border: 1px solid var(--paper-line); padding: 5px; }
article { padding: 10px 0; border-top: 1px dashed var(--paper-line); }
article > small, summary small { margin-left: 8px; }
.bands { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(95px, 100%), 1fr)); gap: 3px; margin-top: 8px; }
.bands div { text-align: center; background: var(--paper); padding: 6px 0; }
b { display: block; font-size: 17px; font-variant-numeric: tabular-nums; }
.bands span { display: block; font-size: 13px; }
</style>
