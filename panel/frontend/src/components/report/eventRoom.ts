import type { api } from '../../api'
import type { EventTimelineReport } from '../../types'
type Flower = NonNullable<Awaited<ReturnType<typeof api.delegatePreview>>['flower']>
const fmt = (v: number) => v.toLocaleString('zh-CN')
export function rewardSteps(room: NonNullable<ReturnType<typeof roomFor>>) {
  return (room.flower?.steps ?? []).map(value => {
    const goal = value === room.target
    const reached = room.current != null && room.current >= value
    const label = value % 10000 === 0 ? value / 10000 + ' 万玉' : fmt(value) + ' 玉'
    let status = '未达'
    if (reached) status = '已达标'
    else if (value > room.target) status = '目标外'
    else if (room.upcoming) status = '未开幕'
    else if (room.current == null) status = '待同步'
    if (goal) status = status === '未达' ? '本期目标' : '目标 · ' + status
    return { value, label, reached, goal, status }
  })
}

export function eventDate(value: string) {
  const d = new Date(new Date(value).getTime() + 8 * 3600000)
  return d.toISOString().slice(5, 16).replace('-', '/').replace('T', ' ')
}

export function roomFor(report: EventTimelineReport | null, preview?: Flower | null) {
  if (!report) return
  const upcoming = !report.ongoing.length
  const entry = (upcoming ? report.upcoming : report.ongoing)[0]
  const budget = entry?.budget
  if (
    !entry?.precise ||
    !entry.start_at ||
    !entry.end_at ||
    budget?.mechanics !== 'hanafuda' ||
    !budget.tama_target
  )
    return
  const start = Date.parse(entry.start_at),
    end = Date.parse(entry.end_at)
  if (!(end > start)) return
  const period = eventDate(entry.start_at) + ' 至 ' + eventDate(entry.end_at)
  const flower = preview?.period === period ? preview : null
  const target = budget.tama_target
  const current = upcoming ? null : (budget.tama_current ?? null)
  const done = current != null && current >= target
  const progress = current == null ? null : Math.min(100, Math.floor((current * 100) / target))
  // 上期试算只用于开幕前，调目标后旧估算立即失效。
  const estimate = upcoming && flower?.upcoming && flower.target === target ? flower : null
  const cost = done ? 0 : upcoming ? estimate?.cost : current == null ? null : budget.koban_cost
  const advice = done
    ? '目标已经达成，今天可以收工啦。'
    : upcoming
      ? '开幕后先用免费手形跑几圈，看看这一期每圈能拿多少玉。'
      : current == null
        ? '本期累计还没同步，先用免费手形跑一圈。'
        : budget.can_finish === false
          ? '照目前的圈速可能赶不上，去活动日历检查圈速和目标。'
          : budget.runs_needed == null
            ? '还差 ' + fmt(target - current) + ' 玉。先积累几圈记录，再估算补票。'
            : '还差 ' +
              fmt(target - current) +
              ' 玉，预计还要 ' +
              fmt(budget.runs_needed) +
              ' 圈。' +
              (budget.paid_tickets ? '优先用完免费手形。' : '')
  return {
    entry,
    budget,
    start,
    end,
    period,
    upcoming,
    flower,
    estimate,
    target,
    current,
    progress,
    advice,
    cost,
  }
}
export function until(at: number, now: number) {
  const m = Math.ceil((at - now) / 60000)
  if (m <= 0) return '等待日历更新'
  return (
    (m >= 1440 ? Math.floor(m / 1440) + ' 天 ' : '') +
    (m >= 60 ? Math.floor((m % 1440) / 60) + ' 小时 ' : '') +
    (m < 1440 && m % 60 ? (m % 60) + ' 分钟' : '')
  )
}
