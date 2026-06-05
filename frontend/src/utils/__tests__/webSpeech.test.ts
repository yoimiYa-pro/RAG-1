import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import {
  detectWebSpeechCapabilities,
  speakText,
  startVoiceInput,
  stopSpeaking,
} from '@/utils/webSpeech'

class MockSpeechRecognition {
  lang = ''
  continuous = false
  interimResults = false
  onresult: ((event: unknown) => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null

  start = vi.fn(() => {
    queueMicrotask(() => {
      this.onresult?.({
        resultIndex: 0,
        results: [
          { isFinal: false, 0: { transcript: '你好' } },
          { isFinal: true, 0: { transcript: '世界' } },
        ],
      })
      this.onend?.()
    })
  })

  stop = vi.fn()
  abort = vi.fn()
}

class MockSpeechSynthesisUtterance {
  text: string
  lang = ''
  onend: (() => void) | null = null
  onerror: (() => void) | null = null

  constructor(text: string) {
    this.text = text
  }
}

describe('webSpeech', () => {
  beforeEach(() => {
    vi.stubGlobal('SpeechRecognition', MockSpeechRecognition)
    vi.stubGlobal('SpeechSynthesisUtterance', MockSpeechSynthesisUtterance)
    vi.stubGlobal('speechSynthesis', {
      cancel: vi.fn(),
      speak: vi.fn(),
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('detects recognition and synthesis support', () => {
    const caps = detectWebSpeechCapabilities()
    expect(caps.speechRecognition).toBe(true)
    expect(caps.speechSynthesis).toBe(true)
  })

  it('startVoiceInput delivers interim and final transcripts', async () => {
    const onInterim = vi.fn()
    const onFinal = vi.fn()
    const onEnd = vi.fn()
    const controller = startVoiceInput({
      onInterim,
      onFinal,
      onEnd,
    })
    expect(controller).not.toBeNull()
    await flushPromises()
    expect(onInterim).toHaveBeenCalledWith('你好')
    expect(onFinal).toHaveBeenCalledWith('世界')
    expect(onEnd).toHaveBeenCalled()
  })

  it('speakText uses speechSynthesis', () => {
    const cancel = vi.fn()
    const speak = vi.fn()
    vi.stubGlobal('SpeechSynthesisUtterance', MockSpeechSynthesisUtterance)
    vi.stubGlobal('speechSynthesis', { cancel, speak })
    const onEnd = vi.fn()
    const ok = speakText('测试朗读', { onEnd })
    expect(ok).toBe(true)
    expect(cancel).toHaveBeenCalled()
    expect(speak).toHaveBeenCalled()
    const utterance = speak.mock.calls[0][0] as MockSpeechSynthesisUtterance
    expect(utterance.text).toBe('测试朗读')
    expect(utterance.lang).toBe('zh-CN')
  })

  it('stopSpeaking cancels synthesis', () => {
    const cancel = vi.fn()
    vi.stubGlobal('speechSynthesis', { cancel, speak: vi.fn() })
    stopSpeaking()
    expect(cancel).toHaveBeenCalled()
  })

  it('returns null when recognition is unavailable', () => {
    vi.stubGlobal('SpeechRecognition', undefined)
    vi.stubGlobal('webkitSpeechRecognition', undefined)
    expect(startVoiceInput({ onFinal: vi.fn() })).toBeNull()
    const caps = detectWebSpeechCapabilities()
    expect(caps.speechRecognition).toBe(false)
  })
})
