<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useSwordPortraits } from './useSwordPortraits'
import SwordPortrait from './SwordPortrait.vue'
import GameIcon from './GameIcon.vue'
import { duplicateOrdinals, SWORD_TYPE_OPTIONS } from '../archive'
import { api } from '../api'
import type { CustomFormation, CustomFormationSlotEntry, FormationCandidate, HonmaruFormationProfile } from '../types'
import {
  occupiedSeat,
  candidateEvidenceGaps,
  candidateFormLabel,
  candidateName,
  formationSlotForCandidate,
  presetCandidatePickable,
  presetSlotCount,
  presetSlotSummary,
  validatePresetDraft,
} from '../formation'

// 这里只管理「想套用什么队」的预设，不复刻游戏当前五队，也不把历史
// 点名冒充实时编队。真正套用预设由出阵/远征/任务流在开工前统一调用。

const props = withDefaults(defineProps<{
  server?: string
  running?: boolean
  current?: string | null
  stopping?: boolean
  starting?: boolean
}>(), { running: false, current: null, stopping: false, starting: false })
const emit = defineEmits<{ stop: []; runInventory: []; notify: [message: string] }>()

const TEAM_LABELS = ['部队一', '部队二', '部队三', '部队四', '部队五']
const MAX_PRESETS = 5 // 后端合同：预设编队最多存 5 套
const TREASURE_OPTIONS = [
  { label: '曜变天目', value: '曜变天目' },
  { label: '狮子螺钿鞍', value: '狮子螺钿鞍' },
  { label: '南蛮胴具足', value: '南蛮胴具足' },
  { label: '鍔·月下梅树透图', value: '锷·月下梅树透图' },
  { label: '鍔·双鹤', value: '锷·双鹤' },
  { label: '三所物·菊', value: '三所物·菊' },
  { label: '三所物·狮子', value: '三所物·狮子' },
] as const
const TROOP_SPECIAL = [
  { label: '轻步兵（新春）', value: '轻步兵·新春' },
  { label: '轻骑兵（新春）', value: '轻骑兵·新春' },
] as const
const TROOP_KINDS = [
  '轻步兵', '投石兵', '枪兵', '重步兵', '盾兵', '轻骑兵',
  '重骑兵', '精锐兵', '弓兵', '铳兵', '水炮兵',
] as const
const TROOP_GRADES = ['中', '上', '特上'] as const
const HORSE_OPTIONS = [
  { label: '王庭', value: '01王庭' }, { label: '三国黑', value: '02三国黑' },
  { label: '松风', value: '03松风' }, { label: '小云雀', value: '04小云雀' },
  { label: '高楯黑', value: '05高楯黑' }, { label: '花柑子', value: '06花柑子' },
  { label: '青海波', value: '07青海波' }, { label: '望月', value: '08望月' },
  ...['白毛', '鹿毛', '青毛'].map(name => ({ label: name, value: name })),
  ...['一', '二', '三', '四', '五', '六', '七', '八', '九'].map(no => ({ label: `祝${no}号`, value: `祝${no}号` })),
]
const CHARM_OPTIONS = ['御守', '御守·极', '御守·桃'] as const

const clientInventory = ref<Awaited<ReturnType<typeof api.clientInventory>> | null>(null)
const profile = ref<HonmaruFormationProfile | null>(null)
const loading = ref(true)
const loadError = ref('')

const pool = computed(() => profile.value?.candidate_pool || null)
const poolDone = computed(() => Boolean(pool.value?.done))
const entries = computed(() => poolDone.value ? pool.value?.entries || [] : [])

