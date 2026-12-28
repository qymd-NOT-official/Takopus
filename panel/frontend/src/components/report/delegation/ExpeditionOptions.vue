<script setup lang="ts">
import { computed } from 'vue'
import { useDelegate } from './useDelegate'

const { plan, choices, selected, loading, flower, busy, notice, departures, hints } = useDelegate()
const excluded = computed(() => [...new Set([
  ...(plan.value?.dispatchChoices ?? []).map(row => row.team), ...choices.skipDispatch,
])].sort())
function duration(minutes: number) {
  const hours = Math.floor(minutes / 60)
  return (hours ? hours + ' 小时' : '') + (minutes % 60 ? minutes % 60 + ' 分' : '')
}
</script>

<template>
  <p v-if="!selected">加入后先收归来奖励，再按空闲队伍安排远征。独立排班照常。</p>
  <template v-else>
    <div v-if="notice || loading" role="status">{{ notice ? '请先检查委托设置。' : '正在核对队伍…' }}</div>
    <section v-else-if="plan?.dispatchBoard" class="dispatch" aria-label="本次派遣">
      <header>
        <b>{{ hints.expedition }}</b>
        <small>{{ choices.kobanDispatch ? '秘宝小判远征' : '常用安排' }}</small>
      </header>
      <div v-for="row in plan.dispatchBoard" :key="row.team" class="team-row" :class="{ away: row.destination }">
        <b>部队{{ row.team }}</b>
        <div v-if="row.destination">
          <strong>{{ row.destination }}</strong>
          <small v-if="row.preset || row.sakura">{{ [row.preset && '使用编队预设', row.sakura && '出发前刷花'].filter(Boolean).join(' · ') }}</small>
        </div>
        <span v-else>{{ row.reason }}</span>
        <small>{{ row.destination ? (row.minutes ? duration(row.minutes) : '拟派遣') : '不加派' }}</small>
      </div>
      <small v-if="choices.kobanDispatch && flower?.outlook?.gap != null">
        {{ flower.outlook.gap ? '预留票费和现钱后还差 ' + flower.outlook.gap.toLocaleString() + ' 小判。' : '现钱已够支付预计票费并达到保留目标。' }}
        {{ departures?.length ? '收取后按实际缺口减派。' : '' }}
      </small>
      <small v-if="departures?.length && choices.kobanRepeats">原队原图续派，够钱就停，末趟也收。</small>
    </section>
    <div v-if="flower || choices.kobanDispatch" class="options">
      <label class="horses"><input v-model="choices.kobanDispatch" :disabled="busy" type="checkbox" />
        这次为秘宝攒小判
      </label>
      <small>勾选后改按秘宝缺口派遣，留出活动队，不换人、不刷花。独立排班照常。</small>
      <template v-if="choices.kobanDispatch">
        <label>有队派出时
          <select v-model.number="choices.kobanRepeats" class="team" aria-label="小判远征续派">
            <option :value="0">只派首趟，归来自己收</option>
            <option v-for="n in 3" :key="n" :value="n">自动收取，首趟之外最多再派 {{ n }} 趟</option>
          </select>
        </label>
        <small v-if="choices.kobanRepeats && departures?.length">委托顺利结束后等归来。请保持游戏在本丸，空闲时按缺口续派原队原图，末趟也收。「我要玩」期间暂停，可在「时间表」取消。</small>
        <small v-else-if="choices.kobanRepeats && !loading && !notice">这次没有派出队伍，不会安排续派。</small>
      </template>
    </div>
    <details v-if="excluded.length">
      <summary>本次不派的队伍 · {{ choices.skipDispatch.length ? '已指定部队' + choices.skipDispatch.join('、') : '按安排自动避让' }}</summary>
      <label v-for="team in excluded" :key="team" class="horses">
        <input v-model="choices.skipDispatch" type="checkbox" :value="team" :disabled="busy" /> 部队{{ team }}
      </label>
      <small>勾选后，即使其他安排改变，本次也不派这支队。独立排班照常。</small>
    </details>
  </template>
</template>

<style scoped>
.dispatch { padding:10px 14px; background:var(--wash); border-left:3px solid #83a289 }
header,.team-row { display:flex; align-items:center; gap:4px 12px; flex-wrap:wrap; padding:7px 0 }
header { justify-content:space-between; color:var(--accent); font-size:16px }
.team-row { border-top:1px solid var(--rule); color:var(--quiet) }
.team-row>b { padding:1px 6px; background:#dce6da; white-space:nowrap }
.team-row.away { color:var(--accent) }
.away>b { background:var(--accent); color:white }
.team-row>div,.team-row>span { flex:1; min-width:5em }
.dispatch>small { margin-top:6px }
.options { margin:10px 0 }
.options label,.options select { max-width:100% }
summary { cursor:pointer; font-weight:650 }
</style>
