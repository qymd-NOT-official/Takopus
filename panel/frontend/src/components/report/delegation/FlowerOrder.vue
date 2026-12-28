<script setup lang="ts">
import { computed } from 'vue'
import FlowerEstimate from './FlowerEstimate.vue'
import FlowerParty from './FlowerParty.vue'
import { useDelegate } from './useDelegate'

const { plan, choices, flower, busy, selected, notice, loading } = useDelegate()
const rotation = computed(() => choices.flowerRotation ?? plan.value?.savedFlowerRotation)
const included = computed(() => choices.goals.includes('daily') && plan.value?.dailyEvent)
</script>

<template>
  <section v-if="flower && plan" aria-label="秘宝之里安排">
    <div class="suggest">
      <header>
        <b>秘宝之里</b>
        <span>{{ flower.current == null ? '累计待同步' : '累计 ' + flower.current.toLocaleString() + ' 玉' }}</span>
      </header>
      <small v-if="included && !selected">日课已包含活动。单独设置次数后可调整控花和补票。</small>
      <template v-if="selected || included">
        <small v-if="loading">正在核对本次安排…</small>
        <small v-else-if="notice">请先检查本次设置。</small>
        <template v-else>
          <p>{{ plan.details.event[0] }}</p>
          <FlowerEstimate />
        </template>
      </template>
      <small v-if="flower.outlook?.warning" class="warning">{{ flower.outlook.warning }}</small>
    </div>
    <button v-if="selected && flower.sample && flower.dailyRuns" class="pace" :disabled="busy"
      @click="choices.eventRuns = flower.dailyRuns">按日均填入 {{ flower.dailyRuns }} 次</button>
    <FlowerParty v-if="(selected || included) && (plan.canFlowerLineup || choices.flowerLineup)" />
    <details v-if="selected && plan.savedFlowerRotation != null">
      <summary>控花 · {{ rotation ? '气力差 ' + rotation + ' 点轮换' : '固定队长' }}</summary>
      <label>本次控花
        <select class="team" v-model="choices.flowerRotation" :disabled="busy" aria-label="本次控花">
          <option :value="null">沿用玩法设置（{{ plan.savedFlowerRotation ? '差 ' + plan.savedFlowerRotation + ' 点轮换' : '固定队长' }}）</option>
          <option :value="0">固定队长</option>
          <option v-for="n in [5, 10, 20]" :key="n" :value="n">差 {{ n }} 点轮换</option>
        </select>
      </label>
      <small v-if="rotation">每圈出阵前，气力最低的队员比队长少至少 {{ rotation }} 点，就换他当队长。数据不全时跳过轮换。</small>
      <small v-else>每圈保留原队长。</small>
    </details>
    <details v-if="selected">
      <summary :class="{ warning: choices.flowerTickets }">补票 · {{ choices.flowerTickets
        ? '最多 ' + choices.flowerTickets + ' 张，' + (choices.flowerTickets * flower.price).toLocaleString() + ' 小判'
        : '只用现有手形，不花小判' }}</summary>
      <label>这次最多补 <input v-model.number="choices.flowerTickets" :disabled="busy" aria-label="本次补票上限" type="number" min="0" :max="choices.eventRuns" /> 张</label>
      <button v-if="choices.flowerTickets" :disabled="busy" @click="choices.flowerTickets = 0">取消补票</button>
      <small>手形用完才补，每张 {{ flower.price }} 小判。只对本次生效，达到累计目标就停。</small>
    </details>
  </section>
</template>

<style scoped>
header { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 14px; color:var(--accent) }
header b { font-size:16px }
p { margin:6px 0 }
summary { cursor:pointer; font-weight:650; padding:6px 0 }
.warning { color:#8a451b }
button { border:1px solid #a5b5a7; padding:4px 8px; background:var(--chrome); font-size:13px }
.pace { margin-bottom:6px }
label { max-width:100% }
select { max-width:100% }
</style>
