import { computed, inject, provide, type InjectionKey, reactive, ref, watch, type Ref } from 'vue'
import type { DelegateResult } from './resultModel'
import { api, type GuardPins } from '../../../api'

export const names = { daily: '日课', event: '活动', training: '练级', expedition: '远征' }
export type Goal = keyof typeof names
const recordKey = 'maamaru-cn-training-records'
const recordNumbers = [2, 3, 4, 5]
function readRecords(): number[] {
  try {
    const list: unknown = JSON.parse(localStorage.getItem(recordKey) ?? '[]')
    return recordNumbers.filter(n => Array.isArray(list) && list.includes(n))
  } catch { return [] }
}

const key: InjectionKey<ReturnType<typeof createDelegate>> = Symbol('delegate')
export function useDelegate() {
  return inject(key)!
}

export function provideDelegate() {
  const state = createDelegate()
  provide(key, state)
  return state
}

function createDelegate() {
  const host = inject<{
    submitted: Ref<string>, lastResult: Ref<DelegateResult | null>
    enabled: Ref<boolean>, running: Ref<boolean>, changingControl: Ref<boolean>
    control: Ref<'auto' | 'yielding' | 'player'>, handover: () => Promise<void>, pollStatus: () => Promise<void>
  }>('delegation')!
  const editing = ref(false)
  const focus = ref<Goal>('daily')
  const choices = reactive({ goals: ['daily', 'expedition'] as Goal[], eventMode: 'extra', eventRuns: 6, flowerTickets: 0, flowerRotation: null as number | null, reserveCash: 1000000, loops: 1, autoPractice: false as boolean | 'matchup', yosariTeam: null as number | null, team: 3,
    trainTeam: null as number | null, trainChapter: null as number | null, skipDispatch: [] as number[], kobanDispatch: false, kobanRepeats: 0,
    flowerLineup: false, trainMode: 'full', trainRetreat: null as boolean | null,
    trainGuards: null as GuardPins | null, trainIds: [] as string[], trainHorses: false, trainRecords: readRecords(), releaseBench: '', chapter: 1, map: 4, floor: 1 })
  const plan = ref<Awaited<ReturnType<typeof api.delegatePreview>>>()
  const flower = computed(() => plan.value?.flower)
  watch(() => choices.goals.join(','), () => { choices.flowerLineup = false })
  watch(() => choices.goals.includes('event'), active => {
    if (!active) {
      choices.flowerTickets = 0
      choices.flowerRotation = null
    }
  })
  watch(() => choices.goals.includes('expedition'), active => {
    if (!active) choices.kobanDispatch = false
  })
  watch(() => choices.kobanDispatch, enabled => {
    if (!enabled) choices.kobanRepeats = 0
  })
  watch(() => choices.eventRuns, n => {
    if (choices.flowerTickets > n) choices.flowerTickets = 0
  })
  const routes = computed(() => plan.value?.routeAdvice)
  const reviewing = ref(false)
  const busy = ref(false)
  const advice = computed(() => plan.value?.advice?.[focus.value] ?? [])
  const actions = computed(() => {
    const lines = plan.value?.details[focus.value] ?? []
    const hasTrainingSummary = focus.value === 'training' && choices.trainIds.length > 0
    return lines.slice(hasTrainingSummary ? 1 : 0, lines.length - advice.value.length)
  })
  const reviewAdvice = computed(() => Object.values(plan.value?.advice ?? {}).flat())
  const loading = ref(false)
  const notice = ref('')
  const selected = computed(() => choices.goals.includes(focus.value))
  const held = computed(() => host.control.value !== 'auto' || host.running.value)
  const date = new Date().toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })
  const departures = computed(() => plan.value?.dispatchBoard?.filter(row => row.destination))
  const expeditionHint = computed(() => {
    if (choices.goals.includes('expedition') && departures.value) {
      if (!departures.value.length) return '只收归来奖励'
      const again = choices.kobanDispatch && choices.kobanRepeats
      return '收取后派 ' + departures.value.length + ' 队' + (again ? ' · 最多再派 ' + again + ' 趟' : ' · 只派首趟')
    }
    if (plan.value?.details.expedition?.length === 1) return '只收归来奖励'
    if (!choices.kobanDispatch) return '收取奖励 · 按常用安排派遣'
    return choices.kobanRepeats ? '小判远征 · 每队最多续派 ' + choices.kobanRepeats + ' 趟' : '收取奖励 · 按秘宝缺口派首趟'
  })
  const hints = computed(() => ({
    daily: '签到、演练、异去等', event: flower.value?.upcoming ? (plan.value?.eventName || '预告') + ' · 秘宝之里即将开放' : plan.value?.eventName || '暂无可确认活动',
    training: choices.trainIds.length ? `点名 ${choices.trainIds.length} 振 · ${choices.loops} 圈` : `合战场 ${choices.chapter}-${choices.map} · ${choices.loops} 圈`,
    expedition: expeditionHint.value,
  }))
  let revision = 0
  const budget = ref<HTMLDetailsElement>()
  const staleBudget = ref(false)
  // 展开时只更新试算。核对单、授权额度和玩家正在编辑的选项仍走原来的刷新流程。
  watch(budget, (box, _, cleanup) => {
    if (!box) return
    let pending = false
    const visible = () => box.open && box.isConnected && !document.hidden && box.getClientRects().length > 0
    async function syncBudget() {
      if (!visible() || pending || loading.value || busy.value || reviewing.value || !plan.value) return
      const current = revision
      pending = true
      try {
        const updated = await api.delegatePreview(choices)
        if (current === revision && visible() && !reviewing.value && !busy.value) {
          plan.value.flower = updated.flower
          if (choices.kobanDispatch) {
            plan.value.dispatchChoices = updated.dispatchChoices
            plan.value.dispatchBoard = updated.dispatchBoard
            plan.value.details.expedition = updated.details.expedition
          }
          staleBudget.value = false
        }
      } catch {
        if (current === revision) staleBudget.value = true
      } finally { pending = false }
    }
    const timer = window.setInterval(syncBudget, 30000)
    box.addEventListener('toggle', syncBudget)
    document.addEventListener('visibilitychange', syncBudget)
    cleanup(() => {
      window.clearInterval(timer)
      box.removeEventListener('toggle', syncBudget)
      document.removeEventListener('visibilitychange', syncBudget)
    })
  })
  async function refresh() {
    reviewing.value = false
    const current = ++revision
    if (!host.enabled.value) return
    loading.value = true
    notice.value = ''
    try {
      const preview = await api.delegatePreview(choices)
      if (current === revision) {
        plan.value = preview
        staleBudget.value = false
        if (choices.releaseBench && choices.releaseBench !== preview.releaseOption?.key) {
          choices.releaseBench = ''
          return
        }
        return preview
      }
    } catch (err) {
      if (current === revision) notice.value = String(err instanceof Error ? err.message : err)
    } finally {
      if (current === revision) loading.value = false
    }
  }
  watch([() => choices.trainIds.join(','), () => choices.goals.includes('training'),
    () => choices.trainMode, () => choices.trainRetreat, () => choices.trainTeam, () => choices.trainChapter, () => choices.trainHorses, () => choices.trainGuards], () => {
    if (!choices.trainIds.length) {
      choices.trainMode = 'full'
      choices.trainRetreat = null
      choices.trainTeam = null
      choices.trainChapter = null
      choices.trainGuards = null
    }
    choices.releaseBench = ''
  })
  watch(() => choices.trainRecords, rows => {
    try { localStorage.setItem(recordKey, JSON.stringify(rows)) } catch { /* 仅本页有效 */ }
  })
  watch([choices, host.enabled], refresh, { immediate: true, deep: true })
  watch(host.running, running => { if (!running) refresh() })
  watch(held, () => { reviewing.value = false })
  async function review() {
    if (held.value) return host.handover()
    if (reviewing.value) {
      reviewing.value = false
      return
    }
    const preview = await refresh()
    if (preview?.ready && !preview.review?.length) {
      notice.value = '还没有收到核对单，请更新面板服务后重试'
      return
    }
    reviewing.value = !!preview?.ready && !held.value && !loading.value
  }
  async function start() {
    if (!reviewing.value || held.value || !host.enabled.value || host.changingControl.value) return
    if (busy.value || loading.value || !plan.value?.ready || notice.value) return
    busy.value = true
    try {
      const result = await api.run('workflow', { workflow_id: 'builtin-delegation', choices, signature: plan.value.signature, limits: plan.value.limits })
      if (!result.ok) throw new Error('未能启动委托')
      host.submitted.value = result.run_id ?? ''
      editing.value = false
      choices.flowerLineup = false
      choices.releaseBench = ''
      choices.flowerTickets = 0
      choices.flowerRotation = null
      await host.pollStatus()
    } catch (err) {
      notice.value = err instanceof Error ? err.message : '未确认委托状态，请刷新'
    } finally { busy.value = false; reviewing.value = false }
  }
  return { host, choices, focus, editing, plan, flower, routes, reviewing, busy, advice, actions, reviewAdvice, departures,
    loading, notice, selected, held, date, hints, budget, staleBudget, refresh, review, start, recordNumbers }
}
