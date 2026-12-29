import { describe, expect, it } from 'vitest'
import { portraitNumber } from './useSwordPortraits'

describe('刀帐头像导入', () => {
  it('支持番号和现有的带形态文件名', () => {
    expect(portraitNumber('003.png')).toBe(3)
    expect(portraitNumber('0004_极_三日月宗近.PNG')).toBe(4)
    expect(portraitNumber('111-髭切.webp')).toBe(111)
    expect(portraitNumber('115 膝丸.jpeg')).toBe(115)
  })
  it('不从名字、等级或不完整的番号猜测', () => {
    for (const file of ['信浓99.png', '003a.png', '0000.png', '12345.jpg', '3.svg', '三日月宗近.png']) {
      expect(portraitNumber(file)).toBe(0)
    }
  })
})
