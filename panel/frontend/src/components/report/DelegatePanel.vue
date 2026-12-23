<script setup lang="ts">
import { computed, inject, reactive, ref, watch, type Ref } from 'vue'
import { api, type GuardPins } from '../../api'
import TrainingGuards from './TrainingGuards.vue'
import TrainingPicker from './TrainingPicker.vue'

const host = inject<{
  enabled: Ref<boolean>, running: Ref<boolean>, changingControl: Ref<boolean>
  control: Ref<'auto' | 'yielding' | 'player'>, handover: () => Promise<void>, pollStatus: () => Promise<void>
}>('delegation')!
const names = { daily: '日课', event: '活动', training: '练级', expedition: '远征' }
type Goal = keyof typeof names
const focus = ref<Goal>('daily')
const recordKey = 'maamaru-cn-training-records'
const recordNumbers = [2, 3, 4, 5]
function readRecords(): number[] {
  try {
    const list: unknown = JSON.parse(localStorage.getItem(recordKey) ?? '[]')
    return recordNumbers.filter(n => Array.isArray(list) && list.includes(n))
  } catch { return [] }
}
const choices = reactive({ goals: ['daily', 'expedition'] as Goal[], eventMode: 'extra', eventRuns: 6, flowerTickets: 0, reserveCash: 1000000, loops: 1, autoPractice: false as boolean | 'matchup', yosariTeam: null as number | null, team: 3,
  trainTeam: null as number | null, trainChapter: null as number | null, skipDispatch: [] as number[], kobanDispatch: false, kobanRepeats: 0,
  trainMode: 'full', trainRetreat: null as boolean | null,
  trainGuards: null as GuardPins | null, trainIds: [] as string[], trainHorses: false, trainRecords: readRecords(), releaseBench: '', chapter: 1, map: 4, floor: 1 })
const plan = ref<Awaited<ReturnType<typeof api.delegatePreview>>>()
const flower = computed(() => plan.value?.flower)
watch(() => choices.goals.includes('event'), active => {
  if (!active) choices.flowerTickets = 0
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
const hints = computed(() => ({
  daily: '每日固定事项', event: flower.value?.upcoming ? (plan.value?.eventName || '预告') + ' · 秘宝之里即将开放' : plan.value?.eventName || '暂无可确认活动',
  training: choices.trainIds.length ? `点名 ${choices.trainIds.length} 振 · ${choices.loops} 圈` : `合战场 ${choices.chapter}-${choices.map} · ${choices.loops} 圈`, expedition: choices.kobanDispatch ? (choices.kobanRepeats ? '小判远征 · 每队最多续派 ' + choices.kobanRepeats + ' 趟' : '收取奖励 · 按秘宝缺口派首趟') : '收取奖励 · 按常用安排派遣',
}))
const summary = computed(() => {
  const d = plan.value?.details
  if (!d) return []
  const left = plan.value?.progress?.[0]?.remainingMax
  return [d.expedition.join('、'), d.daily.length ? '日课 · 异去' + (left == null ? '开工核对' : left ? '最多再打 ' + left + ' 次' : '已达标') : '',
    d.event[0], d.training[0]].filter(Boolean)
})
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
    choices.releaseBench = ''
    choices.flowerTickets = 0
    await host.pollStatus()
  } catch (err) {
    notice.value = err instanceof Error ? err.message : '未确认委托状态，请刷新'
  } finally { busy.value = false; reviewing.value = false }
}
</script>

