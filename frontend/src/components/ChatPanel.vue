<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import MessageBubble from '@/components/MessageBubble.vue'
import DocumentScopeSelector from '@/components/DocumentScopeSelector.vue'
import KnowledgeBaseScopeSelector from '@/components/KnowledgeBaseScopeSelector.vue'
import EmptyState from '@/components/EmptyState.vue'
import { getFeatureFlags } from '@/api/config'
import { getErrorMessage } from '@/api/http'
import { exportSessionMarkdown, getSessionMessages } from '@/api/sessions'
import { streamChat } from '@/api/sse'
import type { ChatSseStage, Citation, MessageListItem } from '@/types/api'
import {
  WEB_SPEECH_UNSUPPORTED_HINT,
  detectWebSpeechCapabilities,
  speakText,
  startVoiceInput,
  stopSpeaking,
  type VoiceInputController,
} from '@/utils/webSpeech'

const STAGE_LABELS: Record<ChatSseStage, string> = {
  retrieving: '正在检索知识库…',
  generating: '正在生成回答…',
}

const props = defineProps<{
  sessionId: string | null
  readonly?: boolean
}>()

const emit = defineEmits<{
  'session-updated': []
}>()

interface UiMessage {
  role: string
  content: string
  citations?: Citation[] | null
  streaming?: boolean
  stageHint?: string | null
  followupSuggestions?: string[]
}

const messages = ref<UiMessage[]>([])
const input = ref('')
const scopedDocumentIds = ref<string[]>([])
const scopedTags = ref<string[]>([])
const scopedKbIds = ref<string[]>([])
const multiKbEnabled = ref(false)
const scopedQaEnabled = ref(false)
const loadingHistory = ref(false)
const sending = ref(false)
const sourcePreviewEnabled = ref(false)
const conversationExportEnabled = ref(false)
const followupSuggestionsEnabled = ref(false)
const voiceInputEnabled = ref(false)
const ttsEnabled = ref(false)
const voiceListening = ref(false)
const ttsSpeakingIndex = ref<number | null>(null)
const speechCaps = ref(detectWebSpeechCapabilities())
const exporting = ref(false)
const scopeOpen = ref(false)
const listRef = ref<HTMLElement | null>(null)

const activeScopeCount = computed(
  () =>
    scopedKbIds.value.length +
    scopedDocumentIds.value.length +
    scopedTags.value.length,
)
let abortController: AbortController | null = null
let voiceController: VoiceInputController | null = null

async function loadMessages() {
  if (!props.sessionId) {
    messages.value = []
    return
  }
  loadingHistory.value = true
  try {
    const items = await getSessionMessages(props.sessionId)
    messages.value = items.map((m: MessageListItem) => ({
      role: m.role,
      content: m.content,
      citations: (m.citations as Citation[] | null) ?? null,
    }))
    await scrollToBottom()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loadingHistory.value = false
  }
}

async function scrollToBottom() {
  await nextTick()
  const el = listRef.value
  if (el) {
    el.scrollTop = el.scrollHeight
  }
}

async function sendMessage() {
  const question = input.value.trim()
  if (!question || !props.sessionId || sending.value || props.readonly) {
    return
  }

  input.value = ''
  messages.value.push({ role: 'user', content: question })
  const assistantIdx = messages.value.length
  messages.value.push({
    role: 'assistant',
    content: '',
    citations: null,
    streaming: true,
    stageHint: null,
  })

  sending.value = true
  abortController = new AbortController()

  try {
    await streamChat(
      props.sessionId,
      question,
      {
        onStage(stage) {
          const msg = messages.value[assistantIdx]
          if (msg) {
            msg.stageHint = STAGE_LABELS[stage]
          }
          void scrollToBottom()
        },
        onToken(delta) {
          const msg = messages.value[assistantIdx]
          if (msg) {
            msg.content += delta
            if (msg.content) {
              msg.stageHint = null
            }
          }
          void scrollToBottom()
        },
        onCitations(citations) {
          const msg = messages.value[assistantIdx]
          if (msg) {
            msg.citations = citations
          }
        },
        onDone(_messageId, sessionTitle, followupSuggestions) {
          const msg = messages.value[assistantIdx]
          if (msg) {
            msg.streaming = false
            msg.stageHint = null
            if (followupSuggestions?.length) {
              msg.followupSuggestions = followupSuggestions
            }
          }
          if (sessionTitle) {
            emit('session-updated')
          }
        },
        onError(code, message) {
          const msg = messages.value[assistantIdx]
          if (msg) {
            msg.content = message || code
            msg.streaming = false
          }
          ElMessage.error(message)
        },
      },
      abortController.signal,
      {
        document_ids: scopedDocumentIds.value.length
          ? scopedDocumentIds.value
          : undefined,
        tags: scopedTags.value.length ? scopedTags.value : undefined,
        kb_ids: scopedKbIds.value.length ? scopedKbIds.value : undefined,
      },
    )
    const msg = messages.value[assistantIdx]
    if (msg?.streaming) {
      msg.streaming = false
    }
  } catch (err) {
    const msg = messages.value[assistantIdx]
    if (msg) {
      msg.content = getErrorMessage(err)
      msg.streaming = false
    }
    ElMessage.error(getErrorMessage(err))
  } finally {
    sending.value = false
    abortController = null
    await scrollToBottom()
  }
}

