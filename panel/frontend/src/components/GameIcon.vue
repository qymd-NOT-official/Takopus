<script setup lang="ts">
import { computed } from 'vue'
import DeskIcon from './report/delegation/DeskIcon.vue'

const pal: Record<string, string> = {x:'#233550',d:'#475265',r:'#ce5645',s:'#ff9675',o:'#ae6038',g:'#f5b650',y:'#ffdf94',c:'#fff7d5',b:'#61adfa',a:'#799aae',w:'#d2e9ed',l:'#77b27c',v:'#328369'}
const art = {
  koshuGold: '.....xxxx/...xxcyyyxx/..xccggggyyx/.xcygyooygygx/.xygyyooyygox/xygyyoyyoyygox/xygooyccyoogox/xygooyycyoogox/xggyyoyyoyygox/.xogyyooyygox/.xoggyooyggox/..xoggggggox/...xxooooxx/.....xxxx',
  koban: '....xxxxxxx/..xxgyccyygx/.xyygggccygox/.xggygggccgox/.xogogogccgox/.xggggggccgox/xxxoooxxxxgoxx/xyyyggyyccggox/xggygggggccgox/xogogoogoccoox/xggggggggccgox/.xxogogogccox/..xxxxxxxxxx',
  charcoal: '/....xxxxxxxx/..xxwaaaadddx/..xwxdxxxxxdx/.xdaxddddddxx/.xxxxxxxxxxx/xwaxdxxwaaaddx/xaxwxxwxdxxxdx/xwxdxdaxdddddx/.xxxxwxdxxxxx/.....xxxx',
  tamahagane: '/......xxx/....xxwcwx/...xwcwawcx/..xcawdxwacx/..xwdcwwdcax/.xdaxawdxwdx/.xdddxdadddx/.ogxxxxxxxgo/ogyyyyyyygggo/ogggggggggggo/.ooooooooooo',
  waterTray: '/....xxxxxxxxxx/...xyooooooyox/..xyoxxxxxyoox/.xyxabbwbxyogx/xyxbwwbbbxygox/xyyyyyyyyyxogx/xoooooooooxgox/xogggggggoxox/xoooooooooxo/xgggggggggxx/xxxxxxxxxxx',
  whetstone: '/...xxxxx/..xcccwwxxxx/.xwwwwwwcccwxx/xddxxxxwwwcwxx/xaxddddxxxxxax/xwaaxxdddddxx/xwwwwaxxxxxax/.xxxwwwwwwax/...xxxxwwaax/.......xxxx',
  home: '......xx/.....xssx/....xssrrx/...xssrrrrx/..xssrrrrrrx/.xssrrrrrrrrx/xsrrrrrrrrrrrx/xxxxxxxxxxxxxx/..xyyyyyyyyx/..xycxxxxcyx/..xycxggxcyx/..xycxogxcyx/..xycxogxcyx/.xxxxxxxxxxxx',
  chest: '.xxxxxxxxxxxx/xggggggggggggx/xgyyssssssyygx/xgyyooooooyygx/xgyyooooooyygx/xxxxxxxxxxxxxx/xggggxxxxggggx/xxxxxxyyxxxxxx/xoyyoxyyxoyyox/xoyyooxxooyyox/xoyyooooooyyox/xoyyooooooyyox/xxxxxxxxxxxxxx',
  book: '.xxxxxxxxxxx/xccxxxxxxccx/xcrrrrrrrrcx/xcrccccccrcx/xcrrrrrrrrcx/xcrrrrrrrrcx/xcrgggrrrrcx/xcrrrrrrrrcx/xcrrrrrrrrcx/xcrrrrrrrrcx/xcrrrrrrrrcx/xxxxxxxxxxxx/xccccccccccx/xxxxxxxxxxxx',
  fish: '....xxxxxx/..xxwwbbbbx/.xwwbbbbbbbx.xx/.xwbbbbbbbbxxbx/xbbbbbbbbbbbbbx/xbbbxxbbbbbbbbx/xbbbxxbbbbbbxbx/xbbbbbbbbbbxxbx/.xbbbbbbbbbx.xx/.xbbbbbbbbbx/..xxbbbbbbx/....xxxxxx',
  bell: '.....xxx/.....xgx/...xxxyxxx/..xyyyyyygx/..xyygggggx/..xyggggggx/..xyggggggx/..xyggggggx/.xyggggggggx/xgggggggggggx/xxxxxxxxxxxxx/.....xox/.....xxx',
  sun: '......x/...x..x..x/.x.........x/...xxxxxxx/...xyyyyyx/..xyygggggx/xxxyggggggxxx/..xyggggggx/...xgggggx/...xxxxxxx/.x.........x/...x..x..x/......x',
  gear: '.....xxxx/..xx.xwwx.xx/.xwwxxwwxxwwx/.xawwwwwwwwax/..xwwxxxxwwx/xxxwxccccxwxxx/xwwwxccccxwwwx/xaaaxccccxaaax/xxxaxccccxaxxx/..xaaxxxxaax/.xaaaaaaaaaax/.xaaxxaaxxaax/..xx.xaax.xx/.....xxxx',
  forge: '.....x/....xsx/....xyx..x/...xyysxxsx/..xsyyssysx/.xyssrrsysx/.xrsryrssrx/xrrryygrrrrx/xrrgyyygrrrx/xrrgycygrrrx/.xrrgyygrrx/..xxxxxxxx',
  leaf: '..........xxxx/........xxlllx/.......xlllvvx/xxxx..xlllvvx/xlllx.xllvvvx/xllvlxxlvvvx/.xllvvxlvvx/..xvvvxxvx/...xxxvx/......vx/......vx/...xxxxxxxx/....xoooox/.....xxxx',
}

type Desk = 'daily' | 'event' | 'training' | 'expedition' | 'overview' | 'edit' | 'schedule' | 'refresh'
const props = defineProps<{ name: keyof typeof art | Desk }>()
// Group each colour into one path so the menu stays light.
const paths = computed(() => {
  if (!(props.name in art)) return null
  const colours: Record<string, string> = {}
  const rows = art[props.name as keyof typeof art].split('/')
  rows.forEach((row, y) => [...row].forEach((key, x) => {
    if (pal[key]) colours[key] = (colours[key] || '') + `M${x+1} ${y+1}h1v1h-1z`
  }))
  return colours
})
</script>

<template>
  <svg v-if="paths" class="game-icon" width="24" height="24" viewBox="0 0 16 16" aria-hidden="true" shape-rendering="crispEdges">
    <path v-for="(path, key) in paths" :key="key" :d="path" :fill="pal[key]" />
  </svg>
  <DeskIcon v-else class="game-icon" :icon="name as Desk" />
</template>
