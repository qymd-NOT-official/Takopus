<script setup lang="ts">
import SwordVitals from './SwordVitals.vue'
import FirstAlbum from './FirstAlbum.vue'
import { computed, onMounted, ref, watch } from 'vue'
import SwordPortrait from './SwordPortrait.vue'
import { useSwordPortraits } from './useSwordPortraits'
import { api } from '../api'
import PaperCard from './PaperCard.vue'
import SwordGrowth from './report/SwordGrowth.vue'
import KiwameEstimate from './KiwameEstimate.vue'
import SwordReadActions from './SwordReadActions.vue'
import PixelControl from './PixelControl.vue'
import SegmentedControl from './SegmentedControl.vue'
import type { SwordAnnotationBody, SwordArchiveAttentionItem, SwordArchiveEntry, SwordArchiveResponse } from '../types'
import {
  ARCHIVE_ALL_TYPES,
  SWORD_TYPE_OPTIONS,
  archiveFormLabel,
  archiveFormSource,
  archiveName,
  attentionReasonTexts,
  attentionTarget,
  duplicateOrdinals,
  favoriteBody,
  filterArchiveEntries,
  formConfirmBody,
  groupAttentionItems,
  matchesRoster,
  keeperBody,
  levelConfirmBody,
  parseLevelInput,
  partitionWatchEntries,
  sortArchiveEntries,
  watchBody,
} from '../archive'

// 刀帐档案：先按「待核对 / 特别关心 / 要练 / 常用 / 整本」选择要看的范围。

const props = defineProps<{
  server?: string
  running: boolean
  current: string | null
  stopping: boolean
  starting: boolean
}>()
const emit = defineEmits<{ runInventory: [] }>()

const { picker, visible: portraitsVisible, toggle: togglePortraits, busy: importing, notice: portraitNotice,
  customCount, choose: choosePortrait, upload: importPortraits, source: portraitSource, broken } = useSwordPortraits()
const data = ref<SwordArchiveResponse | null>(null)
const loading = ref(true)
const error = ref('')
const saving = ref(false)
const libraryOpen = ref(false)
const query = ref('')
const swordType = ref<string>(ARCHIVE_ALL_TYPES)
const archiveView = ref<'attention' | 'watch' | 'keeper' | 'favorite' | 'all'>('attention')
const selected = ref('')
const form = ref('')
const level = ref('')
const health = ref('')
const roster = ref<HTMLElement>()
const sheet = ref<HTMLElement>()
function clearFilters() {
  query.value = form.value = level.value = health.value = ''
  swordType.value = ARCHIVE_ALL_TYPES
}
// 每条「等级没读出来」的等级草稿，按 attentionKey 各自独立绑定，互不串行
const levelDrafts = ref<Record<string, string>>({})

const done = computed(() => Boolean(data.value?.done))
const summary = computed(() => data.value?.summary || null)
const entries = computed(() => data.value?.entries || [])
const attention = computed(() => data.value?.attention || [])

const sortedEntries = computed(() => sortArchiveEntries(entries.value))
const ordinals = computed(() => duplicateOrdinals(entries.value))
const markedCounts = computed(() => ({
  watch: entries.value.filter(entry => entry.human?.watch).length,
  keeper: entries.value.filter(entry => entry.human?.keeper).length,
  favorite: entries.value.filter(entry => entry.human?.favorite).length,
}))
const viewItems = computed(() => [
  { value: 'attention', label: '待核对', badge: attention.value.length },
  { value: 'watch', label: '特别关心', badge: markedCounts.value.watch },
  { value: 'keeper', label: '要练', badge: markedCounts.value.keeper },
  { value: 'favorite', label: '常用', badge: markedCounts.value.favorite },
  { value: 'all', label: '整本', badge: entries.value.length },
])
const viewTitle = computed(() => {
  if (archiveView.value === 'watch') return '特别关心'
  if (archiveView.value === 'keeper') return '要练的刀'
  if (archiveView.value === 'favorite') return '常用刀'
  return '整本刀帐'
})
const visibleEntries = computed(() => {
  const filtered = filterArchiveEntries(sortedEntries.value, query.value, swordType.value)
    .filter(item => matchesRoster(item, form.value, level.value, health.value, props.server))
  if (archiveView.value === 'watch') return filtered.filter(entry => entry.human?.watch)
  if (archiveView.value === 'keeper') return filtered.filter(entry => entry.human?.keeper)
  if (archiveView.value === 'favorite') return filtered.filter(entry => entry.human?.favorite)
  return filtered
})

