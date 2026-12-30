<script setup lang="ts">
import { ref, watch } from 'vue'
import { api } from '../api'
import { appServer } from '../server'
import FirstPhoto from './FirstPhoto.vue'
import { shanghaiDate } from './report/reportModel'

const props = defineProps<{ running?: boolean; embedded?: boolean }>()
const rows = ref<Awaited<ReturnType<typeof api.firstGet>>>([])
const album = ref<HTMLDialogElement>()
const error = ref(false)
async function load() {
  try { rows.value = await api.firstGet(appServer); error.value = false }
  catch { error.value = true }
}
function open() { album.value?.showModal(); void load() }
defineExpose({ open })
watch(() => props.running, busy => { if (!busy && !props.embedded) void load() }, { immediate: true })
</script>

<template>
  <button v-if="!embedded" class="library-toggle" type="button" @click="open">初见簿{{ rows.length ? ' · ' + rows.length : '' }}</button>
  <dialog ref="album" aria-label="初见簿" class="first-album" :class="{ single: rows.length < 2 }" @click.self="album?.close()">
    <header><strong>初见簿 · {{ rows.length }} 振</strong><button type="button" @click="album?.close()">关闭</button></header>
    <p v-if="error">暂时没能翻开初见簿。</p>
    <p v-else-if="!rows.length">还没有初入手记录。下次见到带「初」印的刀剑时，会试着留一张纪念照。</p>
    <section v-else>
      <article v-for="row in rows" :key="row.name">
        <strong>{{ row.name }}</strong>
        <small>{{ shanghaiDate(row.ts) }} · {{ row.source || '初入手' }}</small>
        <FirstPhoto v-if="row.photo" :photo="row.photo" :name="row.name" />
        <small v-else>未拍到初见画面</small>
      </article>
    </section>
  </dialog>
</template>

<style scoped>
.first-album { color:inherit; background:var(--paper,#fffaf0); width:min(92vw,860px); max-height:82vh; padding:0; border:2px solid currentColor }
.first-album::backdrop { background:#10263780 }
.first-album.single { width:min(92vw,334px) }
header { display:flex; justify-content:space-between; align-items:center; position:sticky; top:0; padding:10px 14px; color:#fffaf0; background:#20364f }
section { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,232px),1fr)); gap:12px; padding:14px }
article { border-left:3px solid #c28042; padding:6px 12px }
small { display:block; margin-top:5px }
p { margin:20px }
</style>
