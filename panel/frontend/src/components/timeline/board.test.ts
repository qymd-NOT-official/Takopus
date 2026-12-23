import { it, expect } from 'vitest'
import type { DayTimeline, HonmaruSituation } from '../../types'
import { board } from './board'
const base = new Date(2026, 11, 24).getTime() / 1000
const now = base + 3600
const home = (end: number | null, age = 0) =>
  ({
    parties: [
      {
        party_no: 4,
        members: [{ name: '同名' }, { name: '同名' }],
        finished_at: end ? new Date(end * 1000 + 28800000).toISOString().slice(0, 19) : null,
      },
    ],
    parties_observed_at: new Date((now - age) * 1000 + 28800000).toISOString().slice(0, 19),
    kiwame_return: [],
  }) as unknown as HonmaruSituation
const data = {
  day_start: base,
  runs: [],
  conductor: { blocks: [] },
  expeditions: [
    {
      team_no: 4,
      kind: 'running',
      planned_at: base - 100,
      time_min: 0,
      duration_min: 90,
      map_code: 'B1',
      state: 'running',
    },
    { team_no: 5, kind: 'forced', planned_at: now + 10, time_min: 61, duration_min: 90, will_run: false },
  ],
} as unknown as DayTimeline
it('跨午夜倒计时按裁过的时段算，没启用的班次不入表', () => {
  const v = board(now, data, null, [], [], false)
  expect(v.lanes).toHaveLength(6)
  expect(v.upcoming.map((i) => i.at)).toEqual([base + 5400])
  expect(v.lanes[4].current?.label).toBe('B1')
})
it('手动收取或重新派遣以后以更新的编队为准', () => {
  const v = board(now, data, home(null), [], [], false)
  expect(v.lanes[4].status).toBe('待命')
  expect(v.lanes[4].party?.members).toHaveLength(2)
  expect(board(now, data, home(now + 500), [], [], false).upcoming.map((i) => i.at)).toEqual([now + 500])
})
it('日服归来时刻只画剩余时段，旧编队不推断空闲', () => {
  const v = board(now, null, home(now + 200), [], [{ time: '02:00', label: '日课' }], true)
  expect(v.lanes[4].current?.start).toBe(now)
  expect(v.upcoming.map((i) => i.at)).toEqual([now + 200, base + 7200])
  expect(board(now, null, home(null, 86400), [], [], true).lanes[4].status).toBe('待同步')
})
