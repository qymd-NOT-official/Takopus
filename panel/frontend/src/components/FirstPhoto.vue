<script setup lang="ts">
import { ref } from 'vue'
import { appServer } from '../server'

defineProps<{ photo: string; name: string }>()
const viewer = ref<HTMLDialogElement>()
</script>

<template>
  <button type="button" class="first-print" :aria-label="'放大初见纪念照 · ' + name" @click="viewer?.showModal()">
    <img loading="lazy" :src="`/api/first-get/${photo}?server=${appServer}`" :alt="name + '的初见纪念照'">
  </button>
  <dialog ref="viewer" class="first-viewer" :aria-label="name + '的初见纪念照'" @click.self="viewer?.close()">
    <header><strong>{{ name }} · 初见</strong><button type="button" @click="viewer?.close()">关闭</button></header>
    <img v-if="viewer" loading="lazy" :src="`/api/first-get/${photo}?server=${appServer}`" :alt="name">
  </dialog>
</template>

<style scoped>
.first-print { display:block; padding:4px; margin:8px 0 3px; width:min(100%, 268px); border:1px solid currentColor; background:#fffdf6; box-shadow:2px 2px 0 #35241730; cursor:zoom-in }
.first-print img { display:block; width:100%; aspect-ratio:16/9; object-fit:cover }
.first-viewer { padding:10px; color:inherit; background:var(--paper,#fffaf0); max-width:94vw; max-height:94vh }
.first-viewer::backdrop { background:#102637ad }
.first-viewer header { display:flex; justify-content:space-between; align-items:center; margin-bottom:8px }
.first-viewer img { display:block; max-width:88vw; max-height:76vh; object-fit:contain }
</style>
