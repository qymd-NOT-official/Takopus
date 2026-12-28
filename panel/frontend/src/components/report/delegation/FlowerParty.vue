<script setup lang="ts">
import { useDelegate } from './useDelegate'

defineProps<{ readonly?: boolean }>()
const { plan, choices, loading, busy, notice } = useDelegate()
</script>

<template>
  <div class="party">
    <strong v-if="readonly">临时编队 · 出阵前站位</strong>
    <label v-else>
      <input type="checkbox" v-model="choices.flowerLineup" :disabled="busy" />
      花札超难 · 本次临时编队
    </label>
    <small v-if="!choices.flowerLineup">沿用玩法设置。勾选可看试排，整批打完归还原队。</small>
    <small v-else-if="loading">正在核对队员和刀装…</small>
    <template v-else-if="!notice && plan?.flowerPartyOrder?.length">
      <div class="slots" aria-label="出阵前站位">
        <span v-for="(name, i) in plan.flowerPartyOrder" :key="i">
          <b>{{ i + 1 }}</b>{{ name }}
        </span>
      </div>
      <small>{{ plan.flowerPartyNote }}</small>
    </template>
    <small v-else>暂时排不出这队。取消勾选可沿用玩法设置。</small>
  </div>
</template>

<style scoped>
.party { container-type:inline-size; margin:8px 0; padding:9px 12px; background:var(--wash); border:1px solid #b7cbb7 }
label { display:flex; align-items:center; gap:7px; font-weight:650; cursor:pointer }
.party input[type=checkbox] { width:16px; height:16px; margin:0; box-shadow:none; accent-color:var(--accent) }
small { margin-top:4px; line-height:1.65 }
.slots { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:5px; margin:8px 0; font-size:13px }
.slots span { display:flex; align-items:center; gap:7px; background:#fffefa; border:1px solid var(--rule); padding:4px 6px }
.slots b { background:#456c59; color:white; text-align:center; flex:0 0 19px; line-height:19px }
.slots span:first-child b { background:#916322 }
@container (max-width:510px) { .slots { grid-template-columns:repeat(2,minmax(0,1fr)) } }
@container (max-width:310px) {
  .slots span { flex-direction:column; align-items:flex-start; gap:2px }
  .slots b { width:19px }
}
@container (max-width:240px) { .slots { grid-template-columns:1fr } }
</style>
