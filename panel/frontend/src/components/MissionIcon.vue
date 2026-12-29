<script setup lang="ts">
import { computed } from 'vue'
import GameIcon from './GameIcon.vue'

const props = defineProps<{ task: string; src: string }>()
const icons: Record<string, InstanceType<typeof GameIcon>['$props']['name']> = {
  inbox_supplies: 'chest', inbox_scan: 'bell', game_inventory: 'koban', sword_inventory: 'book',
  formation_preset: 'overview', task_rewards: 'chest', duty: 'leaf', compose: 'forge',
  hyakki: 'event', kyouka: 'training',
}
const icon = computed(() => icons[props.task.replace(/^jp-/, '').replace(/-/g, '_')])
</script>

<template>
  <GameIcon v-if="icon" :name="icon" />
  <img v-else :src="src" alt="">
</template>
