<script setup lang="ts">
import { useDelegate } from './useDelegate'

const { plan, choices, selected, busy, flower, focus, budget, staleBudget } = useDelegate()
</script>

<template>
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
      <template v-if="plan.savedFlowerRotation != null">
        <label class="rotation">本次控花
          <select class="team" v-model="choices.flowerRotation" :disabled="busy" aria-label="本次控花">
            <option :value="null">沿用玩法设置（{{ plan.savedFlowerRotation ? '差 ' + plan.savedFlowerRotation + ' 点轮换' : '固定队长' }}）</option>
            <option :value="0">固定队长</option>
            <option v-for="n in [5, 10, 20]" :key="n" :value="n">差 {{ n }} 点轮换</option>
          </select>
        </label>
        <small v-if="choices.flowerRotation ?? plan.savedFlowerRotation">
          每圈出阵前看实测气力。最低的队员比队长少至少 {{ choices.flowerRotation ?? plan.savedFlowerRotation }} 点就换到队长位。数据不全时跳过轮换。
        </small>
        <small v-else>保留当前队长。想让队员轮流补花，可以选「差 10 点轮换」。</small>
      </template>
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
  <template v-if="focus === 'event' && selected">
    <p>{{ plan?.eventName || '没有确认到唯一开放的适配活动。可取消活动勾选，其他安排照常。' }}</p>
    <label v-if="plan?.canTotal || choices.eventMode === 'today'">活动目标
      <select v-model="choices.eventMode" class="team" aria-label="活动次数计算方式">
        <option value="extra">本次再打</option>
        <option value="today" :disabled="!plan?.canTotal">今天合计</option>
      </select>
    </label>
    <label>{{ plan?.canTotal ? '' : '本次再打' }} <input v-model.number="choices.eventRuns" aria-label="活动次数" type="number" min="1" max="99" /> 次</label>
    <p v-if="choices.eventMode === 'today'">只扣本次登录能确认的整圈。漏记时可能多打，最多打「本次合计」所列次数。</p>
    <p v-if="choices.goals.includes('daily') && plan?.dailyEvent !== false">{{ plan?.canTotal && choices.eventMode === 'extra' ? '和日课还差的次数取较大值，不相加。' : '日课的 6 次已包含在内，两项目标取较大值。' }}</p>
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
</template>

<style scoped>
.floor-options { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:6px; margin-top:12px }
.floor-options button { border:1px solid #bdcdb8; border-radius:8px; padding:7px 2px; background:#fffefa }
.floor-options button[aria-pressed=true] { color:white; background:#205840; border-color:#205840 }
.floor-options button[aria-pressed=true] small { color:inherit }
.floors > small { margin-top:4px }
.flower .rotation { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:10px }
.rotation select { max-width:100%; min-width:0; font:inherit; color:inherit; padding:4px }
.flower button { display:block; margin:10px 0; padding:7px 12px; color:#205840; background:#fff; border:1px solid #b7cbb7; border-radius:7px }
.koban input { width:9em; max-width:100% }
.flower .team-caution { color:#825126; font-weight:650 }
.flower a { color:inherit; text-decoration:underline }
.milestones { display:flex; flex-wrap:wrap; gap:5px 14px; margin:8px 0; font-size:13px }
.milestones .earned { color:#205840; font-weight:700 }
.routes { margin:10px 0; border-block:1px solid #d8e3d3; padding:9px 0 }
.routes summary { cursor:pointer; font-weight:650 }
.routes small { margin:5px 0 }
.routes a { color:#205840; text-decoration:underline }
.route { margin:10px 0; padding:6px 10px; background:#f5f6ed; border-radius:8px }
.route span { color:#205840; font-size:12px; margin-left:8px }
</style>
