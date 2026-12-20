<script setup lang="ts">
defineProps<{ octopus: boolean }>()
</script>

<template>
  <div class="walk" :class="{ octopus }" aria-hidden="true">
    <svg viewBox="0 0 32 26" shape-rendering="crispEdges">
      <!-- 卷尖朝上，左右错开半拍。 -->
      <g v-for="side in 2" :key="side" :transform="side === 2 ? 'translate(32 0) scale(-1 1)' : undefined">
        <g class="curl" :class="{ late: side === 2 }">
          <path d="M10 17H6v1H3v-2H1v3h1v1h2v1h6Z"/>
          <path class="tip" d="M1 18h1v1h2v1h3v1H4v-1H2v-1H1Z"/>
        </g>
      </g>
      <path d="M7 17h18v4H7Z"/>
      <!-- 脚尖贴地向后推，提起时向前收。 -->
      <g v-for="i in 4" :key="i" :transform="`translate(${6 + (i - 1) * 5} 18)`">
        <g class="foot" :style="{ animationDelay: -0.3 * i + 's' }">
          <path d="M1 0h3v5H1V4H0V2h1Z"/>
          <path class="tip" d="M0 3h1v1h2v1H1V4H0Z"/>
        </g>
      </g>
    </svg>
    <div class="body">
      <svg v-if="octopus" viewBox="0 0 32 26" shape-rendering="crispEdges">
        <path d="M13 6h6v1h1v1h1v1h1v2h1v1h1v2h1v2h1v4h-1v1h-1v1H8v-1H7v-1H6v-4h1v-2h1v-2h1v-1h1V9h1V8h1V7h1Z"/>
        <path fill="#172421" d="M11 14h2v2h-2zM19 14h2v2h-2z"/>
        <g class="features">
          <path fill="#ffb797" d="M9 16h3v1H9zM20 16h3v1h-3zM12 10h2v1h-2zM14 9h2v1h-2z"/>
          <path fill="#ffab87" d="M15 16h2v1h1v2h-1v1h-2v-1h-1v-2h1Z"/>
          <path fill="#822f32" d="M15 17h2v2h-2z"/>
        </g>
        <rect class="nori" fill="#476158" x="13" y="17" width="6" height="5"/>
      </svg>
      <slot v-else />
    </div>
  </div>
</template>

<style scoped>
.walk, svg, .body { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.body { transform: translateY(-7.6923%); }
.walk { fill: #fff8e4; }
.tip { fill: #476158; }
.octopus { fill: #ee6550; }
.octopus .tip { fill: #ac403a; }
.nori { opacity: 0; transform-origin: 16px 20px; }
@media (prefers-reduced-motion: no-preference) {
  .octopus { animation: blush .5s steps(5); }
  .octopus .tip { animation: tint .5s steps(5); }
  .features { animation: peek .3s .2s steps(3) backwards; }
  .nori { animation: drop .7s .25s steps(6) backwards; }
  .foot { animation: paddle .8s step-end infinite; }
  .curl { animation: wave 1.6s step-end infinite; }
  .late { animation-delay: -.8s; }
  .body { animation: bob 1.6s step-end infinite; }
}
@keyframes blush { from { fill: #fff8e4; } }
@keyframes tint { from { fill: #476158; } }
@keyframes peek { from { opacity: 0; } }
@keyframes drop {
  0% { opacity: 1; }
  70% { opacity: 1; transform: translate(6px, 3px) rotate(-40deg); }
  100% { opacity: 0; transform: translate(9px, 6px) rotate(-75deg); }
}
@keyframes paddle {
  0% { transform: translate(-1px, 0); }
  12.5% { transform: translate(0, 0); }
  37.5% { transform: translate(1px, 0); }
  50% { transform: translate(1px, -1px); }
  62.5% { transform: translate(0, -1px); }
  75% { transform: translate(-1px, -1px); }
}
@keyframes wave {
  0%, 87.5% { transform: translate(0, 0); }
  12.5%, 75% { transform: translate(0, -1px); }
  25%, 62.5% { transform: translate(1px, 0); }
  37.5% { transform: translate(2px, 1px); }
}
/* 32 × 26 画布上横移一格，身体始终贴着触手。 */
@keyframes bob {
  0%, 50% { transform: translate(0, -7.6923%); }
  12.5%, 37.5% { transform: translate(-3.125%, -7.6923%); }
  25% { transform: translate(-3.125%, -3.8462%); }
  62.5%, 87.5% { transform: translate(3.125%, -7.6923%); }
  75% { transform: translate(3.125%, -3.8462%); }
}
</style>