function stopStream() {
  abortController?.abort()
}

function askFollowup(suggestion: string) {
  if (!props.sessionId || sending.value || props.readonly) {
    return
  }
  input.value = suggestion
  void sendMessage()
}

function stopVoiceInput() {
  voiceController?.stop()
  voiceController = null
  voiceListening.value = false
}

function toggleVoiceInput() {
  if (!voiceInputEnabled.value || props.readonly) {
    return
  }
  if (!speechCaps.value.speechRecognition) {
    ElMessage.warning(WEB_SPEECH_UNSUPPORTED_HINT)
    return
  }
  if (voiceListening.value) {
    stopVoiceInput()
    return
  }
  const baseInput = input.value
  voiceController = startVoiceInput({
    onInterim(interim) {
      input.value = baseInput ? `${baseInput} ${interim}` : interim
    },
    onFinal(finalText) {
      input.value = baseInput ? `${baseInput} ${finalText}` : finalText
      stopVoiceInput()
    },
    onError(message) {
      ElMessage.warning(message)
      stopVoiceInput()
    },
    onEnd() {
      voiceListening.value = false
      voiceController = null
    },
  })
  if (!voiceController) {
    ElMessage.warning(WEB_SPEECH_UNSUPPORTED_HINT)
    return
  }
  voiceListening.value = true
}

function readAloud(index: number, content: string) {
  if (!ttsEnabled.value || !content.trim()) {
    return
  }
  if (!speechCaps.value.speechSynthesis) {
    ElMessage.warning(WEB_SPEECH_UNSUPPORTED_HINT)
    return
  }
  stopSpeaking()
  ttsSpeakingIndex.value = index
  const started = speakText(content, {
    onEnd() {
      if (ttsSpeakingIndex.value === index) {
        ttsSpeakingIndex.value = null
      }
    },
  })
  if (!started) {
    ttsSpeakingIndex.value = null
    ElMessage.warning('无法朗读该内容')
  }
}

function stopReadAloud() {
  stopSpeaking()
  ttsSpeakingIndex.value = null
}

async function onExportMarkdown() {
  if (!props.sessionId || exporting.value) {
    return
  }
  exporting.value = true
  try {
    await exportSessionMarkdown(props.sessionId)
    ElMessage.success('已导出 Markdown')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void getFeatureFlags()
    .then((flags) => {
      sourcePreviewEnabled.value = flags.pdf_source_preview_enabled
      multiKbEnabled.value = flags.multi_kb_enabled
      scopedQaEnabled.value = flags.scoped_qa_enabled
      conversationExportEnabled.value = flags.conversation_export_enabled
      followupSuggestionsEnabled.value = flags.followup_suggestions_enabled
      voiceInputEnabled.value = flags.voice_input_enabled
      ttsEnabled.value = flags.tts_enabled
    })
    .catch(() => {
      sourcePreviewEnabled.value = false
      multiKbEnabled.value = false
      scopedQaEnabled.value = false
      conversationExportEnabled.value = false
      followupSuggestionsEnabled.value = false
      voiceInputEnabled.value = false
      ttsEnabled.value = false
    })
  speechCaps.value = detectWebSpeechCapabilities()
})

watch(
  () => props.sessionId,
  () => {
    void loadMessages()
  },
  { immediate: true },
)
</script>

