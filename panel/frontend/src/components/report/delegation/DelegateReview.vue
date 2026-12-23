<script setup lang="ts">
import { useDelegate } from './useDelegate'

const { plan, choices, reviewAdvice, reviewing, busy, held, host, start } = useDelegate()
</script>

<template>
  <section v-if="reviewing && plan" class="sheet review">
    <h3>麻麻露会按这个顺序做</h3>
    <small>先启动并登录。开工前复核委托内容。已指定的带练队伍和地图不会自动换掉。</small>
    <div v-for="group in plan.review" :key="group.title" class="group">
      <b>{{ group.title }}</b>
      <div>
        <div v-for="(line, i) in group.lines" :key="i">{{ line }}
          <small v-if="group.title === '日课' && plan.choreNotes?.[i]">{{ plan.choreNotes[i] }}</small>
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
.group { display:grid; grid-template-columns:4em minmax(0,1fr); gap:8px; border-bottom:1px solid #dee6d9; padding:14px 0 }
.group b { color:#205840 }
.group summary { cursor:pointer }
.confirm { display:flex; justify-content:flex-end; gap:24px; margin-top:16px }
@media (max-width: 540px) {
  .group { grid-template-columns: 1fr; gap: 4px }
}
</style>
