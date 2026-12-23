const sprites = [
  [
    '..........gg....',
    '.........gyg....',
    '........gyg.....',
    '.......gyg......',
    '......gyg.......',
    '.....gyg........',
    '..s.gyg.........',
    '..ssyg..........',
    '...ss...........',
    '..b.ss..........',
    '.b...s..........',
    's...............',
  ],
  [
    '......r.....',
    '.....rrr....',
    '....rrrrr...',
    '..sssssssss.',
    '...yrrrrry..',
    '...yrrrrry..',
    '...yyyyyyy..',
    '...b.....b..',
    '..bbb...bbb.',
    '.sssssssssss',
  ],
  [
    '......g.....',
    '.....ggg....',
    '....ggggg...',
    '...eeeeeee..',
    '..gwwwwwggg.',
    '..ggwwggggg.',
    '..g.ggggg.g.',
    '....sssss...',
    '...sssssss..',
    '..ss..s..ss.',
  ],
  [
    '.........b.b..',
    '.........bbb..',
    '...yyyy.bbwbb.',
    '...yooy.bbbbbb',
    '..byyyybbb..ss',
    '.sbbbbbbbb....',
    's.bbbbbbb.....',
    '..bb...bb.....',
    '..b....b......',
    '.ss....ss.....',
  ],
  [
    '.....yyy.....',
    '....yyooy....',
    '...yyyyyyy...',
    '....bbbbb....',
    '...booyoob...',
    '..booyyyoob..',
    '.booyoyoyoob.',
    '.booyyyyyoob.',
    '.bbooooooobb.',
    '..bbbbbbbbb..',
  ],
]
const cols: Record<string, string> = {
  s: '#253d36',
  b: '#7a4b37',
  o: '#d98d3d',
  y: '#ffdb79',
  g: '#537768',
  w: '#fff6dd',
  e: '#aacbb0',
  r: '#cf5138',
}
function pix(c: CanvasRenderingContext2D, n: number, x: number, y: number, walk = 0) {
  sprites[n].forEach((row, i) =>
    [...row].forEach((v, j) => {
      if (cols[v]) {
        c.fillStyle = cols[v]
        c.fillRect(x + j + (walk && i > 7 ? (j > 5 ? -1 : 1) : 0), y + i, 1, 1)
      }
    }),
  )
}
export function unitIcon(n: number) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 16
  pix(canvas.getContext('2d')!, n, 1, 2)
  return canvas.toDataURL()
}
export function scene(
  c: CanvasRenderingContext2D,
  now: number,
  frame: number,
  away: boolean,
  waiting: boolean,
) {
  const night = now >= 1110 || now < 330,
    dusk = now >= 990 && !night
  let seed = 945
  const rand = (n: number) => {
    seed = (seed * 16807) % 2147483647
    return Math.floor((seed / 2147483647) * n)
  }
  function r(x: number, y: number, w: number, h: number, col: string) {
    c.fillStyle = col
    c.fillRect(Math.round(x), Math.round(y), w, h)
  }
  r(0, 0, 352, 58, night ? '#404d70' : dusk ? '#f4bb89' : '#b9e0e1')
  r(0, 18, 352, 18, night ? '#6c7691' : dusk ? '#f7dca8' : '#e0eee1')
  let sx = night ? 198 : 55 + Math.floor((now - 360) / 4),
    sy = night ? 9 : Math.round(6 + Math.pow((now - 730) / 135, 2))
  for (let y = -6; y <= 6; y++) {
    let a = Math.round(Math.sqrt(38 - y * y))
    r(sx - a, sy + y, a * 2, 1, night ? '#fcf6d3' : '#fff5cc')
  }
  for (let i = 0; i < 11; i++) {
    let x = ((rand(380) + Math.floor(frame / 10)) % 380) - 28,
      y = rand(17) + 3
    if (night) {
      r(x, y, 1, 1, '#fff')
      continue
    }
    for (let k = 0; k < 5; k++) {
      let h = rand(4) + 1
      r(x + k * 5, y - h, rand(8) + 5, h, '#fffbee')
    }
  }
  for (let l = 0; l < 2; l++)
    for (let x = 0; x < 352; x += 2) {
      let y = 24 + l * 6 + Math.sin(x / 17) * 3 + Math.cos(x / 9 + l) * 3 + rand(2)
      r(x, y, 2, 38, l ? '#80ab91' : '#9fc2ae')
    }
  r(0, 34, 352, 24, '#abc776')
  for (let x = 0; x < 352; x += 7) r(x, 34 + rand(6), rand(11), 1, '#d8d88b')
  function tree(x: number, y: number, h: number) {
    r(x, y - h, 2, h, '#5c5840')
    for (let i = 0; i < 4; i++) {
      let w = 3 + rand(4)
      r(x - w, y - h + i * 2, w * 2, 4, '#346951')
      r(x - w + 1, y - h + i * 2 - 1, w + 1, 3, i ? '#568456' : '#81a656')
    }
  }
  for (let x = 4; x < 350; x += 9 + rand(7)) if (x < 127 || x > 220) tree(x, 40, 11 + rand(8))
  function roof(x: number, y: number, w: number, h: number) {
    for (let i = 0; i < h; i++) {
      let b = w - h * 2 + i * 2
      r(x - b, y + i, 2 * b, 1, i % 2 ? '#455c5d' : '#375253')
    }
    r(x - w, y + h, 2 * w, 2, '#293e43')
    r(x - w, y + h - 1, 3, 1, '#293e43')
    r(x + w - 3, y + h - 1, 3, 1, '#293e43')
    r(x - w + 2 * h - 2, y - 1, 2 * w - 4 * h + 4, 1, '#233e42')
  }
  function house(x: number, y: number, w: number, h: number) {
    r(x - w, y, 2 * w, h, '#fbebc5')
    for (let i = x - w; i < x + w; i += 6) {
      r(i, y, 2, h, '#9b5537')
      r(i + 2, y + 2, 3, h - 5, night ? '#ffcb60' : '#c89565')
    }
    r(x - w, y + h - 2, 2 * w, 2, '#644337')
    roof(x, y - 5, w + 4, 5)
  }
  house(276, 29, 35, 12)
  house(269, 19, 16, 8)
  house(269, 11, 10, 7)
  house(316, 32, 18, 10)
  for (let x of [231, 237, 295, 329, 345]) tree(x, 44, 14 + rand(9))
  for (let x of [163, 183]) r(x, 26, 2, 15, '#ad4430')
  r(158, 25, 32, 2, '#b94830')
  r(156, 24, 36, 1, '#493a31')
  r(160, 30, 28, 1, '#b94830')
  r(0, 43, 352, 6, '#ecd49d')
  r(0, 48, 352, 1, '#b9a276')
  for (let j = 0; j < 53; j++) r(rand(350), 44 + rand(4), rand(3) + 1, 1, '#d7ba82')
  r(0, 50, 352, 8, '#79b9bc')
  for (let j = 0; j < 65; j++) r((rand(352) + (frame % 5)) % 352, 50 + rand(8), rand(7) + 1, 1, '#c2e0cf')
  for (let i = 0; i < 55; i++) {
    let x = rand(352)
    r(x, 49, rand(12), 2, '#73904f')
    r(x, 48, rand(6), 2, '#9db956')
  }
  for (let x of [51, 78, 323, 341, 6]) tree(x, 56, 17 + rand(6))
  if (night || dusk) r(0, 24, 352, 34, night ? '#17194765' : '#e3803426')
  if (night) for (let x = 245; x < 303; x += 6) r(x, 32, 3, 4, '#ffd573')
  if (away) {
    const x = 112 + (Math.floor(frame / 2) % 104)
    pix(c, 3, x, 37, frame % 2)
    pix(c, 3, x - 20, 37, (frame + 1) % 2)
  }
  if (waiting) pix(c, 4, 236, 36)
}
