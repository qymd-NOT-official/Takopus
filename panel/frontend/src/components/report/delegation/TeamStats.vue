<script setup lang="ts">
const labels = {
  hp_max: '生存上限', atk: '打击', def: '防御', mobile: '机动',
  back: '冲力', scout: '侦察', hide: '隐蔽', loyalties: '必杀',
}
defineProps<{ stats: Record<keyof typeof labels, number | null>; line: string | null }>()
</script>

<template>
  <section class="team-stats">
    <header><strong>部队综合能力</strong><b v-if="line">7-4 预计走{{ line }}</b></header>
    <dl>
      <div v-for="(label, key) in labels" :key="key" :class="{ scout: key === 'scout' }">
        <dt>{{ label }}</dt><dd>{{ stats[key] ?? '—' }}</dd>
      </div>
    </dl>
    <small>按现有刀装和马匹合计。换装后请复核侦察，320 起中线，500 起短线。</small>
  </section>
</template>

<style scoped>
.team-stats { container-type: inline-size; margin: 12px 0; font-size: 13px; color: var(--ink) }
header { display: flex; justify-content: space-between; gap: 4px 12px; flex-wrap: wrap }
dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; margin: 8px 0 }
@container (min-width: 620px) { dl { grid-template-columns: repeat(8, minmax(0, 1fr)) } }
@container (max-width: 240px) { dl { grid-template-columns: repeat(2, minmax(0, 1fr)) } }
div { text-align: center; padding: 6px 2px; border: 1px solid var(--paper-line); border-radius: 6px }
dt { font-size: 12px }
dd { margin: 2px 0 0; font-weight: 650; font-size: 16px; font-variant-numeric: tabular-nums }
.scout { background: #dcebdd; color: #164c39; border-color: #94bca7 }
small { color: var(--ink-dim); line-height: 1.6 }
</style>
