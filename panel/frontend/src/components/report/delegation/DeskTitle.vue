<script setup lang="ts">
defineProps<{ title: string; status?: string }>()
</script>

<template>
  <header class="desk-title">
    <img src="../../../assets/onigiri.svg" alt="" />
    <strong>麻麻露　·　{{ title }}</strong>
    <i aria-hidden="true"></i>
    <span v-if="status">{{ status }}</span>
  </header>
</template>

<style scoped>
.desk-title {
  grid-column:1/-1; font-size:14px; line-height:1.55; margin:0 -8px; padding:4px 10px; display:flex; align-items:center; gap:10px;
  color:white; background:linear-gradient(90deg,#185649,#347e6c 72%,#327465);
}
.desk-title strong { letter-spacing:1px }
.desk-title img { width:23px; height:23px; image-rendering:pixelated }
.desk-title i { flex:1; height:12px; background:repeating-linear-gradient(transparent 0 2px,#fff4 2px 3px) }
.desk-title span { font-size:13px }
@media (max-width:800px) {
  .desk-title { margin:0 -4px; gap:5px; padding:4px 6px }
  .desk-title strong { letter-spacing:0; font-size:13px }
  .desk-title span { font-size:12px }
}
</style>
