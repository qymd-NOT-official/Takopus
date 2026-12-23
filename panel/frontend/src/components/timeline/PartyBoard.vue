<script setup lang="ts">
import { computed, inject, ref, watch, watchEffect, type Ref } from 'vue'
import { api } from '../../api'
import type { DayTimeline, HonmaruSituation, PartyRecord } from '../../types'
import { scriptLabel } from '../runTimeline'
import rice from '../../assets/onigiri.svg'
import { scene, unitIcon } from './garden'
import { board, time, type Slot, type Segment } from './board'
const props = defineProps<{
  data: DayTimeline | null
  server?: string
  visible: boolean
  jp: boolean
  jpHome?: HonmaruSituation | null
  slots?: Slot[]
  activeScript?: string | null
  refreshing: boolean
}>()
const emit = defineEmits<{ refresh: [] }>()
const host = inject<{
  enabled: Ref<boolean>
  control: Ref<string>
  changingControl: Ref<boolean>
  handover: () => Promise<void>
}>('delegation')
const control = computed(() => (host?.enabled.value ? host.control.value : 'auto'))
const now = ref(Date.now() / 1000)
const home = ref<HonmaruSituation | null>(null)
const state = computed(() => (props.jp ? (props.jpHome ?? null) : home.value))
const history = ref<PartyRecord[]>([])
const error = ref('')
const loading = ref(false)
const garden = ref<HTMLCanvasElement>()
const selected = ref(0)
const chosen = ref<string>()
const icons = [rice, ...[0, 1, 2, 3, 4].map(unitIcon)]
const view = computed(() =>
  board(now.value, props.data, state.value, history.value, props.slots ?? [], props.jp),
)
const recent = computed(() =>
  view.value.lanes
    .flatMap((l) => l.list.filter((s) => s.state === 'past'))
    .sort((a, b) => b.end - a.end)
    .slice(0, 3),
)
const lane = computed(() => view.value.lanes[selected.value])
const away = computed(() => view.value.lanes.filter((l) => l.team && l.current?.state === 'live'))
const waiting = computed(() => view.value.lanes.some((l) => l.current?.state === 'waiting'))
const running = computed(() =>
  props.activeScript
    ? props.data?.workflow_active?.name ||
      view.value.lanes[0].current?.label ||
      scriptLabel(props.activeScript.replace(/^jp-/, ''))
    : view.value.lanes[0].current?.label,
)
const headline = computed(() => {
  if (control.value === 'player') return '本丸交给你啦。'
  if (control.value === 'yielding') return '正在等当前步骤安全结束。'
  if (running.value) return '正在执行 · ' + running.value
  if (away.value.length) return away.value.map((l) => l.name).join('、') + '正在外面忙。'
  if (waiting.value) return '有远征预计已归来，等待核对。'
  if ((!props.jp && !props.data) || (loading.value && !state.value)) return '正在读取时间表…'
  return view.value.upcoming.length ? '本丸暂时空闲。' : '今天暂时没有后续安排。'
})
const fraction = computed(() => Math.max(0, Math.min(1, (now.value - view.value.base) / view.value.span)))
const ticks = computed(() =>
  Array.from({ length: props.jp ? 7 : 8 }, (_, i) => ({
    x: i / (props.jp ? 6 : 7),
    label: i * 4 < 24 ? String(i * 4).padStart(2, '0') : props.jp ? '24' : '次日 0' + (i * 4 - 24),
  })),
)
const date = computed(() =>
  new Date(now.value * 1000).toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'short' }),
)
const key = (s: Segment) => [s.team, s.kind, s.label, s.start].join('/')
const focus = computed(
  () =>
    lane.value.list.find((s) => key(s) === chosen.value) ??
    lane.value.current ??
    lane.value.list.find((s) => s.state === 'future') ??
    lane.value.list.at(-1),
)
function select(team: number, s?: Segment) {
  selected.value = team
  chosen.value = s ? key(s) : undefined
}
function period(s: Segment) {
  if (s.start === s.end || s.note === '预计归来') return stamp(s.end)
  if (s.state === 'past' && stamp(s.start) === stamp(s.end))
    return stamp(s.start) + ' · ' + Math.max(1, Math.round(s.end - s.start)) + ' 秒'
  return stamp(s.start) + ' – ' + (s.state === 'live' && s.kind !== 'trip' ? '现在' : stamp(s.end))
}
function stamp(ts: number) {
  const delta = Math.floor((ts - view.value.base) / 86400)
  return (
    (delta === 1
      ? '次日 '
      : delta === -1
        ? '前日 '
        : delta
          ? new Date(ts * 1000).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) + ' '
          : '') + time(ts)
  )
}
function style(s: Segment) {
  const { base, span } = view.value
  const left = Math.max(0, (s.start - base) / span) * 100
  const width = Math.min(100 - left, ((s.end - base) / span) * 100 - left)
  return { left: 'min(' + left + '%, calc(100% - 6px))', width: 'max(6px, calc(' + width + '% - 2px))' }
}
const detail = computed(() => {
  const s = focus.value
  if (!s) return lane.value.team ? lane.value.status : '暂无执务记录'
  const mins = Math.ceil((s.end - now.value) / 60)
  return (
    s.note +
    (s.kind === 'trip' && s.state === 'live' && mins > 0
      ? ' · 还需 ' + (mins >= 60 ? Math.floor(mins / 60) + ' 小时 ' : '') + (mins % 60) + ' 分钟'
      : '')
  )
})
function refresh() {
  void read()
  emit('refresh')
}
let revision = 0
async function read() {
  if (!props.visible) return
  const token = ++revision
  loading.value = true
  const [events, situation] = await Promise.allSettled([
    api.partyTimeline(props.server).then((result) => {
      if (token === revision) history.value = result.items
    }),
    props.jp
      ? Promise.resolve()
      : api.honmaruSituation(props.server).then((result) => {
          if (token === revision) home.value = result.situation
        }),
  ])
  if (token !== revision) return
  if (events.status === 'rejected') history.value = []
  if (situation.status === 'rejected') home.value = null
  error.value =
    events.status === 'rejected' ? '部队记录暂时不可用' : situation.status === 'rejected' ? '队员暂未同步' : ''
  loading.value = false
  now.value = Date.now() / 1000
}
watch(
  () => [props.visible, props.server, props.activeScript],
  () => void read(),
  { immediate: true },
)
watchEffect((clean) => {
  if (!props.visible) return
  const clock = window.setInterval(() => {
    if (!document.hidden) now.value = Date.now() / 1000
  }, 10000)
  const id = window.setInterval(() => {
    if (!document.hidden && !loading.value) void read()
  }, 30000)
  clean(() => {
    window.clearInterval(clock)
    window.clearInterval(id)
  })
})
let frame = 0
watchEffect((clean) => {
  const ctx = garden.value?.getContext('2d')
  if (!ctx || !props.visible) return
  const date = new Date(now.value * 1000)
  const minute = date.getHours() * 60 + date.getMinutes()
  const moving = away.value.some((l) => l.current?.kind === 'trip')
  const pending = waiting.value
  const paint = () => scene(ctx, minute, frame, moving, pending)
  paint()
  if (control.value !== 'auto' || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const id = window.setInterval(() => {
    if (!document.hidden) {
      frame++
      paint()
    }
  }, 400)
  clean(() => window.clearInterval(id))
})
</script>
<template>
  <section class="board" :class="{ jp }" aria-label="本丸部队时间表">
    <div class="bar">
      <div>
        <b>{{ date }}</b
        >　<small>{{ error || (away.length ? away.length + ' 队在外' : '部队近况') }}</small>
      </div>
      <div class="actions">
        <button :disabled="loading || refreshing" @click="refresh">
          {{ loading || refreshing ? '刷新中…' : '刷新' }}
        </button>
        <button
          class="primary"
          v-if="host?.enabled.value"
          :disabled="host.changingControl.value || control === 'yielding'"
          @click="host.handover"
        >
          {{ control === 'player' ? '交还麻麻露' : control === 'yielding' ? '正在交接…' : '我要玩' }}
        </button>
      </div>
    </div>
    <div class="hero inset" :class="{ pause: control !== 'auto' }">
      <div class="intro">
        <div class="row">
          <span class="clock">{{ time(now) }}</span
          ><span class="status">{{
            control === 'player'
              ? '玩家接手'
              : control === 'yielding'
                ? '交接中'
                : running
                  ? '执务中'
                  : '待命中'
          }}</span>
        </div>
        <h3>{{ headline }}</h3>
        <div class="sub">
          {{
            control === 'player'
              ? '自动操作和排班已暂停。'
              : view.upcoming.length
                ? '接下来　' + stamp(view.upcoming[0].at) + ' ' + view.upcoming[0].label
                : '点部队查看成员和记录'
          }}
        </div>
      </div>
      <div class="scene"><canvas ref="garden" width="352" height="58" aria-hidden="true" /></div>
    </div>
    <div class="chart inset" :style="{ '--f': fraction }">
      <div class="line">
        <div class="unit">部队 / 时刻</div>
        <div class="axis">
          <span
            v-for="tick in ticks"
            :key="tick.x"
            :style="{
              left: tick.x * 100 + '%',
              visibility: Math.abs(fraction - tick.x) < 0.065 ? 'hidden' : 'visible',
            }"
            >{{ tick.label }}</span
          >
        </div>
      </div>
      <div v-for="l in view.lanes" :key="l.team" class="line" :class="{ chosen: selected === l.team }">
        <button class="unit" :aria-pressed="selected === l.team" @click="select(l.team)">
          <img :src="icons[l.team]" alt="" /><span
            >{{ l.name
            }}<small>{{
              !l.team && control !== 'auto' ? '暂停' : !l.team && running ? running : l.status
            }}</small></span
          >
        </button>
        <div class="track">
          <button
            v-for="(s, k) in l.list"
            :key="k"
            class="block"
            :class="[s.kind, s.state, { picked: chosen === key(s) }]"
            :style="style(s)"
            :title="[l.name, s.label, period(s), s.note].join(' · ')"
            :aria-label="[l.name, s.label, period(s), s.note].join(' · ')"
            @click="select(l.team, s)"
          >
            <span>{{ s.label }}</span>
          </button>
          <span v-if="!l.list.length" class="ghost">{{
            l.team ? (l.status === '待命' ? '本丸待命' : l.status) : running || '暂无记录'
          }}</span>
          <img
            v-if="l.current?.state === 'live' && (!l.team || l.current.kind === 'trip')"
            class="sprite"
            :class="{ runner: control === 'auto' }"
            :src="l.team ? icons[4] : rice"
            alt=""
          />
        </div>
      </div>
      <div class="needle">
        <b
          :style="{ transform: 'translateX(' + (fraction > 0.92 ? -96 : fraction < 0.08 ? -4 : -50) + '%)' }"
          >{{ time(now) }}</b
        >
      </div>
    </div>
    <div class="legend">
      <span class="key"><i />已结束</span><span class="key"><i />进行中</span><span class="key"><i />预计</span
      ><small>点击部队或时段查看详情</small>
    </div>
    <div class="bottom">
      <section class="inset panel">
        <h2 v-if="view.upcoming.length">接下来 <small>预计时间</small></h2>
        <h2 v-else>最近动态 <small>结束时间</small></h2>
        <button
          v-for="(item, i) in view.upcoming.slice(0, 3)"
          :key="i"
          class="next"
          @click="
            select(
              item.team,
              view.lanes[item.team].list.find((s) => s.start === item.at || s.end === item.at),
            )
          "
        >
          <b>{{ stamp(item.at) }}</b
          >{{ item.label }}
        </button>
        <template v-if="!view.upcoming.length">
          <button v-for="(item, i) in recent" :key="i" class="next" @click="select(item.team, item)">
            <b>{{ stamp(item.end) }}</b
            >{{ view.lanes[item.team].name }} · {{ item.label }}
          </button>
          <p v-if="!recent.length">暂无今日记录。</p>
        </template>
      </section>
      <section class="inset panel detail" aria-live="polite">
        <h2>
          {{ lane.name }}　{{ focus?.label }}<small>{{ focus ? period(focus) : '' }}</small>
        </h2>
        <p>{{ detail }}</p>
        <p class="members" v-if="lane.party?.members.length">
          {{ lane.party.members.map((m) => m.label || m.name).join('、') }}
        </p>
        <small v-if="lane.team && state?.parties_observed_at"
          >{{ view.stale ? '上次编队' : '编队' }} · {{ state.parties_observed_at }} 同步</small
        >
        <small v-if="!lane.team">{{ jp ? '按本机时间显示日服定时任务' : '次日 04:00 刷新日课' }}</small>
      </section>
    </div>
  </section>
</template>
<style scoped src="./board.css"></style>
