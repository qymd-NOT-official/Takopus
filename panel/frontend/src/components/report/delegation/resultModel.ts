interface Step { name: string; status: string }
interface Change { resource: string; delta: number }
interface ReturnState { team?: number; status: string; reason?: string }
interface Report {
  run_id: string
  finished: boolean
  finished_at: string
  steps: Step[]
  summary?: {
    run_id: string
    income: Change[]
    cost: Change[]
    formation_return: ReturnState
    unfinished: Step[]
    skipped: Step[]
  }
}
interface Outcome { run_id: string; status: string }
export interface DelegateResult extends Outcome { report?: Report }

// 面板和成绩单可能先后更新。保留已对上的终版，不把其他脚本的结果拼进来。
export function matchResult(id: string, outcome: Outcome, report?: Report, previous?: DelegateResult | null): DelegateResult | null {
  if (!id || outcome.run_id !== id) return null
  const old = previous?.run_id === id ? previous.report : undefined
  const current = report?.run_id === id && report.finished ? report : old
  if (!current) return outcome
  return { ...outcome, report: { ...current, summary: current.summary?.run_id === id ? current.summary : undefined } }
}

export function resultLines(result: DelegateResult) {
  const steps = result.report?.steps ?? []
  const summary = result.report?.summary
  const unfinished = summary?.unfinished ?? steps.filter(s => !/^[✓⏭]/.test(s.status.trim()))
  const skipped = summary?.skipped ?? steps.filter(s => s.status.trim().startsWith('⏭'))
  const completed = steps.filter(s => s.status.trim().startsWith('✓'))
  const highlights = completed.flatMap(s => {
    const detail = s.status.trim().slice(1).trim()
    return detail ? [{ name: s.name, detail }] : []
  })
  const changes = [...(summary?.income ?? []), ...(summary?.cost ?? [])]
  return { unfinished, skipped, completed, highlights, changes, formation: summary?.formation_return }
}

export function returnLabel(row: ReturnState) {
  const team = row.team ? '部队' + row.team : '借队'
  switch (row.status) {
    case 'restored': return team + '已归还，原阵容已核对'
    case 'taken_over': return team + '已有新安排，已保留现状'
    case 'kept': return team + '按设置保留当前阵容'
    case 'none': return ''
    case 'pending': return team + '待核对归还情况'
    default: return team + '未确认归还'
  }
}