<template>
  <section v-if="host.enabled.value" class="delegate" aria-label="今日委托">
    <div class="banner">
      <div>
        <small>今日委托　/　{{ date }}</small>
        <h2>{{ host.control.value === 'player' ? '本丸交给你啦。' : host.running.value ? '麻麻露正在忙。' : reviewing ? '核对本次委托' : choices.goals.length ? '今天安排 ' + choices.goals.length + ' 件事。' : '今天想做什么？' }}</h2>
        <span>{{ held ? '交接完成后，自动操作和排班都会暂停。' : '改动只用于本次委托，原排班照常。' }}</span>
      </div>
      <div class="garden"><img src="../../assets/onigiri.svg" alt="" /></div>
      <button class="start" :disabled="host.changingControl.value || host.control.value === 'yielding' || busy || (!held && (loading || !plan?.ready || !!notice))" @click="review">
        {{ host.control.value === 'player' ? '交还麻麻露' : host.control.value === 'yielding' ? '正在交接…' : host.running.value ? '我要玩' : reviewing ? '返回修改' : '核对委托' }}
      </button>
    </div>
      <div v-if="notice || plan?.warnings.length" role="status" class="warn">
        <div v-if="notice">{{ notice }}　<button @click="refresh">重新预览</button></div>
        <div v-for="line in plan?.warnings" :key="line">{{ line }}</div>
      </div>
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
    <template v-else>
    <section v-if="!notice && plan?.progress?.length" class="progress-today">
      <div>
        <b>今日进度</b>　<button :disabled="loading" @click="refresh">刷新</button>
        <small>北京时间 4 点换日 · {{ choices.goals.includes('daily') || plan.todayTarget ? '开工前再核对' : '本次不扣已打次数' }}</small>
      </div>
      <div v-for="item in plan.progress" :key="item.label">
        <b>{{ item.label }}</b> · 每日目标 {{ item.target }} 次
        <small v-if="item.confirmed === null">尚未确认 · {{ item.basis }}</small>
        <small v-else>
          已确认 {{ item.confirmed }} 次 · {{ item.remainingMax ? '至多还差 ' + item.remainingMax + ' 次' : '已达标' }}
          · {{ item.last }} {{ item.basis }}
        </small>
      </div>
    </section>
    <div class="side">
      <div class="sheet">
        <h3>交给麻麻露</h3>
        <small>勾选要做的事，点名称看安排</small>
        <div class="list">
          <div v-for="(name, key) in names" :key="key" :class="{ chosen: key === focus }">
            <input v-model="choices.goals" type="checkbox" :value="key" :aria-label="name" :disabled="busy" @change="focus = key" />
            <button :aria-pressed="focus === key" @click="focus = key"><strong>{{ name }}</strong><small>{{ hints[key] }}</small></button>
          </div>
        </div>
      </div>
      <div class="total"><b>本次合计</b><div v-for="line in summary" :key="line">{{ line }}</div>
        <div v-if="summary.length">收尾检查任务角标，有奖励再领</div>
        <button @click="refresh">刷新预览 ↻</button>
      </div>
    </div>
    <div class="sheet main-plan">
      <div class="heading">
        <h3>{{ focus === 'daily' ? '一键日课' : names[focus] }}</h3>
        <small>{{ selected ? '已选' : '未选' }}</small>
        <button :disabled="busy" @click="choices.goals = [focus]">只做{{ names[focus] }} ›</button>
      </div>
      <p v-if="focus === 'daily'">沿用日课的名单和配方。异去今天补到 3 次，{{ plan?.canTotal ? '百鬼补到 6 次，和活动目标合并。' : '其他适配活动最多安排 6 次。' }}</p>
      <label v-if="focus === 'daily' && selected">本次演练
        <select v-model="choices.autoPractice" class="team">
          <option :value="false">沿用日课安排</option>
          <option :value="true">按对手选队</option>
          <option value="matchup">按对手选队和阵形</option>
        </select>
      </label>
      <label v-if="focus === 'daily' && selected">本次异去
        <select v-model="choices.yosariTeam" class="team">
          <option :value="null">优先原队</option>
          <option v-for="n in 5" :key="n" :value="n">部队{{ n }}</option>
        </select>
      </label>
      <p v-if="focus === 'daily' && selected && choices.autoPractice">
        只用二至五队里待命的现成队，避开远征排班，不换人、不套预设。没有合适的队就跳过。
        <template v-if="choices.autoPractice === 'matchup'">三盾极太迎战极短用横队阵，极短抢先用逆行阵，其他情况沿用日课阵形。</template>
      </p>
      <div v-if="flower && focus === 'event'" class="suggest flower">
        <b>秘宝之里 · {{ flower.upcoming ? '即将开放' : '花牌收集' }} · 目标 {{ flower.target.toLocaleString() }} 玉</b>
        <small>{{ flower.period }}（北京时间） · <a :href="flower.source" target="_blank" rel="noopener noreferrer">活动公告</a></small>
        <div class="milestones">
          <span v-for="(step, i) in flower.steps" :key="step" :class="{ earned: (flower.current ?? 0) >= step }">
            {{ (flower.current ?? 0) >= step ? '✓ ' : '' }}{{ step / 10000 }} 万玉 · {{ flower.reward }} × {{ i + 1 }}
          </span>
        </div>
        <small v-for="line in flower.lines" :key="line">{{ line }}</small>
        <small v-if="flower.outlook?.warning" class="team-caution">{{ flower.outlook.warning }}</small>
        <small v-if="flower.upcoming">本期尚未开放，以下委托只针对当前活动。</small>
        <template v-else-if="plan?.harvest && selected">
          <button v-if="flower.dailyRuns" :disabled="busy" @click="choices.eventRuns = flower.dailyRuns">
            按日均填入 {{ flower.dailyRuns }} 次
          </button>
          <label>这次最多补 <input v-model.number="choices.flowerTickets" aria-label="本次补票上限" type="number" min="0" :max="choices.eventRuns" /> 张</label>
          <small>{{ choices.flowerTickets ? '用完手形后最多花 ' + (choices.flowerTickets * flower.price).toLocaleString() + ' 小判。' : '填 0 只用现有手形。' }}达到累计目标即停，补票额度只对本次委托有效。</small>
        </template>
      </div>
      <details v-if="flower && (focus === 'event' || focus === 'expedition')" ref="budget" class="routes koban">
        <summary>秘宝之里 · 留多少小判？</summary>
        <label>想保留的现钱 <input v-model.number="choices.reserveCash" type="number" min="0" max="100000000" step="10000" aria-label="想保留的小判" /></label>
        <small>展开时每 30 秒重算，不限制补票，不开箱，不改排班。</small>
        <small v-if="staleBudget" class="team-caution">暂时没能更新，仍显示上次试算。</small>
        <template v-if="flower.outlook">
          <small v-for="line in flower.outlook.cash" :key="line">{{ line }}</small>
          <div v-if="flower.outlook.routes.length" class="route">
            <b>先靠远征补小判</b>
            <small v-for="line in flower.outlook.routes" :key="line">{{ line }}</small>
          </div>
          <details v-if="flower.outlook.fallback">
            <summary>预计票费仍不够，查看备选办法</summary>
            <small>{{ flower.outlook.fallback }}</small>
          </details>
        </template>
        <small v-else>需要有效目标、小判库存和票费估值才能试算。</small>
      </details>
      <template v-if="focus === 'event'">
        <p>{{ plan?.eventName || '没有确认到唯一开放的适配活动。可取消活动勾选，其他安排照常。' }}</p>
        <label v-if="plan?.canTotal || choices.eventMode === 'today'">活动目标
          <select v-model="choices.eventMode" class="team" aria-label="活动次数计算方式">
            <option value="extra">本次再打</option>
            <option value="today" :disabled="!plan?.canTotal">今天合计</option>
          </select>
        </label>
        <label>{{ plan?.canTotal ? '' : '本次再打' }} <input v-model.number="choices.eventRuns" aria-label="活动次数" type="number" min="1" max="99" /> 次</label>
        <p v-if="choices.eventMode === 'today'">只扣本次登录能确认的整圈。漏记时可能多打，最多打「本次合计」所列次数。</p>
        <p v-if="choices.goals.includes('daily')">{{ plan?.canTotal && choices.eventMode === 'extra' ? '和日课还差的次数取较大值，不相加。' : '日课的 6 次已包含在内，两项目标取较大值。' }}</p>
      </template>
      <div v-if="plan?.osaka && (focus === 'event' || (focus === 'daily' && selected))" class="suggest floors">
        <b>大阪城 · 挖小判</b>
        <small v-if="plan.floorAdvice">{{ plan.floorAdvice.reason }}</small>
        <small v-else>加入委托后按活动队上次同步的阵容比较楼层。</small>
        <div class="floor-options">
          <button v-for="(purpose, n) in { 88: '避开高速枪', 91: '先试高层', 99: '三弓控花' }" :key="n"
                  :aria-pressed="choices.floor === Number(n)" @click="choices.floor = Number(n)">
            {{ n }} 层{{ plan.floorAdvice?.floor === Number(n) ? ' · 建议' : '' }}
            <small>{{ purpose }}</small>
          </button>
        </div>
        <label>本次指定地下 <input v-model.number="choices.floor" type="number" min="1" max="99" /> 层</label>
        <small>按往期打法比较，请先确认本期已解锁。只按指定层出阵，不自动换层或调整丙子的站位。每小时小判收益待实测。</small>
      </div>
      <template v-if="focus === 'training'">
        <TrainingPicker v-model="choices.trainIds" :disabled="busy" />
        <div v-if="choices.trainIds.length && selected" class="suggest" aria-live="polite">
          <b>{{ loading ? '正在重排…' : plan?.details.training[0] || '暂未排出带练队伍' }}</b>
          <template v-if="choices.trainMode === 'full'">
            <small v-if="!loading && plan?.guardMenu?.growing">
              {{ plan.guardMenu.growing }} 振未满级 · {{ plan.guardMenu.retreat ? '王点前撤退' : '允许进王，留意检非违使进度' }}
            </small>
            <small v-if="!loading && plan?.guardMenu?.reason">{{ plan.guardMenu.reason }}</small>
            <small v-else>护卫和刀装够用时，优先补刀帐、补乱舞，再看练度。</small>
          </template>
          <small v-else>只带一振打 1-4，王点前撤退。临时拆队限初姿 25 级以下，护卫要有花和远战刀装。</small>
          <label>带练方式
            <select v-model="choices.trainMode" class="team" :disabled="!!choices.trainGuards">
              <option value="full">六人练级</option>
              <option value="pair" :disabled="choices.trainIds.length > 1">双人带练 · 1-4</option>
            </select>
          </label>
          <label v-if="choices.trainMode === 'full'">本次路线
            <select v-model="choices.trainRetreat" class="team">
              <option :value="null">沿用合战场设置</option>
              <option :value="true">王点前撤退</option>
              <option :value="false">允许进王</option>
            </select>
          </label>
          <label>带练部队
            <select v-model="choices.trainTeam" class="team">
              <option :value="null">自动推荐</option>
              <option v-for="n in 5" :key="n" :value="n">指定部队{{ n }}</option>
            </select>
          </label>
          <label v-if="choices.trainMode === 'full'">带练地图
            <select v-model="choices.trainChapter" class="team">
              <option :value="null">自动推荐</option>
              <option v-for="n in plan?.trainingMaps" :key="n" :value="n">指定 {{ n }}-4</option>
            </select>
          </label>
          <small v-if="choices.trainGuards">切换带练方式前，请先恢复自动选护卫。</small>
          <small v-if="choices.trainTeam || (choices.trainMode === 'full' && choices.trainChapter)">已指定的选项会保留。选回「自动推荐」即可解除。</small>
        </div>
        <label v-if="choices.trainIds.length" class="horses">
          <input v-model="choices.trainHorses" type="checkbox" :disabled="busy" /> 自动补装时给护卫配空闲快马
        </label>
        <template v-else>
        <p>用当前部队刷合战场，伤势和疲劳按合战场设置处理。</p>
        <label>部队 <select v-model="choices.team"><option v-for="n in 5" :key="n" :value="n">{{ n }}</option></select></label>
        <label>章节 <select v-model="choices.chapter"><option v-for="n in 8" :key="n" :value="n">{{ n }}</option></select></label>
        <label>地图 <select v-model="choices.map"><option v-for="n in 4" :key="n" :value="n">{{ n }}</option></select></label>
        </template>
        <details v-if="selected && routes" class="routes">
          <summary>练级与捞刀参考 · {{ routes.rows.find(r => r.fits)?.stage || '查看条件' }}</summary>
          <small>{{ routes.planned ? '试排阵容' : '上次同步' }} · 部队{{ routes.team }}最低 {{ routes.lowest }} 级，{{ routes.flowers }}/6 飘花。仅供手动参考，不改变本次委托。</small>
          <p v-if="routes.caution">{{ routes.caution }}</p>
          <small>7-4 侦察{{ routes.scout ? '小计 ' + routes.scout + '，预估' + routes.line : '待核对' }}。以换装后编队页总值为准，320 起中线，500 起短线。</small>
          <div v-for="r in routes.rows" :key="r.stage + r.title" class="route">
            <b>{{ r.stage }} · {{ r.title }}</b>
            <span v-if="r.xp">点均 {{ r.xp }}</span>
            <small v-if="r.manual">需手动撤退</small>
            <span v-if="r.fits">符合参考练度</span>
            <small>{{ r.reason }}</small>
            <small v-if="r.drops">{{ r.drops }}</small>
          </div>
          <details>
            <summary>多图共有掉落</summary>
            <small>六图起王点及 7-4 道中可见一期一振、莺丸、鹤丸国永、江雪左文字、萤丸。</small>
            <small>六图王点及七图起全图可见石切丸、太郎太刀、次郎太刀、蜻蛉切、御手杵。髭切、膝丸看检非违使。</small>
          </details>
          <small>点均按攻略的路线总经验除以总点数，特殊路线单独估算，未计耗时和战损。</small>
          <small>参考 <a href="https://www.taptap.cn/moment/280037516180981438" target="_blank" rel="noopener noreferrer">白月魔女的国服攻略</a>（2024）。按飘花、满合成估计，碰瓷路线另需全员中伤、满盾兵，请自行核对刀装，掉落以当期为准。未覆盖的混编、枪和薙刀不推算。</small>
        </details>
        <TrainingGuards v-if="choices.trainIds.length && selected" v-model="choices.trainGuards"
                        :menu="plan?.guardMenu" :disabled="loading || busy" />
        <details v-if="choices.trainIds.length" class="record-settings">
          <summary>游戏内部队记录 · {{ choices.trainRecords.length ? '允许使用 ' + choices.trainRecords.slice().sort().join('、') : '不使用' }}</summary>
          <div>
            <label v-for="n in recordNumbers" :key="n" class="horses">
              <input v-model="choices.trainRecords" type="checkbox" :value="n" :disabled="busy || held" /> 记录{{ n }}
            </label>
          </div>
          <small>只用空位或麻麻露保存的记录。选一个存练级队，选多个时最小编号备份原队。玩家改过的记录会跳过。取消勾选不清空游戏记录。</small>
        </details>
        <div v-if="selected && plan?.releaseOption" class="note">
          <label class="horses">
            <input v-model="choices.releaseBench" type="checkbox" :true-value="plan.releaseOption.key"
                   false-value="" :disabled="busy || loading" />
            仅本次，库存不足时解除部队以外的全部刀装
          </label>
          <small>影响队外 {{ plan.releaseOption.swords }} 振，共 {{ plan.releaseOption.count }} 件，{{ plan.releaseOption.names }}。
            不动五队、马匹、御守和宝物。剩余刀装留在库存。</small>
        </div>
        <label>刷 <input v-model.number="choices.loops" type="number" min="1" max="99" /> 圈</label>
      </template>
      <p v-if="focus === 'expedition'">开工先收一次归来奖励。{{ choices.kobanDispatch ? '留出秘宝队' : '只派常用安排中启用的队伍' }}，避开演练、出阵和自动排班占用的队伍。</p>
      <div v-if="focus === 'expedition' && selected && (flower || choices.kobanDispatch)" class="suggest">
        <label class="horses"><input v-model="choices.kobanDispatch" type="checkbox" />
          这次为秘宝攒小判
        </label>
        <small>替代本次常用安排，够钱就不派。不换队、不刷花，独立排班照常。</small>
        <template v-if="choices.kobanDispatch">
          <label>归来后
            <select v-model.number="choices.kobanRepeats" class="team" aria-label="小判远征续派">
              <option :value="0">只派首趟，归来自己收</option>
              <option v-for="n in 3" :key="n" :value="n">自动收取，首趟之外最多再派 {{ n }} 趟</option>
            </select>
          </label>
          <small v-if="choices.kobanRepeats">委托顺利结束后等归来。请保持游戏在本丸，空闲时按缺口续派原队原图，末趟也收。「我要玩」期间暂停，可在「今日时间表」取消。</small>
        </template>
      </div>
      <div v-if="focus === 'expedition' && selected && plan?.dispatchChoices?.length" class="suggest">
        <b>这次哪些队不派远征？</b>
        <div v-for="row in plan.dispatchChoices" :key="row.team">
          <label class="horses"><input v-model="choices.skipDispatch" type="checkbox" :value="row.team" />
            部队{{ row.team }} · {{ choices.skipDispatch.includes(row.team) ? '已指定不派' : row.reason || '按常用安排派遣' }}
          </label>
        </div>
        <small>勾选后即使其他安排改变，本次也不派这支队。独立排班照常。</small>
      </div>
      <small v-else-if="focus === 'expedition' && selected && plan && !loading">
        {{ choices.kobanDispatch ? '本次只收奖励，不加派小判远征。' : '常用安排里没有启用的远征队，这次只收奖励。独立排班照常。' }}
      </small>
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
      <p v-if="!selected">勾选「{{ names[focus] }}」即可加入本次委托。</p>
      <details v-if="focus === 'training' && selected && plan?.details.equipment?.length" class="gear">
        <summary>查看每振刀装和马匹</summary>
        <div v-for="line in plan.details.equipment" :key="line">{{ line }}</div>
      </details>
      <div v-if="plan?.details.event.length && focus === 'daily'">{{ plan.details.event[0] }} · 不买票</div>
      <p v-if="!choices.flowerTickets && !plan?.osaka && (focus === 'daily' || focus === 'event') && plan?.details.event.length" class="note">本次出阵只用现有手形或令牌。活动按玩法设置出阵，不执行日课里的自动编队。</p>

    </div>
    </template>
  </section>