const { source, broken } = useSwordPortraits()
const swordType = ref('')
const archiveRows = computed(() => new Map(archive.value?.entries.map(row => [row.observation_id, row])))
const ordinals = computed(() => duplicateOrdinals(archive.value?.entries ?? []))
const seats = computed(() => Array.from({ length: 6 }, (_, index) => {
  const no = index + 1
  const slot = draftSlots.value[no]
  const match = slot?.observation_id ? archiveRows.value.get(slot.observation_id) : undefined
  const row = match && match.sword_catalog_id === slot.sword_catalog_id && match.form_status === slot.form_status ? match : undefined
  const horse = HORSE_OPTIONS.find(option => option.value === slot?.horse)?.label ?? slot?.horse
  const equipment = [ ...Object.values(slot?.troops ?? {}), horse, slot?.charm, slot?.treasure?.name ].filter(Boolean)
  return { no, slot, row, equipment }
}))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [profileResult, inventoryResult, archiveResult] = await Promise.allSettled([
      api.honmaruProfile(props.server), api.clientInventory(props.server), api.swordArchive(props.server),
    ])
    if (archiveResult.status === 'fulfilled') archive.value = archiveResult.value
    if (inventoryResult.status === 'fulfilled') clientInventory.value = inventoryResult.value
    if (profileResult.status === 'fulfilled') profile.value = profileResult.value
    else loadError.value = '刀帐暂时没有翻开，请更新刀帐后再选刀。'
    if (archiveResult.status === 'rejected') loadError.value = '刀帐标签暂时没有翻开，请重新读取。'
  } catch (cause) {
    loadError.value = cause instanceof Error ? cause.message : '本丸档案没有翻开'
  } finally {
    loading.value = false
  }
}

// 预设编队管理：增删改只动记录、不碰游戏；真正应用时由玩法入口把关。
const presets = ref<CustomFormation[]>([])
const presetsLoading = ref(false)
const presetsError = ref('')
const editorOpen = ref(false)
const editingId = ref('') // '' = 新建
const draftName = ref('')
const draftTeam = ref(1)
const draftSlots = ref<Record<string, CustomFormationSlotEntry>>({})
const pickerSlot = ref<number | null>(null) // 正在选刀的格子
const equipmentSlot = ref<number | null>(null)
const pickerTag = ref<'favorite' | 'watch' | 'keeper' | 'all'>('all')
const archive = ref<Awaited<ReturnType<typeof api.swordArchive>> | null>(null)
const pickerTags = [{ value: 'favorite', label: '常用' }, { value: 'watch', label: '特别关心' }, { value: 'keeper', label: '要练' }, { value: 'all', label: '整本' }] as const
function candidateMarks(entry: FormationCandidate) {
  return archiveRows.value.get(entry.observation_id)?.human
}
const presetQuery = ref('')
const presetSaving = ref(false)
const presetMessage = ref('')
const presetFailed = ref(false)
const savedDraft = ref('')
const draftFingerprint = computed(() => JSON.stringify({ name: draftName.value, team: draftTeam.value, slots: draftSlots.value }))
const draftDirty = computed(() => editorOpen.value && savedDraft.value !== draftFingerprint.value)
const pendingAction = ref<'switch' | 'close' | ''>('')
const pendingPreset = ref<CustomFormation | undefined>()

function discardDraft() {
  const action = pendingAction.value
  const preset = pendingPreset.value
  pendingAction.value = ''
  savedDraft.value = draftFingerprint.value
  if (action === 'switch') openPresetEditor(preset)
  else if (action === 'close') closePresetEditor()
}

const currentPreset = computed(() => presets.value.find(p => p.id === editingId.value))
const occupied = computed(() => new Map(candidates.value.map(entry =>
  [entry.observation_id, occupiedSeat(draftSlots.value, pickerSlot.value, entry)])))
const draftSlotCount = computed(() => presetSlotCount({ slots: draftSlots.value }))
const draftError = computed(() => validatePresetDraft({
  name: draftName.value,
  target_team: draftTeam.value,
  slots: draftSlots.value,
}))

const sortedCandidates = computed(() => [...entries.value].sort((a, b) =>
  candidateName(a).localeCompare(candidateName(b), 'zh-CN')))