// 特别关心置顶：搜完筛完再切，特别关心的一组顶在整本前面，中间画分隔线
const watchSplit = computed(() => partitionWatchEntries(visibleEntries.value))
const displayEntries = computed(() => [...watchSplit.value.watched, ...watchSplit.value.rest])
const entry = computed(() => displayEntries.value.find(item => item.observation_id === selected.value) ?? displayEntries.value[0])
watch([archiveView, query, swordType, form, level, health], () => {
  selected.value = ''
  roster.value?.scrollTo(0, 0)
})
function selectSword(id: string) {
  selected.value = id
  if (window.matchMedia('(max-width: 850px)').matches) sheet.value?.scrollIntoView({ block: 'start' })
}
const editing = ref(false)
watch(() => entry.value?.observation_id, () => { editing.value = false })
const watchedCount = computed(() => watchSplit.value.watched.length)
const attentionGroups = computed(() => groupAttentionItems(attention.value))

// 行的形态来源徽标：算一次按 observation_id 查，别在模板里反复调
interface RowSource { kind: 'machine' | 'human' | 'overridden'; text: string; origin: string | null }
function rowSourceOf(entry: SwordArchiveEntry): RowSource {
  const source = archiveFormSource(entry)
  if (source.kind === 'machine') return { kind: 'machine', text: entry.data_source === 'youzu_log' || entry.data_source === 'jp' ? '游戏记录' : '盘点识别', origin: null }
  if (source.kind === 'human') return { kind: 'human', text: '你确认过', origin: null }
  return { kind: 'overridden', text: '你改判的', origin: `原识别：${source.machineText}` }
}
const sourceById = computed(() => {
  const map = new Map<string, RowSource>()
  for (const entry of entries.value) map.set(entry.observation_id, rowSourceOf(entry))
  return map
})

const typeItems = computed(() => [
  { value: ARCHIVE_ALL_TYPES, label: ARCHIVE_ALL_TYPES, badge: entries.value.length },
  ...SWORD_TYPE_OPTIONS.map(type => ({
    value: type as string,
    label: type,
    badge: entries.value.filter(entry => entry.sword_type === type).length,
  })),
])

const overviewSubtitle = computed(() => {
  if (!data.value) return '整本刀帐 + 你亲手记下的标注'
  const parts = [`档案时间 ${data.value.observed_at ? fmtTime(data.value.observed_at) : '—'}`]
  if (data.value.snapshot_id != null) parts.push(`第 ${data.value.snapshot_id} 号盘点`)
  if (data.value.data_source === 'youzu_log' || data.value.data_source === 'jp') parts.push('游戏所持名单')
  return parts.join(' · ')
})

function fmtTime(value: number) {
  return new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
    timeZone: 'Asia/Shanghai',
  }).format(new Date(value * 1000))
}

function entryOf(observationId: string | null): SwordArchiveEntry | null {
  if (observationId == null) return null
  return entries.value.find(entry => entry.observation_id === observationId) || null
}

// stale 条目没有 observation_id（标注对不上任何行），key 用指纹兜底
function attentionKey(item: SwordArchiveAttentionItem): string {
  return item.observation_id || `stale:${item.sword_catalog_id || '?'}:${item.kiwame_date || '?'}`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.swordArchive(props.server)
    if (archiveView.value === 'attention' && !data.value.attention.length) archiveView.value = 'all'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '刀帐档案没有翻开'
  } finally {
    loading.value = false
  }
}


async function annotate(body: SwordAnnotationBody): Promise<boolean> {
  if (saving.value) return false
  saving.value = true
  error.value = ''
  try {
    await api.saveSwordAnnotation(body, props.server)
    await load()
    return true
  } catch (cause) {
    error.value = cause instanceof Error ? `这次没能记下：${cause.message}` : '这次没能记下，请重试'
    return false
  } finally {
    saving.value = false
  }
}

// ---- 整本刀帐行操作：改判形态 / 三个标记开关 / 撤销标注 ----

// 每行都能改判：只翻 form 一位，旧标注其余字段由 formConfirmBody 递回
function confirmEntryForm(entry: SwordArchiveEntry, form: 'kiwame' | 'normal') {
  annotate(formConfirmBody(entry, form, entry.human))
}

