import { afterEach, describe, expect, it, vi } from 'vitest'
import { streamSummarize } from '@/api/summarize'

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

describe('streamSummarize', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('streams tokens from POST /api/summarize', async () => {
    const sse =
      'event: token\ndata: {"delta":"摘"}\n\n' +
      'event: token\ndata: {"delta":"要"}\n\n' +
      'event: done\ndata: {"content":"摘要"}\n\n'
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(mockSseResponse([sse])),
    )

    const tokens: string[] = []
    await streamSummarize({ topic: '产品规划' }, {
      onToken: (delta) => tokens.push(delta),
    })

    expect(fetch).toHaveBeenCalledWith(
      '/api/summarize',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ topic: '产品规划' }),
      }),
    )
    expect(tokens).toEqual(['摘', '要'])
  })

  it('throws ApiError on non-OK response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ code: 'validation_error', message: '缺少输入' }), {
          status: 422,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await expect(
      streamSummarize({ topic: '' }, {}),
    ).rejects.toMatchObject({ code: 'validation_error', message: '缺少输入' })
  })
})
