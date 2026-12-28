<script setup lang="ts">
import { computed, ref, watch, watchEffect } from 'vue'
import { rewardSteps, roomFor, until } from './eventRoom'
import HanafudaScene from './HanafudaScene.vue'
import type { EventTimelineReport } from '../../types'

const props = defineProps<{
  timeline: EventTimelineReport | null
  preview?: Parameters<typeof roomFor>[1]
  visible: boolean
  loading: boolean
  error: string
}>()
const emit = defineEmits<{ refresh: []; target: [entry: NonNullable<ReturnType<typeof roomFor>>['entry']] }>()
const tabs = {
  rewards: '主要奖励',
  team: '推荐编队',
  budget: '小判预算',
  history: '战绩',
  calendar: '活动日历',
}
const tab = ref<keyof typeof tabs>('rewards')
const room = computed(() => roomFor(props.timeline, props.preview))
const now = ref(Date.now())
const fmt = (n: number | null | undefined) => (n == null ? '待同步' : n.toLocaleString('zh-CN'))
const boundary = computed(() => (room.value?.upcoming ? room.value.start : room.value?.end))
watch(
  () => room.value?.start,
  () => {
    tab.value = 'rewards'
  },
)
watchEffect((clean) => {
  if (!props.visible) return
  now.value = Date.now()
  const id = window.setInterval(() => {
    now.value = Date.now()
  }, 30000)
  clean(() => window.clearInterval(id))
})
watch([now, boundary, () => props.visible], ([ms, at, visible]) => {
  if (visible && at && ms >= at && !props.loading) emit('refresh')
})
</script>
<template>
  <section v-if="room" class="room" aria-label="秘宝之里作战室">
    <div class="poster">
      <div class="title">
        <div class="ticker">
          {{ room.upcoming ? '距开幕' : '距收官' }}　{{ until(room.upcoming ? room.start : room.end, now) }}
        </div>
        <h2>{{ room.entry.name }}</h2>
        <p>花牌收集　·　虚拟伤害</p>
        <small>{{ room.period }}</small>
      </div>
      <HanafudaScene />
    </div>
    <div class="stats">
      <div>
        <small>本期目标</small><b>{{ fmt(room.target) }} 玉</b
        ><button @click="emit('target', room.entry)">修改目标</button>
      </div>
      <div>
        <small>当前进度</small
        ><b>{{
          room.upcoming ? '尚未开幕' : room.current == null ? '等待首次同步' : fmt(room.current) + ' 玉'
        }}</b>
        <progress
          v-if="room.current != null"
          :value="room.current"
          :max="room.target"
          :aria-label="'已完成 ' + room.progress + '%'"
        />
      </div>
      <div>
        <small>预计补票 · {{ room.upcoming ? '上期试算' : '本期估算' }}</small
        ><b>{{ room.cost == null ? '等待实测' : fmt(room.cost) + ' 小判' }}</b>
      </div>
    </div>
    <div class="say">
      <img src="../../assets/onigiri.svg" alt="麻麻露" /><span>{{ room.advice }}</span>
      <button :disabled="loading" @click="emit('refresh')">{{ loading ? '更新中…' : '刷新' }}</button>
    </div>
    <p role="status" v-if="error || timeline?.calendar_stale" class="warning">
      {{ error || '活动日历可能已过期，请对照游戏公告。' }}
    </p>
    <nav aria-label="活动情报分区">
      <button v-for="(label, key) in tabs" :key="key" :aria-pressed="tab === key" @click="tab = key">
        {{ label }}
      </button>
    </nav>
    <section v-if="tab === 'rewards'" class="pane">
      <h3>累计玉奖励 <small>按本期进度标记，实际领取以游戏为准</small></h3>
      <div v-if="room.flower?.steps.length" class="rewards">
        <div class="prize">
          <b>{{ room.flower.reward }}</b>
          <small>每档 1 振 · 共 {{ room.flower.steps.length }} 振</small>
        </div>
        <ol aria-label="奖励档位">
          <li v-for="step in rewardSteps(room)" :key="step.value" :class="{ reached: step.reached, goal: step.goal }">
            <b>{{ step.label }}</b>
            <small>{{ step.status }}</small>
          </li>
        </ol>
      </div>
      <p v-else>{{ room.budget.message }}</p>
      <p>{{ room.entry.note }}</p>
    </section>
    <section v-if="tab === 'budget'" class="pane">
      <h3>补票试算 <small>只做估算，不会购买手形</small></h3>
      <p>
        手头小判　<b>{{ fmt(room.budget.available_now) }}</b>
      </p>
      <template v-if="room.estimate">
        <p v-for="line in room.estimate.lines" :key="line">{{ line }}</p>
      </template>
      <template v-else-if="!room.upcoming && room.current != null">
        <p v-if="room.budget.tama_per_loop">
          本期每圈约 {{ fmt(Math.round(room.budget.tama_per_loop)) }} 玉，已记录
          {{ fmt(room.budget.tama_samples) }} 圈。
        </p>
        <p v-if="room.budget.paid_tickets != null">
          预计补 {{ fmt(room.budget.paid_tickets) }} 张手形，约 {{ fmt(room.cost) }} 小判。
        </p>
        <p v-else>本期记录不足，暂时算不出补票金额。</p>
      </template>
      <p v-else>等本期实测后再估算。</p>
      <button @click="tab = 'calendar'">查看活动日历与详细安排 ›</button>
    </section>
  </section>
  <div v-show="!room || tab === 'calendar'" class="room-section"><slot name="calendar" /></div>
  <div v-show="!room || tab === 'history'" class="room-section">
    <slot name="history" :startDate="room?.entry.start_date" :open="!!room && tab === 'history' && visible" />
  </div>
  <div v-show="!room || tab === 'team'" class="room-section">
    <slot name="team" :recommend="!!room && tab === 'team' && visible" />
  </div>
