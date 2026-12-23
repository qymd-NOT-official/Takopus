<script setup lang="ts">
import { onMounted, ref } from 'vue'
const canvas = ref<HTMLCanvasElement>()
// 低分辨率原画。固定花枝、云层和水面的位置，切换分区时不重新随机。
onMounted(() => {
  const c = canvas.value!.getContext('2d')!
  let seed = 144
  const rnd = (n: number) => {
    seed = (seed * 16807) % 2147483647
    return Math.floor((seed * n) / 2147483647)
  }
  function box(x: number, y: number, w: number, h: number, color: string) {
    c.fillStyle = color
    c.fillRect(Math.round(x), Math.round(y), w, h)
  }
  function disc(x: number, y: number, r: number, color: string) {
    for (let i = -r; i <= r; i++) {
      const w = Math.round(Math.sqrt(r * r - i * i))
      box(x - w, y + i, 2 * w + 1, 1, color)
    }
  }
  const ink = '#233747',
    rose = '#d55e73',
    gold = '#ffc576'
  ;['#354669', '#4e5981', '#6a7094', '#968199', '#bb8d99', '#e3a496', '#f5bf93', '#ffda9d'].forEach((tone, i) =>
    box(0, i * 8, 368, 8, tone),
  )
  for (let i = 0; i < 60; i++) box(rnd(360), rnd(34), 1, 1, '#ffedc1')
  disc(170, 29, 21, '#ffcf96')
  disc(170, 29, 19, '#ffebbd')
  disc(170, 29, 17, '#fff2ca')
  for (let k = 0; k < 30; k++) {
    const x = rnd(335),
      y = rnd(39) + 6
    box(x, y, rnd(42) + 10, 1, '#ffe4bc88')
    box(x + 7, y - 2, rnd(21) + 5, 2, '#ffdfb74d')
  }
  for (let j = 0; j < 2; j++)
    for (let x = 0; x < 368; x += 2) {
      const y = 48 + j * 6 + Math.cos(x / 17 + j) * 4 + Math.sin(x / 7) * 2 + rnd(2)
      box(x, y, 2, 21, j ? '#47556a' : '#85788c')
    }
  box(0, 60, 368, 29, '#486680')
  for (let i = 0; i < 250; i++) box(rnd(365), 60 + rnd(28), rnd(12) + 1, 1, i % 3 ? '#7994a3' : '#365777')
  for (let i = 0; i < 50; i++)
    box(168 - rnd(17) + rnd(13), 60 + rnd(28), rnd(14) + 1, 1, i % 3 ? gold : '#fff4c4')
  function pine(x: number, y: number, h: number) {
    box(x, y - h, 1, h, ink)
    for (let j = 0; j < 3; j++)
      for (let k = 0; k < h / 3; k++)
        box(x - k, y - h + (j * h) / 5 + k, 2 * k + 1, 1, j === 0 ? '#334e54' : '#28464e')
  }
  for (let i = 0; i < 44; i++) {
    const x = rnd(370)
    if (x < 100 || x > 207) pine(x, 62, rnd(18) + 7)
  }
  function roof(x: number, y: number, w: number) {
    for (let i = 0; i < 6; i++)
      box(x - w + 10 - i * 2, y + i, (w - 10 + i * 2) * 2, 1, i % 2 ? '#293345' : '#364a55')
    box(x - w, y + 5, w * 2 + 1, 2, ink)
    box(x - w - 1, y + 4, 3, 1, ink)
    box(x + w - 1, y + 4, 3, 1, ink)
    box(x - w + 6, y + 7, w * 2 - 12, 5, '#9c4641')
    for (let i = 8; i < w * 2 - 7; i += 4) box(x - w + i, y + 8, 2, 3, '#ffcf77')
  }
  box(221, 13, 1, 12, ink)
  box(220, 16, 3, 1, ink)
  box(219, 19, 5, 1, ink)
  roof(221, 21, 14)
  roof(221, 31, 17)
  roof(221, 41, 20)
  roof(219, 51, 31)
  for (let x = 65; x < 179; x++) {
    const y = 57 + Math.round(12 * ((x - 122) / 56) ** 2)
    if (x % 22 === 0) box(x, y, 4, 76 - y, ink)
    box(x, y, 1, 4, '#643c46')
    box(x, y, 1, 1, '#f28555')
    box(x, y - 6, 1, 2, '#b64038')
    box(x, y - 6, 1, 1, '#ff9562')
    if (x % 8 === 0) {
      box(x, y - 8, 2, 9, '#af3d36')
      box(x, y - 9, 2, 2, '#ffe796')
    }
  }
  for (let x of [82, 123, 163]) {
    const y = x === 123 ? 45 : 51
    box(x, y, 1, 11, ink)
    disc(x, y, 3, '#e6673c')
    box(x - 1, y - 2, 3, 5, '#ffdf83')
    box(x - 2, y - 4, 5, 1, ink)
  }
  for (let i = 0; i < 75; i++) {
    const x = rnd(365)
    if (x < 90 || x > 204) disc(x, 75 + rnd(20), rnd(7) + 2, i % 2 ? '#243c47' : '#36534e')
  }
  function blossom(x: number, y: number) {
    for (let i = 0; i < 15; i++) {
      const u = x + rnd(17) - 8,
        v = y + rnd(9) - 4
      disc(u, v, rnd(4) + 1, [rose, '#aa475e', '#f19592', '#fbbaaa'][rnd(4)])
      box(u, v, 1, 1, '#ffe7b4')
    }
  }
  for (let i = 0; i < 111; i++) {
    box(259 - i, Math.round((i * i) / 2100) - 1, 2, 3, ink)
    if (i % 16 === 0) blossom(259 - i, (i * i) / 2100)
  }
  for (let i = 0; i < 50; i++) {
    box(38 + i, 46 - i / 2, 2, 3, ink)
    if (i % 11 === 0) blossom(38 + i, 46 - i / 2)
  }
  for (let i = 0; i < 27; i++) box(65 + rnd(176), rnd(78), 2, 1, '#ffafa0')
  // 三张小花牌，用月、松和藤作纹样。
  for (let i = 0; i < 3; i++) {
    c.save()
    c.translate(267 + 28 * i, i === 1 ? 44 : 51)
    c.rotate((i - 1) * 0.21)
    box(-21, -32, 43, 66, ink)
    box(-20, -31, 40, 62, '#fff3cf')
    box(-18, -29, 36, 58, i === 0 ? '#dc5552' : i === 1 ? '#fff0d2' : '#9c899c')
    if (i === 0) {
      disc(0, -10, 11, '#fff1bb')
      for (let k = -18; k < 18; k++) {
        const y = 15 - Math.round(Math.sqrt(440 - k * k))
        box(k, y + 8, 1, 21 - y, ink)
      }
    }
    if (i === 1) {
      disc(3, -14, 11, '#e34f38')
      for (let k = 0; k < 4; k++) {
        box(-2 + k, 3 + k * 6, 3, 8, '#663f35')
        for (let a = 0; a < 4; a++) disc(-12 + a * 7, 4 + k * 6 + rnd(5), 5, '#26574e')
      }
      box(-6, -2, 13, 6, '#fffdf0')
      box(-12, -5, 7, 6, ink)
      box(-15, -9, 6, 5, ink)
      box(5, -11, 3, 12, '#fffdf0')
      box(6, -13, 5, 4, '#fffdf0')
      box(7, -14, 3, 2, rose)
      box(11, -12, 5, 1, ink)
      box(0, 4, 1, 10, ink)
      box(-3, 4, 1, 8, ink)
    }
    if (i === 2) {
      for (let n = 0; n < 6; n++)
        for (let k = 0; k < rnd(12) + 6; k++) disc(-15 + n * 6, -26 + k * 3, 2, k % 2 ? '#574469' : '#d9bace')
      box(-15, 2, 9, 24, '#c24556')
      box(-13, 5, 5, 1, '#fff2bc')
      box(-13, 9, 5, 1, '#fff2bc')
    }
    c.restore()
  }
})
</script>
<template><canvas ref="canvas" width="368" height="88" aria-hidden="true" /></template>
<style scoped>
canvas {
  display: block;
  width: 100%;
  height: 100%;
  image-rendering: pixelated;
}
</style>
