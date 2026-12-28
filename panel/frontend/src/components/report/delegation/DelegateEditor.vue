<script setup lang="ts">
import { useDelegate, names } from './useDelegate'
import TrainingOptions from './TrainingOptions.vue'
import EventOptions from './EventOptions.vue'
import ExpeditionOptions from './ExpeditionOptions.vue'
const { focus, choices, selected, plan, busy, advice, actions, editing } = useDelegate()
</script>

<template>
  <section class="sheet main-plan" aria-label="调整安排">
    <div class="heading">
      <h3>{{ names[focus] }}</h3>
      <button v-if="!selected" :disabled="busy" @click="choices.goals.push(focus)">加入委托</button>
      <button v-else :disabled="busy" @click="choices.goals = [focus]">只做{{ names[focus] }}</button>
    </div>
    <p v-if="focus === 'daily'">名单和配方在「日课偏好」里改。<template v-if="selected && plan?.dailyYosari !== false">异去今天补到 3 次。</template><template v-if="selected && plan?.dailyEvent !== false">{{ plan?.canTotal ? '百鬼补到 6 次，和活动目标合并。' : '适配活动最多安排 6 次。' }}</template></p>
    <label v-if="focus === 'daily' && selected && plan?.dailyPractice !== false">本次演练
      <select v-model="choices.autoPractice" class="team">
        <option :value="false">沿用日课安排</option>
        <option :value="true">按对手选队</option>
        <option value="matchup">按对手选队和阵形</option>
      </select>
    </label>
    <label v-if="focus === 'daily' && selected && plan?.dailyYosari !== false">本次异去
      <select v-model="choices.yosariTeam" class="team">
        <option :value="null">优先原队</option>
        <option v-for="n in 5" :key="n" :value="n">部队{{ n }}</option>
      </select>
    </label>
    <p v-if="focus === 'daily' && selected && plan?.dailyPractice !== false && choices.autoPractice">
      只用二至五队里待命的现成队，避开远征排班，不换人、不套预设。没有合适的队就跳过。
      <template v-if="choices.autoPractice === 'matchup'">三盾极太迎战极短用横队阵，极短抢先用逆行阵，其他情况沿用日课阵形。</template>
    </p>
    <EventOptions v-if="focus === 'event' || focus === 'expedition' || (focus === 'daily' && plan?.osaka)" />
    <div v-if="selected && (focus === 'event' || (focus === 'daily' && plan?.dailyEvent)) && (plan?.canFlowerLineup || choices.flowerLineup)" class="flower-team">
      <label><input type="checkbox" v-model="choices.flowerLineup" :disabled="busy" /> 花札超难 · 本次临时编队</label>
      <template v-if="choices.flowerLineup && plan?.flowerPartyNote">
        <div class="slots"><span v-for="(name, i) in plan.flowerPartyOrder" :key="i"><b>{{ i + 1 }}</b> {{ name }}</span></div>
        <small>{{ plan.flowerPartyNote }}</small>
      </template>
      <small v-else>用本队和队外空闲成员搭配，库存只补空位，整批打完还原站位。不开启就沿用玩法设置。</small>
    </div>
    <TrainingOptions v-if="focus === 'training'" />
    <ExpeditionOptions v-if="focus === 'expedition'" />
    <small v-if="selected && focus === 'daily' && plan?.choreNotes?.length" class="chore-hint">记录不全时，锻刀、刀解和合成先看游戏日常任务，仍无法确认就跳过。出阵圈数不明时只用现有免费票，可能超过今日目标。</small>
    <ol v-if="selected && plan && actions.length">
      <li v-for="(line, index) in actions" :key="index">
        {{ line }}
        <small v-if="focus === 'daily' && plan.choreNotes?.[index]">{{ plan.choreNotes[index] }}</small>
      </li>
    </ol>
    <div v-if="selected && advice.length" class="note">
      <b>供你参考 · 不会照建议自动调队</b>
      <div v-for="line in advice" :key="line">{{ line }}</div>
    </div>
    <p v-if="!selected">尚未加入本次委托。</p>
    <details v-if="focus === 'training' && selected && plan?.details.equipment?.length" class="gear">
      <summary>查看每振刀装和马匹</summary>
      <div v-for="line in plan.details.equipment" :key="line">{{ line }}</div>
    </details>
    <div v-if="selected && plan?.details.event.length && focus === 'daily'">{{ plan.details.event[0] }}</div>
    <p v-if="!choices.flowerTickets && !plan?.osaka && (focus === 'daily' || focus === 'event') && plan?.details.event.length" class="note">本次出阵只用现有手形或令牌。<template v-if="!choices.flowerLineup">活动按玩法设置出阵，不执行日课里的自动编队。</template></p>
    <button class="back" @click="editing = false">回到总览</button>
  </section>
</template>

<style scoped>
.heading { display:flex; align-items:center; gap:14px }
.heading button { padding:3px 10px; background:var(--chrome); border:1px solid #a5b5a7; box-shadow:inset 1px 1px white,inset -1px -1px #c3cdc0 }
.heading button:last-child { margin-left:auto }
.main-plan p { margin:6px 0 14px; color:#486454 }
.main-plan ol { display:grid; grid-template-columns:repeat(auto-fit,minmax(205px,1fr)); gap:0 20px; padding:0; list-style:none; counter-reset:step }
.main-plan li { padding:10px 0; border-bottom:1px solid #dee6d9; counter-increment:step; font-weight:600 }
.main-plan li::before { content:counter(step,decimal-leading-zero); margin-right:12px; color:#78927c; font:13px monospace }
.main-plan li small { margin-left:28px }
.main-plan .chore-hint { margin:8px 0; color:#825126 }
.flower-team { container-type:inline-size; margin:12px 0; padding:10px 13px; background:var(--chrome); border:1px solid #b7cbb7; border-radius:8px; line-height:1.7 }
.flower-team label { font-weight:650; cursor:pointer }
.flower-team input[type=checkbox] { width:16px; height:16px; vertical-align:middle; margin:0 5px 2px 0; box-shadow:none; accent-color:var(--accent) }
.flower-team small { display:block; margin-top:4px; overflow-wrap:anywhere }
.slots { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:5px; margin:8px 0; font-size:14px }
@container (max-width:510px) { .slots { grid-template-columns:repeat(2,minmax(0,1fr)); font-size:13px } }
@container (max-width:286px) { .slots { grid-template-columns:1fr } }
.slots span { background:#fffdf8; padding:4px 8px; border-radius:4px }
.slots b { color:var(--accent); margin-right:4px }
.gear { font-size:14px; line-height:1.6; overflow-wrap:anywhere }
.gear summary { cursor:pointer; font-weight:700; padding:8px 0 }
.gear div { padding:6px 0; border-top:1px solid #dee6d9 }
.heading { flex-wrap:wrap; margin-bottom:12px }
.back { margin-top:16px }

</style>