const candidates = computed(() => {
  const needle = presetQuery.value.trim()
  return sortedCandidates.value.filter(entry =>
    (!needle || candidateName(entry).includes(needle)) &&
    (!swordType.value || archiveRows.value.get(entry.observation_id)?.sword_type === swordType.value) &&
    (pickerTag.value === 'all' || candidateMarks(entry)?.[pickerTag.value]))
})

function cloneSlots(slots: Record<string, CustomFormationSlotEntry>): Record<string, CustomFormationSlotEntry> {
  return JSON.parse(JSON.stringify(slots || {})) as Record<string, CustomFormationSlotEntry>
}

async function loadPresets() {
  presetsLoading.value = true
  presetsError.value = ''
  try {
    const body = await api.customFormations(props.server)
    presets.value = body.formations || []
    if (!editorOpen.value) openPresetEditor(presets.value[0])
  } catch (cause) {
    presetsError.value = cause instanceof Error ? cause.message : '预设名单没有翻开'
  } finally {
    presetsLoading.value = false
  }
}

function openPresetEditor(preset?: CustomFormation) {
  if (presetSaving.value) return
  if (editorOpen.value && preset?.id === editingId.value) return
  if (draftDirty.value) {
    pendingPreset.value = preset
    pendingAction.value = 'switch'
    return
  }
  if (preset) {
    editingId.value = preset.id
    draftName.value = preset.name
    draftTeam.value = preset.target_team
    draftSlots.value = cloneSlots(preset.slots)
  } else {
    editingId.value = ''
    draftName.value = ''
    draftTeam.value = 1
    draftSlots.value = {}
  }
  pickerSlot.value = preset ? null : 1
  equipmentSlot.value = null
  swordType.value = ''
  presetQuery.value = ''
  presetMessage.value = ''
  presetFailed.value = false
  editorOpen.value = true
  pendingAction.value = ''
  savedDraft.value = draftFingerprint.value
}

function closePresetEditor() {
  if (presetSaving.value) return
  if (draftDirty.value) {
    pendingAction.value = 'close'
    return
  }
  editorOpen.value = false
  pendingAction.value = ''
  pickerSlot.value = null
  equipmentSlot.value = null
}

function togglePresetPicker(no: number) {
  pickerSlot.value = pickerSlot.value === no ? null : no
  equipmentSlot.value = null
  presetQuery.value = ''
}

function toggleEquipmentEditor(no: number) {
  equipmentSlot.value = equipmentSlot.value === no ? null : no
  pickerSlot.value = null
}

function assignPresetCandidate(entry: FormationCandidate) {
  if (pickerSlot.value == null || occupied.value.get(entry.observation_id) || !presetCandidatePickable(entry)) return
  const next = cloneSlots(draftSlots.value)
  next[String(pickerSlot.value)] = {
    ...formationSlotForCandidate(entry),
    ...(next[String(pickerSlot.value)]?.treasure ? { treasure: next[String(pickerSlot.value)].treasure } : {}),
    ...(next[String(pickerSlot.value)]?.troops ? { troops: next[String(pickerSlot.value)].troops } : {}),
    ...(next[String(pickerSlot.value)]?.horse ? { horse: next[String(pickerSlot.value)].horse } : {}),
    ...(next[String(pickerSlot.value)]?.charm ? { charm: next[String(pickerSlot.value)].charm } : {}),
  }
  draftSlots.value = next
  presetMessage.value = ''
  // 选完自动滑到下一个空位，一口气能把六个格子点完
  const rest = [1, 2, 3, 4, 5, 6].find(no => no !== pickerSlot.value && !next[String(no)])
  pickerSlot.value = rest ?? null
  presetQuery.value = ''
}

function clearPresetSlot(no: number) {
  const next = cloneSlots(draftSlots.value)
  delete next[String(no)]
  draftSlots.value = next
  if (equipmentSlot.value === no) equipmentSlot.value = null
}

