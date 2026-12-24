<script setup lang="ts">
import { computed } from 'vue'
import type { EventBriefingCandidate } from '../../types'

const props = defineProps<{ members: EventBriefingCandidate[] }>()
const order = computed(() => {
  if (props.members.some(m => !m.combat)) return ''
  return [...props.members].sort((a, b) => b.combat!.speed - a.combat!.speed).map(m => m.name).join(' → ')
})
</script>

<template>
  <details class="combat-estimate">
    <summary>看队内战力试算</summary>
    <p v-if="order"><strong>预计白刃战顺序</strong>　{{ order }}</p>
    <p v-else>部分成员资料不全，暂不排出手顺序。</p>
    <p>按昼战、刀帐面板和候选气力比较，同速按站位。未另加装备、阵形和特殊技能效果。</p>
    <ul>
      <li v-for="(m, i) in members" :key="i">
        <strong>{{ m.name }}</strong>
        <template v-if="m.combat">
          <span>机动 {{ m.combat.speed }}</span>
          <span>统率 {{ m.combat.guard }}</span>
          <span>打击 {{ m.combat.old_strike ?? '—' }} / {{ m.combat.new_strike }}</span>
          <span>单击倍率 {{ m.combat.damage_pct }}%</span>
        </template>
        <span v-else>资料不足</span>
      </li>
    </ul>
    <p>打击分别按日服 2026 年 10 月调整前、后两套公式估算，国服版本待核对。单击倍率作用于扣除敌方统率后的差值。敌情未知，暂不估算实际伤害。</p>
  </details>
</template>

<style scoped>
.combat-estimate { margin-top: 10px; color: var(--ink-dim); font-size: 12px; line-height: 1.65; }
summary { cursor: pointer; color: var(--ink); font-weight: 600; font-size: 13px; }
p { margin: 6px 0; }
ul { list-style: none; padding: 0; margin: 8px 0; }
li { display: grid; grid-template-columns: 1.2fr 1fr 1fr 1.6fr 1fr; gap: 4px; padding: 5px 0; border-top: 1px solid var(--paper-line); font-variant-numeric: tabular-nums; }
strong { color: var(--ink); }
@media (max-width: 850px) {
  li { grid-template-columns: 1.4fr 1fr; }
  li strong { grid-column: 1 / -1; }
}
</style>
