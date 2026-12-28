<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import DeskTitle from './delegation/DeskTitle.vue'
import DeskIcon from './delegation/DeskIcon.vue'
import DelegateEditor from './delegation/DelegateEditor.vue'
import DelegateOverview from './delegation/DelegateOverview.vue'
import DelegateReview from './delegation/DelegateReview.vue'
import DelegateResult from './delegation/DelegateResult.vue'
import { names, provideDelegate, type Goal } from './delegation/useDelegate'

const { host, date, held, choices, plan, notice, loading, busy, hints, focus, editing, reviewing, refresh, review, budget } = provideDelegate()
const props = defineProps<{ visible?: boolean }>()
// 时间表和活动页都可能改动计划依据，回来重新核对，保留本次填写的选项。
watch(() => props.visible, visible => {
  if (visible && !busy.value && !held.value) void refresh()
})
const preferences = ref(false)
function preferencesSaved() {
  preferences.value = false
  void refresh()
}
const preferencesTarget = ref<HTMLElement>()
const flower = computed(() => plan.value?.flower)
defineExpose({ preferencesSaved, preferencesTarget, flower })
const content = ref<HTMLElement>()
const title = computed(() => {
  if (host.control.value === 'player') return '本丸交给你啦。'
  if (host.control.value === 'yielding') return '正在交接…'
  if (host.running.value) return '麻麻露正在忙。'
  if (reviewing.value) return '核对本次委托'
  return choices.goals.length ? choices.goals.map(key => names[key]).join('、') : '今天想做什么？'
})
async function open(key: Goal, showBudget = false) {
  const fromReview = reviewing.value
  reviewing.value = false
  focus.value = key
  editing.value = true
  await nextTick()
  if (showBudget && budget.value) {
    budget.value.open = true
    budget.value.querySelector('summary')?.focus({ preventScroll: true })
    budget.value.scrollIntoView({ block: 'nearest' })
    return
  }
  content.value?.focus({ preventScroll: true })
  if (fromReview || (content.value?.getBoundingClientRect().top ?? 0) > window.innerHeight / 2)
    content.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <section v-if="host.enabled.value" class="delegate" aria-label="今日委托">
    <DeskTitle title="今日委托" :status="held ? title : date" />
    <div class="tools" v-if="preferences">
      <strong>日课偏好</strong>
      <button class="start" @click="preferences = false">返回委托</button>
    </div>
    <div v-else class="tools">
      <div v-if="!reviewing" class="views" role="group" aria-label="委托视图">
        <button :aria-pressed="!editing" @click="editing = false"><DeskIcon icon="overview" />总览</button>
        <button :aria-pressed="editing" @click="open(focus)"><DeskIcon icon="edit" />分项调整</button>
      </div>
      <strong v-else>核对本次委托</strong>
      <button v-if="!reviewing" class="refresh" aria-label="刷新预览" title="刷新预览" :disabled="busy || loading" @click="refresh">
        <DeskIcon icon="refresh" /><span>刷新</span>
      </button>
      <button class="start" :disabled="host.changingControl.value || host.control.value === 'yielding' || busy || (!held && !reviewing && (loading || !plan?.ready || !!notice))" @click="review">
        {{ host.control.value === 'player' ? '交还麻麻露' : host.control.value === 'yielding' ? '正在交接…' : host.running.value ? '我要玩' : reviewing ? '返回修改' : '核对委托' }}
      </button>
    </div>
    <div ref="preferencesTarget" class="daily-preferences" v-show="preferences"></div>
    <template v-if="!preferences">
    <div v-if="notice || plan?.warnings.length" role="status" class="warn">
      <div v-if="notice">{{ notice }}　<button @click="refresh">重新预览</button></div>
      <div v-for="line in plan?.warnings" :key="line">{{ line }}</div>
    </div>
    <DelegateResult v-if="!reviewing && !editing" />
    <DelegateReview v-if="reviewing" @edit="open" />
    <template v-else>
      <div class="side">
        <fieldset>
          <legend>交给麻麻露</legend>
          <div class="list">
            <div v-for="(name, key) in names" :key="key" :class="{ chosen: editing && key === focus }">
              <input v-model="choices.goals" type="checkbox" :value="key" :aria-label="name" :disabled="busy" @change="focus = key" />
              <button :aria-pressed="editing && key === focus" @click="open(key)">
                <DeskIcon :icon="key" />
                <span><strong>{{ name }}</strong><small>{{ hints[key] }}</small></span>
              </button>
            </div>
          </div>
        </fieldset>
        <button class="prefs-link" :disabled="busy" @click="preferences = true">日课偏好　›</button>
        <div class="garden" aria-hidden="true"><img src="../../assets/onigiri.svg" alt="" /></div>
      </div>
      <div ref="content" class="delegate-content" tabindex="-1">
        <DelegateEditor v-if="editing" />
        <DelegateOverview v-else @edit="open" />
      </div>
    </template>
    <footer class="desk-status">
      <span><i :class="{ attention: notice || held || plan?.warnings.length }"></i>{{ loading && !held ? '正在核对…' : title }}</span>
      <span>{{ held ? '交接完成后，自动操作和排班都会暂停。' : '仅本次生效，原排班照常' }}</span>
      <span>已选 {{ choices.goals.length }} / 4</span>
    </footer>
    </template>
  </section>
</template>

<style scoped>
.delegate {
  display:grid; grid-template-columns:minmax(235px,29%) minmax(0,1fr);
  gap:10px 14px; padding:4px 12px 8px; margin-bottom:10px;
  color:#203d37; font-size:14px; line-height:1.55;
  background:var(--chrome); border:1px solid #385b53;
  box-shadow:inset 1px 1px white, inset -1px -1px #83968a, 2px 2px #173b322b;
}
.daily-preferences {
  grid-column:1/-1; min-width:0; padding:12px; background:#f2f5ec; border:1px solid #92a399;
  --ink:#203d37; --ink-dim:#52685b; --paper-line:#bfccbd; --line:#bfccbd;
  --paper-card:#fffefa; --paper:#fffefa; --paper-panel:#f2f5ec;
  --fox-gold-deep:#225e4e; --fox-gold:#225e4e; --fox-gold-pale:#e5eee2;
}
.daily-preferences:empty::after { content:'正在读取日课。如长时间没有显示，请到时间表刷新。' }
.prefs-link { width:100%; border:1px solid #9aa99d; padding:6px 12px; text-align:left; font:inherit; color:#25483f; background:#f8faf1; cursor:pointer }
.tools,.desk-status,.warn { grid-column:1/-1 }
.tools,.views,.tools button { display:flex; align-items:center; gap:7px }
.tools { padding:0 0 9px; border-bottom:1px solid #a4afa1; box-shadow:0 1px white }
.tools button:not(.start) { padding:6px 12px; color:inherit; border:1px solid transparent }
.views button[aria-pressed=true] {
  background:repeating-conic-gradient(#fff9 0 25%,transparent 25% 50%) 0/4px 4px,#e0e6d9;
  box-shadow:var(--inset);
}
.tools button:not(.start):hover { border-color:#819589; background:#fffefa }
.tools .refresh { margin-left:auto }
.tools .start { margin-left:auto; justify-content:center }
.refresh+.start { margin-left:0 }
.side { min-width:0; display:flex; flex-direction:column; gap:10px }
fieldset { min-width:0; margin:0; padding:4px 9px 10px; border:1px solid #9daea1; box-shadow:1px 1px white, inset 1px 1px white }
legend { padding:0 6px; font-weight:700; color:#254b41 }
.list>div { display:flex; align-items:center; gap:10px; padding:6px 8px }
.list>div + div { border-top:1px dotted #adbfb1 }
.list>div:hover { background:var(--wash) }
.list .chosen { background:#cedfd3; box-shadow:var(--inset) }
.list input { accent-color:var(--accent); margin:0; width:18px; height:18px; cursor:pointer; flex:none }
.list button { display:flex; gap:10px; align-items:center; min-height:48px; text-align:left; color:inherit; flex:1 }
.list svg { flex:none }
.list strong { font-size:15px }
.list small { margin-top:1px; line-height:1.4 }
.garden { width:min(100%,265px); margin:auto auto 0; aspect-ratio:3.45; background:url('../../assets/delegate-garden.svg') center bottom / contain no-repeat; display:flex; align-items:flex-end }
.garden img { width:17%; margin:0 0 4% 28%; image-rendering:pixelated }
.delegate-content { min-width:0; outline:none; display:grid; grid-template-columns:minmax(0,1fr) }
.warn { padding:8px 12px; background:#fff2d9; color:#825126; box-shadow:var(--inset) }
.desk-status { display:flex; gap:4px; font-size:13px; color:var(--quiet) }
.desk-status span { padding:3px 10px; box-shadow:var(--inset) }
.desk-status span:first-child { flex:1 }
.desk-status i { display:inline-block; margin-right:8px; height:9px; width:9px; border:1px solid #365e42; background:#6eb96b }
.desk-status i.attention { background:#f6b353 }
@media(max-width:800px) {
  .delegate { grid-template-columns:minmax(0,1fr); padding:4px 8px 8px; gap:8px }
  .garden,.list small,.refresh span,.desk-status span:nth-child(2) { display:none }
  .tools,.views,.tools button { gap:4px }
  .tools button:not(.start) { padding:6px 5px }
  .list { display:grid; grid-template-columns:1fr 1fr }
  .list>div { padding:0 6px }
  .list>div:nth-child(2) { border-top:0 }
  .list button { min-height:38px }
  .tools .refresh { min-width:32px; justify-content:center }
  fieldset { padding:0 6px 4px }
}
@media(max-width:360px) { .views svg { display:none } }
</style>

<style src="./delegation/delegate.css"></style>
