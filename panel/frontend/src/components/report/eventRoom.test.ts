import { describe, expect, it } from 'vitest'
import { rewardSteps, roomFor, until } from './eventRoom'
import type { EventTimelineReport } from '../../types'

function timeline(active = false, current: number | null = null): EventTimelineReport {
  const entry = {
    name: '秘宝之里',
    precise: true,
    start_at: '2026-12-24T02:00:00Z',
    end_at: '2027-01-07T05:00:00+08:00',
    start_date: '2026-12-24',
    end_date: '2027-01-07',
    note: '',
    days_left: 14,
    budget: {
      mechanics: 'hanafuda',
      tama_target: 300000,
      tama_current: current,
      koban_cost: 600,
      available_now: null,
      shortfall: null,
      sufficient: null,
      message: '',
    },
  }
  return {
    generated_at: '',
    calendar_stale: false,
    ongoing: active ? [entry] : [],
    upcoming: active ? [] : [entry],
    later: [],
    unverified: [],
  }
}
const preview = {
  period: '12/24 10:00 至 01/07 05:00',
  upcoming: true,
  target: 300000,
  cost: 88200,
  current: null,
  reward: '俱利伽罗江',
  steps: [100000, 200000, 300000],
  dailyRuns: 6,
  lines: [],
  price: 300,
  source: '',
}

describe('秘宝之里作战室', () => {
  it('开幕前仅采用同档期同目标的试算，改目标仍保留奖励', () => {
    expect(roomFor(timeline(false, 12000), preview)).toMatchObject({ current: null, cost: 88200 })
    const changed = roomFor(timeline(), { ...preview, target: 100000 })
    expect(changed?.cost).toBeUndefined()
    expect(changed?.flower?.steps).toHaveLength(3)
    expect(roomFor(timeline(), { ...preview, period: '上期' })?.flower).toBeNull()
  })
  it('开幕后区分未知、零玉和超额达标，停用上期试算', () => {
    expect(roomFor(timeline(true), preview)).toMatchObject({ cost: null, progress: null, estimate: null })
    expect(roomFor(timeline(true, 0), preview)).toMatchObject({ cost: 600, progress: 0 })
    expect(roomFor(timeline(true, 320000), preview)).toMatchObject({ cost: 0, progress: 100 })
  })
  it('其他活动和错误档期保留普通日历', () => {
    const data = timeline()
    data.upcoming[0].end_at = 'invalid'
    expect(roomFor(data)).toBeUndefined()
    data.ongoing = [{ ...timeline().upcoming[0], budget: null }]
    data.upcoming = timeline().upcoming
    expect(roomFor(data)).toBeUndefined()
    expect(until(100, 99)).toBe('1 分钟')
    expect(until(100, 100)).toBe('等待日历更新')
  })
})
it('同一振的各档独立标记，达到目标仍保留目标位置', () => {
  const room = roomFor(timeline(true, 200000), preview)!
  const steps = rewardSteps({ ...room, target: 200000 })
  expect(steps.map(s => s.status)).toEqual(['已达标', '目标 · 已达标', '目标外'])
  expect(steps.map(s => s.label)).toEqual(['10 万玉', '20 万玉', '30 万玉'])
  expect(rewardSteps({ ...room, current: null })[0].status).toBe('待同步')
  expect(rewardSteps({ ...room, flower: null })).toEqual([])
})
