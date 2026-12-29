<script setup lang="ts">
import type { SwordArchiveEntry } from '../types'
defineProps<{ entry: SwordArchiveEntry }>()
const stats = ['打击', '统率', '机动', '冲力', '侦察', '隐蔽', '必杀']
</script>

<template>
  <section class="vitals">
    <div class="bars">
      <label>生存 <b>{{ entry.survival ?? '—' }} / {{ entry.survival_max ?? '—' }}</b>
        <meter v-if="entry.survival != null && entry.survival_max" :value="entry.survival" :max="entry.survival_max" />
      </label>
      <label>记录气力 <b>{{ entry.fatigue ?? '—' }} / 100</b>
        <meter v-if="entry.fatigue != null" :value="entry.fatigue" max="100" />
      </label>
    </div>
    <div class="facts">
      <span>累计经验 <b>{{ entry.exp?.toLocaleString() ?? '—' }}</b></span>
      <span>乱舞 <b>Lv.{{ entry.tou_level ?? '—' }}</b></span>
      <span v-if="entry.ranbu_exp != null">习合值 <b>{{ entry.ranbu_exp.toLocaleString() }}</b></span>
      <span>显现 <b>{{ entry.kiwame_date || '—' }}</b></span>
    </div>
    <div v-if="stats.some(key => entry.stats?.[key] != null)" class="stats">
      <span v-for="key in stats" :key="key">{{ key }}<b>{{ entry.stats?.[key] ?? '—' }}</b></span>
    </div>
    <small>{{ entry.locked == null ? '保护状态未知' : entry.locked ? '已保护' : '未保护' }}</small>
  </section>
</template>

<style scoped>
.vitals { display:grid; gap:14px; font-size:13px; color:var(--ink-dim); font-variant-numeric:tabular-nums }
.bars { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px }
label { display:flex; flex-wrap:wrap; justify-content:space-between; gap:6px }
meter { appearance:none; width:100%; height:10px; border:1px solid var(--game-ink); background:var(--paper) }
meter::-webkit-meter-bar { background:transparent; border:none; border-radius:0 }
meter::-webkit-meter-optimum-value { background:#439770 }
label + label meter::-webkit-meter-optimum-value { background:#cc7795 }
.facts { display:flex; flex-wrap:wrap; gap:12px 24px }
b { color:var(--game-ink); font-size:15px }
.facts b { display:block; margin-top:4px }
.stats { display:grid; grid-template-columns:repeat(7,1fr); gap:1px; background:var(--paper-line); border:1px solid var(--paper-line) }
.stats span { text-align:center; padding:6px 0; background:var(--game-shell) }
.stats b { display:block; background:var(--game-paper); margin:6px 0 -6px; padding:7px 0; font-size:17px }
@media(max-width:520px) { .stats { grid-template-columns:repeat(4,1fr) } .stats span:last-child { grid-column:span 2 } }
</style>
