import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({
  gfm: true,
  breaks: true,
})

// 让所有外链在新标签页打开，避免离开应用，并补充安全 rel。
DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'A' && node.getAttribute('href')) {
    node.setAttribute('target', '_blank')
    node.setAttribute('rel', 'noopener noreferrer')
  }
})

/**
 * 将 Markdown 文本渲染为经过 XSS 清洗的安全 HTML。
 * 仅用于受信任流程中展示模型输出，务必经过 DOMPurify 后再 v-html。
 */
export function renderMarkdown(text: string): string {
  if (!text) {
    return ''
  }
  const rawHtml = marked.parse(text, { async: false })
  return DOMPurify.sanitize(rawHtml)
}
