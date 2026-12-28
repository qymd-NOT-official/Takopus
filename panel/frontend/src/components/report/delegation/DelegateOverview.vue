<script setup lang="ts">
import { computed } from 'vue'
import FlowerParty from './FlowerParty.vue'
import DeskIcon from './DeskIcon.vue'
import { useDelegate, type Goal } from './useDelegate'

const emit = defineEmits<{ edit: [goal: Goal, showBudget?: boolean] }>()
const { choices, plan, flower, notice, loading } = useDelegate()
const sections: Record<string, Goal> = { '日课': 'daily', '活动': 'event', '练级': 'training', '远征': 'expedition' }
const groups = computed(() => (plan.value?.review ?? []).map(group => {
  const goal = sections[group.title]
  const lines = group.lines
  const kinds = plan.value?.dailyKinds
  const assigned = (i: number) => goal === 'daily' && ['practice', 'yosari'].includes(kinds?.[i] ?? '')
  const assignments = lines.filter((_, i) => assigned(i))
  const chores = lines.filter((_, i) => !assigned(i))
  const headline = goal === 'daily' ? chores.map(line => line.split(' · ')[0]).join('、')
    : goal === 'event' || goal === 'training' ? lines[0] : lines.join('、')
  const notes = goal === 'daily' ? chores.filter(line => line.includes(' · '))
    : goal === 'training' ? lines.slice(1) : []
  return { title: group.title, goal, headline, notes, assignments }
}))
const forecast = computed(() => {
  const f = flower.value
  const runs = plan.value?.limits.eventRuns
  if (!plan.value?.harvest || !f || f.upcoming || !f.sample || typeof runs !== 'number' || runs < 1
    || (f.current != null && f.current >= f.target)) return null
  return { ...f.sample, count: runs, gain: Math.round(f.sample.average * runs) }
})
</script>

<template>
  <section class="sheet overview" :aria-busy="loading">
    <div class="top">
      <h3>本次安排</h3>
      <small v-if="plan?.progress?.length">北京时间 4 点换日</small>
    </div>
    <button v-if="choices.flowerLineup && notice" @click="choices.flowerLineup = false">取消临时编队，重新预览</button>
    <p v-if="notice">预览未更新，重新预览后再核对安排。</p>
    <p v-else-if="!choices.goals.length">勾选想交给麻麻露的事，可以只做一项。</p>
    <template v-else-if="plan && !loading">
      <div v-if="plan.progress?.length" class="progress">
        <details v-for="item in plan.progress" :key="item.label">
          <summary>
            <b>{{ item.label }}</b>
            <span v-if="item.confirmed == null">进度待确认</span>
            <span v-else>{{ item.confirmed }} / {{ item.target }} 次</span>
            <span class="meter" :class="{ unknown: item.confirmed == null }" aria-hidden="true">
              <i v-for="n in Math.min(12, item.target)" :key="n"
                :class="{ filled: item.confirmed != null && n * item.target <= item.confirmed * Math.min(12, item.target) }"></i>
            </span>
            <small v-if="item.remainingMax != null">{{ item.remainingMax ? '至多还差 ' + item.remainingMax + ' 次' : '今日已达标' }}</small>
            <small v-else>每日目标 {{ item.target }} 次</small>
          </summary>
          <small>{{ item.last }} {{ item.basis }}</small>
        </details>
      </div>
      <small v-if="plan.progress?.length && !choices.goals.includes('daily') && !plan.todayTarget">按本次指定次数执行，不扣除已打次数。</small>
      <ol>
        <li v-for="group in groups" :key="group.title">
          <b><DeskIcon v-if="group.goal" :icon="group.goal" />{{ group.title }}</b>
          <div>
            {{ group.headline }}
            <details v-if="group.notes.length" class="notes">
              <summary>{{ group.goal === 'daily' ? '看日课详情' : '看练级安排' }}</summary>
              <small v-for="line in group.notes" :key="line">{{ line }}</small>
            </details>
            <small v-if="group.goal === 'event' && !choices.goals.includes('event')">已包含在日课里。勾选活动可调整圈数。</small>
            <small v-if="group.goal === 'event' && choices.flowerTickets && flower">补票上限 {{ choices.flowerTickets }} 张 · 最多 {{ (choices.flowerTickets * flower.price).toLocaleString() }} 小判</small>
            <small v-if="group.goal === 'training' && choices.releaseBench">本次允许解除队外刀装</small>
          </div>
          <button v-if="group.goal" :aria-label="'调整' + group.title" @click="emit('edit', group.goal)">调整</button>
          <div v-for="line in group.assignments" :key="line" class="assignment">
            <strong>{{ line.split(' · ')[0] }}</strong>
            <span>{{ line.split(' · ').slice(1).join(' · ') }}</span>
          </div>
          <div v-if="group.goal === 'event' && plan.harvest" class="sortie">
            <div v-if="forecast" class="estimate">
              <strong>跑满 {{ forecast.count }} 圈约得 {{ forecast.gain.toLocaleString() }} 玉</strong>
              <small>{{ forecast.prior ? '上期' : '本期' }}同难度 {{ forecast.runs }} 圈 · 场均 {{ Math.round(forecast.average).toLocaleString() }} 玉</small>
            </div>
            <FlowerParty v-if="plan.flowerPartyOrder?.length" readonly />
            <small v-else-if="plan.canFlowerLineup">沿用现有阵容。点「调整」可试排临时编队。</small>
          </div>
        </li>
      </ol>
      <div v-if="flower && (flower.upcoming || plan.harvest)" class="outlook">
        <div>
          <b>{{ flower.upcoming ? '下期 · 秘宝之里' : '秘宝之里' }}</b>
          <span>目标 {{ flower.target.toLocaleString() }} 玉</span>
          <button @click="emit('edit', 'event', true)">看预算 ›</button>
        </div>
        <progress v-if="flower.current != null" :max="flower.target" :value="Math.min(flower.current, flower.target)" aria-label="累计玉进度" />
        <small>{{ flower.lines[0] }}{{ flower.dailyRuns && flower.sample ? '每天约 ' + flower.dailyRuns + ' 次。' : '' }}</small>
      </div>
    </template>
    <p v-else>正在核对本丸记录…</p>
  </section>
