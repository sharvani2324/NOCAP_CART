import type {
  CatalogueFacets,
  ChatResponse,
  CompareResponse,
  ConversationSummary,
  Product,
  ProductSearchResponse,
  SystemHealth,
} from '../types'

const envBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
const isLocalBrowser =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
const fallbackBase = isLocalBrowser ? 'http://localhost:8000' : 'https://nocap-cart-api.onrender.com'
const rawBase =
  envBase && (isLocalBrowser || !/^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?$/i.test(envBase))
    ? envBase
    : fallbackBase
export const API_BASE_URL = rawBase.replace(/\/+$/, '')

async function fetchWithRetry(url: string, init: RequestInit, allowRetry: boolean): Promise<Response> {
  const maxAttempts = allowRetry ? 2 : 1
  let lastErr: unknown
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const res = await fetch(url, init)
      if (allowRetry && attempt < maxAttempts && (res.status === 502 || res.status === 503 || res.status === 504)) {
        await new Promise((r) => setTimeout(r, 1200))
        continue
      }
      return res
    } catch (err) {
      lastErr = err
      if (!allowRetry || attempt >= maxAttempts || (err instanceof DOMException && err.name === 'AbortError')) {
        throw err
      }
      await new Promise((r) => setTimeout(r, 1200))
    }
  }
  throw lastErr
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 65000)
  const externalSignal = options?.signal
  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort()
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true })
    }
  }
  try {
    const method = (options?.method || 'GET').toUpperCase()
    const allowRetry = method === 'GET' || path === '/api/products/search'
    const res = await fetchWithRetry(
      `${API_BASE_URL}${path}`,
      {
        ...options,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(options?.headers || {}),
        },
      },
      allowRetry,
    )
    if (!res.ok) {
      let detail = `HTTP ${res.status}`
      try {
        const body = await res.json()
        if (body?.detail) detail = String(body.detail)
      } catch {
        // ignore parse failure
      }
      throw new Error(detail)
    }
    return (await res.json()) as T
  } finally {
    clearTimeout(timeout)
    externalSignal?.removeEventListener('abort', onExternalAbort)
  }
}

export const api = {
  getHealth: () => request<SystemHealth>('/health', { cache: 'no-store' }),

  getFacets: () => request<CatalogueFacets>('/api/products/meta/facets'),

  searchProducts: (payload: Record<string, unknown>, signal?: AbortSignal) =>
    request<ProductSearchResponse>('/api/products/search', {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }),

  getProduct: (productId: string) => request<Product>(`/api/products/${encodeURIComponent(productId)}`),

  sendChat: (
    payload: {
      message: string
      conversation_id?: string | null
      selected_product_id?: string | null
      context_product_ids?: string[] | null
      context_query?: string | null
      reset_context?: boolean
    },
    signal?: AbortSignal,
  ) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      signal,
      body: JSON.stringify(payload),
    }),

  listConversations: () => request<{ items: ConversationSummary[] }>('/api/conversations'),

  createConversation: (title?: string) =>
    request<{ conversation_id: string; title: string }>('/api/conversations', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),

  getConversation: (conversationId: string) =>
    request<{
      conversation_id: string
      title: string
      messages: Array<Record<string, unknown>>
      state: Record<string, unknown>
    }>(`/api/conversations/${encodeURIComponent(conversationId)}`),

  compareProducts: (
    productIds: string[],
    conversationId?: string | null,
    priorityQuery?: string | null,
    signal?: AbortSignal,
  ) =>
    request<CompareResponse>('/api/compare', {
      method: 'POST',
      cache: 'no-store',
      signal,
      body: JSON.stringify({
        product_ids: productIds,
        conversation_id: conversationId || null,
        priority_query: priorityQuery || null,
      }),
    }),

  getVoiceStatus: () =>
    request<{
      available: boolean
      loaded: boolean
      model_cached: boolean
      engine: string
      error: string | null
    }>('/api/voice/status', { cache: 'no-store' }),

  transcribeNavAudio: async (
    wavBlob: Blob,
    options: { language: 'en' | 'hi'; mode: 'auto' | 'ptt'; signal?: AbortSignal },
  ) => {
    const form = new FormData()
    form.append('audio', wavBlob, 'nav_command.wav')
    form.append('language', options.language)
    form.append('mode', options.mode)
    const res = await fetch(`${API_BASE_URL}/api/voice/transcribe`, {
      method: 'POST',
      signal: options.signal,
      body: form,
    })
    if (!res.ok) {
      let detail = `HTTP ${res.status}`
      try {
        const body = await res.json()
        if (body?.detail) detail = String(body.detail)
      } catch {
        // ignore
      }
      throw new Error(detail)
    }
    return (await res.json()) as {
      ok: boolean
      unclear: boolean
      transcript: string
      confidence: number
      language: string
      reason: string | null
    }
  },
}
