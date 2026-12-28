import { expect, it } from 'vitest'
import { matchResult, resultLines, returnLabel } from './resultModel'

const outcome = { run_id: 'one', status: 'waiting' }
const report = {
  run_id: 'one', finished: true, finished_at: '12:30',
  steps: [{ name: '演练', status: '✓' }, { name: '刀解', status: '⏭ 已完成' }, { name: '领奖', status: '✗ 未确认' }],
  summary: {
    run_id: 'one', formation_return: { status: 'pending', team: 4 },
    income: [{ resource: '小判', delta: 200 }], cost: [{ resource: '木炭', delta: -50 }],
    unfinished: [{ name: '领奖', status: '✗ 未确认' }], skipped: [{ name: '刀解', status: '⏭ 已完成' }],
  },
}

it('只接本次提交的终版，单跑和后到的其他成绩单不串入', () => {
  expect(matchResult('two', outcome, report)).toBeNull()
  expect(matchResult('one', outcome, { ...report, finished: false })?.report).toBeUndefined()
  const first = matchResult('one', outcome, report)
  expect(matchResult('one', outcome, { ...report, run_id: 'other' }, first)?.report).toEqual(report)
})

it('等待继续也能看见未完成、跳过、净变化和借队状态', () => {
  const lines = resultLines({ ...outcome, report })
  expect(lines.completed.map(s => s.name)).toEqual(['演练'])
  expect(lines.unfinished[0]?.name).toBe('领奖')
  expect(lines.skipped[0]?.name).toBe('刀解')
  expect(lines.changes.map(row => row.delta)).toEqual([200, -50])
  expect(returnLabel(lines.formation!)).toContain('待核对')
  expect(returnLabel({ status: 'taken_over' })).toContain('保留现状')
  expect(returnLabel({ status: 'verified' })).toContain('未确认')
})

it('保留实际成果，缺汇总时也把未确认的步骤列出', () => {
  const steps = [
    { name: '登录', status: '✓' },
    { name: '秘宝之里', status: ' ✓ 跑了 2 圈，合计带回 4173 个玉' },
    { name: '远征', status: '未确认归来' },
    { name: '领奖', status: '' },
  ]
  const lines = resultLines({ ...outcome, report: { ...report, summary: undefined, steps } })
  expect(lines.highlights).toEqual([{ name: '秘宝之里', detail: '跑了 2 圈，合计带回 4173 个玉' }])
  expect(lines.unfinished).toEqual(steps.slice(2))
  expect(lines.completed).toHaveLength(2)
})

it('汇总编号不符只用步骤，未知收支不报零', () => {
  const mismatched = { ...report, summary: { ...report.summary, run_id: 'other' } }
  const lines = resultLines(matchResult('one', outcome, mismatched)!)
  expect(lines.changes).toEqual([])
  expect(lines.formation).toBeUndefined()
  expect(lines.unfinished[0]?.name).toBe('领奖')
  expect(lines.skipped[0]?.name).toBe('刀解')
})
