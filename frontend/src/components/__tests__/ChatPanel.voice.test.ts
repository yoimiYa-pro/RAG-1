import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import ElementPlus from 'element-plus'
import ChatPanel from '@/components/ChatPanel.vue'

vi.mock('@/api/config', () => ({
  getFeatureFlags: vi.fn(),
}))

vi.mock('@/api/sessions', () => ({
  getSessionMessages: vi.fn().mockResolvedValue([
    {
      role: 'assistant',
      content: '这是助手回答',
      citations: null,
    },
  ]),
  exportSessionMarkdown: vi.fn(),
}))

vi.mock('@/api/sse', () => ({
  streamChat: vi.fn(),
}))

vi.mock('@/utils/webSpeech', () => ({
  WEB_SPEECH_UNSUPPORTED_HINT: '不支持',
  detectWebSpeechCapabilities: vi.fn(() => ({
    speechRecognition: true,
    speechSynthesis: true,
  })),
  startVoiceInput: vi.fn(() => ({
    stop: vi.fn(),
  })),
  speakText: vi.fn(() => true),
  stopSpeaking: vi.fn(),
}))

import { getFeatureFlags } from '@/api/config'
import { startVoiceInput, speakText } from '@/utils/webSpeech'

describe('ChatPanel voice / TTS', () => {
  it('shows voice and TTS controls when flags enabled', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue({
      pdf_source_preview_enabled: false,
      multi_kb_enabled: false,
      scoped_qa_enabled: false,
      url_import_enabled: false,
      folder_watch_enabled: false,
      near_duplicate_detection_enabled: false,
      conversation_export_enabled: false,
      followup_suggestions_enabled: false,
      voice_input_enabled: true,
      tts_enabled: true,
      knowledge_graph_enabled: false,
      multimodal_enabled: false,
    })

    const wrapper = mount(ChatPanel, {
      props: { sessionId: 'sess-1' },
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('语音输入')
    expect(wrapper.text()).toContain('朗读')
  })

  it('hides voice and TTS when flags disabled', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue({
      pdf_source_preview_enabled: false,
      multi_kb_enabled: false,
      scoped_qa_enabled: false,
      url_import_enabled: false,
      folder_watch_enabled: false,
      near_duplicate_detection_enabled: false,
      conversation_export_enabled: false,
      followup_suggestions_enabled: false,
      voice_input_enabled: false,
      tts_enabled: false,
      knowledge_graph_enabled: false,
      multimodal_enabled: false,
    })

    const wrapper = mount(ChatPanel, {
      props: { sessionId: 'sess-1' },
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()

    expect(wrapper.text()).not.toContain('语音输入')
    expect(wrapper.text()).not.toContain('朗读')
  })

  it('starts voice input on button click', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue({
      pdf_source_preview_enabled: false,
      multi_kb_enabled: false,
      scoped_qa_enabled: false,
      url_import_enabled: false,
      folder_watch_enabled: false,
      near_duplicate_detection_enabled: false,
      conversation_export_enabled: false,
      followup_suggestions_enabled: false,
      voice_input_enabled: true,
      tts_enabled: false,
      knowledge_graph_enabled: false,
      multimodal_enabled: false,
    })

    const wrapper = mount(ChatPanel, {
      props: { sessionId: 'sess-1' },
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()

    const voiceBtn = wrapper.findAll('button').find((b) => b.text().includes('语音输入'))
    expect(voiceBtn).toBeDefined()
    await voiceBtn!.trigger('click')
    expect(startVoiceInput).toHaveBeenCalled()
  })

  it('reads assistant message aloud when TTS clicked', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue({
      pdf_source_preview_enabled: false,
      multi_kb_enabled: false,
      scoped_qa_enabled: false,
      url_import_enabled: false,
      folder_watch_enabled: false,
      near_duplicate_detection_enabled: false,
      conversation_export_enabled: false,
      followup_suggestions_enabled: false,
      voice_input_enabled: false,
      tts_enabled: true,
      knowledge_graph_enabled: false,
      multimodal_enabled: false,
    })

    const wrapper = mount(ChatPanel, {
      props: { sessionId: 'sess-1' },
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()

    const readBtn = wrapper.findAll('button').find((b) => b.text() === '朗读')
    expect(readBtn).toBeDefined()
    await readBtn!.trigger('click')
    expect(speakText).toHaveBeenCalledWith('这是助手回答', expect.any(Object))
  })
})
