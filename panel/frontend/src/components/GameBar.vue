<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import GameIcon from './GameIcon.vue'
import type { HonmaruProfile } from '../types'

defineProps<{ profile?: HonmaruProfile; serverLabel: string; ledger: boolean }>()
defineEmits<{ profile: [] }>()
const now = ref(new Date())
const date = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })
const clock = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
let timer: number
onMounted(() => { timer = window.setInterval(() => { now.value = new Date() }, 10000) })
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <header class="game-bar">
    <div class="rail-brand"><img src="../assets/takopus.svg" alt="Takopus"></div>
    <button v-if="!ledger" class="game-profile" type="button" title="查看本丸档案" @click="$emit('profile')">
      <span><img v-if="profile?.avatar" :src="profile.avatar" alt=""><GameIcon v-else name="fish" /></span>
      <strong>{{ profile?.honmaru_name || profile?.saniwa_name || '我的本丸' }}</strong>
      <small>{{ serverLabel }}</small>
    </button>
    <span v-else>{{ serverLabel }}</span>
    <time><span>{{ date.format(now) }}</span><GameIcon name="schedule" />{{ clock.format(now) }}</time>
    <div class="rail-tools"><slot /></div>
  </header>
</template>
