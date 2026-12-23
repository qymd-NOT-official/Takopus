<script setup lang="ts">
import type { Goal } from './useDelegate'
defineProps<{ icon: Goal | 'overview' | 'edit' | 'refresh' | 'schedule' | 'goals' }>()
</script>

<template>
  <svg width="20" height="20" viewBox="0 0 16 16" fill="#28483f" shape-rendering="crispEdges" aria-hidden="true">
    <g v-if="icon === 'daily'">
      <path d="M2 2h12v13H2zM5 1h6v3H5z"/>
      <path fill="#fffbea" d="M3 3h10v11H3z"/>
      <path fill="#bd8940" d="M5 2h6v2H5z"/>
      <path fill="#41926e" d="M4 8h2v2H4zM6 10h2v2H6zM8 8h2v2H8zM10 6h2v2h-2z"/>
    </g>
    <g v-else-if="icon === 'event'">
      <path d="M7 1h2v2h3v2h2v7h-2v1H9v2H7v-2H4v-1H2V5h2V3h3z"/>
      <path fill="#dc6550" d="M5 4h6v1h2v6h-2v1H5v-1H3V5h2z"/>
      <path fill="#ffdda0" d="M5 5h2v5H5zM3 7h10v1H3z"/>
    </g>
    <g v-else-if="icon === 'training'">
      <path d="M12 1h3v4h-1v1h-1v1h-1v1h-1v1h-1v1H9v1H8v2H6v-1H5v2H4v1H1v-3h1v-1h1v-1H2V8h3V7h1V6h1V5h1V4h1V3h1V2h2z"/>
      <path fill="#a8cee0" d="M6 8h1V7h1V6h1V5h1V4h1V3h2v2h-1v1h-1v1h-1v1H9v1H8v1H6z"/>
      <path fill="#efab46" d="M3 8h2v1h1v1h1v1h1v2H7v-1H6v-1H5v-1H4V9H3z"/>
    </g>
    <g v-else-if="icon === 'expedition'">
      <path d="M1 3h4V2h6v1h4v11h-4v-1H5v1H1z"/>
      <path fill="#ffdf93" d="M2 4h3v9H2zM11 4h3v9h-3z"/>
      <path fill="#fff3c6" d="M6 3h4v9H6z"/>
      <path fill="#508968" d="M2 10h1V8h1V6h1v5H2zM7 7h2v2H7zM11 9h3v3h-3z"/>
      <path fill="#d85842" d="M10 3h3v2h-2v3h-1z"/>
    </g>
    <g v-else-if="icon === 'overview'">
      <path d="M1 2h14v12H1z"/><path fill="#fffcdf" d="M2 5h12v8H2z"/>
      <path fill="#70ab99" d="M2 3h12v1H2zM3 6h3v6H3zM7 6h6v2H7zM7 9h6v1H7z"/>
    </g>
    <g v-else-if="icon === 'edit'">
      <path d="M2 1h10v14H2z"/><path fill="#fffbe4" d="M3 2h8v12H3z"/>
      <path d="M4 4h5v1H4zM4 6h4v1H4zM5 10h1V9h1V8h1V7h1V6h1V5h1V4h1V3h2v1h1v1h1v2h-1v1h-1v1h-1v1h-1v1h-1v1h-1v1H9v1H5z"/>
      <path fill="#e9ae52" d="M6 11h1v-1h1V9h1V8h1V7h1V6h1V5h1v1h1v1h-1v1h-1v1h-1v1h-1v1h-1v1H8v1H6z"/>
    </g>
    <g v-else-if="icon === 'schedule'">
      <path d="M4 1h8v1h2v2h1v8h-1v2h-2v1H4v-1H2v-2H1V4h1V2h2z"/>
      <path fill="#c4e2ee" d="M5 2h6v1h2v2h1v6h-1v2h-2v1H5v-1H3v-2H2V5h1V3h2z"/>
      <path fill="#fffdee" d="M5 3h6v2h1v6h-1v1H5v-1H4V5h1z"/>
      <path d="M7 4h2v4h2v2H7z"/>
    </g>
    <g v-else-if="icon === 'goals'">
      <path d="M1 2h6v1h8v11H1z"/>
      <path fill="#e3a946" d="M2 3h4v1h8v9H2z"/>
      <path fill="#fff7d8" d="M3 5h10v6H3z"/>
      <path fill="#f8d883" d="M2 7h12v6H2z"/>
      <path fill="#be7a28" d="M8 9h5v2H8z"/>
    </g>
    <path v-else fill="#227264" d="M5 2h6v1h2V1h2v6H9V5h2V4H5v1H4v2H2V5h1V4h1V3h1zM11 14H5v-1H3v2H1V9h6v2H5v1h6v-1h1V9h2v2h-1v1h-1v1h-1z"/>
  </svg>
</template>
