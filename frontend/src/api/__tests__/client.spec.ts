import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, ApiRequestError, CONNECTION_MESSAGE } from '../client'

afterEach(() => vi.unstubAllGlobals())

// 2026-12-16 production check: when the backend is not answering (Caddy 502 with an empty body)
// or the phone loses the connection, the raw browser error ("Failed to fetch",
// "Unexpected end of JSON input") was shown in the chat.
describe('api client errors', () => {
  it('keeps the server message for a JSON error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ code: 'llm_unavailable', message: '증상 분석이 잠시 어렵습니다. 잠시 후 다시 시도해 주세요.' }), { status: 503 }),
    ))
    await expect(api.sendMessage('s', '무릎이 아파요')).rejects.toMatchObject({
      status: 503,
      message: '증상 분석이 잠시 어렵습니다. 잠시 후 다시 시도해 주세요.',
    })
  })

  it('shows a Korean message when the response is not JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 502 })))
    const err = await api.sendMessage('s', '무릎이 아파요').catch((e) => e)
    expect(err).toBeInstanceOf(ApiRequestError)
    expect(err).toMatchObject({ status: 502, message: CONNECTION_MESSAGE })
  })

  it('shows a Korean message when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.createSession()).rejects.toMatchObject({ status: 0, message: CONNECTION_MESSAGE })
  })
})
