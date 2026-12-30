/**
 * 拾光家 · 前后端 API 契约类型（v1.0）
 * 对应 docs/API_CONTRACT.md，仅描述前端实际消费的字段。
 */

export type ChatMode = 'openai' | 'scripted' | (string & {})

export interface HealthResponse {
  status: string
  app_name: string
  version: string
  mode: ChatMode
  model: string
  llm_ready: boolean
  database: {
    connected: boolean
    kind: string
    vector_extension?: string
    chunk_count: number
    memory_count: number
  }
  memory: {
    checkpointer: string
    long_term: string
    short_term_ready: boolean
    long_term_ready: boolean
  }
  rag: {
    embedding_model: string
    reranker_model: string
    coarse_k: number
    top_n: number
  }
  awareness?: {
    mcp_enabled: boolean
    search_enabled: boolean
    callback_logging: boolean
  }
  datetime?: string
}

export interface FamilyMember {
  id: string
  role: string
  name: string
  avatar: string
  color: string
  tagline?: string
  thread_id?: string
  email?: string
  profile_count?: number
}

export interface MembersResponse {
  family_name: string
  members: FamilyMember[]
}

export interface WeatherInfo {
  city: string
  condition: string
  temp_low: number
  temp_high: number
  advice: string
  icon: string
}

export interface HomeStats {
  members: number
  chunks: number
  sections: number
  memories: number
  bills_due_soon: number
}

export interface ScheduleItem {
  time: string
  title: string
  tag: string
  member_id: string
  status: 'done' | 'todo' | (string & {})
}

export interface UpcomingItem {
  date: string
  date_label: string
  title: string
  amount?: string | number
  days_left: number
  tag: string
  urgency: 'soon' | 'normal' | (string & {})
}

export interface QuickPrompt {
  label: string
  prompt: string
  hint: string
  icon: string
  member_id: string
}

export interface RecentNote {
  member_id: string
  role: string
  content: string
  updated_at: string
}

export interface HomeResponse {
  greeting: string
  date_label: string
  date_iso: string
  family_name: string
  today_weather: WeatherInfo
  stats: HomeStats
  members: FamilyMember[]
  today_schedule: ScheduleItem[]
  upcoming: UpcomingItem[]
  quick_prompts: QuickPrompt[]
  recent_notes: RecentNote[]
}

export interface ToolCall {
  name: string
  label: string
  arguments?: unknown
  result?: string
  status: 'success' | 'error' | (string & {})
  duration_ms?: number
}

export interface Source {
  index: number
  chunk_id?: string
  title: string
  section: string
  snippet: string
  rerank_score?: number
  vector_score?: number
  content?: string
}

export interface ChatRequest {
  message: string
  member_id: string
  thread_id?: string
}

export interface ChatResponse {
  thread_id: string
  member_id: string
  answer: string
  tool_calls?: ToolCall[]
  sources?: Source[]
  latency_ms?: number
  mode?: ChatMode
  model?: string
  injection_suspected?: boolean
}

export interface HistoryMessage {
  id: string
  role: 'user' | 'assistant' | (string & {})
  content: string
  created_at?: string | null
  latency_ms?: number | null
  mode?: ChatMode | null
  model?: string | null
  tool_calls?: ToolCall[]
  sources?: Source[]
  injection_suspected?: boolean
}

export interface ChatHistoryResponse {
  thread_id: string
  member_id?: string | null
  messages: HistoryMessage[]
}

export interface RagSource extends Source {
  content?: string
  vector_score?: number
  rerank_score?: number
}

export interface RagCoarseItem {
  rank: number
  chunk_id?: string
  title: string
  section: string
  snippet: string
  content?: string
  vector_score?: number
}

export interface RagTimings {
  embed?: number
  coarse?: number
  rerank?: number
  generate?: number
  total?: number
}

export interface RagAskResponse {
  question: string
  answer: string
  grounded: boolean
  fallback: boolean
  sources: RagSource[]
  coarse: RagCoarseItem[]
  rerank?: RagCoarseItem[]
  timings_ms?: RagTimings
  mode?: ChatMode
  injection_suspected?: boolean
}

export interface RagSection {
  id: string
  title: string
  chunk_count: number
}

export interface RagChapter {
  id: string
  number: string
  title: string
  chunk_count: number
  sections: RagSection[]
}

export interface RagOverview {
  chunk_count: number
  section_count: number
  chapter_count: number
  embedding_model: string
  reranker_model: string
  coarse_k: number
  top_n: number
  vector_dimension: number
  store: string
  updated_at: string
  chapters: RagChapter[]
  examples: string[]
}

export interface MemoryProfileItem {
  memory_id: string
  content: string
  created_at?: string | null
  updated_at?: string | null
}

export interface MemoryResponse {
  member: {
    id: string
    role: string
    name: string
    avatar: string
    color: string
  }
  namespace: string[]
  profile: MemoryProfileItem[]
  count: number
  updated_at?: string
}

export interface ToolInfo {
  name: string
  label: string
  description: string
}

export interface ToolsResponse {
  tools: ToolInfo[]
}

/** 统一的安全请求信封：页面用它区分加载、成功与温和错误态 */
export type ApiResult<T> = { ok: true; data: T } | { ok: false; message: string; status?: number }
