/** IM30: browser Web Speech API helpers with graceful degradation. */

export interface WebSpeechCapabilities {
  speechRecognition: boolean
  speechSynthesis: boolean
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike

interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechRecognitionResultEventLike) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

interface SpeechRecognitionResultEventLike {
  resultIndex: number
  results: {
    length: number
    [index: number]: {
      isFinal: boolean
      0: { transcript: string }
    }
  }
}

function getRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') {
    return null
  }
  const w = window as Window & {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function detectWebSpeechCapabilities(): WebSpeechCapabilities {
  return {
    speechRecognition: getRecognitionCtor() !== null,
    speechSynthesis:
      typeof window !== 'undefined' && typeof window.speechSynthesis !== 'undefined',
  }
}

export interface VoiceInputController {
  stop: () => void
}

export interface VoiceInputOptions {
  lang?: string
  onInterim?: (text: string) => void
  onFinal: (text: string) => void
  onError?: (message: string) => void
  onEnd?: () => void
}

const RECOGNITION_ERROR_MESSAGES: Record<string, string> = {
  'not-allowed': '未获得麦克风权限，请在浏览器设置中允许访问麦克风',
  'no-speech': '未检测到语音，请重试',
  'network': '语音识别需要网络连接',
  'aborted': '语音输入已取消',
  'audio-capture': '无法访问麦克风设备',
  'service-not-allowed': '当前环境不支持语音识别',
}

export function startVoiceInput(options: VoiceInputOptions): VoiceInputController | null {
  const Ctor = getRecognitionCtor()
  if (!Ctor) {
    return null
  }

  const recognition = new Ctor()
  recognition.lang = options.lang ?? 'zh-CN'
  recognition.continuous = false
  recognition.interimResults = true

  let stopped = false

  recognition.onresult = (event) => {
    let interim = ''
    let finalText = ''
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i]
      const transcript = result[0]?.transcript ?? ''
      if (result.isFinal) {
        finalText += transcript
      } else {
        interim += transcript
      }
    }
    if (interim && options.onInterim) {
      options.onInterim(interim)
    }
    if (finalText.trim()) {
      options.onFinal(finalText.trim())
    }
  }

  recognition.onerror = (event) => {
    if (stopped || event.error === 'aborted') {
      return
    }
    const message =
      RECOGNITION_ERROR_MESSAGES[event.error] ??
      `语音识别失败（${event.error}）`
    options.onError?.(message)
  }

  recognition.onend = () => {
    if (!stopped) {
      options.onEnd?.()
    }
  }

  try {
    recognition.start()
  } catch {
    options.onError?.('无法启动语音识别')
    return null
  }

  return {
    stop() {
      stopped = true
      recognition.stop()
    },
  }
}

export interface SpeakOptions {
  lang?: string
  onEnd?: () => void
}

export function speakText(text: string, options?: SpeakOptions): boolean {
  const trimmed = text.trim()
  if (!trimmed || typeof window === 'undefined' || !window.speechSynthesis) {
    return false
  }
  window.speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(trimmed)
  utterance.lang = options?.lang ?? 'zh-CN'
  utterance.onend = () => options?.onEnd?.()
  utterance.onerror = () => options?.onEnd?.()
  window.speechSynthesis.speak(utterance)
  return true
}

export function stopSpeaking(): void {
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    window.speechSynthesis.cancel()
  }
}

export const WEB_SPEECH_UNSUPPORTED_HINT =
  '当前浏览器不支持语音功能，请使用 Chrome 或 Edge 等现代浏览器'
