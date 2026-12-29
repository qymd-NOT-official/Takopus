<script setup lang="ts">
import type { SwordArchiveEntry } from '../types'
import { archiveName, archiveFormLabel } from '../archive'
import GameIcon from './GameIcon.vue'

defineProps<{ entry: SwordArchiveEntry; src: string; busy: boolean; preview?: boolean }>()
defineEmits<{ failed: [src: string]; choose: [] }>()
const seals: Record<string, string> = {
  短刀: '短', 胁差: '胁', 打刀: '打', 太刀: '太', 大太刀: '大', 枪: '枪', 薙刀: '薙', 剑: '剑',
}
</script>

<template>
  <component :is="preview ? 'span' : 'button'" :type="preview ? undefined : 'button'" :aria-hidden="preview"  class="sword-portrait" :disabled="busy || !entry.portrait_no"
    :title="preview ? undefined : entry.portrait_no ? '更换头像 · 刀帐番号 ' + entry.portrait_no : '番号或形态待确认'"
    :aria-label="archiveName(entry) + ' · ' + archiveFormLabel(entry) + '头像'" @click="!preview && $emit('choose')">
    <img v-if="src" :key="src" loading="lazy" :src="src" alt="" @error="$emit('failed', ($event.target as HTMLImageElement).getAttribute('src') || '')">
    <template v-else><GameIcon name="training" /><span>{{ seals[entry.sword_type || ''] || '?' }}</span></template>
  </component>
</template>

<style scoped>
.sword-portrait {
  position:relative; display:grid; place-items:center; flex:none; width:48px; height:42px; padding:0;
  border:2px solid var(--game-ink); background:var(--game-paper); box-shadow:1px 2px #23355038;
  border-radius:0; overflow:hidden; cursor:pointer;
}
button.sword-portrait:disabled { cursor:default; opacity:1 }
button.sword-portrait:enabled:hover { outline:2px solid #db9834 }
img { display:block; width:100%; height:100%; position:absolute; inset:0; object-fit:cover }
.game-icon { width:26px; height:26px; margin:-4px 4px 0 0 }
.sword-portrait > span { position:absolute; bottom:0; right:0; font-size:12px; line-height:16px; width:16px; background:var(--game-ink); color:white }
</style>
