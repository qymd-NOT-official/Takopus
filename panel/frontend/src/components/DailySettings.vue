<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { osakaRecommendation, type OsakaPaceRun } from './osakaRecommendation'
import { api } from '../api'
import { dailySettingsSource } from './dailySettingsSource'
import AdvancedSettingLink from './AdvancedSettingLink.vue'
import ParamField from './ParamField.vue'
import SwordListDrawer from './SwordListDrawer.vue'
import { matchesRule } from '../visibility'
import { raidDayRecommendation } from './report/planningLinkModel'
import { activityTypes, autoActivityType, compileDaily, listJumpDraft, makeNode, scheduledPreset, scheduleFlagsOf, withRecommendedRuns, type DailyRow } from './dailySettingsModel'
import type { DayTimeline, ScriptParams, WorkflowNode, WorkflowNodeDef, WorkflowPreset } from '../types'
function clone<T>(value: T): T { return JSON.parse(JSON.stringify(value)) as T }
const props = defineProps<{ timeline?: DayTimeline; preferencesTarget?: HTMLElement; server?: string; activeScript?: string | null }>()
const source = dailySettingsSource(props.server)
const emit = defineEmits<{preferencesSaved: []; saved: []; openDismantleList: []; paramsSaved: [params: ScriptParams]}>()
const defs = ref<WorkflowNodeDef[]>([])
const rows = ref<DailyRow[]>([])
const preset = ref<WorkflowPreset | null>(null)
const tail = ref<WorkflowNode[]>([])
const selected = ref('signin')
const busy = ref(false)
const loading = ref(true)
const message = ref('')
const after = ref<WorkflowPreset['after']>('none')
const startTime = ref('')
const autoSchedule = ref(false)
const autoExecutePlan = ref(false)
const trainingAutoSend = ref(false)
const osakaRuns = ref<OsakaPaceRun[]>([])
const osakaPaceError = ref(false)
const clock = ref(new Date())
const clockTimer = window.setInterval(() => { clock.value = new Date() }, 30000)
onUnmounted(() => window.clearInterval(clockTimer))
const osakaAdvice = computed(() => {
  const node = rows.value.find(row => row.id === 'activity')?.nodes[0]
  return osakaRecommendation(osakaRuns.value, node?.params.select_floor ? Number(node.params.target_floor ?? 81) : null, startTime.value, clock.value)
})
function applyOsakaAdvice() {
  clock.value = new Date()
  const node = rows.value.find(row => row.id === 'activity')?.nodes[0]
  if (node?.type === 'osaka' && osakaAdvice.value.runs > 0) node.params.runs = osakaAdvice.value.runs
}
const plannedExpeditions = ref(true)
const running = ref(false)
const defaultLabels = ref<string[]>([])
const ready = computed(() => source.scripted ? rows.value.length > 0 : !!preset.value)
watch(() => props.activeScript, script => { running.value = !!script })
const useRecommendedRuns = ref(false)
const manualActivityParams = ref<WorkflowNode['params'] | null>(null)
const savedSignature = ref('')
const activityNotice = ref('')
const settingsSignature = computed(() => JSON.stringify([rows.value, useRecommendedRuns.value, manualActivityParams.value]))
const scheduleMessage = ref('')
const unsaved = computed(() => !loading.value && settingsSignature.value !== savedSignature.value)
const recommendation = computed(() => {
  if (!props.timeline) return null
  const result = raidDayRecommendation(props.timeline, rows.value.find(r => r.id === 'activity')?.nodes[0]?.type === 'raid')
  return result && result.runs > 99 ? {...result, available: false, reason: '本次建议超过 99 圈，请先调整活动目标或使用手动圈数。'} : result
})
const activeRow = computed(() => rows.value.find(r => r.id === selected.value))
const activityOptions = computed(() => (props.timeline?.gameplay_options || []).filter(o => o.available && o.script !== 'yosari' && o.script !== 'sortie'))
const enabledCount = computed(() => rows.value.filter(r => r.enabled).length)
function definition(type: string) { return defs.value.find(d => d.type === type) }
const activeHasParameters = computed(() => activeRow.value?.nodes.some(node => node.type === 'dismantle' || !!definition(node.type)?.params.length))
const simpleDescription = computed(() => ({signin: '签到加领取万屋的暖心礼包。', naihanka: '开工后安排内番，已经安排过时自动跳过。', rewards: '领取已完成任务的奖励。', inbox: '领取杂物箱里的物品。', scan: '查看待领邮件的到期时间。提醒渠道在「设置 → 收件箱体检」选择。', sugar: '日课收工前执行炼糖。'}[activeRow.value?.id || ''] || '无需额外设置，开工后会按顺序处理。'))
function valueFor(node: WorkflowNode, key: string) {
  if (source.scripted && key === 'steps') return [definition(node.type)?.label]
  return node.params[key] ?? definition(node.type)?.params.find(f => f.key === key)?.default
}
function summary(row: DailyRow) {
  return row.nodes.map(node => {
    const fields = (definition(node.type)?.params || []).filter(f => f.type !== 'note' && matchesRule(f.visibleWhen, key => valueFor(node, key)))
    const parts = fields.slice(0, 2).map(f => {
      const value = node.params[f.key] ?? f.default
      const option = f.options?.find(o => String(Array.isArray(o) ? o[0] : o) === String(value))
      return `${f.label}：${Array.isArray(option) ? option[1] : typeof value === 'boolean' ? value ? '开启' : '关闭' : value ?? ''}`
    })
    if (node.type === 'pumpkin' && watchListOf(node).length) parts.push(`目标 ${watchListOf(node).length} 把`)
    return parts.join(' · ')
  }).filter(Boolean).join('；') || '无需额外设置'
}
async function load() {
  loading.value = true; message.value = ''
  try {
    const settings = await source.load(activityOptions.value.map(option => option.script))
    defs.value = settings.defs
    rows.value = settings.rows
    running.value = settings.running
    defaultLabels.value = settings.defaults
    preset.value = settings.preset
    if (!preset.value) {
      selected.value = rows.value[0].id
      savedSignature.value = settingsSignature.value
      return
    }
    const draft = 'draft' in settings ? settings.draft : null
    const previousActivity = preset.value.daily_ui?.rows.find(row => row.id === 'activity')?.nodes[0]?.type
      || preset.value.nodes.find(node => activityTypes.includes(node.type))?.type
      || String(preset.value.nodes.find(node => node.type === 'daily_sortie')?.params.sortie_mode || '')
    tail.value = clone(preset.value.nodes.filter(n => ['snapshot', 'ledger_sync'].includes(n.type)))
    useRecommendedRuns.value = (draft || preset.value).daily_ui?.useRecommendedRuns === true
    manualActivityParams.value = clone((draft || preset.value).daily_ui?.manualActivityParams ?? null)
    plannedExpeditions.value = preset.value.daily_ui?.plannedExpeditions !== false
    after.value = preset.value.after || 'none'; startTime.value = preset.value.daily_ui?.startTime || ''
    const flags = scheduleFlagsOf(preset.value.daily_ui)
    autoSchedule.value = flags.autoSchedule
    autoExecutePlan.value = flags.autoExecutePlan
    const currentActivity = rows.value.find(row => row.id === 'activity')?.nodes[0]?.type
    const changed = !!previousActivity && !!currentActivity && previousActivity !== currentActivity
    if (currentActivity !== 'raid') { useRecommendedRuns.value = false; manualActivityParams.value = null }
    const newActivity = rows.value.find(row => row.id === 'activity')?.nodes[0]
    const teamNotice = currentActivity === 'hyakki' ? '百鬼夜行固定使用第一部队。'
      : newActivity?.params.team_no != null ? '请核对出阵部队。' : ''
    activityNotice.value = changed ? `原来的${definition(previousActivity)?.label || previousActivity}已不在当期活动中，已切换为${definition(currentActivity!)?.label || currentActivity}。${teamNotice}请确认设置后保存。` : ''
    savedSignature.value = (changed || draft) ? '' : settingsSignature.value
  } catch (err) { message.value = err instanceof Error ? err.message : '日课加载失败' }
  finally { loading.value = false }
}
function changeActivity(event: Event) {
  if (useRecommendedRuns.value) setRecommendedRuns(false)
  const type = (event.target as HTMLSelectElement).value
  const row = rows.value.find(r => r.id === 'activity')!
  row.nodes = [makeNode(type, defs.value)]
}
function setRecommendedRuns(enabled: boolean) {
  const node = rows.value.find(row => row.id === 'activity')?.nodes[0]
  if (!node || node.type !== 'raid') return
  if (enabled) {
    if (!recommendation.value?.available) return
    manualActivityParams.value = clone(node.params)
    node.params = withRecommendedRuns(node, recommendation.value.runs).params
  } else if (manualActivityParams.value) node.params = clone(manualActivityParams.value)
  useRecommendedRuns.value = enabled
}
const pumpkinDrawerNode = ref<WorkflowNode | null>(null)
function watchListOf(node: WorkflowNode): string[] {
  const raw = node.params.watch
  return Array.isArray(raw)
    ? raw.map(String)
    : String(raw || '').replace(/，/g, ',').split(',').map(name => name.trim()).filter(Boolean)
}
function openDismantleList() {
  if (preset.value) listJumpDraft.value = {...clone(preset.value), nodes: compileDaily(rows.value, tail.value), after: after.value,
    daily_ui: { rows: clone(rows.value), startTime: startTime.value, plannedExpeditions: plannedExpeditions.value, useRecommendedRuns: useRecommendedRuns.value, autoSchedule: autoSchedule.value, autoExecutePlan: autoExecutePlan.value, manualActivityParams: manualActivityParams.value ? clone(manualActivityParams.value) : undefined }}
  emit('openDismantleList')
}
async function saveExpeditionPrefs(rounds: number, teams: number[]) {
  busy.value = true
  try { await api.setExpeditionHelpPrefs(rounds, teams); emit('saved') }
  catch (err) { scheduleMessage.value = err instanceof Error ? err.message : '远征偏好没有保存成功' }
  finally { busy.value = false }
}
async function saveTrainingAutoSend(event: Event) {
  // 全局配置（touken.json），保存即生效，不属于这份日课预设
  const enabled = (event.target as HTMLInputElement).checked
  busy.value = true
  try {
    await api.setTrainingAutoSend(enabled)
    trainingAutoSend.value = enabled
    message.value = enabled ? '自动送修行已开启：见申请就送，每次烧一套修行道具' : '自动送修行已关闭：申请一律婉拒'
    emit('saved')
  } catch (err) { message.value = err instanceof Error ? err.message : '自动送修行没有保存成功' }
  finally { busy.value = false }
}
async function setResourceFocus(event: Event) {
  busy.value = true
  try { await api.setExpeditionResourceFocus((event.target as HTMLSelectElement).value); emit('saved') }
  catch (err) { scheduleMessage.value = err instanceof Error ? err.message : '远征偏好没有保存成功' }
  finally { busy.value = false }
}
function setRounds(event: Event) { void saveExpeditionPrefs(Number((event.target as HTMLSelectElement).value), props.timeline!.expedition_help.available_teams) }
function toggleTeam(team: number) {
  const teams = props.timeline!.expedition_help.available_teams
  void saveExpeditionPrefs(props.timeline!.expedition_help.rounds_per_team, teams.includes(team) ? teams.filter(t => t !== team) : [...teams, team].sort())
}
function workflowDraft(current: WorkflowPreset): WorkflowPreset {
  const activityNode = rows.value.find(row => row.id === 'activity')?.nodes[0]
  if (useRecommendedRuns.value && activityNode?.type === 'raid') {
    if (!recommendation.value?.available) throw new Error(recommendation.value?.reason || '暂时没有可用的建议圈数')
    activityNode.params = withRecommendedRuns(activityNode, recommendation.value.runs).params
  }
  const nodes = compileDaily(rows.value, tail.value)
  const activity = rows.value.find(r => r.id === 'activity')
  const activityType = activity?.nodes[0]?.type
  if (activity?.enabled && activityType !== autoActivityType && !activityOptions.value.some(d => d.script === activityType)) throw new Error('当前选择的活动未开放，请更换活动或取消勾选')
  return {...current, nodes, daily_mode: true,
    daily_ui: {startTime: '', ...current.daily_ui, rows: clone(rows.value), useRecommendedRuns: useRecommendedRuns.value,
      manualActivityParams: manualActivityParams.value ? clone(manualActivityParams.value) : undefined}}
}
async function save(start = false, schedule = false) {
  if (!ready.value || busy.value) return
  const feedback = schedule ? scheduleMessage : message
  busy.value = true
  feedback.value = ''
  try {
    running.value = (await source.status()).running
    if (running.value) throw new Error('当前任务收工后再调整日课')
    if (!schedule && !enabledCount.value) throw new Error('先勾选一项日课')
    if (!source.scripted && start && (!schedule || !startTime.value)) throw new Error('请填写预约时间')
    const current = preset.value
    const draft = current && (schedule ? scheduledPreset(current, {
      startTime: startTime.value, plannedExpeditions: plannedExpeditions.value,
      autoSchedule: autoSchedule.value, autoExecutePlan: autoExecutePlan.value,
    }, after.value) : workflowDraft(current))
    const result = await source.save(rows.value, draft)
    if (result.params) emit('paramsSaved', result.params)
    if (result.preset) {
      preset.value = result.preset
      emit('saved')
    }
    if (!schedule) {
      if (result.preset?.daily_ui) rows.value = clone(result.preset.daily_ui.rows)
      savedSignature.value = settingsSignature.value
      activityNotice.value = ''
      if (!source.scripted) emit('preferencesSaved')
    }
    feedback.value = start ? await source.start(result.params) : schedule ? '定时设置已保存' : source.scripted ? '日课设置已保存' : ''
  } catch (err) { feedback.value = err instanceof Error ? err.message : '保存失败，请重试' }
  finally { busy.value = false }
}
onMounted(load)
onMounted(async () => {
  if (source.scripted) return
  // 开关读不到就保持关（安全默认），不挡日课设置页本身
  try { trainingAutoSend.value = (await api.trainingAutoSend()).enabled }
  catch { trainingAutoSend.value = false }
})
onMounted(async () => {
  if (source.scripted) return
  try { osakaRuns.value = (await api.dataRuns(100, undefined, Date.now() / 1000 - 14 * 86400, undefined, undefined, '', 'osaka')).items }
  catch { osakaPaceError.value = true }
})
async function stopToday() {
  busy.value = true
  try {
    const feedback = source.scripted ? message : scheduleMessage
    feedback.value = await source.stop()
    running.value = (await source.status()).running
    if (!source.scripted) emit('saved')
  } catch (err) { (source.scripted ? message : scheduleMessage).value = err instanceof Error ? err.message : '暂时没能叫停，请重试' }
  finally { busy.value = false }
}
async function stopExpeditions() {
  busy.value = true
  try {
    scheduleMessage.value = (await api.stopExpeditions()).message
    emit('saved')
  } catch (err) { scheduleMessage.value = err instanceof Error ? err.message : '远征安排未能关闭，请重试' }
  finally { busy.value = false }
}
</script>

