import type { DayTimeline, HonmaruSituation, PartyRecord } from '../../types'
import { gameStamp, homeMoments } from '../homeClockModel'

export type Slot = { label: string; time: string }
export type Segment = {
  team: number
  start: number
  end: number
  label: string
  kind: PartyRecord['kind'] | 'work'
  state: 'past' | 'live' | 'future' | 'waiting'
  note: string
}
export const names = ['麻麻露', '一队', '二队', '三队', '四队', '五队']
export function time(ts: number) {
  return new Date(ts * 1000).toTimeString().slice(0, 5)
}
export function board(
  now: number,
  data: DayTimeline | null,
  home: HonmaruSituation | null,
  history: PartyRecord[],
  slots: Slot[],
  jp: boolean,
) {
  const midnight = new Date(now * 1000).setHours(0, 0, 0, 0) / 1000
  const base = data?.day_start ?? midnight
  const span = (jp ? 24 : 28) * 3600
  const segments: Segment[] = []
  const upcoming: { at: number; label: string; team: number }[] = []
  function queue(at: number, label: string, team = 0) {
    if (at > now && Number.isFinite(at)) upcoming.push({ at, label, team })
  }
  function add(
    team: number,
    start: number,
    end: number,
    label: string,
    kind: Segment['kind'],
    state: Segment['state'],
    note: string,
  ) {
    if (team < 0 || team > 5 || end < base || start >= base + span || end < start) return
    segments.push({ team, start, end, label, kind, state, note })
  }
  for (const item of history) {
    const end = item.end ?? now
    add(
      item.team,
      item.start ?? end,
      end,
      item.label,
      item.kind,
      item.live ? 'live' : 'past',
      item.live
        ? '本圈已开始，等待结果'
        : item.kind === 'trip'
          ? '已收取远征奖励'
          : item.start
            ? '本圈已结束'
            : '本圈结算',
    )
  }
  for (const run of data?.runs ?? []) {
    const live = run.tone === 'running'
    add(
      0,
      run.started_at,
      run.ended_at ?? (live ? now : run.started_at),
      run.label,
      'work',
      live ? 'live' : 'past',
      { ok: '已完成', failed: '未完成', stopped: '已停止', waiting: '等待继续', running: '执行中' }[run.tone],
    )
  }
  for (const block of data?.conductor.blocks ?? []) {
    if (block.status !== 'pending' || !data?.conductor.enabled) continue
    const at = base + block.start_min * 60
    if (at < now) continue
    add(0, at, at, block.label, 'work', 'future', '预计开始')
    queue(at, block.label)
  }
  for (const wait of data?.workflow_waits ?? []) {
    if (wait.status === 'waiting') queue(wait.wake_at, wait.name + ' · 预计继续')
  }
  for (const slot of slots) {
    const [h, m] = slot.time.split(':').map(Number)
    const at = midnight + (h * 60 + m) * 60
    if (!Number.isFinite(at)) continue
    if (at >= now) add(0, at, at, slot.label, 'work', 'future', '每日定时')
    queue(at < now ? at + 86400 : at, slot.label)
  }
  const observed = home?.parties_observed_at ? gameStamp(home.parties_observed_at) / 1000 : 0
  for (const item of data?.expeditions ?? []) {
    const team = item.team_no
    const start = item.planned_at
    const end = base + (item.time_min + item.duration_min) * 60
    if (item.kind === 'running') {
      // 手动收取或重新派遣后，旧的倒计时不能盖过更新的部队信息。
      const party = home?.parties.find((p) => p.party_no === team)
      if (history.some((r) => r.team === team && r.kind === 'trip' && r.end && r.end > start)) continue
      if (
        party &&
        observed > start &&
        (!party.finished_at || Math.abs(gameStamp(party.finished_at) / 1000 - end) > 90)
      )
        continue
      const waiting = item.state === 'awaiting_collect' || end <= now
      add(
        team,
        start,
        Math.max(start, end),
        item.map_code || '远征',
        'trip',
        waiting ? 'waiting' : 'live',
        waiting ? '预计已归来，待核对' : '预计归来',
      )
    } else if (item.will_run && item.state !== 'dispatched' && item.state !== 'failed_unknown' && start > now) {
      add(team, start, Math.max(start, end), item.map_code, 'trip', 'future', item.blocked_reason || '计划远征')
      queue(start, names[team] + ' · ' + item.map_code + ' 计划出发', team)
    }
  }
  for (const party of home?.parties ?? []) {
    if (!party.finished_at) continue
    const end = gameStamp(party.finished_at) / 1000,
      team = party.party_no
    if (
      !Number.isFinite(end) ||
      segments.some(
        (s) =>
          s.team === team &&
          s.kind === 'trip' &&
          (s.state === 'live' || s.state === 'waiting' || (s.state === 'past' && s.end >= end - 60)),
      )
    )
      continue
    if (end <= now) continue
    // 只知道归来时间时，仅绘制剩余时段，不推算历史出发时间。
    add(team, now, end, '远征', 'trip', 'live', '预计归来')
  }
  for (const seg of segments) {
    if (seg.kind === 'trip' && seg.state === 'live')
      queue(seg.end, names[seg.team] + ' · ' + seg.label + ' 预计归来', seg.team)
  }
  for (const moment of homeMoments(home, now * 1000)) {
    if (!moment.key.startsWith('party-')) queue(gameStamp(moment.time) / 1000, moment.label)
  }
  const stale = !observed || observed < base
  const lanes = names.map((name, team) => {
    const party = home?.parties.find((p) => p.party_no === team)
    const list = segments.filter((s) => s.team === team).sort((a, b) => a.start - b.start)
    const current = list.find((s) => s.state === 'live') ?? list.find((s) => s.state === 'waiting')
    const status =
      current?.state === 'waiting'
        ? '待核对'
        : (current?.label ??
          (!team ? '待命' : !party ? '未同步' : stale ? '待同步' : !party.members.length ? '空队' : '待命'))
    return { name, team, party, list, current, status }
  })
  return { base, span, lanes, stale, upcoming: upcoming.sort((a, b) => a.at - b.at) }
}