function toggleKeeper(entry: SwordArchiveEntry) {
  annotate(keeperBody(entry, !(entry.human?.keeper ?? false), entry.human))
}
function toggleFavorite(entry: SwordArchiveEntry) {
  annotate(favoriteBody(entry, !(entry.human?.favorite ?? false), entry.human))
}
function toggleWatch(entry: SwordArchiveEntry) {
  annotate(watchBody(entry, !(entry.human?.watch ?? false), entry.human))
}

// 撤销：软删整条人工标注，这振回到机器盘点的识别结果，三种标记也一起放下
async function revokeEntry(entry: SwordArchiveEntry) {
  const human = entry.human
  if (!human || saving.value) return
  if (!window.confirm(`撤销对「${archiveName(entry)}」的亲手标注吗？\n撤销后这振会回到机器盘点的识别结果，常用/特别关心/要练的标记也会一起放下。`)) return
  saving.value = true
  error.value = ''
  try {
    await api.revokeSwordAnnotation(human.id, props.server)
    await load()
  } catch (cause) {
    error.value = cause instanceof Error ? `这次没能撤销：${cause.message}` : '这次没能撤销，请重试'
  } finally {
    saving.value = false
  }
}

function viewSameName(item: SwordArchiveAttentionItem) {
  query.value = item.name_zh || ''
  swordType.value = ARCHIVE_ALL_TYPES
  archiveView.value = 'all'
}

async function revokeOldAnnotation(item: SwordArchiveAttentionItem) {
  if (!item.annotation_id || saving.value) return
  if (!window.confirm(`撤销「${item.name_zh || '这振刀'}」${item.kiwame_date || ''} 的旧标注吗？\n只撤销本地标记，不影响游戏里的刀剑。`)) return
  saving.value = true
  error.value = ''
  try {
    await api.revokeSwordAnnotation(item.annotation_id, props.server)
    await load()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '旧标注未能撤销'
  } finally {
    saving.value = false
  }
}

// 待核对区：是极 / 是普通 / 是要练的刀。旧标注从同 observation_id
// 的档案行里找回来，改一位、其余原样带回。
function confirmAttention(item: SwordArchiveAttentionItem, form: 'kiwame' | 'normal') {
  annotate(formConfirmBody(attentionTarget(item), form, entryOf(item.observation_id)?.human))
}
function keepAttention(item: SwordArchiveAttentionItem) {
  annotate(keeperBody(attentionTarget(item), true, entryOf(item.observation_id)?.human))
}

// 等级没读出来的条目：填 1~99 的整数才给递，记下成功就清掉这行的草稿
async function confirmLevel(item: SwordArchiveAttentionItem) {
  const key = attentionKey(item)
  const parsed = parseLevelInput(levelDrafts.value[key] || '')
  const body = parsed == null
    ? null
    : levelConfirmBody(attentionTarget(item), parsed, entryOf(item.observation_id)?.human)
  if (!body) {
    error.value = '等级要填 1～99 的整数，才能记下。'
    return
  }
  if (await annotate(body)) {
    const drafts = { ...levelDrafts.value }
    delete drafts[key]
    levelDrafts.value = drafts
  }
}

onMounted(load)
</script>

