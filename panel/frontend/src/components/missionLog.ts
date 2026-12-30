import { lineStatus, scriptLabel, type LogEntry } from './runTimeline'

const detail = /^\[(?:NAV|ADB|MAA|cnOCR|cv2)\]/i
const step = /^(?:\[[^\]]+\]|【[^】]+】)\s*▶\s*(第\s*\d+(?:\s*\/\s*\d+)?\s*(?:步|块)[:：].+)$/

function tone(text: string) {
  const status = lineStatus(text)
  if (status !== 'info' && status !== 'ok') return status
  if (/失败|异常|错误|看门狗已处决/.test(text)) return 'fail'
  if (/部分完成|手动停止|超时|未完成|未成功|未领取|等待指定时间/.test(text)) return 'warn'
  if (status === 'ok' || /完成|成功|已领|带回|图鉴 \+1/.test(text)) return 'ok'
  return 'info'
}

export function isProgress(entry: LogEntry) {
  const text = entry.message.trim()
  return !!text && (!detail.test(text) || /⚠|🛑|✗|异常|错误|失败|超时/.test(text))
}

export const logLimit = 500

// 历史按页倒序补入，实时推送可能先到。按编号保序去重，两种视图分别限长。
export function mergeLogPage(current: LogEntry[], page: LogEntry[]) {
  const byId = new Map<number, LogEntry>()
  for (const row of [...page, ...current]) byId.set(row.id, row)
  return [...byId.values()].sort((a, b) => a.id - b.id).slice(-logLimit)
}

export function missionLines(entries: LogEntry[], labels: Record<string, { label: string }> = {}) {
  let previous: LogEntry | undefined
  return entries.flatMap(entry => {
    const text = entry.message.trim()
    if (!isProgress(entry)) return []
    const first = previous?.run_id !== entry.run_id || previous?.script !== entry.script
    const task = labels[entry.script]?.label || scriptLabel(entry.script)
    const stage = step.exec(text)?.[1] || /^={5,}\s*(.+?)\s*={5,}$/.exec(text)?.[1]
    const boundary = stage ? task + ' · ' + stage : first ? task : ''
    const date = new Date(entry.ts * 1000)
    const showDay = !previous || new Date(previous.ts * 1000).toDateString() !== date.toDateString()
    const heading = showDay ? date.getMonth() + 1 + '月' + date.getDate() + '日 · ' + (boundary || task) : boundary
    previous = entry
    const message = text.replace(/^\[脚本\]\s*/, '').replace(/^(\[|【)([^】\]]+)(】|\])\s*/, (full, _, name) =>
      name === task || name === '工作流' ? '' : full).replace(/\s*— run \S+$/, '')
    return [{ ...entry, heading, message: stage ? '' : message || text, tone: tone(text) }]
  })
}
