<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import DelegateEditor from './delegation/DelegateEditor.vue'
import DelegateOverview from './delegation/DelegateOverview.vue'
import DelegateReview from './delegation/DelegateReview.vue'
import DelegateResult from './delegation/DelegateResult.vue'
import { names, provideDelegate, type Goal } from './delegation/useDelegate'

const { host, date, held, choices, plan, notice, loading, busy, hints, focus, editing, reviewing, refresh, review, budget } = provideDelegate()
const content = ref<HTMLElement>()
const title = computed(() => {
  if (host.control.value === 'player') return '本丸交给你啦。'
  if (host.control.value === 'yielding') return '正在交接…'
  if (host.running.value) return '麻麻露正在忙。'
  if (reviewing.value) return '核对本次委托'
  return choices.goals.length ? choices.goals.map(key => names[key]).join('、') : '今天想做什么？'
})
async function open(key: Goal, showBudget = false) {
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
  if ((content.value?.getBoundingClientRect().top ?? 0) > window.innerHeight / 2)
    content.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <section v-if="host.enabled.value" class="delegate" aria-label="今日委托">
    <header class="banner">
      <div>
        <small>今日委托　/　{{ date }}</small>
        <h2>{{ title }}</h2>
        <span>{{ held ? '交接完成后，自动操作和排班都会暂停。' : '只调整本次委托，原排班照常。' }}</span>
      </div>
      <div class="garden"><img src="../../assets/onigiri.svg" alt="" /></div>
      <button class="start" :disabled="host.changingControl.value || host.control.value === 'yielding' || busy || (!held && !reviewing && (loading || !plan?.ready || !!notice))" @click="review">
        {{ host.control.value === 'player' ? '交还麻麻露' : host.control.value === 'yielding' ? '正在交接…' : host.running.value ? '我要玩' : reviewing ? '返回修改' : '核对委托' }}
      </button>
    </header>
    <div v-if="notice || plan?.warnings.length" role="status" class="warn">
      <div v-if="notice">{{ notice }}　<button @click="refresh">重新预览</button></div>
      <div v-for="line in plan?.warnings" :key="line">{{ line }}</div>
    </div>
    <DelegateResult v-if="!reviewing && !editing" />
    <DelegateReview v-if="reviewing" />
    <template v-else>
      <div class="side">
        <section class="sheet">
          <h3>交给麻麻露</h3>
          <small>勾选要做的事，点名称调整</small>
          <div class="list">
            <div v-for="(name, key) in names" :key="key" :class="{ chosen: editing && key === focus }">
              <input v-model="choices.goals" type="checkbox" :value="key" :aria-label="name" :disabled="busy" @change="focus = key" />
              <button :aria-pressed="editing && key === focus" @click="open(key)">
                <strong>{{ name }}</strong><small>{{ hints[key] }}</small>
              </button>
            </div>
          </div>
        </section>
      </div>
      <div ref="content" class="delegate-content" tabindex="-1">
        <DelegateEditor v-if="editing" />
        <DelegateOverview v-else @edit="open" />
      </div>
    </template>
  </section>
</template>

<style scoped>
.delegate { display:grid; grid-template-columns:minmax(235px,32%) minmax(0,1fr); gap:16px; color:#213e36; font-size:14px; line-height:1.65; margin-bottom:10px; }
.banner { grid-column:1/-1; display:flex; justify-content:space-between; align-items:center; gap:18px; border-radius:17px; background:#e8f1de; font-size:13px }
.garden { flex:1; max-width:254px; height:74px; background:url('../../assets/delegate-garden.svg') right bottom / contain no-repeat; display:flex; align-items:flex-end; container-type:inline-size }
.garden img { width:17%; margin:0 0 4% 28% }
.list { margin:12px -10px -6px; display:grid; gap:5px }
.list>div { display:flex; align-items:center; gap:10px; padding:10px; border:1px solid transparent; border-radius:10px }
.list .chosen { background:#eef4e6; border-color:#89ad84 }
.list input { accent-color:#205840; width:20px; height:20px; margin:0; flex-shrink:0; cursor:pointer }
.list button { text-align:left; flex:1 }
.list strong { font-size:17px; color:#213e36 }
.list button::before { content:'›'; float:right; margin-top:8px }
.delegate-content { min-width:0; outline:none }
.banner { padding:12px 22px }
.list>div:hover { background:var(--wash) }
.list>div + div:not(.chosen) { border-top-color:var(--rule) }
.list button { min-height:46px }
.warn { grid-column:1/-1; padding:10px 14px; background:#fff2d9; border-radius:9px; color:#825126 }
@media (max-width:800px) {
  .delegate { grid-template-columns:minmax(0,1fr); gap:10px }
  .garden,.list small { display:none }
  .banner { gap:8px; padding:14px }
  .list { grid-template-columns:1fr 1fr; margin:8px 0 0 }
  .list>div { padding:4px 8px }
  .list button { min-height:36px }
  .list button::before { margin:0 }
  .list>div + div:not(.chosen) { border-color:transparent }
}
</style>

<style src="./delegation/delegate.css"></style>
