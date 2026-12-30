import type {
  ChatHistoryResponse,
  ChatRequest,
  ChatResponse,
  HealthResponse,
  HomeResponse,
  MembersResponse,
  MemoryResponse,
  RagAskResponse,
  RagOverview,
  ToolsResponse
} from '~/types/api'

/**
 * 拾光家 API 客户端。
 * 所有请求都走 runtimeConfig.public.apiBase（默认 http://127.0.0.1:8000），
 * 不在浏览器端拼装任何模型请求，也不接触任何密钥。
 */
export function useFamilyApi() {
  const config = useRuntimeConfig()
  const baseUrl = String(config.public.apiBase || 'http://127.0.0.1:8000').replace(/\/+$/, '')

  const readTimeout = 12_000
  const answerTimeout = 90_000

  function request<T>(path: string, options: Record<string, unknown> = {}): Promise<T> {
    return $fetch<T>(`${baseUrl}${path}`, {
      retry: 0,
      ...options
    } as Parameters<typeof $fetch>[1]) as Promise<T>
  }

  return {
    baseUrl,
    health: () => request<HealthResponse>('/api/health', { timeout: readTimeout }),
    members: () => request<MembersResponse>('/api/members', { timeout: readTimeout }),
    home: () => request<HomeResponse>('/api/home', { timeout: readTimeout }),
    tools: () => request<ToolsResponse>('/api/tools', { timeout: readTimeout }),
    ragOverview: () => request<RagOverview>('/api/rag/overview', { timeout: readTimeout }),
    memory: (memberId: string) =>
      request<MemoryResponse>(`/api/memory/${encodeURIComponent(memberId)}`, { timeout: readTimeout }),
    chatHistory: (threadId: string, memberId?: string) =>
      request<ChatHistoryResponse>('/api/chat/history', {
        query: {
          thread_id: threadId,
          ...(memberId ? { member_id: memberId } : {})
        },
        timeout: readTimeout
      }),
    chat: (payload: ChatRequest) =>
      request<ChatResponse>('/api/chat', {
        method: 'POST',
        body: payload,
        timeout: answerTimeout
      }),
    ragAsk: (question: string) =>
      request<RagAskResponse>('/api/rag/ask', {
        method: 'POST',
        body: { question },
        timeout: answerTimeout
      })
  }
}

export type FamilyApi = ReturnType<typeof useFamilyApi>