</template>
<style scoped>
.room {
  color: var(--ink);
  min-width: 0;
}
.poster {
  display: grid;
  grid-template-columns: 34% minmax(0, 1fr);
  border: 1px solid #253647;
  background: #354669;
  overflow: hidden;
}
.title {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-start;
  gap: 7px;
  color: #fff5d9;
  padding: 17px 0 17px 22px;
  background: linear-gradient(110deg, #222d49, #354669);
}
.title:after {
  content: '';
  position: absolute;
  left: 100%;
  top: 0;
  height: 100%;
  width: 36%;
  background: linear-gradient(90deg, #354669, transparent);
  pointer-events: none;
}
.ticker {
  font:
    600 12px/1.6 'Microsoft YaHei',
    sans-serif;
  color: #4b3033;
  background: #ffdaa0;
  padding: 1px 8px;
  box-shadow: 2px 2px #17283e;
}
h2,
h3,
p {
  margin: 0;
}
.title h2 {
  font-size: clamp(25px, 3vw, 38px);
  letter-spacing: 0.14em;
  font-family: SimSun, serif;
  color: #fff7dd;
  text-shadow: 2px 2px #182c41;
}
.title p,
.title small {
  color: #f8e1c6;
  font-size: 13px;
}
.title small {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.stats {
  border: 1px solid #a4b3a8;
  border-top: 0;
  background: #fffef8;
}
.stats > div {
  padding: 13px 17px;
  position: relative;
  min-width: 0;
}
.stats > div + div {
  border-left: 1px solid #cbd6c9;
}
small {
  font-size: 12px;
  color: #52685b;
  font-weight: 400;
}
.stats b,
.rewards b {
  display: block;
  font-size: 17px;
  line-height: 1.6;
  font-variant-numeric: tabular-nums;
}
button {
  cursor: pointer;
  font: inherit;
  color: inherit;
  background: var(--desk-bg);
  border: 1px solid #8ea196;
  border-radius: 0;
  padding: 5px 12px;
  box-shadow:
    inset 1px 1px white,
    inset -1px -1px #bbc6b9;
}
button:hover {
  background: #f7f9ed;
}
.stats button {
  position: absolute;
  right: 10px;
  top: 9px;
  padding: 2px 6px;
  font-size: 12px;
}
progress {
  display: block;
  accent-color: #347d60;
  width: 100%;
  height: 7px;
}
.say {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 10px 4px;
  font-size: 14px;
}
.say img {
  width: 34px;
  image-rendering: pixelated;
  background: #528571;
  border: 1px solid #325c4d;
  box-shadow: inset 1px 1px #92b7a4;
}
.say button {
  margin-left: auto;
  flex: none;
  font-size: 12px;
}
nav {
  display: flex;
  gap: 3px;
  flex-wrap: wrap;
}
nav button {
  font-size: 14px;
  font-weight: 600;
  min-height: 35px;
  padding: 5px 17px;
}
nav button[aria-pressed='true'] {
  color: white;
  background: #225c4b;
  border-color: #224a3d;
  box-shadow: inset 1px 1px #659680;
}
.pane {
  background: var(--paper-card);
  border: 1px solid #96aa9b;
  padding: 16px;
  font-size: 14px;
}
h3 {
  font-size: 16px;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 5px;
  flex-wrap: wrap;
}
.rewards {
  display: grid;
  grid-template-columns: minmax(155px, 25%) 1fr;
  align-items: center;
  margin-top: 12px;
  padding: 12px;
  border: 1px solid #c0cbbb;
  background: #f3f6ed;
}
.prize {
  padding-left: 12px;
  border-left: 4px solid #c49344;
}
.rewards ol {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(80px, 100%), 1fr));
  padding: 0;
  margin: 0;
  list-style: none;
}
.rewards li {
  text-align: center;
  border-left: 1px solid #c0cbbb;
}
.rewards li b { font-size: 15px }
.goal b { color: #86451b }
.goal small {
  background: #ffe6a8;
  color: #693816;
  padding: 1px 5px;
}
.reached b::before { content: '✓ '; color: #205840 }
.pane p {
  color: #52685b;
  font-size: 13px;
  line-height: 1.7;
  margin: 10px 0 0;
}
.pane button {
  margin-top: 12px;
}
.warning {
  color: #943821;
  margin-bottom: 9px;
}
.room-section {
  min-width: 0;
}
@media (max-width: 800px) {
  .poster {
    grid-template-columns: 1fr;
  }
  .title {
    padding: 12px 10px;
    gap: 4px;
  }
  .title:after {
    display: none;
  }
  .ticker {
    position: absolute;
    right: 9px;
    top: 15px;
    font-size: 11px;
  }
  .title h2 {
    font-size: 24px;
  }
  .stats > div {
    padding: 8px;
  }
  .stats b {
    font-size: 13px;
  }
  .stats button {
    position: static;
    margin-top: 4px;
  }
  .stats small {
    font-size: 11px;
  }
  .say {
    font-size: 13px;
    gap: 7px;
  }
  .say img {
    width: 27px;
  }
  nav button {
    font-size: 12px;
    flex: 1;
    padding: 3px 4px;
    min-width: 40px;
  }
  .pane {
    padding: 10px;
  }
  .rewards {
    grid-template-columns: 1fr;
    gap: 10px;
    padding: 9px 4px;
  }
  .prize {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 4px 12px;
    margin-left: 6px;
    padding-left: 8px;
  }
  .rewards li:first-child { border-left: none }
  .rewards li b { font-size: 13px }
  .rewards small { font-size: 12px }
}
@media (max-width: 370px) {
  .ticker {
    position: static;
  }
  .stats b {
    font-size: 12px;
  }
  .title h2 {
    font-size: 22px;
  }
}
</style>
