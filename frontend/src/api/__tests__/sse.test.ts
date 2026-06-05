import { afterEach, describe, expect, it, vi } from 'vitest'
import { dispatchSseFrame, parseSseBuffer, streamChat } from '@/api/sse'
import type { Citation } from '@/types/api'

function mockSseResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  let index = 0
  const stream = new ReadableStream<Uint8Array>({
    pull(controller) {
      if (index >= chunks.length) {
        controller.close()
        return
      }
      controller.enqueue(encoder.encode(chunks[index]))
      index += 1
    },
  })
  return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

describe('parseSseBuffer', () => {
  it('parses complete SSE frames', () => {
    const raw =
      'event: token\ndata: {"delta":"你好"}\n\n' +
      'event: citations\ndata: {"citations":[]}\n\n'
    const { frames, remainder } = parseSseBuffer(raw)
    expect(frames).toHaveLength(2)
    expect(frames[0].event).toBe('token')
    expect(frames[1].event).toBe('citations')
    expect(remainder).toBe('')
  })

  it('keeps incomplete frame in remainder', () => {
    const raw = 'event: token\ndata: {"delta":"a"}'
    const { frames, remainder } = parseSseBuffer(raw)
    expect(frames).toHaveLength(0)
    expect(remainder).toBe(raw)
  })
})

describe('dispatchSseFrame', () => {
  it('invokes stage, token, citations, done, and error handlers', () => {
    const onStage = vi.fn()
    const onToken = vi.fn()
    const onCitations = vi.fn()
    const onDone = vi.fn()
    const onError = vi.fn()

    dispatchSseFrame(
      { event: 'stage', data: '{"stage":"retrieving"}' },
      { onStage, onToken, onCitations, onDone, onError },
    )
    expect(onStage).toHaveBeenCalledWith('retrieving')

    dispatchSseFrame(
      { event: 'stage', data: '{"stage":"unknown"}' },
      { onStage, onToken, onCitations, onDone, onError },
    )
    expect(onStage).toHaveBeenCalledTimes(1)

    dispatchSseFrame(
      { event: 'token', data: '{"delta":"Hi"}' },
      { onStage, onToken, onCitations, onDone, onError },
    )
    expect(onToken).toHaveBeenCalledWith('Hi')

    const citations: Citation[] = [
      {
        document_id: 'd1',
        filename: 'a.pdf',
        position_meta: { page: 1 },
        snippet: 'text',
      },
    ]
    dispatchSseFrame(
      { event: 'citations', data: JSON.stringify({ citations }) },
      { onToken, onCitations, onDone, onError },
    )
    expect(onCitations).toHaveBeenCalledWith(citations, undefined)

    dispatchSseFrame(
      {
        event: 'done',
        data: '{"message_id":"m1","session_title":"AHP 简介"}',
      },
      { onToken, onCitations, onDone, onError },
    )
    expect(onDone).toHaveBeenCalledWith('m1', 'AHP 简介', undefined)

    dispatchSseFrame(
      {
        event: 'done',
        data: '{"message_id":"m2","followup_suggestions":["问一","问二"]}',
      },
      { onToken, onCitations, onDone, onError },
    )
    expect(onDone).toHaveBeenCalledWith('m2', undefined, ['问一', '问二'])

    dispatchSseFrame(
      { event: 'error', data: '{"code":"x","message":"失败"}' },
      { onToken, onCitations, onDone, onError },
    )
    expect(onError).toHaveBeenCalledWith('x', '失败')
  })
})

describe('streamChat', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('includes document scope in POST body when provided', async () => {
    const sse =
      'event: token\ndata: {"delta":"ok"}\n\n' +
      'event: done\ndata: {"message_id":"m1"}\n\n'
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(mockSseResponse([sse])),
    )

    await streamChat(
      'session-1',
      '问题',
      {},
      undefined,
      { document_ids: ['doc-1'], tags: ['finance'] },
    )

    expect(fetch).toHaveBeenCalledWith(
      '/api/chat',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          session_id: 'session-1',
          question: '问题',
          document_ids: ['doc-1'],
          tags: ['finance'],
        }),
      }),
    )
  })
})
