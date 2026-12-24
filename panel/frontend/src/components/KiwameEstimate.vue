<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SwordArchiveEntry } from '../types'

const props = defineProps<{
  entry: SwordArchiveEntry
  estimate: NonNullable<SwordArchiveEntry['kiwame_exp']>
  curve: number[]
  server?: string
}>()
const { serial_id, sword_catalog_id } = props.entry
const key = serial_id && sword_catalog_id
  ? `kiwameGoal:${props.server || 'cn'}:${serial_id}:${sword_catalog_id}` : ''
const valid = (level: number) => Number.isInteger(level) && level >= 1 && level <= 99
function readGoal() {
  try {
    const value = key && Number(localStorage.getItem(key))
    if (value && valid(value)) return value
  } catch { /* 仍可临时试算 */ }
  return null
}
const saved = ref(readGoal())
const goal = ref<number | string>(saved.value ?? (props.entry.form_status === 'kiwame' ? 99 : 50))
const failed = ref(false)
const total = computed(() => valid(Number(goal.value)) ? props.curve[Number(goal.value) - 1] + props.estimate.base : null)
const gap = computed(() => total.value == null ? 0 : Math.max(0, total.value - (props.entry.exp ?? 0)))
const fmt = (n: number) => n.toLocaleString('zh-CN')
function save(value: number | null) {
  if (!key || (value != null && !valid(value))) return
  try {
    if (value == null) localStorage.removeItem(key)
    else localStorage.setItem(key, String(value))
    saved.value = value
    failed.value = false
  } catch { failed.value = true }
}
</script>

<template>
  <section class="kiwame-estimate" aria-label="修行经验试算">
    <div class="goal">
      <strong>{{ estimate.base ? '修行试算' : '极化成长' }}</strong>
      <label>目标极 <input v-model.number="goal" aria-label="目标极化等级" type="number" min="1" max="99" /> 级</label>
      <b aria-live="polite">{{ total == null ? '请输入 1～99 的整数' : gap ? `还差 ${fmt(gap)} 经验` : '经验已够' }}</b>
      <button v-if="key && goal !== saved" class="secondary" type="button" :disabled="total == null" @click="save(Number(goal))">记住目标</button>
      <button v-if="saved" class="secondary" type="button" @click="save(null)">取消目标 · 极 {{ saved }}</button>
    </div>
    <p v-if="estimate.base">
      {{ estimate.projected ? `按现有经验，修行归来预计极 ${estimate.projected} 级` : `距修行等级还差 ${fmt(estimate.base - (entry.exp ?? 0))} 经验` }}。
      只继承初始 {{ estimate.required_level }} 级（{{ fmt(estimate.base) }} 经验）以上的部分。是否开放修行以游戏为准。
    </p>
    <p>
      <template v-if="total != null">目标累计 {{ fmt(total) }} 经验。 </template>
      <template v-if="estimate.approximate">剑暂按大太刀估算。 </template>
      {{ failed ? '未能保存目标。' : key ? '目标仅记在本机浏览器，不会自动出阵或送修。' : '仅供本次试算。' }}
    </p>
  </section>
</template>

<style scoped>
.kiwame-estimate { flex: 1 0 100%; min-width: 0; color: var(--ink); font-size: 12px; line-height: 1.6; font-variant-numeric: tabular-nums; }
.goal { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; }
.goal strong { font-size: 14px; }
.goal b { color: var(--fox-gold-deep); }
.goal input { width: 4em; padding: 4px; border: 1px solid var(--paper-line); border-radius: 5px; background: var(--paper); color: inherit; font: inherit; }
.goal button { padding: 4px 9px; font-size: inherit; }
p { margin: 4px 0; color: var(--ink-dim); }
</style>
