<script setup lang="ts">
import { computed } from 'vue'
import { useDelegate, type Goal } from './useDelegate'

const emit = defineEmits<{ edit: [goal: Goal, showBudget?: boolean] }>()
const { choices, plan, flower, notice, loading, refresh } = useDelegate()
const sections: Record<string, Goal> = { '日课': 'daily', '活动': 'event', '练级': 'training', '远征': 'expedition' }
const groups = computed(() => (plan.value?.review ?? []).map(group => {
  const goal = sections[group.title]
  const lines = group.lines
  const headline = goal === 'daily' ? lines.map(line => line.split(' · ')[0]).join('、')
    : goal === 'training' ? lines[0] : lines.join('、')
  return { title: group.title, goal, headline }
}))
</script>

<template>
  <section class="sheet overview" :aria-busy="loading">
    <div class="top">
      <h3>本次安排</h3>
      <button :disabled="loading" @click="refresh">{{ loading ? '核对中…' : '刷新预览 ↻' }}</button>
    </div>
    <p v-if="notice">预览未更新，重新预览后再核对安排。</p>
    <p v-else-if="!choices.goals.length">勾选想交给麻麻露的事，可以只做一项。</p>
    <template v-else-if="plan && !loading">
      <div v-if="plan.progress?.length" class="progress">
        <details v-for="item in plan.progress" :key="item.label">
          <summary>
            <b>{{ item.label }}</b>
            <span v-if="item.confirmed == null">进度待确认</span>
            <span v-else>{{ item.confirmed }} / {{ item.target }} 次</span>
            <small v-if="item.remainingMax != null">{{ item.remainingMax ? '至多还差 ' + item.remainingMax + ' 次' : '今日已达标' }}</small>
            <small v-else>每日目标 {{ item.target }} 次</small>
          </summary>
          <small>{{ item.last }} {{ item.basis }} · 北京时间 4 点换日</small>
        </details>
      </div>
      <small v-if="plan.progress?.length && !choices.goals.includes('daily') && !plan.todayTarget">按本次指定次数执行，不扣除已打次数。</small>
      <ol>
        <li v-for="group in groups" :key="group.title">
          <b>{{ group.title }}</b>
          <div>
            {{ group.headline }}
            <small v-if="group.goal === 'event' && !choices.goals.includes('event')">日课已包含这项活动。想多打几次，可勾选活动。</small>
            <small v-if="group.goal === 'event' && choices.flowerTickets && flower">补票上限 {{ choices.flowerTickets }} 张 · 最多 {{ (choices.flowerTickets * flower.price).toLocaleString() }} 小判</small>
            <small v-if="group.goal === 'training' && choices.releaseBench">本次允许解除队外刀装</small>
          </div>
          <button v-if="group.goal" :aria-label="'调整' + group.title" @click="emit('edit', group.goal)">调整</button>
        </li>
      </ol>
      <div v-if="flower && (flower.upcoming || plan.harvest)" class="outlook">
        <div>
          <b>{{ flower.upcoming ? '下期 · 秘宝之里' : '秘宝之里' }}</b>
          <span>目标 {{ flower.target.toLocaleString() }} 玉</span>
          <button @click="emit('edit', 'event', true)">看预算 ›</button>
        </div>
        <small>{{ flower.lines[0] }}{{ flower.dailyRuns ? '按日均约 ' + flower.dailyRuns + ' 次。' : '' }}</small>
      </div>
    </template>
    <p v-else>正在核对本丸记录…</p>
  </section>
</template>

<style scoped>
.overview { min-height:100% }
.top,.outlook>div { display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px }
.top button,.outlook button { margin-left:auto; font-size:13px }
.progress { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(185px,100%),1fr)); gap:8px; margin:12px 0 4px }
details { padding:10px 14px; background:var(--wash); border-radius:10px }
summary { cursor:pointer; display:grid; grid-template-columns:1fr auto; align-items:center; gap:0 6px }
summary span { color:var(--accent); font-weight:650 }
summary small { grid-column:1/-1 }
summary small::after { content:' ＋'; float:right }
details[open] summary small::after { content:' −' }
ol { list-style:none; padding:0; margin:8px 0 0 }
li { display:grid; grid-template-columns:3em 1fr auto; gap:8px; padding:12px 0; align-items:baseline }
li+li { border-top:1px solid var(--rule) }
li button { font-size:13px }
.outlook { background:#f8f3e7; padding:10px 14px; border-radius:10px; margin-top:4px }
.outlook b { color:#784d22 }
.outlook span { font-size:13px }
</style>