</template>

<style scoped>
.delegate { display:grid; grid-template-columns:minmax(235px,32%) minmax(0,1fr); gap:16px; color:#213e36; font-size:14px; line-height:1.65; margin-bottom:10px; }
.delegate button { cursor:pointer; background:none; border:0; font:inherit; color:#205840; padding:0; font-weight:650 }
.delegate button:disabled { opacity:.55; cursor:default }
.progress-today { grid-column:1/-1; display:flex; flex-wrap:wrap; gap:10px 24px; padding:0 12px }
.progress-today>div { flex:1 1 250px }
.progress-today button { font-size:13px }
.banner { grid-column:1/-1; display:flex; justify-content:space-between; align-items:center; gap:18px; border-radius:17px; padding:18px 26px; background:#e8f1de; font-size:13px }
.garden { flex:1; max-width:360px; height:103px; background:url('../../assets/delegate-garden.svg') right bottom / contain no-repeat; display:flex; align-items:flex-end; container-type:inline-size }
.garden img { width:17%; margin:0 0 4% 28% }
.delegate .start { background:#205840; color:white; border-radius:12px; padding:12px 18px; min-width:140px; font-size:20px; box-shadow:0 3px #123d2a }
.delegate h2,.delegate h3 { color:inherit; margin:0; font-size:18px; font-weight:700 }
.delegate h2 { font-size:25px; margin:4px 0 }
.delegate small { font-size:13px; color:#49675a; display:block; font-weight:400 }
.sheet { background:#fffefa; border-radius:16px; border:1px solid #d8e3d3; padding:20px 23px }
.list { margin:12px -10px -6px; display:grid; gap:5px }
.list>div { display:flex; align-items:center; gap:10px; padding:10px; border:1px solid transparent; border-radius:10px }
.list .chosen { background:#eef4e6; border-color:#89ad84 }
.list input { accent-color:#205840; width:18px; height:18px; margin:0; flex-shrink:0; cursor:pointer }
.list button { text-align:left; flex:1 }
.list strong { font-size:17px; color:#213e36 }
.list button::before { content:'›'; float:right; margin-top:8px }
.total { padding:14px 6px 0; font-size:13px }
.total button { margin-top:6px }
.heading { display:flex; align-items:center; gap:14px }
.heading small { background:#e9f1df; padding:2px 8px; border-radius:5px }
.heading button { margin-left:auto }
.main-plan p { margin:6px 0 14px; color:#486454 }
.main-plan ol { display:grid; grid-template-columns:repeat(auto-fit,minmax(205px,1fr)); gap:0 20px; padding:0; list-style:none; counter-reset:step }
.main-plan li { padding:10px 0; border-bottom:1px solid #dee6d9; counter-increment:step; font-weight:600 }
.main-plan li::before { content:counter(step,decimal-leading-zero); margin-right:12px; color:#78927c; font:13px monospace }
.main-plan li small { margin-left:28px }
.main-plan .chore-hint { margin:8px 0; color:#825126 }
.main-plan label { display:inline-block; margin:8px 14px 8px 0 }
.main-plan input,.main-plan select { font:inherit; color:inherit; background:white; width:62px; padding:5px; border:1px solid #bdcdb8; border-radius:6px }
.review { grid-column:1/-1; overflow-wrap:anywhere }
.group { display:grid; grid-template-columns:4em minmax(0,1fr); gap:8px; border-bottom:1px solid #dee6d9; padding:14px 0 }
.group b { color:#205840 }
.group summary { cursor:pointer }
.confirm { display:flex; justify-content:flex-end; gap:24px; margin-top:16px }
.suggest { background:#eef4e6; padding:12px 16px; border-radius:10px; margin:12px 0 }
.floor-options { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:6px; margin-top:12px }
.floor-options button { border:1px solid #bdcdb8; border-radius:8px; padding:7px 2px; background:#fffefa }
.floor-options button[aria-pressed=true] { color:white; background:#205840; border-color:#205840 }
.floor-options button[aria-pressed=true] small { color:inherit }
.floors > small { margin-top:4px }
.delegate .note,.warn:not(:empty) { padding:12px; background:#f5f6ed; border-radius:9px; margin:12px 0 0; font-size:13px }
.warn:not(:empty) { grid-column:1/-1; background:#fff2d9; color:#825126; margin:0 }
.delegate .flower button { display:block; margin:10px 0; padding:7px 12px; color:#205840; background:#fff; border:1px solid #b7cbb7; border-radius:7px }
.delegate .koban input { width:9em; max-width:100% }
.delegate .flower .team-caution { color:#825126; font-weight:650 }
.flower a { color:inherit; text-decoration:underline }
.milestones { display:flex; flex-wrap:wrap; gap:5px 14px; margin:8px 0; font-size:13px }
.milestones .earned { color:#205840; font-weight:700 }
.routes { margin:10px 0; border-block:1px solid #d8e3d3; padding:9px 0 }
.routes summary { cursor:pointer; font-weight:650 }
.routes small { margin:5px 0 }
.routes a { color:#205840; text-decoration:underline }
.route { margin:10px 0; padding:6px 10px; background:#f5f6ed; border-radius:8px }
.route span { color:#205840; font-size:12px; margin-left:8px }
.record-settings { flex: 1 0 100%; min-width: 0; font-size: .9em }
.record-settings summary { cursor: pointer }
.record-settings > div { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-block: 8px }
.record-settings small { display: block; line-height: 1.6 }
.main-plan select.team,.main-plan .horses input { width:auto }
.gear { font-size:14px; line-height:1.6; overflow-wrap:anywhere }
.gear summary { cursor:pointer; font-weight:700; padding:8px 0 }
.gear div { padding:6px 0; border-top:1px solid #dee6d9 }
@media(max-width:800px) {
  .delegate { grid-template-columns:1fr; gap:10px }
  .garden,.list small { display:none }
  .banner,.sheet { padding:14px }
  .delegate h2 { font-size:19px }
  .delegate .start { min-width:88px; padding:10px; font-size:16px }
  .list { grid-template-columns:1fr 1fr; margin:10px 0 0 }
  .list button::before { margin:0 }
  .total { padding:8px 4px }
}
</style>
