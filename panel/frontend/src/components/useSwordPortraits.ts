import { computed, onMounted, ref } from 'vue'
import { archiveFormLabel, archiveName } from '../archive'
import type { SwordArchiveEntry } from '../types'

const base = '/api/sword-portraits'
const pref = 'archive.showPortraits'
type Library = { builtin: number[]; local: Record<number, string> }

export function portraitNumber(filename: string) {
  const match = /^(\d{1,4})(?:[_ -].+)?\.(?:png|jpe?g|webp)$/i.exec(filename)
  return match ? Number(match[1]) : 0
}

export function useSwordPortraits() {
  const library = ref<Library>({ builtin: [], local: {} })
  const builtin = computed(() => new Set(library.value.builtin))
  const customCount = computed(() => Object.keys(library.value.local).length)
  const visible = ref(localStorage.getItem(pref) !== 'off')
  const busy = ref(false)
  const notice = ref('')
  const picker = ref<HTMLInputElement>()
  const target = ref<SwordArchiveEntry>()
  const broken = ref(new Set<string>())

  onMounted(async () => {
    try {
      const response = await fetch(base)
      if (!response.ok) throw new Error()
      library.value = await response.json()
    } catch { notice.value = '头像库暂时读不到，先显示刀种。' }
  })

  function source(no?: number | null) {
    if (!visible.value || !no) return ''
    const version = library.value.local[no]
    const custom = version && base + '/' + no + '?v=' + version
    if (custom && !broken.value.has(custom)) return custom
    const original = '/api/journal/avatar/' + no
    return builtin.value.has(no) && !broken.value.has(original) ? original : ''
  }

  function toggle() {
    visible.value = !visible.value
    localStorage.setItem(pref, visible.value ? 'on' : 'off')
  }

  function choose(entry?: SwordArchiveEntry) {
    if (busy.value || !picker.value) return
    target.value = entry
    picker.value.multiple = !entry
    picker.value.click()
  }

  async function upload() {
    const input = picker.value
    if (!input?.files?.length || busy.value) return
    const files = Array.from(input.files)
    input.value = ''
    const entry = target.value
    const jobs = new Map<number, File>()
    const duplicates = new Set<number>()
    for (const file of files) {
      const no = entry ? entry.portrait_no : portraitNumber(file.name)
      if (!no) continue
      if (jobs.has(no)) duplicates.add(no)
      jobs.set(no, file)
    }
    for (const no of duplicates) jobs.delete(no)
    if (!jobs.size) {
      notice.value = '未导入。文件名请用刀帐番号，重复番号会跳过。'
      return
    }
    const replacements = [...jobs.keys()].filter(no => library.value.local[no]).length
    const label = entry ? archiveName(entry) + ' · ' + archiveFormLabel(entry) + '（' + entry.portrait_no + '）' : jobs.size + ' 张头像'
    if (!window.confirm('导入' + label + '？国服、日服相同番号共用。' +
      (replacements ? '将替换 ' + replacements + ' 张本地头像。' : '') +
      (files.length > jobs.size ? '跳过 ' + (files.length - jobs.size) + ' 个番号重复或不明的文件。' : ''))) return
    busy.value = true
    let done = 0
    const failures: string[] = []
    try {
      for (const [no, file] of jobs) {
        notice.value = '正在导入 ' + (done + failures.length + 1) + ' / ' + jobs.size
        try {
          if (file.size > 5 * 1024 * 1024) throw new Error('图片超过 5 MB')
          const response = await fetch(base + '/' + no, {
            method: 'POST', body: file, headers: { 'X-Portrait-Version': library.value.local[no] ?? '' },
          })
          const result = await response.json()
          if (!response.ok || !result.version) throw new Error(result.detail || '未保存')
          library.value.local[no] = result.version
          done++
        } catch (error) { failures.push(no + ' ' + (error instanceof Error ? error.message : '未保存')) }
      }
      if (done && !visible.value) toggle()
      notice.value = '已导入 ' + done + ' 张。' + (failures.length ? '失败 ' + failures.length + ' 张：' + failures.join('、') : '')
    } finally { busy.value = false }
  }

  return { picker, visible, toggle, busy, notice, customCount, choose, upload, source, broken }
}
