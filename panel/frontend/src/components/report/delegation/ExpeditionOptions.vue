<script setup lang="ts">
import { useDelegate } from './useDelegate'

const { plan, choices, selected, loading, flower, focus } = useDelegate()
</script>

<template>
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
</template>