<template>
  <section class="archive-panel">
    <div class="archive-heading">
      <SegmentedControl v-if="data && !error" v-model="archiveView" class="archive-view-switch" :items="viewItems" label="查看刀帐" />
      <small v-if="data" :title="overviewSubtitle">{{ data.observed_at ? fmtTime(data.observed_at) : '未更新' }}</small>
      <FirstAlbum :running="running" />
      <button type="button" class="library-toggle" :aria-expanded="libraryOpen" aria-controls="portrait-library"
        @click="libraryOpen = !libraryOpen">{{ libraryOpen ? '▼' : '▶' }} 头像库</button>
      <SwordReadActions :server="server" :running="running" :current="current" :stopping="stopping" :starting="starting"
        @updated="load" @error="error = $event" @run-inventory="emit('runInventory')" />
    </div>
    <section v-show="libraryOpen" id="portrait-library" class="portrait-library">
      <p>本地已导入 {{ customCount }} 张</p>
      <p>两服按刀帐番号共用。点详情里的头像可单独换头像，批量导入请按番号命名，如 003.png、004_极_三日月宗近.png。</p>
      <p>请选择有权使用的头像，支持 PNG、JPEG、WebP，单张不超过 5 MB。仅在本机保存缩略图。</p>
      <button type="button" class="secondary" :disabled="importing" @click="choosePortrait()">导入头像</button>
      <input ref="picker" hidden type="file" accept="image/png,image/jpeg,image/webp" @change="importPortraits">
    </section>
    <p v-if="portraitNotice" role="status" class="archive-notice">{{ portraitNotice }}</p>
    <p v-if="server === 'jp' && done && data?.roster_complete === false" class="archive-notice">已恢复目前读到的刀剑记录；进入「结成」更新完整名单后，可确认当前所持数量。</p>
    <p v-if="!done && data" class="archive-notice">
      {{ data.reason || '还没有所持刀剑名单' }}。进入本丸后点“更新刀帐”。
    </p>

    <p v-if="error" class="archive-error" role="alert">{{ error }}</p>
    <div v-else-if="loading && !data" class="archive-empty">正在翻刀帐……</div>

    <template v-else-if="data">
      <PaperCard v-if="archiveView !== 'attention'" variant="task" tag="section" class="archive-book">
        <div class="archive-toolbar">
          <PixelControl v-model="query" type="search" placeholder="搜索刀名" aria-label="搜索刀名" />
          <PixelControl as="select" v-model="swordType" aria-label="刀种">
            <option v-for="t in typeItems" :key="t.value" :value="t.value">{{ t.value === ARCHIVE_ALL_TYPES ? '全部刀种' : t.label }} ({{ t.badge }})</option>
          </PixelControl>
          <PixelControl as="select" v-model="form" aria-label="形态">
            <option value="">全部形态</option><option value="normal">普通</option><option value="kiwame">极</option><option value="pending">未确认或存疑</option>
          </PixelControl>
          <PixelControl as="select" v-model="level" aria-label="等级">
            <option value="">全部等级</option><option value="training">未满级</option><option value="max">已满级</option>
            <option value="low">50 级以下</option><option value="high">50 级及以上</option>
          </PixelControl>
          <PixelControl as="select" v-model="health" aria-label="伤势">
            <option value="">全部伤势</option><option value="hurt">带伤</option><option value="full">满血</option>
          </PixelControl>
          <button type="button" class="secondary" @click="clearFilters">重置筛选</button>
        </div>
        <div class="pages">
          <section class="index">
            <div class="index-title">{{ viewTitle }} · {{ displayEntries.length }} 振
              <button type="button" class="portrait-toggle" :aria-pressed="portraitsVisible" @click="togglePortraits">{{ portraitsVisible ? '只看刀种' : '显示头像' }}</button>
            </div>
            <div ref="roster" class="archive-list">
              <template v-for="(item, index) in displayEntries" :key="item.observation_id">
                <div v-if="archiveView === 'all' && index === watchedCount && watchedCount" class="divider">其余刀剑</div>
                <button class="roster-row" type="button" :aria-pressed="entry?.observation_id === item.observation_id" @click="selectSword(item.observation_id)">
                  <SwordPortrait preview :entry="item" :src="portraitSource(item.portrait_no)" :busy="false" @failed="broken.add($event)" />
                  <span><b>{{ item.human?.watch ? '★ ' : '' }}{{ archiveName(item) }}</b>
                    <small>{{ item.sword_type || '未知' }} · {{ archiveFormLabel(item) }}<template v-if="ordinals.has(item.observation_id)"> · 第 {{ ordinals.get(item.observation_id) }} 振</template></small>
                  </span>
                  <strong>Lv.{{ item.level ?? '—' }}</strong>
                </button>
              </template>
            </div>
          </section>
          <div ref="sheet" class="sheet">
            <article v-if="entry" :key="entry.observation_id">
              <button type="button" class="secondary back" @click="roster?.scrollIntoView()">↑ 返回名册</button>
              <div class="identity">
                <SwordPortrait :entry="entry" :src="portraitSource(entry.portrait_no)" :busy="importing" @failed="broken.add($event)" @choose="choosePortrait(entry)" />
                <div>
                  <small :title="entry.form_evidence?.join('；')">{{ entry.sword_type || '刀种未知' }} · {{ archiveFormLabel(entry) }} <template v-if="ordinals.has(entry.observation_id)"> · 第 {{ ordinals.get(entry.observation_id) }} 振</template></small>
                  <h3>{{ archiveName(entry) }}</h3>
                </div>
                <strong>Lv.{{ entry.level ?? '—' }}<small v-if="entry.human?.level != null">你填的</small></strong>
              </div>
              <div class="archive-entry-actions">
                <button type="button" class="archive-pill favorite" :class="{ active: entry.human?.favorite }" :aria-pressed="Boolean(entry.human?.favorite)" :disabled="saving" title="顺手就要用的刀，再点取消" @click="toggleFavorite(entry)">{{ entry.human?.favorite ? '常用 ✓' : '常用' }}</button>
                <button type="button" class="archive-pill watch" :class="{ active: entry.human?.watch }" :aria-pressed="Boolean(entry.human?.watch)" :disabled="saving" title="置顶特别盯着，再点取消" @click="toggleWatch(entry)">{{ entry.human?.watch ? '特别关心 ✓' : '特别关心' }}</button>
                <button type="button" class="archive-pill keeper" :class="{ active: entry.human?.keeper }" :aria-pressed="Boolean(entry.human?.keeper)" :disabled="saving" title="点了就是要练的刀，再点取消" @click="toggleKeeper(entry)">{{ entry.human?.keeper ? '要练 ✓' : '要练' }}</button>
                <button type="button" class="secondary archive-edit-toggle" :aria-expanded="editing" @click="editing = !editing">{{ editing ? '收好' : '整理' }}</button>
              </div>
              <small v-if="entry.human?.stale" class="archive-stale-note">同名同日有多振，标记挂在这一组上，不保证选中具体哪一振</small>
              <div v-if="editing" class="archive-entry-actions">
                <span class="archive-form-confirm" role="group" aria-label="改判形态">
                  <button type="button" class="secondary" :disabled="saving" @click="confirmEntryForm(entry, 'kiwame')">是极</button>
                  <button type="button" class="secondary" :disabled="saving" @click="confirmEntryForm(entry, 'normal')">是普通</button>
                </span>
                <button v-if="entry.human" type="button" class="archive-revoke" :disabled="saving" title="撤销亲手标注，回到机器盘点的识别结果" @click="revokeEntry(entry)">撤销</button>
              </div>
              <SwordVitals :entry="entry" />
              <div class="sources">
                <i class="archive-source" :class="sourceById.get(entry.observation_id)?.kind">{{ sourceById.get(entry.observation_id)?.text }}</i>
                <small v-if="sourceById.get(entry.observation_id)?.origin" class="archive-source-origin">{{ sourceById.get(entry.observation_id)?.origin }}</small>
                <i v-for="hint in entry.hints" :key="hint" class="archive-hint">{{ hint }}</i>
                <span v-if="entry.acquisition" :title="entry.acquisition.origin_message">获得：{{ entry.acquisition.label }}{{ entry.acquisition.location ? ` · ${entry.acquisition.location}` : '' }}{{ entry.acquisition.mailbox_id ? ' · 收件箱领取' : '' }}</span>
              </div>
              <KiwameEstimate v-if="entry.kiwame_exp && data?.exp_curves && entry.exp != null"
                :key="entry.observation_id" :entry="entry" :estimate="entry.kiwame_exp"
                :curve="data.exp_curves[entry.kiwame_exp.curve]" :server="server" />
              <SwordGrowth v-if="entry.serial_id" :key="entry.serial_id" :server="server" :serial-id="entry.serial_id" />
            </article>
            <p v-else class="archive-clean">没有找到这样的刀。</p>
          </div>
        </div>
      </PaperCard>

      <PaperCard v-else variant="task" tag="section" class="archive-attention">
        <h3 class="archive-sub">待核对 · {{ attention.length }} 条</h3>
        <p v-if="!attention.length" class="archive-clean">现在没有要核对的条目，刀帐清清爽爽。</p>
        <template v-else>
          <div v-for="group in attentionGroups" :key="group.reason" class="archive-attention-group">
            <h4 class="archive-group-title">{{ group.title }} · {{ group.items.length }} 条</h4>
            <p v-if="group.reason === 'stale_annotation'" class="archive-sub">旧标注的日期与当前名单未匹配，暂未套用。</p>
            <ul class="archive-attention-list">
              <li v-for="item in group.items" :key="attentionKey(item)" class="archive-attention-row">
                <div class="archive-row-head">
                  <b>{{ item.name_zh || '没认出名字' }}</b>
                  <small v-if="item.observation_id && ordinals.get(item.observation_id)">第 {{ ordinals.get(item.observation_id) }} 振</small>
                  <span class="archive-facts">
                    <template v-if="item.level != null">Lv.{{ item.level }}</template>
                    <template v-if="item.kiwame_date"> · {{ item.reasons.includes('stale_annotation') ? '旧标注日期' : '显现' }} {{ item.kiwame_date }}</template>
                  </span>
                </div>
                <div class="archive-badges">
                  <i v-for="text in attentionReasonTexts(item.reasons)" :key="text" class="archive-reason">{{ text }}</i>
                  <i v-for="hint in item.hints" :key="hint" class="archive-hint">{{ hint }}</i>
                </div>
                <div v-if="item.reasons.includes('stale_annotation')" class="archive-actions">
                  <button type="button" class="secondary" @click="viewSameName(item)">查看同名刀</button>
                  <button v-if="item.annotation_id" type="button" class="secondary" :disabled="saving" @click="revokeOldAnnotation(item)">撤销旧标注</button>
                </div>
                <div v-else class="archive-actions">
                  <button type="button" class="secondary" :disabled="saving" @click="confirmAttention(item, 'kiwame')">是极</button>
                  <button type="button" class="secondary" :disabled="saving" @click="confirmAttention(item, 'normal')">是普通</button>
                  <button type="button" class="secondary" :disabled="saving" @click="keepAttention(item)">是要练的刀</button>
                </div>
                <div v-if="item.reasons.includes('level_unknown')" class="archive-level">
                  <PixelControl
                    v-model="levelDrafts[attentionKey(item)]"
                    type="number"
                    :min="1"
                    :max="99"
                    placeholder="等级"
                    aria-label="填等级（1 到 99）"
                    @keyup.enter="confirmLevel(item)"
                  />
                  <button
                    type="button"
                    class="secondary"
                    :disabled="saving || parseLevelInput(levelDrafts[attentionKey(item)] || '') == null"
                    @click="confirmLevel(item)"
                  >记下等级</button>
                  <small v-if="(levelDrafts[attentionKey(item)] || '').trim() && parseLevelInput(levelDrafts[attentionKey(item)] || '') == null" class="archive-level-bad">要填 1～99 的整数</small>
                </div>
              </li>
            </ul>
          </div>
        </template>
      </PaperCard>
      <details v-if="data?.historical_annotations?.length" class="archive-history">
        <summary>历史标注 · {{ data.historical_annotations.length }} 条</summary>
        <p class="archive-sub">已不在当前所持名单，保留原标注。</p>
        <ul class="archive-attention-list">
          <li v-for="item in data.historical_annotations" :key="item.annotation_id" class="archive-attention-row">
            <b>{{ item.name_zh }}</b>
            <span class="archive-facts"> · 显现 {{ item.kiwame_date }}</span>
            <small v-if="item.departure_reason">{{ item.departure_reason === '刀解' ? '已刀解' : `已用于${item.departure_reason}` }}</small>
          </li>
        </ul>
      </details>
      <small v-if="summary" class="archive-foot">{{ overviewSubtitle }} · 你确认过 {{ summary.human_confirmed }} 振</small>
    </template>
  </section>
