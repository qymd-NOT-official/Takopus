<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../../api'

const selected = defineModel<string[]>({ required: true })
defineProps<{ disabled: boolean }>()
const rows = ref<Awaited<ReturnType<typeof api.trainingTargets>>>([])
const query = ref('')
const error = ref('')
const loading = ref(false)
const open = ref(false)
const matches = computed(() => rows.value.filter(row => row.label.includes(query.value.trim())))
const chosen = computed(() => selected.value.map(id => rows.value.find(row => row.id === id)))
async function load() {
  loading.value = true
  error.value = ''
  try {
    rows.value = await api.trainingTargets()
  } catch {
    error.value = '暂时未能读取刀帐'
  } finally {
    loading.value = false
  }
}
onMounted(load)
function toggle(id: string) {
  if (selected.value.includes(id)) selected.value = selected.value.filter(item => item !== id)
  else if (selected.value.length < 3) selected.value = [...selected.value, id]
  query.value = ''
  if (selected.value.length === 3) open.value = false
}
</script>

<template>
  <div class="picker">
    <div class="bar">
      <strong>我想练谁</strong>
      <button :disabled="disabled" :aria-expanded="open" @click="open = !open">{{ open ? '收起' : '选刀' }} · {{ selected.length }}/3</button>
      <button v-if="selected.length" :disabled="disabled" @click="selected = []">用原队</button>
    </div>
    <div v-if="selected.length" class="tags">
      <button v-for="(row, i) in chosen" :key="selected[i]" :disabled="disabled" @click="toggle(selected[i])">
        {{ row ? row.label + ' ' + row.level + '级' : '待核对' }} ×
      </button>
    </div>
    <div v-if="open" class="find">
      <div class="bar">
        <input v-model="query" type="search" placeholder="搜索未满级刀剑" aria-label="搜索未满级刀剑" />
        <button :disabled="loading" @click="load">刷新刀帐</button>
      </div>
      <small>优先沿用所在队，未编队可临时换入。不同队分开练。</small>
      <div v-if="loading">正在读取…</div>
      <div v-else-if="!matches.length">{{ error || (rows.length ? '没找到这振刀' : '暂无未满级刀剑，请先同步刀帐') }}</div>
      <div v-else class="results">
        <button v-for="row in matches" :key="row.id" :aria-pressed="selected.includes(row.id)"
          :disabled="disabled || (!selected.includes(row.id) && (!!row.issue || selected.length >= 3))" @click="toggle(row.id)">
          <span>{{ selected.includes(row.id) ? '✓ ' : '' }}{{ row.label }} · {{ row.level }}级</span>
          <small>{{ row.issue }} {{ row.team ? row.team + '队' + row.slot + '位' : '未编队' }} · 乱舞{{ row.ranbu || '?' }} · #{{ row.id }}</small>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.picker { margin:12px 0; font-size:14px }
.bar,.tags { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
.tags,.find { margin-top:10px }
.picker button { background:#eef3e9; border:1px solid #d3dfcf; border-radius:7px; padding:6px 9px; color:#265740; font:inherit; cursor:pointer }
.picker button:disabled { opacity:.58; cursor:default }
.picker .tags button,.results button[aria-pressed=true] { background:#d9ead5; border-color:#8ab097 }
.picker input { flex:1; width:10em; min-width:0; padding:7px; border:1px solid #a5bcaa; border-radius:6px; font:inherit }
.find small { display:block; margin:6px 0; color:#50685c }
.results { max-height:228px; overflow:auto }
.results button { display:flex; align-items:center; justify-content:space-between; gap:4px 10px; flex-wrap:wrap; width:100%; border:0; border-bottom:1px solid #dee6d9; border-radius:0; background:transparent; text-align:left; padding:8px 5px }
.results button:enabled:hover { background:#eef3e9 }
.results button small { margin:0 }
</style>