<template>
  <section v-if="!source.scripted" class="daily-settings" aria-label="定时开工">
    <header class="daily-heading"><h3>定时开工</h3></header>
    <p class="daily-muted">按已保存的日课偏好开工。临时委托里的改动不带入排班。</p>
    <p v-if="scheduleMessage || !ready" role="status">{{ loading ? '正在读取排班…' : scheduleMessage || message }}</p>
    <button v-if="!loading && !ready" @click="load">重新加载</button>
    <div v-if="ready" class="daily-settings-footer">
      <label>开始时间<input v-model="startTime" type="time" :disabled="busy || running" /><small>留空不预约</small></label>
      <label class="daily-autoschedule"><input v-model="autoSchedule" type="checkbox" :disabled="busy || running" /><span>每天自动预排这段日课<small v-if="autoSchedule && !startTime">还没填开始时间，自动预排不会生效</small></span></label>
      <div class="daily-option-with-help">
        <label class="daily-autoschedule"><input v-model="autoExecutePlan" type="checkbox" :disabled="busy || running || !autoSchedule" /><span>到点执行日课和推荐时段<small v-if="autoExecutePlan && !autoSchedule">需要先开上面的「每天自动预排这段日课」</small></span></label>
        <button type="button" class="daily-help" popovertarget="daily-auto-execute-help" aria-label="到点执行日课和推荐时段说明">?</button>
        <p id="daily-auto-execute-help" class="daily-help-copy" popover="auto">每天到点自动执行已保存的日课，同时采纳远征建议和活动时段。</p>
      </div>
      <label>结束后<select v-model="after" :disabled="busy || running"><option value="none">留在本丸</option><option value="logout">退出游戏</option><option value="shutdown">退出游戏并关闭模拟器</option><option value="sleep">退出游戏、关闭模拟器并休眠电脑</option></select></label>

    </div>
    <section v-if="!loading && preset && timeline" class="daily-planned-expeditions">
      <div class="daily-expedition-title">
        <label><input v-model="plannedExpeditions" type="checkbox" :disabled="busy || running" /> <strong>规划远征</strong></label>
        <button type="button" class="daily-help" popovertarget="daily-expedition-help" aria-label="规划远征说明">?</button>
        <p id="daily-expedition-help" class="daily-help-copy" popover="auto">开工时一起安排远征；取消预约会取消这次带出的远征，保留单独安排的班次。关闭远征安排则取消全部待派班次，日课继续执行。</p>
      </div>
      <label>优先攒什么 <select :value="timeline.expedition_help.resource_focus || ''" :disabled="busy || running" @change="setResourceFocus"><option value="">按资源缺口推荐</option><option v-for="resource in ['小判','木炭','玉钢','冷却材','砥石','委托符','加速符']" :key="resource" :value="resource">{{ resource }}</option></select></label>
      <label>每队 <select :value="timeline.expedition_help.rounds_per_team" :disabled="busy || running" @change="setRounds"><option v-for="n in [0,1,2,3,4,5]" :value="n" :key="n">{{ n }} 次</option></select></label>
      <div class="daily-team-picker"><span>部队</span> <button v-for="team in [1,2,3,4,5]" :key="team" :aria-pressed="timeline.expedition_help.available_teams.includes(team)" :disabled="busy || running" @click="toggleTeam(team)" :aria-label="`规划远征部队${team}`">{{ ['一','二','三','四','五'][team - 1] }}</button></div>
      <button v-if="timeline.expedition_schedule_enabled || timeline.expeditions.some(slot => slot.will_run && slot.state !== 'running' && slot.state !== 'dispatched')" class="daily-save" type="button" :disabled="busy" @click="stopExpeditions">关闭远征安排</button>
    </section>

    <div v-if="ready" class="daily-start timer-actions">
      <button class="daily-stop" :disabled="busy" @click="stopToday">取消本次排班</button>
      <div>
        <button class="daily-save" :disabled="busy || running" @click="save(false, true)">保存定时设置</button>
        <button v-if="startTime" class="primary" :disabled="busy || running" @click="save(true, true)">预约 {{ startTime }} 开工</button>
      </div>
    </div>
    <p v-if="startTime" class="daily-muted">预约会替换现有任务时段，并按建议安排活动。独立的远征排班保留。</p>
  </section>
  <!-- 同一份日课只加载一次，两个视图各自保存自己负责的字段。 -->
  <Teleport v-if="source.scripted || preferencesTarget" :disabled="source.scripted" :to="preferencesTarget || 'body'">
  <section class="daily-settings preferences" aria-label="日课设置">
    <h3 v-if="source.scripted">日服日课</h3>
    <p v-else class="daily-muted">保存后用于日课委托和定时开工。想按自己的顺序跑，可以去流程搭建复制日课。</p>
    <p v-if="activityNotice" class="daily-muted" role="status">{{ activityNotice }}</p>
    <p v-if="unsaved" class="daily-muted">有未保存的修改</p>
    <p v-if="message && (!unsaved || !message.startsWith('日课设置已保存'))" role="status">{{ message }}</p>
    <p v-if="loading">正在取出日课设置…</p>
    <div v-if="!loading && ready" class="daily-settings-layout">
      <aside class="daily-checklist"><div class="daily-list-heading"><strong>日课项目</strong><small>{{ enabledCount }} 项</small></div>
        <div v-for="row in rows" :key="row.id" class="daily-check-row" :class="{selected: selected === row.id}">
          <input v-model="row.enabled" type="checkbox" :aria-label="`执行${row.label}`" :disabled="busy || running" />
          <button type="button" :aria-pressed="selected === row.id" @click="selected = row.id"><strong>{{ row.label }}</strong><small v-if="!source.scripted && ['expedition','repair','sugar','custom','rewards'].includes(row.id)" class="daily-optional">仅定时</small></button>
          <button class="daily-gear" type="button" :aria-label="`${row.label}设置`" @click="selected = row.id">⚙</button>
        </div>
        <div class="daily-select-actions"><button :disabled="busy || running" @click="rows.forEach(r => r.enabled = defaultLabels.includes(r.label))">{{ source.scripted ? '恢复日常勾选' : '日常全选' }}</button><button :disabled="busy || running" @click="rows.forEach(r => r.enabled = false)">清空</button></div>
      </aside>
      <section v-if="activeRow" class="daily-parameters" :aria-label="`${activeRow.label}参数`">
        <div class="daily-parameter-heading"><h4>{{ activeRow.label }}</h4><small>{{ activeRow.enabled ? '已勾选' : '未勾选' }}</small></div><p v-if="activeRow.id === 'practice'" class="daily-summary">挑最简单的打，不打丙子椒林剑。</p><p v-else-if="summary(activeRow) !== '无需额外设置'" class="daily-summary">{{ summary(activeRow) }}</p>
        <p v-if="!source.scripted && ['expedition','repair','sugar','custom','rewards'].includes(activeRow.id)" class="daily-muted">此项只调整定时日课。委托结束时会单独检查任务角标。</p>
        <p v-if="!source.scripted && activeRow.id === 'activity'" class="daily-muted">勾选后，委托会按当期活动安排最多 6 次。下方玩法和圈数只用于定时日课。</p>
        <p v-if="!source.scripted && activeRow.id === 'yosari'" class="daily-muted">委托按今天合计 3 次计算，定时日课使用下方次数。</p>
        <p v-if="activeRow.id === 'expedition'" class="daily-muted">日课执行到这里时，按指定部队和地图派遣一次；时间表里的远征排班另行安排。</p>
        <p v-if="!activeRow.enabled" class="daily-muted">这项今天没有勾选，仍可提前调整设置。</p>
        <label v-if="activeRow.id === 'activity'" class="daily-activity">活动玩法
          <select :value="activeRow.nodes[0]?.type || ''" :disabled="busy || running" @change="changeActivity">
            <option value="" disabled>选择当期活动</option>
            <option v-if="definition(autoActivityType)" :value="autoActivityType">自动编队并出阵</option>
            <option v-if="activeRow.nodes[0] && activeRow.nodes[0].type !== autoActivityType && !activityOptions.some(o => o.script === activeRow!.nodes[0]?.type)" :value="activeRow.nodes[0].type">{{ definition(activeRow.nodes[0].type)?.label || activeRow.nodes[0].type }}（原有安排）</option>
            <option v-for="option in activityOptions" :key="option.script" :value="option.script">{{ option.label }}</option>
          </select>
        </label>
        <p v-if="activeRow.id === 'activity' && activeRow.nodes[0]?.type === autoActivityType" class="daily-muted">按当期活动和刀帐挑人，换好部队后用已有令牌打一局。支持百鬼夜行（固定第一部队）和江户城。</p>
        <div v-if="activeRow.id === 'activity' && activeRow.nodes[0]?.type === 'raid'" class="daily-recommendation">
          <label><input type="checkbox" :checked="useRecommendedRuns" :disabled="busy || running || (!useRecommendedRuns && !recommendation?.available)" @change="setRecommendedRuns(($event.target as HTMLInputElement).checked)" /> 使用建议圈数</label>
          <p class="daily-muted">{{ recommendation?.available ? `本次建议 ${recommendation.runs} 圈` : recommendation?.reason }}<template v-if="useRecommendedRuns"> · 手形不足时使用小判补充</template></p>
        </div>
        <div v-if="activeRow.id === 'activity' && activeRow.nodes[0]?.type === 'osaka'" class="daily-recommendation">
          <button type="button" :disabled="busy || running || !osakaAdvice.runs" @click="applyOsakaAdvice">推荐圈数（凌晨 3 点前）：{{ osakaAdvice.runs || '暂无' }}<template v-if="osakaAdvice.runs"> 圈 · 填入</template></button>
          <p class="daily-muted">{{ osakaPaceError ? '圈速记录暂时没读到，请重新打开后再试。' : osakaAdvice.reason }}</p>
          <p class="daily-muted">预计三点前收工，给任务奖励和杂物箱留到四点；这是本次估算，保存后不会自动改圈数，也不是到点强停。</p>
        </div>
        <p v-if="!activeHasParameters && activeRow.nodes.length" class="daily-muted">{{ simpleDescription }}</p>
        <template v-if="activeHasParameters">
        <fieldset v-for="(node, index) in activeRow.nodes" :key="`${activeRow.id}-${index}-${node.type}`" :disabled="busy || running">
          <legend v-if="activeRow.nodes.length > 1">{{ definition(node.type)?.label || node.type }}</legend>
          <button v-if="node.type === 'dismantle'" type="button" @click="openDismantleList">刀解名单 →</button>
          <div class="daily-fields">
            <template v-for="field in definition(node.type)?.params || []" :key="field.key">
              <ParamField v-if="matchesRule(field.visibleWhen, key => valueFor(node, key)) && !(activeRow.id === 'activity' && useRecommendedRuns && ['runs', 'auto_refill'].includes(field.key))" :field="field" :model-value="node.params[field.key] ?? field.default" @update:model-value="node.params[field.key] = $event" />
            </template>
          </div>
          <div v-if="node.type === 'pumpkin'" class="daily-advanced">
            <span class="advanced-settings-label">特有高级设置</span>
            <AdvancedSettingLink
              title="南瓜目标名单"
              :summary="watchListOf(node).length ? `已选 ${watchListOf(node).length} 把` : '未指定目标'"
              @open="pumpkinDrawerNode = node"
            />
          </div>
          <p v-if="!definition(node.type)?.params.length" class="daily-muted">无需设置，开工后会按顺序处理。</p>
        </fieldset>
        </template>
        <p v-if="source.scripted" class="daily-muted">每项结束后核对是否回到本丸，无法确认时停止后续项目。</p>
        <p v-else-if="activeRow.nodes.length" class="daily-muted">出错时会跳过这一步，同时尝试返回本丸，成功返回本丸后进行下一步。</p>
        <p v-if="!activeRow.nodes.length">当前没有可用的活动玩法。</p>
      </section>
    </div>


    <footer v-if="ready" class="daily-settings-footer">
      <template v-if="!source.scripted">
      <div class="daily-option-with-help">
        <label class="daily-autoschedule"><input type="checkbox" :checked="trainingAutoSend" :disabled="busy || running" @change="saveTrainingAutoSend" /><span>自动送修行<small>开关一按即生效，存在游戏配置里，不属于这份日课预设</small></span></label>
        <button type="button" class="daily-help" popovertarget="daily-training-send-help" aria-label="自动送修行说明">?</button>
        <p id="daily-training-send-help" class="daily-help-copy" popover="auto">开了就见申请就送：扫地遇到「修行启程」直接点确认送走，每次烧一套修行道具，96 小时后回来。没全图鉴、或不想送谁的，别开。</p>
      </div>
      </template>
      <div class="daily-start">
        <button v-if="source.scripted && activeScript === source.daily" class="daily-stop" :disabled="busy" @click="stopToday">停止日课</button>
        <div>
          <button :class="source.scripted ? 'daily-save' : 'primary'" :disabled="busy || running" @click="save(false)">{{ source.scripted ? '保存设置' : '保存偏好并返回' }}</button>
          <button v-if="source.scripted" class="primary" :disabled="busy || running || !enabledCount" @click="save(true)">立即执行日课</button>
        </div>
      </div>
    </footer>
    <button v-if="!loading && !ready" @click="load">重新加载</button>
    <SwordListDrawer
      :open="pumpkinDrawerNode !== null"
      title="南瓜目标名单"
      description="只用于这份日课安排里的南瓜出阵。认出名单外的刀会烧更新令牌换板子；留空则不筛选目标。"
      :model-value="pumpkinDrawerNode ? watchListOf(pumpkinDrawerNode) : []"
      @update:model-value="pumpkinDrawerNode && (pumpkinDrawerNode.params.watch = $event)"
      @close="pumpkinDrawerNode = null"
    />
  </section>
  </Teleport>
