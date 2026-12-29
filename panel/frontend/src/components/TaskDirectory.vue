<script setup lang="ts">
import { computed, ref } from 'vue'
import { groupScripts, type serverFeatures } from '../serverFeatures'
import type { ScriptInfo } from '../types'
import MissionIcon from './MissionIcon.vue'
import SideNavItem from './SideNavItem.vue'

const props = defineProps<{
  scripts: Record<string, ScriptInfo>
  features: ReturnType<typeof serverFeatures>
  selected: string
  current: string | null
  taskIcon: (key: string) => string
}>()
const emit = defineEmits<{ select: [key: string]; formation: []; daily: [] }>()
const query = ref('')
const expanded = ref(false)
const directory = ref<HTMLElement>()
const groups = computed(() => {
  const search = query.value.trim().toLowerCase()
  const all = groupScripts(props.scripts).map(group => ({
    label: group.label,
    items: group.entries.map(([key, info]) => ({ key, label: info.label, icon: props.taskIcon(key) })),
  }))
  all.push(
    { label: '队伍', items: [{ key: '$formation', label: '部队预设', icon: '/static/img/ui/formation.svg' }] },
    { label: '名单设置', items: props.features.lists.map(item => ({ ...item, icon: '/static/img/ui/' + item.icon })) },
  )
  return all.map(group => ({
    label: group.label,
    items: group.items.filter(item => (group.label + item.label).toLowerCase().includes(search)),
  })).filter(group => group.items.length)
})
function choose(key: string) {
  if (key === '$formation') emit('formation')
  else if (key === props.features.daily) emit('daily')
  else {
    emit('select', key)
    expanded.value = false
    if (window.matchMedia('(max-width:720px)').matches) {
      query.value = ''
      directory.value?.scrollIntoView({ block: 'start' })
    }
  }
}
</script>

<template>
  <nav ref="directory" class="sidebar task-directory" :class="{ expanded }" aria-label="功能总览">
    <button class="directory-toggle" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
      {{ expanded ? '收起目录　▴' : '选择功能　▾' }}
    </button>
    <input v-model="query" @focus="expanded = true" type="search" aria-label="搜索玩法或名单" placeholder="搜索玩法或名单" @keydown.esc="query = ''">
    <p v-if="!groups.length" role="status">没找到，换个词试试。</p>
    <details v-for="group in groups" :key="group.label + query.trim()" class="task-nav-group" open>
      <summary>{{ group.label }}</summary>
      <h3>{{ group.label }}</h3>
      <div class="directory-items">
      <SideNavItem v-for="item in group.items" :key="item.key" :active="selected === item.key"
        :running="current === item.key" @click="choose(item.key)">
        <span><MissionIcon class="task-menu-icon" :task="item.key" :src="item.icon" />{{ item.label }}
          <span v-if="item.key === '$formation'" class="task-menu-jump">↗</span>
        </span>
        <small v-if="current === item.key">运行中</small>
      </SideNavItem>
      </div>
    </details>
  </nav>
</template>

<style scoped>
input { width:100%; min-width:0; box-sizing:border-box; background:#fffdf7; border:1px solid var(--game-ink); color:var(--game-ink); padding:8px; font:inherit; font-size:14px; border-radius:0; box-shadow:inset 2px 2px #2136511a }
p { font-size:14px }
.sidebar .directory-toggle { display:none }
@media(max-width:720px) {
  .sidebar .directory-toggle { display:inline-block; width:106px; margin:0 8px 0 0; padding:8px 0; text-align:center }
  .sidebar input { width:calc(100% - 114px) }
  .sidebar:not(.expanded) :is(details,p) { display:none }
}
</style>