function setSlotTroop(no: number, position: number, value: string) {
  const next = cloneSlots(draftSlots.value)
  const entry = next[String(no)]
  if (!entry) return
  const troops = { ...(entry.troops || {}) }
  if (value.trim()) troops[String(position)] = value.trim()
  else delete troops[String(position)]
  if (Object.keys(troops).length) entry.troops = troops
  else delete entry.troops
  draftSlots.value = next
}

function troopKind(name: string) {
  return name.replace(/·(中|上|特上)$/, '')
}

function troopGrade(name: string) {
  return name.match(/·(中|上|特上)$/)?.[1] || '特上'
}

function selectSlotTroopKind(no: number, position: number, kind: string) {
  const current = draftSlots.value[String(no)]?.troops?.[String(position)] || ''
  setSlotTroop(no, position, !kind || !TROOP_KINDS.some(item => item === kind)
    ? kind : `${kind}·${troopGrade(current)}`)
}

function selectSlotTroopGrade(no: number, position: number, grade: string) {
  const current = draftSlots.value[String(no)]?.troops?.[String(position)] || ''
  const kind = troopKind(current)
  if (kind && TROOP_KINDS.some(item => item === kind)) {
    setSlotTroop(no, position, `${kind}·${grade}`)
  }
}

function setSlotTreasure(no: number, field: 'name' | 'level' | 'affection', value: string) {
  const next = cloneSlots(draftSlots.value)
  const entry = next[String(no)]
  if (!entry) return
  const treasure = entry.treasure || { name: '', level: 1, affection: 0 }
  entry.treasure = { ...treasure, [field]: field === 'name' ? value : Number(value) }
  draftSlots.value = next
}

function selectSlotTreasure(no: number, name: string) {
  if (!name) clearSlotTreasure(no)
  else setSlotTreasure(no, 'name', name)
}

function setSlotAccessory(no: number, field: 'horse' | 'charm', value: string) {
  const next = cloneSlots(draftSlots.value)
  const entry = next[String(no)]
  if (!entry) return
  if (value) entry[field] = value
  else delete entry[field]
  draftSlots.value = next
}

function clearSlotTreasure(no: number) {
  const next = cloneSlots(draftSlots.value)
  delete next[String(no)]?.treasure
  draftSlots.value = next
}

async function savePreset() {
  if (presetSaving.value) return
  presetFailed.value = false
  const problem = validatePresetDraft({
    name: draftName.value,
    target_team: draftTeam.value,
    slots: draftSlots.value,
  })
  if (problem) {
    presetMessage.value = problem
    presetFailed.value = true
    return
  }
  presetSaving.value = true
  presetMessage.value = ''
  try {
    const body = await api.saveCustomFormation(
      { name: draftName.value.trim(), target_team: draftTeam.value, slots: draftSlots.value },
      editingId.value || undefined, props.server,
    )
    if (!body.ok) throw new Error('没有保存成功，请重试')
    emit('notify', `预设「${body.formation.name}」已收好`)
    editingId.value = body.formation.id
    pendingAction.value = ''
    savedDraft.value = draftFingerprint.value
    pickerSlot.value = null
    equipmentSlot.value = null
    presetMessage.value = '已保存'
    await loadPresets()
  } catch (cause) {
    presetMessage.value = cause instanceof Error ? cause.message : '保存失败，请重试'
    presetFailed.value = true
  } finally {
    presetSaving.value = false
  }
}

async function removePreset(preset: CustomFormation) {
  if (presetSaving.value) return
  if (!window.confirm(`删除「${preset.name}」？这套预设将从名单里移除，无法恢复。`)) return
  try {
    const body = await api.deleteCustomFormation(preset.id, props.server)
    if (!body.ok) throw new Error('没有删除成功，请重试')
    presets.value = presets.value.filter(item => item.id !== preset.id)
    if (editingId.value === preset.id) {
      editorOpen.value = false
      pendingAction.value = ''
      if (presets.value.length) openPresetEditor(presets.value[0])
    }
    emit('notify', `已删除预设「${preset.name}」`)
  } catch (cause) {
    emit('notify', cause instanceof Error ? cause.message : '删除失败，请重试')
  }
}