<template>
  <div class="chat-panel">
    <div
      v-if="conversationExportEnabled && sessionId"
      class="chat-toolbar"
    >
      <div class="toolbar-inner">
        <el-button
          size="small"
          :loading="exporting"
          :disabled="loadingHistory || messages.length === 0"
          @click="onExportMarkdown"
        >
          导出 Markdown
        </el-button>
      </div>
    </div>
    <div
      ref="listRef"
      v-loading="loadingHistory"
      class="message-list"
    >
      <EmptyState
        v-if="!sessionId"
        illustration="chat"
        title="开始一段问答"
        description="从左侧选择历史会话，或新建一个会话开始向你的知识库提问。"
      />
      <div v-else class="thread">
        <div
          v-for="(m, i) in messages"
          :key="i"
          class="message-row"
        >
          <MessageBubble
            :role="m.role"
            :content="m.content"
            :citations="m.citations"
            :streaming="m.streaming"
            :stage-hint="m.stageHint"
            :source-preview-enabled="sourcePreviewEnabled"
          />
          <div
            v-if="
              ttsEnabled &&
              m.role === 'assistant' &&
              m.content.trim() &&
              !m.streaming
            "
            class="tts-bar"
          >
            <el-button
              v-if="ttsSpeakingIndex !== i"
              link
              type="primary"
              size="small"
              :disabled="readonly"
              @click="readAloud(i, m.content)"
            >
              朗读
            </el-button>
            <el-button
              v-else
              link
              type="warning"
              size="small"
              @click="stopReadAloud"
            >
              停止朗读
            </el-button>
          </div>
          <div
            v-if="
              followupSuggestionsEnabled &&
              m.role === 'assistant' &&
              m.followupSuggestions?.length &&
              !m.streaming
            "
            class="followup-bar"
          >
            <span class="followup-label">继续追问：</span>
            <el-button
              v-for="(suggestion, j) in m.followupSuggestions"
              :key="j"
              link
              type="primary"
              class="followup-chip"
              :disabled="sending || readonly"
              @click="askFollowup(suggestion)"
            >
              {{ suggestion }}
            </el-button>
          </div>
        </div>
        <EmptyState
          v-if="!loadingHistory && messages.length === 0"
          illustration="chat"
          :title="readonly ? '归档会话' : '发送第一个问题'"
          :description="
            readonly
              ? '该会话已归档，仅可查看历史记录。'
              : '在下方输入框提问，回答会带上知识库出处。'
          "
        />
      </div>
    </div>
    <el-alert
      v-if="readonly && sessionId"
      type="info"
      :closable="false"
      show-icon
      title="此会话已归档，无法继续提问。可在侧栏「恢复」后继续使用。"
      class="archive-hint"
    />
    <div class="input-area">
      <div class="input-inner">
        <div
          v-if="multiKbEnabled || scopedQaEnabled"
          class="scope-bar"
        >
          <el-button
            text
            size="small"
            class="scope-toggle"
            @click="scopeOpen = !scopeOpen"
          >
            检索范围
            <span v-if="activeScopeCount" class="scope-count">
              {{ activeScopeCount }}
            </span>
            <span class="scope-arrow">{{ scopeOpen ? '▴' : '▾' }}</span>
          </el-button>
          <div v-show="scopeOpen" class="scope-selectors">
            <KnowledgeBaseScopeSelector
              v-if="multiKbEnabled"
              v-model:kb-ids="scopedKbIds"
            />
            <DocumentScopeSelector
              v-if="scopedQaEnabled"
              v-model:document-ids="scopedDocumentIds"
              v-model:tags="scopedTags"
            />
          </div>
        </div>
        <el-input
          v-model="input"
          type="textarea"
          :rows="3"
          :placeholder="
            readonly
              ? '已归档，无法发送消息'
              : '输入问题，Enter 发送（Shift+Enter 换行）'
          "
          :disabled="!sessionId || sending || readonly"
          @keydown.enter.exact.prevent="sendMessage"
        />
        <div class="input-actions">
          <el-button
            v-if="voiceInputEnabled"
            :type="voiceListening ? 'danger' : 'default'"
            :disabled="!sessionId || sending || readonly"
            @click="toggleVoiceInput"
          >
            {{ voiceListening ? '停止语音' : '语音输入' }}
          </el-button>
          <el-button
            v-if="sending"
            type="warning"
            @click="stopStream"
          >
            停止
          </el-button>
          <el-button
            type="primary"
            :loading="sending"
            :disabled="!sessionId || !input.trim() || readonly"
            @click="sendMessage"
          >
            发送
          </el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 400px;
}
.chat-toolbar {
  padding: 8px 16px 0;
}
.toolbar-inner {
  max-width: 820px;
  margin: 0 auto;
  display: flex;
  justify-content: flex-end;
}
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px 16px;
}
.thread {
  max-width: 820px;
  margin: 0 auto;
  padding: 0 4px;
}
.message-row {
  margin-bottom: 4px;
}
.tts-bar {
  margin: 2px 0 4px 48px;
}
.followup-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  margin: 4px 0 12px 48px;
  font-size: 13px;
}
.followup-label {
  color: var(--el-text-color-secondary);
  flex-shrink: 0;
}
.followup-chip {
  max-width: 100%;
  height: auto;
  white-space: normal;
  text-align: left;
  line-height: 1.4;
  padding: 2px 0;
}
.archive-hint {
  margin: 0 16px;
}
.input-area {
  padding: 12px 16px;
  border-top: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}
.input-inner {
  max-width: 820px;
  margin: 0 auto;
}
.scope-bar {
  margin-bottom: 8px;
}
.scope-toggle {
  padding: 0;
  height: auto;
}
.scope-count {
  display: inline-block;
  min-width: 16px;
  margin-left: 4px;
  padding: 0 5px;
  border-radius: 8px;
  background: var(--el-color-primary);
  color: var(--el-color-white);
  font-size: 12px;
  line-height: 16px;
  text-align: center;
}
.scope-arrow {
  margin-left: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.scope-selectors {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.input-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}
</style>
