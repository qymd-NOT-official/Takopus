<script setup lang="ts">
import type { ClientInventory } from '../../types'
import GameIcon from '../GameIcon.vue'
import { eventTime, resourceLabel } from './reportModel'

defineProps<{ stock: ClientInventory | null; jp: boolean; readAt: number; reading: boolean; busy: boolean; showBalances: boolean }>()
defineEmits<{ read: [] }>()
const icons = {
  小判: { pixel: 'koban' }, 甲州金: { file: 'koushu-gold.png' },
  委托符: { file: 'request-token.png' }, 加速符: { file: 'speed-token.png' },
  木炭: { pixel: 'charcoal' }, 玉钢: { pixel: 'tamahagane' },
  冷却材: { pixel: 'waterTray' }, 砥石: { pixel: 'whetstone' },
} as const
</script>

<template>
  <header class="stock-head">
    <div><strong v-if="showBalances">资源一览</strong><span>{{ readAt ? '最近读取于 ' + eventTime(readAt) : '尚未读取资源' }}</span></div>
    <button type="button" :title="jp ? '打开日服浏览器并更新家底' : '进入游戏本丸后，读取游戏记录并盘点资源。'"
      :disabled="reading || busy" @click="$emit('read')"><GameIcon name="refresh" />{{ reading ? '正在读取…' : '读取游戏家底' }}</button>
  </header>
  <template v-if="showBalances">
    <div class="stock-grid">
      <article v-for="(icon, name) in icons" :key="name">
        <GameIcon v-if="'pixel' in icon" :name="icon.pixel" />
        <img v-else class="game-icon" :src="'/static/img/ui/' + icon.file" alt="">
        <span>{{ jp ? name : resourceLabel(name) }}</span>
        <strong :class="{ missing: !stock?.resources[name] }">{{ stock?.resources[name]?.count.toLocaleString() ?? '未读取' }}</strong>
        <small v-if="stock?.resources[name]" :title="eventTime(stock.resources[name].observed_at)">
          <template v-if="stock.resources[name].source === 'screen'">画面盘点 · </template>
          <template v-if="jp || stock.resources[name].source === 'screen' || stock.resources[name].observed_at !== readAt">{{ eventTime(stock.resources[name].observed_at) }}</template>
        </small>
      </article>
    </div>
    <div v-if="stock?.koban_reserve != null" class="reserve">
      <GameIcon name="chest" />未开箱小判 <b>{{ stock.koban_reserve.toLocaleString() }}</b>
      <span v-if="stock.resources['小判']">含箱合计 <b>{{ (stock.resources['小判'].count + stock.koban_reserve).toLocaleString() }}</b></span>
    </div>
  </template>
</template>

<style scoped>
.stock-head,.stock-head div,.reserve,.stock-head button { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
.stock-head { justify-content:space-between; margin-bottom:14px }
.stock-head strong { font-size:18px }
.stock-head span,small { color:var(--ink-dim); font-size:12px }
.stock-head button { font:inherit; font-size:14px; padding:6px 12px; color:var(--game-ink); background:var(--game-gold); border:2px solid; box-shadow:var(--game-edge); cursor:pointer }
.stock-head button:enabled:hover { background:#ffeab3 }
.stock-head button:disabled { opacity:.65; cursor:default }
.stock-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px }
article { display:grid; grid-template-columns:auto 1fr; align-items:center; gap:3px 10px; padding:12px; background:#fffdf6; border:1px solid #bdb59f; box-shadow:0 2px #49392226 }
article .game-icon { grid-row:1/3; width:32px; height:32px; image-rendering:pixelated }
article span { font-size:14px }
article strong { font-size:clamp(18px,1.8vw,25px); font-variant-numeric:tabular-nums; overflow-wrap:anywhere }
article:first-child { background:#fff1c6; border-color:#bf954f }
article .missing { color:var(--ink-dim); font-size:15px; font-weight:400 }
small { grid-column:1/-1 }
small:empty { display:none }
.reserve { padding:12px 0 0; font-size:14px }
.reserve span { margin-left:auto }
@media(max-width:1050px) {
  .stock-grid { grid-template-columns:repeat(2,minmax(0,1fr)) }
  article { padding:8px; column-gap:6px }
  article .game-icon { width:24px; height:24px }
}
@media(max-width:540px) {
  .stock-head div { display:grid; gap:3px }
  .stock-head button { font-size:12px; padding:5px; gap:4px }
  .reserve { gap:5px; font-size:12px }
}
</style>