</template>

<style scoped>
/* 一条中轴线：三块卡片铺满同一容器。全局 task-card 的 max-width 和
   margin:0 auto 都要关掉——网格里 auto 外边距会打断拉伸，卡片会缩成
   内容宽悬在中间（编队页"东一块西一块"就是这么来的）。 */
.archive-panel { display: grid; gap: 9px; align-content: start; }
.archive-panel :deep(.task-card) { max-width: none; margin: 0; }
.archive-history summary { cursor: pointer; color: var(--ink-dim); }
.archive-notice { margin: 12px 16px 14px; padding: 10px 13px; color: #9f3d28; background: color-mix(in srgb, #f4dfd7 68%, var(--paper-card)); border: 1px solid #d8a195; border-radius: 8px; font-size: 12px; }
.archive-error { margin: 0; padding: 12px 14px; color: #9f3d28; background: color-mix(in srgb, #f4dfd7 68%, var(--paper-card)); border: 1px solid #d8a195; border-radius: 9px; font-size: 12px; }
.archive-sub { margin: 2px 0 10px; color: var(--ink-dim); font-size: 12px; letter-spacing: .06em; }
.archive-clean { margin: 0; padding: 14px; color: var(--ink-dim); background: var(--paper); border: 1px dashed var(--paper-line); border-radius: 9px; font-size: 12px; text-align: center; }
.archive-empty { display: grid; gap: 3px; margin: 0; padding: 18px; color: var(--ink-dim); background: var(--paper-card); border: 1px dashed var(--paper-line); border-radius: 10px; font-size: 13px; }

.archive-growth-note { color: var(--ink-dim); font-size: 12px; line-height: 1.7; }
.archive-source { padding: 1px 7px; border: 1px solid var(--paper-line); border-radius: 999px; font-size: 10px; font-style: normal; }
.archive-source.machine { color: var(--ink-dim); background: var(--paper-card); }
.archive-source.human { color: #426b36; background: color-mix(in srgb, #dcebd6 72%, var(--paper-card)); border-color: #b2caa8; }
.archive-source.overridden { color: #7a5312; background: color-mix(in srgb, #f4e8cf 75%, var(--paper-card)); border-color: #d9bd84; }
.archive-source-origin { color: var(--ink-dim); font-size: 10px; }
.archive-stale-note { grid-column: 1 / -1; color: #9f3d28; font-size: 10px; }
.archive-entry-actions { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 6px; }
.archive-form-confirm { display: inline-flex; gap: 5px; }
.archive-entry-actions button { min-height: 28px; padding: 3px 11px; font-size: 11px; }
.archive-pill { color: var(--ink-dim); background: var(--paper-card); border: 1px solid var(--paper-line); border-radius: 999px; }
.archive-pill.favorite.active { color: #426b36; background: color-mix(in srgb, #dcebd6 72%, var(--paper-card)); border-color: #b2caa8; font-weight: 700; }
.archive-pill.watch.active { color: #9f3d28; background: color-mix(in srgb, #f4dfd7 70%, var(--paper-card)); border-color: #d8a195; font-weight: 700; }
.archive-pill.keeper.active { color: #75560b; background: var(--fox-gold-pale); border-color: var(--fox-gold); font-weight: 700; }
.archive-revoke { color: var(--ink-dim); background: transparent; border: 1px dashed var(--paper-line); border-radius: 999px; }
/* 待核对：作为默认工作视图，按原因分组直接处理。 */
.archive-attention { border-left: 5px solid var(--fox-gold-deep); }
.archive-attention-group { display: grid; gap: 8px; margin-top: 10px; }
.archive-group-title { margin: 0; color: var(--ink-dim); font-size: 11px; font-weight: 600; letter-spacing: .05em; }
.archive-attention-list { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
.archive-attention-row { display: grid; gap: 8px; padding: 11px 13px; background: var(--paper); border: 1px solid var(--paper-line); border-radius: 9px; }
.archive-row-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; font-size: 13px; }
.archive-row-head small { color: var(--fox-gold-deep); font-size: 11px; }
.archive-facts { color: var(--ink-dim); font-size: 11px; font-variant-numeric: tabular-nums; }
.archive-badges { display: flex; flex-wrap: wrap; gap: 5px; }
.archive-reason { padding: 2px 8px; color: #7a5312; background: color-mix(in srgb, #f4e8cf 75%, var(--paper-card)); border: 1px solid #d9bd84; border-radius: 999px; font-size: 10px; font-style: normal; }
.archive-hint { padding: 2px 8px; color: var(--ink-dim); background: var(--paper-card); border: 1px solid var(--paper-line); border-radius: 999px; font-size: 10px; font-style: normal; }
.archive-actions { display: flex; flex-wrap: wrap; gap: 7px; }
.archive-actions button { min-height: 30px; padding: 4px 13px; font-size: 12px; }
/* 等级填写照操作组的风格排：行内 flex 自然换行，不把行撑歪 */
.archive-level { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
.archive-level :deep(.pixel-control) { width: 96px; min-height: 30px; padding: 4px 9px; color: var(--ink); background: var(--paper-card); border: 1px solid var(--paper-line); border-radius: 8px; font: inherit; font-variant-numeric: tabular-nums; }
.archive-level button { min-height: 30px; padding: 4px 13px; font-size: 12px; }
.archive-level-bad { color: #9f3d28; font-size: 11px; }


.archive-heading { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; font-size:13px }
.archive-heading > small,.archive-foot { color:var(--ink-dim); font-size:12px }
.archive-heading > small { margin-left:auto }
.archive-view-switch { display:flex; flex-wrap:wrap; gap:4px; border:0; background:none; padding:0 }
.archive-panel .archive-view-switch :deep(button) { display:flex; align-items:center; gap:6px; padding:4px 9px; min-height:31px; font-size:13px; border:0; box-shadow:none; background:transparent; color:var(--game-ink) }
.archive-panel .archive-view-switch :deep(button:hover) { background:var(--game-gold) }
.archive-panel .archive-view-switch :deep(button.active) { background:var(--game-ink); color:var(--game-paper) }
.archive-panel .archive-view-switch :deep(em) { color:inherit; background:none; padding:0; font-size:12px; font-style:normal }
.archive-panel .archive-view-switch :deep(button.active em) { color:var(--game-gold) }
.archive-heading :deep(.sword-read-actions button) { min-height:31px; padding:4px 10px }
.archive-heading :deep(.sword-read-actions summary) { padding:7px 0 }
.portrait-library { font-size:13px; line-height:1.6; padding:10px; background:var(--game-paper); border:1px solid var(--paper-line) }
.archive-heading .library-toggle { cursor:pointer; color:var(--game-ink); background:none; border:0; padding:4px 0; box-shadow:none; font:inherit }
.portrait-library p { margin:5px 0; color:var(--ink-dim) }

:global(body[data-theme='washi'] .roster-page .archive-panel) { padding:clamp(10px,1.5vw,24px) }
.archive-panel { min-width:0; grid-template-columns:minmax(0,1fr); color:var(--game-ink) }
.archive-panel .archive-book { padding:0; background:none; box-shadow:none; border:0; min-width:0 }
.archive-toolbar { display:grid; grid-template-columns: minmax(130px,2fr) repeat(4,minmax(0,1fr)) auto; gap:8px; margin-bottom:12px }
.archive-toolbar :deep(.pixel-control), .archive-toolbar button { min-width:0; width:100%; min-height:36px; padding:4px 8px; font-size:13px; color:var(--game-ink); background:var(--game-paper); border:1px solid var(--paper-line) }
.pages { display:grid; grid-template-columns:minmax(285px,34%) minmax(0,1fr); align-items:start; gap:16px }
.index,.sheet { min-width:0; background:var(--game-paper); border:2px solid var(--game-ink); box-shadow:var(--game-edge) }
.index-title,.identity { display:flex; align-items:center; gap:12px; background:var(--game-ink); color:var(--game-paper); padding:10px 14px }
.index-title { justify-content:space-between; font-weight:bold }
.index .portrait-toggle { min-height:24px; padding:0; color:var(--game-gold); font-size:12px; background:none; border:none; box-shadow:none }
.archive-list { max-height:clamp(320px,55vh,720px); overflow:auto }
.index .roster-row { display:flex; align-items:center; width:100%; min-height:64px; text-align:left; gap:12px; padding:9px 12px; border:0; border-radius:0; border-bottom:1px solid var(--paper-line); background:none; color:var(--game-ink); box-shadow:none }
.index .roster-row:hover { background:var(--game-shell) }
.index .roster-row[aria-pressed=true] { background:var(--game-gold); box-shadow:inset 5px 0 var(--game-ink) }
.roster-row b { font-size:15px }
.roster-row small,.identity small { display:block; font-size:12px; font-weight:400 }
.roster-row strong,.identity strong { margin-left:auto; white-space:nowrap }
.divider { text-align:center; font-size:12px; padding:4px; background:var(--game-shell) }
.sheet article { display:grid; grid-template-columns:minmax(0,1fr); gap:14px; padding:18px }
.identity { margin:-18px -18px 0; padding:16px 18px }
.identity :deep(.sword-portrait) { width:82px; height:72px; border:2px solid var(--game-gold) }
.identity h3 { margin:2px 0 0; font-size:23px; color:inherit }
.identity strong { font-size:22px; color:var(--game-gold) }
.archive-entry-actions .archive-edit-toggle { margin-left:auto }
.sources { display:flex; flex-wrap:wrap; align-items:center; gap:6px; font-size:12px }
.back { display:none }
@media(max-width:1050px) {
  .archive-toolbar { grid-template-columns:repeat(3,minmax(0,1fr)) }
}
@media(max-width:850px) {
  .pages { grid-template-columns:minmax(0,1fr) }
  .archive-list { max-height:265px }
  .sheet,.archive-list { scroll-margin-top:75px }
  .back { display:block; grid-row:2; justify-self:start }
  .identity { grid-row:1 }
  .archive-view-switch { flex-basis:100% }
  .archive-heading > small { margin:0 auto 0 0 }
}
@media(max-width:550px) {
  .archive-toolbar { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .identity { gap:8px; padding:10px }
  .identity :deep(.sword-portrait) { width:55px; height:48px }
  .identity h3,.identity strong { font-size:17px }
  .archive-heading { gap:6px 10px }
  .archive-panel .archive-view-switch :deep(button) { flex:1; flex-direction:column; gap:2px; padding:4px 0; font-size:12px; white-space:nowrap }
}
</style>
