<script setup lang="ts">
import { names, useDelegate, type Goal } from './useDelegate'

const { plan, choices, reviewAdvice, reviewing, busy, held, host, start } = useDelegate()
const emit = defineEmits<{ edit: [key: Goal] }>()
const goals = new Map((Object.keys(names) as Goal[]).map(key => [names[key], key]))
function edit(title: string) {
  const goal = goals.get(title)
  if (goal) emit('edit', goal)
}
</script>

<template>
  <section v-if="reviewing && plan" class="sheet review">
    <header>
      <h3>本次委托单</h3>
      <small>先启动并登录，核对后依次执行。<template v-if="choices.goals.includes('training')">已指定的带练队伍和地图不会自动换掉。</template></small>
    </header>
    <div v-for="(group, index) in plan.review" :key="group.title" class="group">
      <div class="stage">
        <b><span>{{ index + 1 }}</span>{{ group.title }}</b>
        <button v-if="goals.has(group.title)" :disabled="busy || held" :aria-label="'调整' + group.title" @click="edit(group.title)">调整</button>
      </div>
      <div class="tasks">
        <div v-for="(line, i) in group.lines" :key="i" class="task">
          <span>{{ line }}</span>
          <small v-if="group.title === '日课' && plan.choreNotes?.[i]" :class="{ done: ['已领取','已确认完成'].includes(plan.choreNotes[i]) }">{{ plan.choreNotes[i] }}</small>
        </div>
        <small v-if="group.title === '远征' && choices.skipDispatch.length">
          本次不派部队{{ choices.skipDispatch.join('、') }}，独立排班照常。
        </small>
        <small v-if="group.title === '活动' && plan.osaka">按指定层出阵，请先确认已解锁。{{ plan.floorAdvice?.reason }}</small>
        <small v-else-if="group.title === '活动' && !choices.flowerTickets">只用现有手形或令牌，不买票。</small>
        <template v-if="group.title === '练级' && choices.trainGuards">
          <small v-for="row in plan.guardMenu?.rows.filter(r => choices.trainGuards?.slots[r.slot])" :key="row.slot">
            指定护卫 · {{ row.slot }}号位 {{ row.current.label }} {{ row.current.level }}级 · #{{ row.current.id }}
          </small>
        </template>
        <details v-if="group.title === '练级' && plan.details.equipment?.length">
          <summary>查看刀装和马匹</summary>
          <div v-for="line in plan.details.equipment" :key="line">{{ line }}</div>
        </details>
      </div>
    </div>
    <div v-if="reviewAdvice.length" class="note">
      <b>供你参考 · 不会照建议自动调队</b>
      <div v-for="line in reviewAdvice" :key="line">{{ line }}</div>
    </div>
    <div class="confirm">
      <button :disabled="busy" @click="reviewing = false">返回修改</button>
      <button class="start" :disabled="busy || held || host.changingControl.value" @click="start">{{ busy ? '委托中…' : '就这么办' }}</button>
    </div>
  </section>
</template>

<style scoped>
.review { grid-column:1/-1; overflow-wrap:anywhere }
header,.task,.stage b { display:flex; align-items:baseline; flex-wrap:wrap; gap:2px 12px }
header { padding-bottom:10px; border-bottom:2px solid var(--accent) }
.group { display:grid; grid-template-columns:7em minmax(0,1fr); gap:14px; border-bottom:1px solid var(--rule); padding:10px 0 }
.stage b { color:var(--accent); gap:8px; font-size:15px }
.stage span { background:var(--accent); color:white; width:21px; text-align:center; line-height:21px; font: bold 14px/21px monospace }
.stage button { margin-left:29px; font-size:13px; text-decoration:underline; text-underline-offset:3px }
.tasks { align-self:center }
.task { justify-content:space-between; padding:3px 0 }
.task + .task { border-top:1px dotted var(--rule) }
.task .done { color:var(--accent); font-weight:600 }
.done::before { content:'✓ ' }
.group summary { cursor:pointer }
.confirm { display:flex; justify-content:flex-end; gap:24px; margin-top:16px }
@media (max-width: 660px) {
  .group { grid-template-columns: 1fr; gap: 4px }
  .stage { display:flex; align-items:center; justify-content:space-between; background:var(--wash); padding-right:8px }
  .stage button { padding:5px }
}
</style>
