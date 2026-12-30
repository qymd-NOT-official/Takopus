<script setup lang="ts">
import { isProgress, logLimit, mergeLogPage, missionLines } from './missionLog'
import { formatClock, type LogEntry } from './runTimeline'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { appServer } from '../server'
import PanelHeader from './PanelHeader.vue'
import GameIcon from './GameIcon.vue'
import { useSwordPortraits } from './useSwordPortraits'
import UiIcon from './UiIcon.vue'

const props = withDefaults(defineProps<{ running?: boolean; stopping?: boolean; taskLabel?: string; onlyScript?: string; scripts: Record<string, { label: string }> }>(), { running: false, stopping: false, taskLabel: '', onlyScript: '' })
const runStatus = computed(() => props.stopping ? '正在停止…' : props.running ? `${props.taskLabel || '任务'}正在执行` : '空闲')

const filtered = ref<LogEntry[]>([])
const progress = ref<LogEntry[]>([])
const raw = ref(false)
const autoScroll = ref(true)
const feedbackFailures = ref(0)
const feedbackDisabled = ref(false)
const showIssueButton = ref(false)
const list = ref<HTMLElement | null>(null)
let source: EventSource | null = null
let reconnectTimer = 0
let feedbackResetTimer = 0

const lines = computed(() => missionLines(progress.value, props.scripts))
const { source: portrait, broken } = useSwordPortraits()
const icons = { 木炭: 'charcoal', 玉钢: 'tamahagane', 冷却材: 'waterTray', 砥石: 'whetstone', 小判: 'koban' } as const
const rewards = ref<Awaited<ReturnType<typeof api.logRewards>>>({})
const ends = computed(() => {
  const last = new Map<string, number>()
  for (const line of lines.value) if (line.run_id) last.set(line.run_id, line.id)
  return last
})
// 日志密集时限频，收尾后再读一次，等最后一笔入账。
let rewardTimer = 0
let generation = 0
function scheduleRewards(delay: number) {
  if (rewardTimer || raw.value || !ends.value.size) return
  rewardTimer = window.setTimeout(async () => {
    rewardTimer = 0
    const current = ++generation
    const runs = [...ends.value.keys()].slice(-24)
    if (!runs.length || raw.value) return
    try {
      const next = await api.logRewards(runs, appServer)
      if (current !== generation) return
      rewards.value = next
      scrollEnd()
    } catch { /* 账本暂时不可用时仍可看日志 */ }
  }, delay)
}
watch([() => filtered.value.at(-1)?.id, raw, () => props.running, () => progress.value.at(-1)?.id], (_, previous) => {
  if (!ends.value.size || raw.value || previous[2] !== props.running) {
    window.clearTimeout(rewardTimer)
    rewardTimer = 0
    generation++
  }
  if (!ends.value.size) rewards.value = {}
  scheduleRewards(previous[0] === undefined || previous[1] ? 0 : props.running ? 2500 : 600)
})
onBeforeUnmount(() => { generation++; window.clearTimeout(rewardTimer) })
const count = computed(() => raw.value ? filtered.value.length : lines.value.length)
watch([raw, autoScroll, () => props.onlyScript], scrollEnd)
const feedbackLabel = computed(() => feedbackDisabled.value ? '狐之助已下班' : '反馈错误')
const issueUrl = 'https://github.com/qymd-NOT-official/Takopus/issues/new'
const feedbackLines: Record<number, string> = {
  1: '导出失败？问问上天',
  2: '还失败？去issue骂作者',
  4: '干嘛不去？',
  5: '你是不是想骂连错误处理系统都做不好？',
  6: '噫吁嚱，惶恐滩头说惶恐，零丁洋里叹零丁。',
  7: '面包店里卖面包，蛋糕店里卖蛋糕。',
  8: '你还点',
  9: '？',
  10: '我没有日志，你也不去issue，你到底想让我怎样',
}

