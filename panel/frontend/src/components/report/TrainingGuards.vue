<script setup lang="ts">
import { ref, watch } from 'vue'
import type { GuardMenu, GuardPins } from '../../api'

const pins = defineModel<GuardPins | null>({ required: true })
const props = defineProps<{ menu?: GuardMenu | null; disabled: boolean }>()
const open = ref(0)
const search = ref('')
watch(() => props.menu, () => { open.value = 0 })
function toggle(slot: number) {
  search.value = ''
  open.value = open.value === slot ? 0 : slot
}
function change(slot: number, id?: string) {
  const source = props.menu ?? pins.value
  if (!source || props.disabled) return
  const { team, pair } = source
  const slots = { ...pins.value?.slots }
  if (id) slots[slot] = id
  else delete slots[slot]
  pins.value = Object.keys(slots).length ? { team, pair, slots } : null
  open.value = 0
}
</script>

<template>
  <div v-if="menu || pins" class="guards">
    <div class="row">
      <b>带练护卫</b>
      <button v-if="pins" :disabled="disabled" @click="pins = null">恢复自动选护卫</button>
    </div>
    <small v-if="pins">已指定部队{{ pins.team }}的{{ Object.keys(pins.slots).join('、') }}号位。换队前请先解除指定。</small>
    <template v-if="pins && !menu">
      <button v-for="(id, slot) in pins.slots" :key="slot" :disabled="disabled" @click="change(Number(slot))">
        解除{{ slot }}号位 · #{{ id }}
      </button>
    </template>
    <small v-if="menu">{{ menu.pair ? '从原队里选能带远战刀装争誉的护卫。' : '可借用队外已锁定、能带当前地图的刀。换人后重新核对刀装。' }}</small>
    <div v-for="row in menu?.rows" :key="row.slot" class="guard">
      <div class="row">
        <span>{{ row.slot }}位　{{ row.current.label }} {{ row.current.level }}级
          <small>气力 {{ row.current.fatigue }} · #{{ row.current.id }}{{ pins?.slots[row.slot] ? ' · 已指定' : '' }}</small>
        </span>
        <button v-if="pins?.slots[row.slot]" :disabled="disabled" @click="change(row.slot)">解除</button>
        <button v-if="row.candidates.length" :aria-expanded="open === row.slot" :disabled="disabled"
                :aria-label="row.slot + '号位换一个护卫'" @click="toggle(row.slot)">{{ open === row.slot ? '收起' : '换一个' }}</button>
        <small v-else>暂无替补</small>
      </div>
      <div v-if="open === row.slot" class="pick">
        <input v-model="search" type="search" placeholder="搜索护卫" aria-label="搜索护卫" @keydown.esc="toggle(row.slot)" />
        <div class="matches">
          <button v-for="m in row.candidates.filter(m => m.label.includes(search.trim()))"
                  :key="m.id" :disabled="disabled" @click="change(row.slot, m.id)">
            {{ m.label }} {{ m.level }}级 <small>气力 {{ m.fatigue }} · #{{ m.id }}</small>
          </button>
          <small v-if="!row.candidates.some(m => m.label.includes(search.trim()))">没找到符合条件的护卫</small>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.guards { margin:14px 0 }
.guards small { display:block; font-size:13px; color:#49675a }
.guards button { font:inherit; font-weight:650; color:#205840; background:none; border:0; padding:4px 0; cursor:pointer }
.guards button:disabled { opacity:.55; cursor:default }
.guard { border-bottom:1px solid #dee6d9; padding:8px 0 }
.row { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
.row > :first-child { margin-right:auto }
.guards .pick { margin-top:8px; background:#eef4e6; border-radius:8px; padding:10px }
.guards .pick input { width:100%; box-sizing:border-box; font:inherit; color:inherit; padding:6px 9px; border:1px solid #bdcdb8; border-radius:6px; background:white }
.matches { max-height:190px; overflow:auto; margin-top:6px }
.guards .matches button { display:flex; flex-wrap:wrap; justify-content:space-between; width:100%; padding:7px }
.guards .matches button:hover { background:#fffefa }
</style>
