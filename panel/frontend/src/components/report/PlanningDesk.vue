<script setup lang="ts">
import { computed, inject, ref, watch, type Ref } from 'vue'
import DeskTitle from './delegation/DeskTitle.vue'
import DeskIcon from './delegation/DeskIcon.vue'

const props = defineProps<{ events: boolean; recoveryRunId?: string; waiting: number; goalCount: number }>()
const host = inject<{ enabled: Ref<boolean> }>('delegation')
const names = { today: '今日委托', schedule: '时间表', events: '活动情报', goals: '资源与目标' } as const
type Page = keyof typeof names
const pages = computed(() => (Object.keys(names) as Page[]).filter(key => {
  if (key === 'today') return host?.enabled.value
  if (key === 'events') return props.events
  return true
}))
const icons = { today: 'daily', schedule: 'schedule', events: 'event', goals: 'goals' } as const
const current = ref<Page>(props.recoveryRunId || !host?.enabled.value ? 'schedule' : 'today')
function show(key: Page) {
  if (pages.value.includes(key)) current.value = key
}
watch(pages, available => {
  if (!available.includes(current.value)) current.value = 'schedule'
})
watch(() => props.recoveryRunId, id => { if (id) show('schedule') })
defineExpose({ show })
</script>

<template>
  <div class="planning-desk">
    <nav class="game-tabs" aria-label="规划分区">
      <button v-for="key in pages" :key="key" type="button" :aria-pressed="current === key" @click="show(key)">
        <DeskIcon :icon="icons[key]" />
        <span>{{ names[key] }}</span>
        <b v-if="key === 'schedule' && waiting" :aria-label="waiting + ' 项后续安排'">{{ waiting }}</b>
        <b v-if="key === 'goals' && goalCount">{{ goalCount }}</b>
      </button>
    </nav>
    <!-- 时间表向活动和预算提供数据。隐藏时保留订阅、表单和已核对的委托。 -->
    <section v-for="key in pages" v-show="current === key" :key="key" :aria-label="names[key]"
      :class="key === 'today' ? 'today' : 'folder'">
      <DeskTitle v-if="key !== 'today'" :title="names[key]" />
      <slot :name="key" :visible="current === key" />
    </section>
  </div>
</template>

<style scoped>
.planning-desk { min-width:0; color:#203d37; --desk-border:#385b53; --desk-bg:#e9ede3 }
nav { display:flex; gap:3px; align-items:end; padding-left:6px }
nav button {
  display:flex; align-items:center; justify-content:center; gap:7px; font:inherit;
  font-size:14px; font-weight:600; cursor:pointer; min-height:35px; padding:5px 16px;
  background:#dbe1d5; color:#40534d; border:1px solid #8c9b90; border-bottom:0;
  border-radius:4px 4px 0 0; box-shadow:inset 1px 1px #fff, inset -1px 0 #a9b2a6;
}
nav button:hover { background:#f4f7ef }
nav button[aria-pressed=true] {
  padding-top:7px; min-height:40px; background:var(--desk-bg); color:#174838;
  border-color:var(--desk-border); box-shadow:inset 0 3px #367664, inset 1px 4px white;
}
nav b { color:white; background:#476d5c; padding:0 4px; font-size:12px; font-variant-numeric:tabular-nums }
.folder {
  display:grid; grid-template-columns:minmax(0,1fr); gap:10px; padding:4px 12px 12px;
  background:var(--desk-bg); border:1px solid var(--desk-border); color:#203d37;
  box-shadow:inset 1px 1px white, inset -1px -1px #83968a, 2px 2px #173b322b;
  --ink:#203d37; --ink-dim:#52685b; --paper-line:#bfccbd; --line:#bfccbd;
  --paper-card:#fffefa; --paper:#fffefa; --paper-panel:#f2f5ec;
  --fox-gold-deep:#225e4e; --fox-gold:#6b927c; --fox-gold-pale:#e5eee2;
}
.folder :deep(:is(.timeline-card,.event-timeline-card,.briefing-form,.event-points-history,
  .planning-form,.planning-goal,.resource-watch,.koban-watch,.forge-pity-wrap,.budget-disclosure)) {
  min-width:0; border:1px solid #a3b2a6; border-radius:0; color:var(--ink);
  background:var(--paper-card); box-shadow:inset 1px 1px #d6dfd4,1px 1px white;
}
.folder :deep(:is(.planning-toolbar,.planning-focus,.tl-card-head,.timeline-heading)) {
  border-radius:0; border-bottom:1px solid var(--paper-line); padding-bottom:8px
}
.folder :deep(:is(.planning-toolbar,.tl-card-actions,.koban-watch,.planning-form-actions) button:not(.planning-close)) {
  border:1px solid #859889; border-radius:0; background:var(--desk-bg); color:var(--ink);
  box-shadow:inset 1px 1px white,inset -1px -1px #bbc6b9; padding:5px 12px;
}
.folder :deep(:is(.planning-form-actions,.briefing-setup) button.primary) { background:#205840; color:white; border:1px solid #143f33; border-radius:0; box-shadow:inset 1px 1px #80ae93; padding:6px 12px }
.folder :deep(:is(.planning-form,.planning-focus,.briefing-setup) :is(input,select)) {
  background:white; color:var(--ink); border-radius:0; border:1px solid #9cae9e; box-shadow:inset 1px 1px #d1d8ce
}
.folder :deep(.tl-card-actions time) { border-radius:0; font-size:12px }
.folder :deep(:is(.briefing-form h2,.daily-heading h3)) { font-size:18px }
@media (max-width:800px) { .folder { padding:4px 8px 8px } }
@media (max-width:700px) {
  nav { padding:0; gap:2px }
  nav button,nav button[aria-pressed=true] { padding:6px 2px; flex:1; gap:3px; position:relative; flex-direction:column; font-size:12px; line-height:1.3 }
  nav b { position:absolute; top:4px; right:2px }
}
</style>