</template>

<style scoped>
.daily-settings { min-width:0; --accent: var(--fox-gold); --ink-muted: var(--ink-dim); margin-top: 18px; padding-top: 20px; border-top: 1px dashed var(--paper-line); }
.daily-preferences .preferences { margin:0; padding:0; border:0 }
.daily-settings h3, .daily-settings h4, .daily-settings p { margin: 0; }
.daily-heading, .daily-parameter-heading, .daily-list-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.daily-heading h3 { font-size: 24px; margin-top: 5px; }
.daily-heading small { letter-spacing: 2px; }
.daily-count { font-size: 12px; border-bottom: 1px solid var(--paper-line); padding: 6px 0; color: var(--ink-muted); }
.daily-settings small, .daily-muted, .daily-summary { color: var(--ink-muted); }
.daily-planned-expeditions { display: flex; flex-wrap: wrap; align-items: center; gap: 16px 22px; margin: 20px 0 24px; padding: 14px 16px; border: 1px solid var(--paper-line); border-left: 3px solid var(--accent); border-radius: 6px; background: var(--paper-panel); }
.daily-planned-expeditions label, .daily-expedition-title, .daily-team-picker, .daily-option-with-help { display: flex; align-items: center; gap: 8px; }
.daily-planned-expeditions label { font-size: 13px; }
.daily-expedition-title { margin-right: auto; }
.daily-expedition-title strong { font-size: 15px; }
.daily-settings input[type=checkbox] { accent-color: var(--accent); width: 15px; height: 15px; }
.daily-help { flex: 0 0 18px; width: 18px; height: 18px; padding: 0; border: 1px solid var(--paper-line); border-radius: 50%; background: transparent; font-size: 12px; line-height: 16px; color: var(--ink-muted); }
.daily-settings .daily-help-copy { margin: auto; width: 280px; max-width: calc(100vw - 24px); padding: 12px; background: var(--paper-panel); color: var(--ink); border: 1px solid var(--paper-line); box-shadow: 0 4px 12px #0001; font-size: 12px; line-height: 1.7; }
@supports (position-area: block-end) {
  .daily-settings .daily-help-copy { margin: 6px 8px; position-area: block-end span-inline-end; position-try-fallbacks: flip-inline, flip-block, flip-block flip-inline; }
}
.daily-team-picker { font-size: 13px; }
.daily-team-picker button { border: 1px solid var(--paper-line); border-radius: 50%; width: 28px; height: 28px; padding: 0; color: var(--ink-muted); background: transparent; }
.daily-team-picker button[aria-pressed=true] { background: var(--accent); color: var(--paper-panel); border-color: var(--accent); }
.daily-settings-layout { display: grid; grid-template-columns: minmax(210px, 260px) minmax(0, 1fr); gap: 26px; }
.daily-checklist { min-width: 0; padding: 12px; border: 1px solid var(--paper-line); border-radius: 6px; align-self: start; }
.daily-list-heading { padding: 6px 5px 14px; margin-bottom: 6px; border-bottom: 1px solid var(--paper-line); }
.daily-list-heading small { font-size: 11px; }
.daily-check-row { display: flex; align-items: center; gap: 9px; min-height: 40px; padding: 3px 8px; border-radius: 4px; }
.daily-check-row.selected { background: color-mix(in srgb, var(--fox-gold) 14%, var(--paper-card)); box-shadow: inset 3px 0 var(--accent); }
.daily-check-row input { flex: 0 0 auto; }
.daily-check-row button { display: flex; align-items: center; gap: 8px; background: transparent; border: 0; text-align: left; padding: 4px; min-width: 0; flex: 1; color: inherit; }
.daily-check-row strong { font-size: 14px; font-weight: 500; }
.daily-check-row.selected strong { color: var(--accent); font-weight: 700; }
.daily-optional { font-size: 10px; white-space: nowrap; }
.daily-check-row .daily-gear { flex: 0 0 24px; justify-content: center; font-size: 17px; color: var(--ink-muted); opacity: .65; }
.daily-check-row.selected .daily-gear { opacity: 1; color: var(--accent); }
.daily-select-actions, .daily-start > div { display: flex; gap: 8px; flex-wrap: wrap; }
.daily-select-actions { margin: 12px 0 0; padding-top: 12px; border-top: 1px solid var(--paper-line); }
.daily-select-actions button, .daily-save { background: transparent; color: var(--ink-muted); border: 1px solid var(--paper-line); padding: 7px 12px; border-radius: 5px; }
.daily-parameters { min-width: 0; align-self: start; padding: 22px; background: var(--paper-card); border: 1px solid var(--paper-line); border-radius: 3px; box-shadow: 4px 4px 0 var(--paper-line); }
.daily-parameter-heading { padding-bottom: 14px; border-bottom: 1px solid var(--paper-line); margin-bottom: 16px; }
.daily-parameter-heading h4 { font-size: 19px; }
.daily-parameter-heading small { font-size: 11px; white-space: nowrap; }
.daily-settings .daily-summary, .daily-settings .daily-muted { font-size: 12px; line-height: 1.7; margin: 12px 0; }
.daily-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.daily-advanced { margin-top: 20px; }
.daily-parameters fieldset { border: 0; padding: 0; margin: 18px 0 0; min-width: 0; }
.daily-parameters legend { margin-bottom: 12px; font-weight: bold; font-size: 13px; }
.daily-settings-footer { display: flex; flex-wrap: wrap; align-items: end; gap: 18px; padding: 18px 0 0; margin-top: 24px; border-top: 1px solid var(--paper-line); }
.daily-settings-footer label, .daily-activity { display: grid; gap: 7px; font-size: 13px; }
.daily-settings-footer .daily-autoschedule { display: flex; align-items: center; gap: 8px; }
.daily-autoschedule small { display: block; color: var(--ink-muted); }
.daily-settings-footer small { font-size: 11px; }
.daily-settings-footer input, .daily-settings select { padding: 8px; border: 1px solid var(--paper-line); border-radius: 5px; background: var(--paper-panel); color: inherit; max-width: 100%; }
.daily-start { margin-left: auto; display: grid; gap: 8px; }
.timer-actions { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap }
.daily-settings .primary { color:white; background:#205840; border:1px solid #143f33; box-shadow:inset 1px 1px #80ae93 }
.daily-settings .daily-start .primary, .daily-settings .daily-checklist, .daily-settings .daily-save { border-radius:0 }
.daily-settings input[type=time], .daily-settings select { min-width:0; max-width:100% }
.daily-start .primary { padding: 11px 22px; border-radius: 6px; font-weight: bold; }
.daily-recommendation { margin-top: 16px; padding: 12px; background: var(--paper-panel); border-radius: 5px; }
.daily-recommendation label { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.daily-stop { margin-top: 12px; padding: 5px 0; border: 0; background: transparent; color: var(--ink-dim); text-decoration: underline; text-underline-offset: 4px; font-size: 12px; }
@media(max-width: 760px) { .daily-settings-layout, .daily-fields { grid-template-columns: minmax(0, 1fr); } .daily-settings-layout { gap: 18px; } .daily-planned-expeditions { gap: 14px; } .daily-expedition-title { width: 100%; } .daily-start { margin-left: 0; width: 100%; } .daily-start > small { text-align: left; } .daily-parameters { padding: 18px; } }
</style>