onMounted(() => { load(); loadPresets() })
</script>

<template>
  <section class="formation-panel">
    <section class="formation-workspace">

      <p v-if="loadError" class="formation-error">{{ loadError }}</p>
      <div v-if="loading && !profile" class="formation-empty">正在读取刀剑名册……</div>
      <template v-else>
        <section class="formation-presets">
          <aside class="formation-preset-sidebar" aria-label="我的部队预设">
            <b v-if="!presets.length && !presetsLoading">我的部队预设</b>
            <button v-for="preset in presets" :key="preset.id" type="button" class="formation-preset-info"
              :aria-pressed="editorOpen && editingId === preset.id" :disabled="presetSaving" @click="openPresetEditor(preset)">
              {{ preset.name }} <small>{{ TEAM_LABELS[preset.target_team - 1] }} · {{ presetSlotCount(preset) }}/6</small>
            </button>
            <button type="button" class="secondary new-preset" :disabled="presetsLoading || presetSaving || presets.length >= MAX_PRESETS"
              @click="openPresetEditor()">{{ presets.length >= MAX_PRESETS ? '最多 5 套' : '＋ 新建预设' }}</button>
            <p v-if="presetsError" class="formation-error" role="alert">{{ presetsError }}</p>
            <p v-else-if="presetsLoading && !presets.length" class="formation-empty">正在翻预设名单……</p>
          </aside>
          <section class="formation-preset-detail" aria-label="调整部队预设">
          <div v-if="pendingAction" class="formation-preset-warn" role="alertdialog" aria-label="未保存的预设修改">
            <p>这套预设还有修改没保存。要放下修改吗？</p>
            <div class="formation-discard-actions"><button type="button" class="secondary" @click="pendingAction = ''">继续编辑</button><button type="button" class="secondary" @click="discardDraft">放下修改</button></div>
          </div>
          <div v-if="editorOpen" class="formation-preset-editor">
            <div class="editor-bar">
              <label class="formation-preset-field">
                <span>预设名字</span>
                <input v-model="draftName" type="text" maxlength="20" placeholder="比如：演练主力队">
              </label>
              <label class="formation-preset-field">
                <span>目标部队</span>
                <select v-model.number="draftTeam">
                  <option v-for="(label, index) in TEAM_LABELS" :key="label" :value="index + 1">{{ label }}</option>
                </select>
              </label>
            <div class="formation-preset-actions">
              <span class="formation-save-state">{{ draftDirty ? '有修改尚未保存' : editingId ? '✓ 已保存' : '新预设' }}</span>
              <button type="button" class="primary" :disabled="presetSaving || Boolean(draftError)" @click="savePreset">{{ presetSaving ? '正在收好……' : '保存预设' }}</button>
              <button type="button" class="secondary" :disabled="presetSaving" @click="closePresetEditor">取消</button>
            </div>
            </div>
            <p v-if="presetFailed && presetMessage" class="formation-error" role="alert">{{ presetMessage }}</p>
            <p v-if="draftError && draftDirty" class="formation-preset-warn">{{ draftError }}</p>
            <ol class="formation-preset-slots">
              <li v-for="{ no, slot, row, equipment } in seats" :key="no" :class="{ active: pickerSlot === no || equipmentSlot === no }">
                <div class="seat-number">
                  <b>{{ no === 1 ? '01 · 队长' : '0' + no }}</b>
                  <button v-if="slot" class="formation-preset-clear" type="button" :aria-label="`清除 ${no} 号位，恢复成不动`" @click="clearPresetSlot(no)">×</button>
                </div>
                <button type="button" class="formation-preset-slot" :aria-pressed="pickerSlot === no"
                  :title="presetSlotSummary(slot)" @click="togglePresetPicker(no)">
                  <template v-if="slot">
                    <SwordPortrait v-if="row" preview :entry="row" :src="source(row.portrait_no)" :busy="false" @failed="broken.add($event)" />
                    <GameIcon v-else name="training" />
                    <b>{{ slot.name_zh || slot.sword_catalog_id || '名字未确认' }}</b>
                    <small>{{ slot.form_status === 'kiwame' ? '极' : slot.form_status === 'normal' ? '普通' : '未确认' }} · {{ slot.selection_policy === 'locked_highest_level' ? '上锁最高级' : 'Lv.' + (slot.level ?? '—') }}</small>
                  </template>
                  <template v-else><strong>＋</strong>选刀<small>保持原样</small></template>
                </button>
                <button v-if="slot" type="button" class="formation-equipment-open" :aria-expanded="equipmentSlot === no"
                  :aria-label="`${no} 号位设置装备`" :title="equipment.join('、')" @click="toggleEquipmentEditor(no)">
                  {{ equipmentSlot === no ? '收起装备' : '设置装备' }}
                  <small v-if="equipment.length">{{ equipment.join(' · ') }}</small>
                </button>
              </li>
            </ol>
            <p v-if="!draftSlotCount" class="formation-hintline">点号位选刀，选完自动跳到下一个空位。空预设可以保存，套用时不会换人。</p>
            <p v-else-if="pickerSlot && draftSlots[pickerSlot]" class="formation-hintline">换人会保留 {{ pickerSlot }} 号位的装备计划。</p>
            <div v-if="equipmentSlot != null && draftSlots[String(equipmentSlot)]" class="formation-treasure-editor">
              <b>{{ equipmentSlot }} 号位 · {{ draftSlots[equipmentSlot].name_zh }} 的装备</b>
              <p>换人会沿用这个位置的装备计划。每格先选种类，再选品级；新春刀装不用选品级。留空的格子保持原样；这振刀没有该格或仓库找不到时会停止应用。</p>
              <div class="formation-preset-form">
                <div v-for="position in [1, 2, 3]" :key="position" class="formation-preset-field">
                  <span>刀装第 {{ position }} 格</span>
                  <div class="formation-troop-selects">
                    <select :aria-label="`刀装第 ${position} 格种类`" :value="troopKind(draftSlots[String(equipmentSlot)].troops?.[String(position)] || '')" @change="selectSlotTroopKind(equipmentSlot!, position, ($event.target as HTMLSelectElement).value)">
                      <option value="">不指定</option>
                      <option v-if="draftSlots[String(equipmentSlot)].troops?.[String(position)] && !TROOP_KINDS.some(kind => kind === troopKind(draftSlots[String(equipmentSlot)].troops?.[String(position)] || '')) && !TROOP_SPECIAL.some(item => item.value === troopKind(draftSlots[String(equipmentSlot)].troops?.[String(position)] || ''))" :value="troopKind(draftSlots[String(equipmentSlot)].troops?.[String(position)] || '')">{{ draftSlots[String(equipmentSlot)].troops?.[String(position)] }}</option>
                      <optgroup label="活动刀装">
                        <option v-for="item in TROOP_SPECIAL" :key="item.value" :value="item.value">{{ item.label }}</option>
                      </optgroup>
                      <optgroup label="普通刀装">
                        <option v-for="kind in TROOP_KINDS" :key="kind" :value="kind">{{ kind }}</option>
                      </optgroup>
                    </select>
                    <select v-if="TROOP_KINDS.some(kind => kind === troopKind(draftSlots[String(equipmentSlot)].troops?.[String(position)] || ''))" :aria-label="`刀装第 ${position} 格品级`" :value="troopGrade(draftSlots[String(equipmentSlot)].troops?.[String(position)] || '')" @change="selectSlotTroopGrade(equipmentSlot!, position, ($event.target as HTMLSelectElement).value)">
                      <option v-for="grade in TROOP_GRADES" :key="grade" :value="grade">{{ grade }}</option>
                    </select>
                  </div>
                </div>
              </div>
              <div class="formation-preset-form formation-accessory-form">
                <label class="formation-preset-field">
                  <span>马匹</span>
                  <select :value="draftSlots[String(equipmentSlot)].horse || ''" @change="setSlotAccessory(equipmentSlot!, 'horse', ($event.target as HTMLSelectElement).value)">
                    <option value="">不指定</option>
                    <option v-if="draftSlots[String(equipmentSlot)].horse && !HORSE_OPTIONS.some(option => option.value === draftSlots[String(equipmentSlot)].horse)" :value="draftSlots[String(equipmentSlot)].horse">{{ draftSlots[String(equipmentSlot)].horse }}</option>
                    <option v-for="option in HORSE_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
                  </select>
                </label>
                <label class="formation-preset-field">
                  <span>御守</span>
                  <select :value="draftSlots[String(equipmentSlot)].charm || ''" @change="setSlotAccessory(equipmentSlot!, 'charm', ($event.target as HTMLSelectElement).value)">
                    <option value="">不指定</option>
                    <option v-if="draftSlots[String(equipmentSlot)].charm && !CHARM_OPTIONS.some(option => option === draftSlots[String(equipmentSlot)].charm)" :value="draftSlots[String(equipmentSlot)].charm">{{ draftSlots[String(equipmentSlot)].charm }}</option>
                    <option v-for="option in CHARM_OPTIONS" :key="option" :value="option">{{ option }}{{ clientInventory?.items?.[option] ? ` · 所持 ${clientInventory.items[option].count}` : '' }}</option>
                  </select>
                </label>
              </div>
              <b class="formation-equipment-subtitle">宝物</b>
              <small v-if="clientInventory?.assets?.artifact">最近读到 {{ clientInventory.assets.artifact.length }} 件宝物</small>
              <p>选填。按游戏里的名称、等级、爱用度填写；同样信息的宝物有多件时会停下，避免选错。</p>
              <div class="formation-preset-form">
                <label class="formation-preset-field">
                  <span>宝物名称</span>
                  <select :value="draftSlots[String(equipmentSlot)].treasure?.name || ''" @change="selectSlotTreasure(equipmentSlot!, ($event.target as HTMLSelectElement).value)">
                    <option value="">不指定</option>
                    <option v-if="draftSlots[String(equipmentSlot)].treasure?.name && !TREASURE_OPTIONS.some(option => option.value === draftSlots[String(equipmentSlot)].treasure?.name)" :value="draftSlots[String(equipmentSlot)].treasure?.name">{{ draftSlots[String(equipmentSlot)].treasure?.name }}</option>
                    <option v-for="option in TREASURE_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
                  </select>
                </label>
                <label class="formation-preset-field">
                  <span>等级</span>
                  <input :value="draftSlots[String(equipmentSlot)].treasure?.level ?? 1" type="number" min="1" @input="setSlotTreasure(equipmentSlot!, 'level', ($event.target as HTMLInputElement).value)">
                </label>
                <label class="formation-preset-field">
                  <span>爱用度</span>
                  <input :value="draftSlots[String(equipmentSlot)].treasure?.affection ?? 0" type="number" min="0" @input="setSlotTreasure(equipmentSlot!, 'affection', ($event.target as HTMLInputElement).value)">
                </label>
              </div>
              <button v-if="draftSlots[String(equipmentSlot)].treasure" type="button" class="secondary" @click="clearSlotTreasure(equipmentSlot!)">不指定宝物</button>
            </div>

            <div v-if="pickerSlot != null" class="formation-preset-picker">
              <div class="picker-bar">
                <b>{{ pickerSlot }} 号位选刀 · {{ candidates.length }} 振</b>
                <div class="formation-picker-modes" role="group" aria-label="刀帐标签">
                  <button v-for="tag in pickerTags" :key="tag.value" type="button" :aria-pressed="pickerTag === tag.value" @click="pickerTag = tag.value">{{ tag.label }}</button>
                </div>
                <select v-model="swordType" aria-label="按刀种筛选">
                  <option value="">全部刀种</option>
                  <option v-for="kind in SWORD_TYPE_OPTIONS" :key="kind">{{ kind }}</option>
                </select>
                <input v-model="presetQuery" aria-label="搜索刀名" type="search" placeholder="搜索刀名">
              </div>
              <p v-if="!poolDone" class="formation-empty">请先更新刀帐，再选择具体一振。</p>
              <div v-else-if="candidates.length" class="formation-preset-candidates">
                <button v-for="entry in candidates" :key="entry.observation_id" type="button" class="formation-candidate"
                  :disabled="!!occupied.get(entry.observation_id) || !presetCandidatePickable(entry)" :title="presetCandidatePickable(entry) ? entry.form_evidence?.join('；') : '名字未确认，请更新刀帐'"
                  @click="assignPresetCandidate(entry)">
                  <SwordPortrait v-if="archiveRows.has(entry.observation_id)" preview :entry="archiveRows.get(entry.observation_id)!"
                    :src="source(archiveRows.get(entry.observation_id)?.portrait_no)" :busy="false" @failed="broken.add($event)" />
                  <span>
                    <b>{{ candidateName(entry) }}</b>
                    <small v-if="occupied.get(entry.observation_id)" class="seat-taken">{{ occupied.get(entry.observation_id) }}号位</small>
                    <small v-if="ordinals.has(entry.observation_id)"> 第 {{ ordinals.get(entry.observation_id) }} 振</small>
                    <small class="attributes">{{ archiveRows.get(entry.observation_id)?.sword_type }} {{ candidateFormLabel(entry) }} · Lv.{{ entry.level ?? '—' }} · 乱舞 {{ entry.tou_level ?? '—' }}</small>
                    <small v-if="entry.survival != null">生存 {{ entry.survival }}/{{ entry.survival_max ?? '—' }} · 记录气力 {{ entry.fatigue ?? '—' }}</small>
                    <small v-for="tag in pickerTags.filter(tag => tag.value !== 'all' && candidateMarks(entry)?.[tag.value])" :key="tag.value"> {{ tag.label }}</small>
                    <small v-for="gap in candidateEvidenceGaps(entry)" :key="gap"> 缺{{ gap }}</small>
                  </span>
                </button>
              </div>
              <p v-else class="formation-empty">这个范围里没有符合条件的刀。</p>
            </div>

            <footer>
              <span>保存只记录预设，留空的位置套用时保持原样。{{ server === 'jp' ? '日服装备仅记录计划。' : '' }}</span>
              <button v-if="currentPreset" type="button" class="danger" :disabled="presetSaving" @click="removePreset(currentPreset)">删除预设</button>
            </footer>
            <p v-if="props.server === 'jp' && presets.length" class="formation-hintline">可在功能页套用预设。默认只换入未编队的刀剑。开启「允许跨队调人」后，也可从其他待命部队调走队员，其他队长和后续任务用队会保留。同名时核对等级、乱舞和最大生存，分不清会停下请你确认。未指定的位置保持原样。装备仅记录计划。中途停止时，已完成的换人会保留。</p>
          </div>
          <div v-else class="formation-detail-empty"><h3>安排一套常用阵容</h3><p>从上方选一套预设，或新建一套，再在这里调整刀剑和装备。</p></div>
          </section>
        </section>
      </template>
    </section>
  </section>
</template>

<style scoped src="./formationPanel.css"></style>
