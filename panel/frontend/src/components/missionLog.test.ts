import { expect, it } from 'vitest'
import { isProgress, mergeLogPage, missionLines } from './missionLog'

const row = (id: number, message: string, run_id = 'a') => ({ id, message, ts: 100 + id, script: 'workflow', run_id })

it('按实际任务和步骤切分，截到半程也不虚构开始或结束', () => {
  const lines = missionLines([row(1, '【工作流】▶ 第 2 块：演练'), row(2, '部队二'),
    row(3, '[脚本] 部分完成 — run a'), row(4, '已返回本丸', 'b')])
  expect(lines.map(line => line.heading)).toEqual([expect.stringContaining('工作流 · 第 2 块：演练'), '', '', '工作流'])
  expect(lines[2]).toMatchObject({ tone: 'warn', message: '部分完成' })
})
it('隐藏识别细节，保留异常和任务上下文，不修改原文', () => {
  const rows = [row(1, '[cv2] 模板未命中'), row(2, '[cnOCR] OCR 识别'), row(3, '[ADB] 连接失败'), row(4, '[异去] ✓ 3 圈')]
  const lines = missionLines(rows)
  expect(lines.map(line => line.tone)).toEqual(['fail', 'ok'])
  expect(lines[1].message).toBe('[异去] ✓ 3 圈')
  expect(rows).toHaveLength(4)
})

it('简明进度不被识图刷走，倒序补历史与实时消息重复也只记一次', () => {
  const first = row(1, '【工作流】▶ 第 2 块：登录游戏')
  const end = row(7000, '[花札] 第 6 圈收工')
  const details = Array.from({ length: 6998 }, (_, i) => row(i + 2, '[cnOCR] OCR 未匹配'))
  const page = [...details, end]
  expect(mergeLogPage([end], page)).toHaveLength(500)
  const progress = mergeLogPage([end], page.filter(isProgress))
  expect(mergeLogPage(progress, [first])).toEqual([first, end])
})