</template>

<style scoped>
.overview { min-height:100% }
.top,.outlook>div { display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px }
.top small,.outlook button { margin-left:auto; font-size:13px }
.progress { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(142px,100%),1fr)); gap:8px; margin:12px 0 4px }
details { padding:8px 12px; background:#f1f5eb; border:1px solid var(--rule) }
summary { cursor:pointer; display:grid; grid-template-columns:1fr auto; align-items:center; gap:0 6px }
summary span { color:var(--accent); font-weight:650 }
summary small { grid-column:1/-1 }
.meter { grid-column:1/-1; display:flex; gap:2px; height:7px; margin:6px 0 }
.meter i { flex:1; background:#d3dece }
.meter i.filled { background:#368265 }
.meter.unknown i { background:repeating-linear-gradient(135deg,#c7d2c0 0 2px,#e6ebe0 2px 4px) }
summary small::after { content:' ＋'; float:right }
details[open] summary small::after { content:' −' }
ol { list-style:none; padding:0; margin:8px 0 0 }
li { display:grid; grid-template-columns:4.4em minmax(0,1fr) auto; gap:4px 8px; padding:10px 0; align-items:baseline }
li>b { display:flex; gap:6px; align-items:center }
.notes { background:none; padding:0; border:0; margin-top:4px }
.notes summary { display:list-item; color:var(--accent); font-size:13px }
.assignment { grid-column:2/-1; display:flex; flex-wrap:wrap; gap:2px 10px; padding:6px 9px; background:var(--wash); border-left:3px solid #83a289 }
.assignment span { flex:1 1 200px }
.sortie { grid-column:2/-1 }
.estimate { display:flex; align-items:baseline; gap:2px 12px; flex-wrap:wrap; color:var(--accent) }
progress { display:block; width:100%; height:9px; margin:6px 0; accent-color:#986d21 }
li+li { border-top:1px solid var(--rule) }
li button { font-size:13px; padding:1px 8px; border:1px solid #a5b5a7; background:var(--chrome); box-shadow:inset 1px 1px white,inset -1px -1px #c3cdc0 }
.outlook { background:#fcf5d9; padding:8px 12px; border-left:3px solid #d2a650; margin-top:4px }
.outlook b { color:#784d22 }
.outlook span { font-size:13px }
@media (max-width: 500px) {
  .progress { grid-template-columns:repeat(2,minmax(0,1fr)) }
  details { padding:7px 8px }
  summary { grid-template-columns:1fr }
  summary span { font-size:13px }
  summary small { font-size:12px }
  li { gap:6px; grid-template-columns:2.3em minmax(0,1fr) auto }
  li>b svg { display:none }
  .sortie,.assignment { grid-column:1/-1 }
}
</style>
