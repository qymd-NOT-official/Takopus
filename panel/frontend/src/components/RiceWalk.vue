<template>
  <div class="walk" aria-hidden="true">
    <svg viewBox="0 0 32 26" shape-rendering="crispEdges" fill="#fff8e4">
      <!-- 卷尖朝上，左右错开半拍。 -->
      <g v-for="side in 2" :key="side" :transform="side === 2 ? 'translate(32 0) scale(-1 1)' : undefined">
        <g class="curl" :class="{ late: side === 2 }">
          <path d="M10 17H6v1H3v-2H1v3h1v1h2v1h6Z"/>
          <path fill="#476158" d="M1 18h1v1h2v1h3v1H4v-1H2v-1H1Z"/>
        </g>
      </g>
      <path d="M7 17h18v4H7Z"/>
      <!-- 脚尖贴地向后推，提起时向前收。 -->
      <g v-for="i in 4" :key="i" :transform="`translate(${6 + (i - 1) * 5} 18)`">
        <g class="foot" :style="{ animationDelay: -0.3 * i + 's' }">
          <path d="M1 0h3v5H1V4H0V2h1Z"/>
          <path fill="#476158" d="M0 3h1v1h2v1H1V4H0Z"/>
        </g>
      </g>
    </svg>
    <div class="body"><slot /></div>
  </div>
</template>

<style scoped>
.walk, svg, .body { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.body { transform: translateY(-7.6923%); }
@media (prefers-reduced-motion: no-preference) {
  .foot { animation: paddle .8s step-end infinite; }
  .curl { animation: wave 1.6s step-end infinite; }
  .late { animation-delay: -.8s; }
  .body { animation: bob 1.6s step-end infinite; }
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