async function exportFeedback() {
  if (feedbackDisabled.value) return
  try {
    // 面板套在 pywebview 里，浏览器下载会被 WebView 静默吞掉（点两下毫无反应
    // 的翻车现场）；让后端把反馈包落盘，并在资源管理器里替用户选好。
    const response = await fetch('/api/diagnostics/export-local', { method: 'POST' })
    if (response.status === 404) {
      // 旧版后端没有这个接口，退回浏览器原生下载
      const probe = await fetch('/api/diagnostics/export')
      if (!probe.ok) throw new Error(`feedback export failed (${probe.status})`)
      window.location.assign('/api/diagnostics/export')
      feedbackFailures.value = 0
      showIssueButton.value = false
      return
    }
    const data = await response.json().catch(() => null)
    if (!response.ok || !data?.ok) throw new Error(data?.message || `feedback export failed (${response.status})`)
    feedbackFailures.value = 0
    showIssueButton.value = true
    window.alert(`错误反馈包已生成，并在文件夹里替你选好了：\n${data.filename}\n\n去 Issue 发帖时把它附上就行。`)
  } catch (_) {
    feedbackFailures.value += 1
    if (feedbackFailures.value === 3) {
      showIssueButton.value = true
      return
    }
    if (feedbackFailures.value >= 11) {
      feedbackDisabled.value = true
      window.clearTimeout(feedbackResetTimer)
      feedbackResetTimer = window.setTimeout(() => {
        feedbackDisabled.value = false
        feedbackFailures.value = 0
        showIssueButton.value = false
      }, 3000)
      return
    }
    window.alert(feedbackLines[feedbackFailures.value] || '导出失败')
  }
}
function openIssue() { window.open(issueUrl, '_blank', 'noopener,noreferrer') }
async function scrollEnd() { await nextTick(); if (autoScroll.value) list.value?.scrollTo({ top: list.value.scrollHeight }) }
let revision = 0
function clearLog() {
  revision++
  filtered.value = []
  progress.value = []
}
function matchesScript(entry: LogEntry) {
  return !props.onlyScript || entry.script === props.onlyScript
}
async function load() {
  const version = ++revision
  let before = 0
  // 每次只取一页，历史回填期间仍接收新消息。旧版服务忽略游标时及时停下。
  for (let page = 0; page < 20; page++) {
    const { logs } = await api.logs(1000, appServer, before).catch(() => ({ logs: [] }))
    if (version !== revision || !logs.length || (before && logs[0].id >= before)) return
    const history = logs.filter(matchesScript)
    if (filtered.value.length < logLimit) filtered.value = mergeLogPage(filtered.value, history)
    progress.value = mergeLogPage(progress.value, history.filter(isProgress))
    scrollEnd()
    if (logs.length < 1000 || progress.value.length >= logLimit) return
    before = logs[0].id
  }
}
watch(() => props.onlyScript, () => { clearLog(); load() })
function connect() {
  source = new EventSource(api.logStreamUrl(appServer))
  source.onmessage = event => {
    if (!event.data) return
    try {
      const entry = JSON.parse(event.data)
      if (entry.script === 'scheduler' && String(entry.message || '').startsWith('⏳')) {
        window.dispatchEvent(new CustomEvent('maamaru:scheduler-warning', { detail: entry.message }))
      }
      if (!matchesScript(entry) || entry.id <= (filtered.value.at(-1)?.id ?? 0)) return
      filtered.value.push(entry)
      if (filtered.value.length > logLimit) filtered.value.shift()
      if (isProgress(entry)) {
        progress.value.push(entry)
        if (progress.value.length > logLimit) progress.value.shift()
      }
      scrollEnd()
    } catch (_) {}
  }
  source.onerror = () => { source?.close(); source = null; reconnectTimer = window.setTimeout(connect, 3000) }
}
onMounted(() => { load(); connect() })
onBeforeUnmount(() => { revision++; source?.close(); window.clearTimeout(reconnectTimer); window.clearTimeout(feedbackResetTimer) })
</script>

<template>
  <section class="log-panel" :class="raw ? 'raw-mode' : 'visual-mode'">
    <PanelHeader title="任务日志" :subtitle="`${count} 条`">
      <template #actions>
      <div class="head-actions">
        <button class="secondary" :class="{ active: !raw }" :aria-pressed="!raw" @click="raw = false"><UiIcon name="cards" />简明</button>
        <button class="secondary" :class="{ active: raw }" :aria-pressed="raw" @click="raw = true"><UiIcon name="code" />原始</button>
        <button class="secondary" @click="clearLog"><UiIcon name="eraser" />清屏</button>
        <button class="secondary" :class="{ active: autoScroll }" :aria-pressed="autoScroll" @click="autoScroll = !autoScroll"><UiIcon name="follow" />自动滚动</button>
        <button class="secondary" :disabled="feedbackDisabled" title="整理错误信息并下载可附在 Issue 中的 ZIP" @click="exportFeedback"><UiIcon name="download" />{{ feedbackLabel }}</button>
        <button v-if="showIssueButton" class="secondary issue-button" @click="openIssue"><UiIcon name="external" />去 Issue</button>
      </div>
      </template>
    </PanelHeader>
    <div ref="list" class="log-list">
      <p v-if="!count" class="log-empty">暂时没有记录</p>
      <template v-if="raw">
        <div v-for="entry in filtered" :key="entry.id" class="log-row">
          <time>{{ formatClock(entry.ts) }}</time><b>{{ entry.script }}</b><span>{{ entry.message }}</span>
        </div>
      </template>
      <template v-else>
        <template v-for="entry in lines" :key="entry.id">
          <div v-if="entry.heading" class="log-divider">{{ entry.heading }}</div>
          <div v-if="entry.message" class="mission-line" :class="entry.tone">
            <time :title="new Date(entry.ts * 1000).toLocaleString()">{{ formatClock(entry.ts) }}</time>
            <span>{{ entry.message }}</span>
          </div>
          <div v-if="ends.get(entry.run_id) === entry.id && rewards[entry.run_id]?.length" class="mission-rewards">
            <strong>本次累计</strong>
            <span v-for="item in rewards[entry.run_id]" :key="[item.label, item.portrait, item.sword].join(':')">
              <img v-if="portrait(item.portrait)" :src="portrait(item.portrait)" alt="" @error="broken.add(portrait(item.portrait))">
              <GameIcon v-else-if="icons[item.label as keyof typeof icons]" :name="icons[item.label as keyof typeof icons]" />
              {{ item.label }}
              <b v-if="!item.first" :class="{ spent: item.amount < 0 }">{{ item.sword ? '×' : item.amount > 0 ? '+' : '' }}{{ item.amount.toLocaleString() }}</b>
            </span>
          </div>
        </template>
      </template>
    </div>
    <footer class="log-status-bar"><span>{{ count }} 条进度</span><span role="status" :title="runStatus">● {{ runStatus }}</span></footer>
  </section>
</template>
