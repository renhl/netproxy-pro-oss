// 共享剪贴板工具：页面复制入口统一使用这里，保证失败时能降级为选中文本。

/**
 * 复制文本到剪贴板
 */
export type ClipboardCopyResult = 'copied' | 'selected' | 'failed'

interface CopyToClipboardOptions {
  manualCopyTarget?: HTMLElement | null
}

const isSelectableTextControl = (target: HTMLElement): target is HTMLInputElement | HTMLTextAreaElement => {
  const inputCtor = typeof HTMLInputElement === 'undefined' ? null : HTMLInputElement
  const textareaCtor = typeof HTMLTextAreaElement === 'undefined' ? null : HTMLTextAreaElement
  return Boolean((inputCtor && target instanceof inputCtor) || (textareaCtor && target instanceof textareaCtor))
}

const selectManualCopyTarget = (target?: HTMLElement | null): boolean => {
  if (!target) return false

  try {
    if (isSelectableTextControl(target)) {
      target.focus()
      target.select()
      target.setSelectionRange(0, target.value.length)
      return true
    }

    const selection = window.getSelection()
    if (!selection) return false

    const range = document.createRange()
    range.selectNodeContents(target)
    selection.removeAllRanges()
    selection.addRange(range)
    return !selection.isCollapsed
  } catch (error) {
    console.error('选择复制内容失败:', error)
    return false
  }
}

export const copyToClipboard = async (
  text: string,
  options: CopyToClipboardOptions = {}
): Promise<ClipboardCopyResult> => {
  let textarea: HTMLTextAreaElement | null = null
  try {
    textarea = document.createElement('textarea')
    textarea.value = text
    textarea.setAttribute('readonly', 'true')
    textarea.style.position = 'fixed'
    textarea.style.top = '0'
    textarea.style.left = '0'
    textarea.style.width = '1px'
    textarea.style.height = '1px'
    textarea.style.opacity = '0'
    textarea.style.pointerEvents = 'none'
    document.body.appendChild(textarea)
    textarea.focus()
    textarea.select()
    textarea.setSelectionRange(0, textarea.value.length)
    if (document.execCommand('copy')) return 'copied'
  } catch {
    // Fall through to the async Clipboard API below.
  } finally {
    if (textarea?.parentNode) {
      document.body.removeChild(textarea)
    }
  }

  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return 'copied'
    }
  } catch (error) {
    console.error('复制失败:', error)
  }

  if (selectManualCopyTarget(options.manualCopyTarget)) return 'selected'
  return 'failed'
}
