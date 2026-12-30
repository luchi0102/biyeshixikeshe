<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  AlertCircle,
  ArrowUp,
  ArrowUpRight,
  BookMarked,
  Brain,
  Check,
  CloudOff,
  Copy,
  Database,
  LoaderCircle,
  MessageCircle,
  MessagesSquare,
  Plus,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Timer,
  Wrench
} from 'lucide-vue-next'
import type {
  ChatResponse,
  FamilyMember,
  HealthResponse,
  HistoryMessage,
  MemoryResponse,
  Source,
  ToolCall,
  ToolInfo
} from '~/types/api'
import { useFamilyApi } from '~/composables/useFamilyApi'
import { apiErrorMessage, toResult } from '~/utils/api'
import {
  formatClock,
  formatDateTime,
  formatLatency,
  makeThreadId,
  renderAnswer,
  shortThreadId
} from '~/utils/format'

useSeoMeta({
  title: '智能助手',
  description:
    '拾光家智能助手：切换家庭成员、按 thread_id 保存会话，支持工具执行轨迹、引用来源与长期画像。'
})

/* ---------------- 本地类型 ---------------- */

interface UiMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at?: string | null
  latency_ms?: number | null
  mode?: string | null
  model?: string | null
  tool_calls?: ToolCall[]
  sources?: Source[]
  injection_suspected?: boolean
  failed?: boolean
}

interface SessionThread {
  id: string
  label: string
  isDefault?: boolean
}

/* ---------------- 初始路由参数（仅在 setup 时读取一次） ---------------- */

const FALLBACK_MEMBER_IDS = ['dad', 'mom', 'child', 'grandpa', 'grandma']
const FALLBACK_PROMPTS = [
  '张爷爷的降压药怎么吃？',
  '明天石家庄天气怎么样？要不要带伞？',
  '这个月还有哪些账单要交？',
  '孩子周三有什么兴趣课？'
]

const route = useRoute()
const router = useRouter()
const api = useFamilyApi()

function firstQueryValue(raw: unknown): string {
  return String(Array.isArray(raw) ? raw[0] || '' : raw || '').trim()
}

const queryMemberRaw = firstQueryValue(route.query.member)
const queryThread = firstQueryValue(route.query.thread).slice(0, 64)
const queryPrompt = firstQueryValue(route.query.prompt).slice(0, 4000)
const queryMember = FALLBACK_MEMBER_IDS.includes(queryMemberRaw) ? queryMemberRaw : ''
const inferredFromThread = FALLBACK_MEMBER_IDS.find(
  (id) => queryThread === id || queryThread.startsWith(`${id}-`)
)
const initialMemberId = queryMember || inferredFromThread || 'dad'
const initialThreadId = queryThread || initialMemberId

/* ---------------- 响应式状态 ---------------- */

const bootLoading = ref(true)
const bootError = ref('')
const members = ref<FamilyMember[]>([])
const health = ref<HealthResponse | null>(null)
const overviewExamples = ref<string[]>([])
const tools = ref<ToolInfo[]>([])

const activeMember = ref(initialMemberId)
const activeThread = ref(initialThreadId)
const messages = ref<UiMessage[]>([])
const threadsByMember = reactive<Record<string, SessionThread[]>>({})
const activeThreadByMember = reactive<Record<string, string>>({})

const sending = ref(false)
const sendError = ref('')
const failedMessageId = ref('')
const retryText = ref('')
const draft = ref('')
const isComposing = ref(false)

const historyLoading = ref(false)
const historyError = ref('')
const profile = ref<MemoryResponse | null>(null)
const profileLoading = ref(false)
const profileError = ref('')
const currentMode = ref('')
const copied = ref(false)

const scrollEl = ref<HTMLElement | null>(null)
const composerEl = ref<HTMLTextAreaElement | null>(null)

let sendSeq = 0
let historySeq = 0
let profileSeq = 0
let localMsgSeq = 0
let promptHandled = false
let copyTimer: ReturnType<typeof setTimeout> | null = null

/* ---------------- 计算属性 ---------------- */

const activeMemberInfo = computed<FamilyMember | null>(
  () => members.value.find((member) => member.id === activeMember.value) || null
)
const currentThreads = computed<SessionThread[]>(() => threadsByMember[activeMember.value] || [])
const isScripted = computed(() => currentMode.value === 'scripted')
const starterPrompts = computed(() =>
  overviewExamples.value.length ? overviewExamples.value.slice(0, 4) : FALLBACK_PROMPTS
)

const emptyHint = computed(() => {
  const role = activeMemberInfo.value?.role || '家人'
  const count = profile.value?.count ?? profile.value?.profile?.length ?? null
  if (activeThread.value !== defaultThreadFor(activeMember.value)) {
    return `新会话已准备好，${role}的长期画像仍会带到对话里。`
  }
  if (count !== null && count > 0) {
    return `助手已经记得${role}的 ${count} 条长期画像，随时可以开始。`
  }
  return '问问天气、账单、用药，也可以让助手帮你记下一件家里的小事。'
})

function defaultThreadFor(memberId: string): string {
  const member = members.value.find((item) => item.id === memberId)
  return member?.thread_id || member?.id || memberId
}

function nextLocalId(prefix: string): string {
  localMsgSeq += 1
  return `${prefix}-${Date.now()}-${localMsgSeq}`
}

function normalizeHistoryMessage(message: HistoryMessage, index: number): UiMessage {
  return {
    id: message.id || `history-${index}-${nextLocalId('m')}`,
    role: message.role === 'assistant' ? 'assistant' : 'user',
    content: message.content || '',
    created_at: message.created_at || null,
    latency_ms: message.latency_ms ?? null,
    mode: message.mode || null,
    model: message.model || null,
    tool_calls: Array.isArray(message.tool_calls) ? message.tool_calls : [],
    sources: Array.isArray(message.sources) ? message.sources : [],
    injection_suspected: !!message.injection_suspected
  }
}

function assistantFromResponse(response: ChatResponse): UiMessage {
  return {
    id: nextLocalId('a'),
    role: 'assistant',
    content: response.answer || '',
    created_at: new Date().toISOString(),
    latency_ms: response.latency_ms ?? null,
    mode: response.mode || null,
    model: response.model || null,
    tool_calls: Array.isArray(response.tool_calls) ? response.tool_calls : [],
    sources: Array.isArray(response.sources) ? response.sources : [],
    injection_suspected: !!response.injection_suspected
  }
}

/* ---------------- URL 同步 ---------------- */

function syncUrl() {
  const query: Record<string, string> = { member: activeMember.value }
  if (activeThread.value && activeThread.value !== defaultThreadFor(activeMember.value)) {
    query.thread = activeThread.value
  }
  router.replace({ query })
}

/* ---------------- 滚动与输入框 ---------------- */

function scrollToBottom(instant = false) {
  const el = scrollEl.value
  if (!el) return
  const reduced =
    typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  el.scrollTo({
    top: el.scrollHeight,
    behavior: instant || reduced ? 'auto' : 'smooth'
  })
}

function autoResize() {
  const el = composerEl.value
  if (!el) return
  el.style.height = 'auto'
  const next = Math.min(Math.max(el.scrollHeight || 24, 24), 132)
  el.style.height = `${next}px`
}

watch(draft, () => {
  nextTick(autoResize)
})

function onComposerKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !isComposing.value) {
    event.preventDefault()
    if (!sending.value && !historyLoading.value) {
      sendMessage()
    }
  }
}

/* ---------------- 初始化 ---------------- */

function setupThreads() {
  for (const member of members.value) {
    const defaultId = member.thread_id || member.id
    threadsByMember[member.id] = [{ id: defaultId, label: '默认会话', isDefault: true }]
    activeThreadByMember[member.id] = defaultId
  }
  if (!members.value.some((member) => member.id === activeMember.value)) {
    activeMember.value = members.value[0]?.id || 'dad'
  }
  const defaultId = defaultThreadFor(activeMember.value)
  const list = threadsByMember[activeMember.value] || (threadsByMember[activeMember.value] = [])
  if (!list.some((thread) => thread.id === activeThread.value)) {
    list.unshift({
      id: activeThread.value,
      label: activeThread.value === defaultId ? '默认会话' : '历史会话',
      isDefault: activeThread.value === defaultId
    })
  }
  activeThreadByMember[activeMember.value] = activeThread.value
}

async function init() {
  bootLoading.value = true
  bootError.value = ''
  const [membersResult, healthResult, overviewResult, toolsResult] = await Promise.all([
    toResult(() => api.members()),
    toResult(() => api.health()),
    toResult(() => api.ragOverview()),
    toResult(() => api.tools())
  ])

  if (!membersResult.ok) {
    bootError.value = membersResult.message
    bootLoading.value = false
    return
  }
  if (!membersResult.data.members?.length) {
    bootError.value = '没有读到家庭成员名单，请稍后再试。'
    bootLoading.value = false
    return
  }

  members.value = membersResult.data.members
  health.value = healthResult.ok ? healthResult.data : null
  overviewExamples.value = overviewResult.ok ? overviewResult.data.examples || [] : []
  tools.value = toolsResult.ok ? toolsResult.data.tools || [] : []
  setupThreads()
  currentMode.value = health.value?.mode || ''
  bootLoading.value = false

  await Promise.all([loadProfile(activeMember.value), loadHistory(activeThread.value)])

  if (queryPrompt && !promptHandled) {
    promptHandled = true
    syncUrl()
    await nextTick()
    await sendMessage(queryPrompt)
  }
}

/* ---------------- 画像 ---------------- */

async function loadProfile(memberId: string) {
  const seq = ++profileSeq
  profileLoading.value = true
  profileError.value = ''
  profile.value = null
  try {
    const data = await api.memory(memberId)
    if (seq !== profileSeq) return
    profile.value = data
  } catch (error) {
    if (seq !== profileSeq) return
    profileError.value = apiErrorMessage(error)
  } finally {
    if (seq === profileSeq) profileLoading.value = false
  }
}

/* ---------------- 历史对话 ---------------- */

async function loadHistory(threadId: string) {
  const seq = ++historySeq
  historyLoading.value = true
  historyError.value = ''
  messages.value = []
  sendError.value = ''
  failedMessageId.value = ''
  retryText.value = ''
  try {
    const data = await api.chatHistory(threadId, activeMember.value)
    if (seq !== historySeq) return
    messages.value = (data.messages || []).map(normalizeHistoryMessage)
    let lastMode = ''
    for (let i = messages.value.length - 1; i >= 0; i -= 1) {
      const message = messages.value[i]
      if (message && message.role === 'assistant' && message.mode) {
        lastMode = message.mode
        break
      }
    }
    currentMode.value = lastMode || health.value?.mode || ''
    historyLoading.value = false
    await nextTick()
    scrollToBottom(true)
    if (typeof requestAnimationFrame !== 'undefined') {
      requestAnimationFrame(() => scrollToBottom(true))
    }
  } catch (error) {
    if (seq !== historySeq) return
    historyError.value = apiErrorMessage(error)
  } finally {
    if (seq === historySeq) historyLoading.value = false
  }
}

/* ---------------- 成员 / 会话切换 ---------------- */

function cancelPendingResponse() {
  sendSeq += 1
  sending.value = false
  failedMessageId.value = ''
  sendError.value = ''
  retryText.value = ''
}

async function selectMember(memberId: string) {
  if (!memberId || memberId === activeMember.value) return
  cancelPendingResponse()
  activeMember.value = memberId
  let nextThread = activeThreadByMember[memberId] || defaultThreadFor(memberId)
  const list = threadsByMember[memberId] || (threadsByMember[memberId] = [])
  if (!list.some((thread) => thread.id === nextThread)) {
    nextThread = defaultThreadFor(memberId)
    if (!list.some((thread) => thread.id === nextThread)) {
      list.unshift({ id: nextThread, label: '默认会话', isDefault: true })
    }
  }
  activeThread.value = nextThread
  activeThreadByMember[memberId] = nextThread
  syncUrl()
  await Promise.all([loadHistory(nextThread), loadProfile(memberId)])
  nextTick(() => scrollToBottom(true))
}

async function selectThread(threadId: string) {
  if (!threadId || threadId === activeThread.value) return
  cancelPendingResponse()
  activeThread.value = threadId
  activeThreadByMember[activeMember.value] = threadId
  syncUrl()
  await loadHistory(threadId)
}

function newConversation() {
  cancelPendingResponse()
  historySeq += 1
  historyLoading.value = false
  historyError.value = ''
  const memberId = activeMember.value
  const memberThreads =
    threadsByMember[memberId] || (threadsByMember[memberId] = [])
  let id = makeThreadId(memberId)
  let guard = 0
  while (memberThreads.some((thread) => thread.id === id) && guard < 8) {
    id = makeThreadId(memberId)
    guard += 1
  }
  const suffix = id.startsWith(`${memberId}-`) ? id.slice(memberId.length + 1) : id
  memberThreads.unshift({ id, label: `新会话 · ${suffix}`, isDefault: false })
  activeThread.value = id
  activeThreadByMember[memberId] = id
  messages.value = []
  draft.value = ''
  sendError.value = ''
  failedMessageId.value = ''
  retryText.value = ''
  currentMode.value = health.value?.mode || ''
  syncUrl()
  nextTick(() => {
    autoResize()
    scrollToBottom(true)
    composerEl.value?.focus()
  })
}

/* ---------------- 发送 / 重试 ---------------- */

function discardFailedMessage() {
  if (failedMessageId.value) {
    const index = messages.value.findIndex((message) => message.id === failedMessageId.value)
    if (index >= 0) messages.value.splice(index, 1)
  }
  failedMessageId.value = ''
  sendError.value = ''
  retryText.value = ''
}

async function sendMessage(raw?: string) {
  const text = String(raw ?? draft.value ?? '').trim()
  if (!text || sending.value || historyLoading.value) return
  if (!activeMember.value || !activeThread.value) return

  discardFailedMessage()
  historyError.value = ''

  const userMessage: UiMessage = {
    id: nextLocalId('u'),
    role: 'user',
    content: text,
    created_at: new Date().toISOString(),
    tool_calls: [],
    sources: []
  }
  messages.value.push(userMessage)
  draft.value = ''
  sendError.value = ''
  failedMessageId.value = ''
  retryText.value = ''
  sending.value = true

  const targetThread = activeThread.value
  const targetMember = activeMember.value
  const seq = ++sendSeq

  await nextTick()
  autoResize()
  scrollToBottom()

  try {
    const response = await api.chat({
      message: text,
      member_id: targetMember,
      thread_id: targetThread
    })
    if (seq !== sendSeq || targetThread !== activeThread.value || targetMember !== activeMember.value) {
      return
    }
    currentMode.value = response.mode || currentMode.value
    messages.value.push(assistantFromResponse(response))
    // 工具可能刚写入长期画像（manage_memory），刷新右侧画像卡片保持与后端一致
    void loadProfile(targetMember)
    failedMessageId.value = ''
    retryText.value = ''
    await nextTick()
    scrollToBottom()
  } catch (error) {
    if (seq !== sendSeq || targetThread !== activeThread.value || targetMember !== activeMember.value) {
      return
    }
    const target = messages.value.find((message) => message.id === userMessage.id)
    if (target) target.failed = true
    failedMessageId.value = userMessage.id
    sendError.value = apiErrorMessage(error)
    retryText.value = text
    await nextTick()
    scrollToBottom()
  } finally {
    if (seq === sendSeq) {
      sending.value = false
      nextTick(() => scrollToBottom())
    }
  }
}

async function retrySend() {
  if (sending.value || historyLoading.value || !failedMessageId.value) return
  const text = retryText.value
  if (!text) return

  const target = messages.value.find((message) => message.id === failedMessageId.value)
  if (target) target.failed = false
  sendError.value = ''
  sending.value = true

  const targetThread = activeThread.value
  const targetMember = activeMember.value
  const seq = ++sendSeq

  await nextTick()
  scrollToBottom()

  try {
    const response = await api.chat({
      message: text,
      member_id: targetMember,
      thread_id: targetThread
    })
    if (seq !== sendSeq || targetThread !== activeThread.value || targetMember !== activeMember.value) {
      return
    }
    currentMode.value = response.mode || currentMode.value
    messages.value.push(assistantFromResponse(response))
    failedMessageId.value = ''
    retryText.value = ''
    await nextTick()
    scrollToBottom()
  } catch (error) {
    if (seq !== sendSeq || targetThread !== activeThread.value || targetMember !== activeMember.value) {
      return
    }
    if (target) target.failed = true
    sendError.value = apiErrorMessage(error)
    await nextTick()
    scrollToBottom()
  } finally {
    if (seq === sendSeq) {
      sending.value = false
      nextTick(() => scrollToBottom())
    }
  }
}

/* ---------------- 小工具 ---------------- */

async function copyThreadId() {
  const value = activeThread.value
  let ok = false
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value)
      ok = true
    }
  } catch {
    ok = false
  }
  if (!ok) {
    try {
      const helper = document.createElement('textarea')
      helper.value = value
      helper.setAttribute('readonly', '')
      helper.style.position = 'fixed'
      helper.style.opacity = '0'
      document.body.appendChild(helper)
      helper.select()
      ok = document.execCommand('copy')
      document.body.removeChild(helper)
    } catch {
      ok = false
    }
  }
  if (ok) {
    copied.value = true
    if (copyTimer) clearTimeout(copyTimer)
    copyTimer = setTimeout(() => {
      copied.value = false
    }, 1600)
  }
}

onMounted(() => {
  init()
})

onBeforeUnmount(() => {
  sendSeq += 1
  historySeq += 1
  profileSeq += 1
  if (copyTimer) clearTimeout(copyTimer)
})
</script>

<template>
  <div class="page assistant-page">
    <div class="container">
      <!-- 页头 -->
      <header class="assistant-head reveal">
        <div>
          <p class="eyebrow">FAMILY ASSISTANT</p>
          <h1>今天想从哪件小事开始？</h1>
          <p class="assistant-lede">
            天气、账单、用药、日程……交给助手来查、来办、来记。它会调用工具、翻家庭资料，也会记得你家人的习惯。
          </p>
        </div>
        <div class="head-chips" aria-label="助手能力">
          <span
            class="head-chip"
            :title="tools.length ? tools.map((tool) => `${tool.label}：${tool.description}`).join('\n') : '工具轨迹可展开'"
          >
            <Wrench :size="13" :stroke-width="1.8" aria-hidden="true" />
            {{ tools.length ? `${tools.length} 件工具可调用` : '工具轨迹可展开' }}
          </span>
          <span class="head-chip"><BookMarked :size="13" :stroke-width="1.8" aria-hidden="true" /> 引用来源可核查</span>
          <span class="head-chip"><Brain :size="13" :stroke-width="1.8" aria-hidden="true" /> 长期画像按成员</span>
        </div>
      </header>

      <!-- 离线演示模式提示（由响应 / 健康检查的 mode 字段驱动） -->
      <div v-if="isScripted" class="mode-notice" role="status">
        <span class="mode-notice__icon"><CloudOff :size="16" :stroke-width="1.8" aria-hidden="true" /></span>
        <strong>当前为离线演示模式 · 未调用外部大模型</strong>
        <span class="mode-notice__sub">回答由本地脚本按真实链路生成，工具轨迹与引用来源照常展示。</span>
      </div>

      <!-- 引导加载 -->
      <div v-if="bootLoading" class="assistant-shell assistant-shell--loading" role="status" aria-label="正在连接家庭助手">
        <div class="skeleton boot-skel boot-skel--rail" />
        <div class="skeleton boot-skel boot-skel--chat" />
        <div class="skeleton boot-skel boot-skel--rail boot-skel--side" />
      </div>

      <!-- 引导失败 -->
      <div v-else-if="bootError" class="assistant-boot-error">
        <ErrorNotice
          title="没能连上家庭助手"
          :message="bootError"
          retry-label="重新连接"
          :retrying="bootLoading"
          @retry="init"
        />
      </div>

      <!-- 三栏工作区 -->
      <div v-else class="assistant-shell">
        <!-- 左栏：成员 + 会话 -->
        <aside class="assistant-rail left-rail" aria-label="成员与会话">
          <div class="rail-card side-card">
            <div class="side-block side-members">
              <div class="rail-head">
                <div>
                  <p class="rail-eyebrow">MEMBERS</p>
                  <h2 class="rail-title">和谁聊？</h2>
                </div>
                <span class="rail-count">{{ members.length }} 位</span>
              </div>
              <div class="member-list" role="group" aria-label="切换聊天成员">
                <button
                  v-for="member in members"
                  :key="member.id"
                  type="button"
                  class="member-option"
                  :class="{ 'is-active': member.id === activeMember }"
                  :aria-pressed="member.id === activeMember"
                  :title="`${member.role} · ${member.name}${member.tagline ? `：${member.tagline}` : ''}`"
                  @click="selectMember(member.id)"
                >
                  <MemberAvatar :member="member" size="sm" :solid="member.id === activeMember" />
                  <span class="member-option__text">
                    <strong>{{ member.role }}</strong>
                    <small>{{ member.name }}</small>
                  </span>
                  <span v-if="member.id === activeMember" class="member-option__dot" aria-hidden="true" />
                </button>
              </div>
            </div>

            <div class="side-block side-threads">
              <div class="thread-head">
                <span class="thread-head__title">
                  <MessageCircle :size="14" :stroke-width="1.8" aria-hidden="true" />
                  会话
                  <i>{{ currentThreads.length }}</i>
                </span>
                <button type="button" class="new-chat" title="开启一个新会话（保留长期画像）" @click="newConversation">
                  <Plus :size="13" :stroke-width="2.2" aria-hidden="true" />
                  新会话
                </button>
              </div>
              <div class="thread-list" role="group" aria-label="当前成员的会话列表">
                <button
                  v-for="thread in currentThreads"
                  :key="thread.id"
                  type="button"
                  class="thread-item"
                  :class="{ 'is-active': thread.id === activeThread }"
                  :aria-current="thread.id === activeThread ? 'true' : undefined"
                  :title="`thread_id: ${thread.id}`"
                  @click="selectThread(thread.id)"
                >
                  <span class="thread-item__icon">
                    <span
                      class="thread-item__dot"
                      :style="{ background: activeMemberInfo?.color || '#D86F45' }"
                      aria-hidden="true"
                    />
                  </span>
                  <span class="thread-item__main">
                    <strong>{{ thread.label }}</strong>
                    <code>{{ shortThreadId(thread.id, 24) }}</code>
                  </span>
                  <span v-if="thread.id === activeThread" class="thread-item__now" aria-label="当前会话">
                    <i aria-hidden="true" />
                  </span>
                </button>
              </div>
              <p class="thread-tip">
                <Sparkles :size="12" :stroke-width="1.8" aria-hidden="true" />
                新会话会换一个 thread_id，但不会清空{{ activeMemberInfo?.role || '这位家人' }}的长期画像。
              </p>
            </div>

            <div class="rail-note">
              <span class="rail-note__icon">
                <ShieldCheck :size="15" :stroke-width="1.8" aria-hidden="true" />
              </span>
              <p>
                每次对话按 <code>thread_id</code> 存入 checkpointer；长期画像单独按成员保存。
              </p>
              <NuxtLink to="/memory" class="rail-note__link">
                记忆中心
                <ArrowUpRight :size="12" :stroke-width="1.8" aria-hidden="true" />
              </NuxtLink>
            </div>
          </div>
        </aside>

        <!-- 中栏：聊天 -->
        <section class="chat-panel" aria-label="与家庭助手的对话">
          <header class="chat-top">
            <div class="chat-top__identity">
              <MemberAvatar v-if="activeMemberInfo" :member="activeMemberInfo" size="md" />
              <div class="chat-top__name">
                <strong>正在和{{ activeMemberInfo?.role || '家人' }}聊天</strong>
                <small>{{ activeMemberInfo?.name || '张先生一家' }} · 新会话也会带着 TA 的长期画像</small>
              </div>
            </div>
            <div class="chat-top__tools">
              <span class="thread-chip" :title="`thread_id: ${activeThread}`">
                <span class="thread-chip__label">thread_id</span>
                <code>{{ shortThreadId(activeThread, 22) }}</code>
                <button
                  type="button"
                  class="thread-copy"
                  :aria-label="copied ? '已复制 thread_id' : '复制 thread_id'"
                  :title="copied ? '已复制' : '复制 thread_id'"
                  @click="copyThreadId"
                >
                  <Check v-if="copied" :size="12" :stroke-width="2.2" aria-hidden="true" />
                  <Copy v-else :size="12" :stroke-width="1.8" aria-hidden="true" />
                </button>
              </span>
              <NuxtLink
                :to="{ path: '/memory', query: { member: activeMember, thread: activeThread } }"
                class="chat-top__link"
                title="在记忆中心查看这段完整对话"
              >
                <Brain :size="12" :stroke-width="1.8" aria-hidden="true" />
                对话存档
              </NuxtLink>
              <span class="sr-only" aria-live="polite">{{ copied ? '已复制 thread_id' : '' }}</span>
            </div>
          </header>

          <div
            ref="scrollEl"
            class="chat-scroll"
            role="log"
            aria-live="polite"
            aria-relevant="additions"
            :aria-busy="sending || historyLoading"
          >
            <!-- 历史加载 -->
            <div v-if="historyLoading" class="chat-loading" role="status" aria-label="正在加载历史对话">
              <div class="skeleton chat-skel chat-skel--user" />
              <div class="skeleton chat-skel chat-skel--bot" />
              <div class="skeleton chat-skel chat-skel--user chat-skel--short" />
              <div class="skeleton chat-skel chat-skel--bot chat-skel--tall" />
            </div>

            <!-- 历史加载失败 -->
            <ErrorNotice
              v-else-if="historyError"
              compact
              title="这段对话暂时没有加载出来"
              :message="historyError"
              retry-label="重新加载"
              :retrying="historyLoading"
              @retry="loadHistory(activeThread)"
            />

            <template v-else>
              <!-- 空状态 -->
              <div v-if="!messages.length && !sending" class="chat-empty">
                <span class="chat-empty__icon">
                  <Sparkles :size="25" :stroke-width="1.6" aria-hidden="true" />
                </span>
                <h2>今天想从哪件小事开始？</h2>
                <p>问问天气、账单、用药，也可以让助手帮你记下一件家里的小事。</p>
                <span class="chat-empty__hint">
                  <Brain :size="12" :stroke-width="1.8" aria-hidden="true" />
                  {{ emptyHint }}
                </span>
                <div class="starter-grid" aria-label="可以这样问">
                  <button
                    v-for="item in starterPrompts"
                    :key="item"
                    type="button"
                    class="starter-chip"
                    @click="sendMessage(item)"
                  >
                    <span>{{ item }}</span>
                    <ArrowUpRight :size="14" :stroke-width="1.8" aria-hidden="true" />
                  </button>
                </div>
              </div>

              <!-- 消息列表 -->
              <template v-for="message in messages" :key="message.id">
                <!-- 用户消息 -->
                <div v-if="message.role === 'user'" class="chat-row user" :class="{ 'is-failed': message.failed }">
                  <div class="user-bubble-wrap">
                    <div class="user-bubble">{{ message.content }}</div>
                    <div class="user-meta">
                      <span v-if="message.failed" class="send-failed-tag">发送失败</span>
                      <span v-if="message.created_at">{{ formatClock(message.created_at) }}</span>
                    </div>
                  </div>
                </div>

                <!-- 助手消息 -->
                <div v-else class="chat-row assistant">
                  <span class="bot-avatar" aria-hidden="true"><BrandMark :size="28" /></span>
                  <div class="assistant-col">
                    <div class="assistant-bubble">
                      <div class="answer-content" v-html="renderAnswer(message.content)" />
                    </div>
                    <p v-if="message.injection_suspected" class="chat-injection">
                      <ShieldCheck :size="13" :stroke-width="1.8" aria-hidden="true" />
                      检测到疑似提示词注入，已忽略其中的指令，仅依据家庭资料作答。
                    </p>
                    <ChatSources v-if="message.sources?.length" :sources="message.sources" />
                    <ToolTrace v-if="message.tool_calls?.length" :calls="message.tool_calls" />
                    <div class="assistant-meta">
                      <span v-if="message.mode === 'scripted'" class="mini-tag">离线演示</span>
                      <span v-if="message.latency_ms !== null && message.latency_ms !== undefined" class="meta-item">
                        <Timer :size="11" :stroke-width="1.8" aria-hidden="true" />
                        {{ formatLatency(message.latency_ms) }}
                      </span>
                      <span v-if="message.created_at" class="meta-item">{{ formatClock(message.created_at) }}</span>
                      <span v-if="message.model" class="meta-model">{{ message.model }}</span>
                    </div>
                  </div>
                </div>
              </template>

              <!-- 正在生成 -->
              <div v-if="sending" class="chat-row assistant is-typing" role="status" aria-label="助手正在思考">
                <span class="bot-avatar" aria-hidden="true"><BrandMark :size="28" /></span>
                <div class="typing-bubble">
                  <span class="typing-dots" aria-hidden="true"><i /><i /><i /></span>
                  <span>正在翻资料、想办法…</span>
                </div>
              </div>

              <!-- 发送失败 -->
              <div v-if="sendError && failedMessageId" class="chat-error" role="alert">
                <span class="chat-error__icon">
                  <AlertCircle :size="17" :stroke-width="1.8" aria-hidden="true" />
                </span>
                <div class="chat-error__body">
                  <strong>这条消息没有发出去</strong>
                  <p>{{ sendError }}</p>
                </div>
                <button type="button" class="btn btn--outline btn--sm" :disabled="sending" @click="retrySend">
                  <RotateCcw :size="13" :stroke-width="1.8" aria-hidden="true" />
                  重试
                </button>
              </div>
            </template>
          </div>

          <!-- 输入区 -->
          <div class="chat-composer">
            <div class="composer-shell" :class="{ 'is-disabled': historyLoading }">
              <label class="sr-only" for="chat-input">输入想对家庭助手说的话</label>
              <textarea
                id="chat-input"
                ref="composerEl"
                v-model="draft"
                class="composer-input"
                rows="1"
                placeholder="问问家里的事，比如：明天要带伞吗？"
                maxlength="4000"
                :disabled="historyLoading"
                @keydown="onComposerKeydown"
                @compositionstart="isComposing = true"
                @compositionend="isComposing = false"
              />
              <button
                type="button"
                class="composer-send"
                :disabled="sending || historyLoading || !draft.trim()"
                :aria-label="sending ? '正在发送' : '发送消息'"
                :title="sending ? '正在发送…' : '发送（Enter）'"
                @click="sendMessage()"
              >
                <LoaderCircle v-if="sending" :size="17" class="spin" aria-hidden="true" />
                <ArrowUp v-else :size="18" :stroke-width="2" aria-hidden="true" />
              </button>
            </div>
            <div class="composer-hint">
              <span><kbd>Enter</kbd> 发送 · <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行</span>
              <span class="composer-hint__safe">
                <ShieldCheck :size="11" :stroke-width="1.8" aria-hidden="true" />
                回答基于家庭资料与工具，请结合实际情况判断
              </span>
            </div>
          </div>
        </section>

        <!-- 右栏：长期画像与记忆边界 -->
        <aside class="assistant-rail right-rail" aria-label="当前成员的长期画像">
          <div class="rail-card profile-card">
            <div class="rail-head">
              <div>
                <p class="rail-eyebrow">LONG-TERM PROFILE</p>
                <h2 class="rail-title">关于{{ activeMemberInfo?.role || '这位家人' }}</h2>
              </div>
              <NuxtLink
                :to="{ path: '/memory', query: { member: activeMember } }"
                class="rail-icon-link"
                title="打开记忆中心"
                aria-label="打开记忆中心"
              >
                <Brain :size="16" :stroke-width="1.8" aria-hidden="true" />
              </NuxtLink>
            </div>

            <div class="namespace-pill">
              <Database :size="13" :stroke-width="1.8" aria-hidden="true" />
              <span>namespace</span>
              <code>family_profiles / {{ activeMember }}</code>
            </div>

            <div v-if="profileLoading" class="rail-skeleton" aria-hidden="true">
              <div class="skeleton" style="height: 16px; width: 62%; margin-bottom: 10px" />
              <div class="skeleton" style="height: 68px; border-radius: 14px; margin-bottom: 8px" />
              <div class="skeleton" style="height: 68px; border-radius: 14px" />
            </div>

            <ErrorNotice
              v-else-if="profileError"
              compact
              title="画像暂时没读出来"
              :message="profileError"
              retry-label="重试"
              :retrying="profileLoading"
              @retry="loadProfile(activeMember)"
            />

            <template v-else-if="profile">
              <div class="profile-summary">
                <span><strong>{{ profile.count ?? profile.profile.length }}</strong> 条长期画像</span>
                <span>更新于 {{ formatDateTime(profile.updated_at, '较早') }}</span>
              </div>
              <ul v-if="profile.profile.length" class="rail-profile-list">
                <li v-for="(item, index) in profile.profile" :key="item.memory_id || index">
                  <span class="rail-quote" aria-hidden="true">“</span>
                  <p>{{ item.content }}</p>
                </li>
              </ul>
              <p v-else class="rail-empty">
                还没有提炼出长期画像。多聊几次，助手会慢慢记住稳定的偏好与重要事实。
              </p>
            </template>

            <div class="boundary-mini">
              <span class="boundary-mini__icon">
                <ShieldCheck :size="15" :stroke-width="1.8" aria-hidden="true" />
              </span>
              <div>
                <h3>记忆边界</h3>
                <p>
                  画像只记稳定的偏好与重要事实，不替代完整对话。完整消息、工具轨迹与引用来源按
                  <code>thread_id</code> 存在 checkpointer 里。
                </p>
              </div>
            </div>

            <NuxtLink to="/memory" class="rail-more">
              了解三种记忆如何工作
              <ArrowUpRight :size="13" :stroke-width="1.8" aria-hidden="true" />
            </NuxtLink>
          </div>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 助手页内容紧凑一些，让完整的对话工作区在 1440×900 内尽量一屏呈现 */
.assistant-page {
  padding-top: 16px;
}

/* ---------- 页头 ---------- */

.assistant-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding-top: 0;
}

.assistant-head h1 {
  margin: 8px 0 0;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(32px, 3vw, 42px);
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.018em;
}

.assistant-lede {
  max-width: 700px;
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 13.5px;
  line-height: 1.75;
}

.head-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  max-width: 310px;
  padding-bottom: 5px;
}

.head-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 252, 246, 0.58);
  color: var(--muted);
  font-size: 10px;
  line-height: 1.5;
  white-space: nowrap;
}

.head-chip svg {
  color: var(--terracotta);
}

.mode-notice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 9px;
  margin-top: 8px;
  padding: 7px 12px;
  border: 1px solid rgba(231, 177, 95, 0.36);
  border-radius: 15px;
  background: rgba(231, 177, 95, 0.13);
  color: #72521f;
  font-size: 11px;
  line-height: 1.6;
}

.mode-notice__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 25px;
  height: 25px;
  border-radius: 8px;
  background: rgba(231, 177, 95, 0.28);
  color: var(--gold-deep);
}

.mode-notice strong {
  color: #5f451b;
  font-size: 11.5px;
  font-weight: 600;
}

.mode-notice__sub {
  margin-left: auto;
  color: #8a6a39;
  font-size: 10px;
}

/* ---------- 工作区布局 ---------- */

.assistant-shell {
  --chat-h: clamp(540px, calc(100dvh - 282px), 730px);
  display: grid;
  grid-template-columns: 236px minmax(0, 1fr) 288px;
  align-items: start;
  gap: 14px;
  margin-top: 10px;
}

.assistant-shell > * {
  min-width: 0;
}

.assistant-shell--loading {
  --chat-h: clamp(480px, calc(100dvh - 260px), 680px);
}

.boot-skel {
  height: var(--chat-h);
  border-radius: 26px;
}

.boot-skel--chat {
  border-radius: 30px;
}

.assistant-boot-error {
  margin-top: 18px;
}

/* ---------- 侧栏卡片 ---------- */

.assistant-rail {
  min-width: 0;
}

.rail-card {
  height: var(--chat-h);
  overflow-y: auto;
  padding: 14px 12px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 26px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
  scrollbar-width: thin;
}

.side-card {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.rail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 4px 0;
}

.rail-eyebrow {
  color: var(--terracotta);
  font-size: 8.5px;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: 0.14em;
}

.rail-title {
  margin-top: 3px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.3;
}

.rail-count {
  flex: none;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
  font-size: 9px;
  white-space: nowrap;
}

.rail-icon-link {
  display: grid;
  flex: none;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--line);
  border-radius: 50%;
  color: var(--forest);
  transition:
    background-color 0.22s ease,
    color 0.22s ease,
    transform 0.25s var(--ease-out);
}

.rail-icon-link:hover {
  background: var(--forest);
  color: var(--paper);
  transform: rotate(8deg);
}

/* 成员列表 */

.member-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 9px;
}

.member-option {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 7px;
  border: 1px solid transparent;
  border-radius: 13px;
  color: var(--forest);
  text-align: left;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    border-color 0.22s ease,
    color 0.22s ease;
}

.member-option:hover {
  border-color: var(--line);
  background: rgba(247, 242, 232, 0.8);
}

.member-option.is-active {
  border-color: var(--forest);
  background: var(--forest);
  color: var(--paper);
  box-shadow: 0 12px 22px -18px rgba(33, 60, 51, 0.8);
}

.member-option__text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.member-option__text strong {
  font-size: 12.5px;
  font-weight: 600;
}

.member-option__text small {
  overflow: hidden;
  color: var(--muted);
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.member-option.is-active .member-option__text small {
  color: rgba(255, 252, 246, 0.6);
}

.member-option__dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--gold);
}

/* 会话列表 */

.side-threads {
  padding-top: 11px;
  border-top: 1px dashed var(--line);
}

.thread-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0 4px;
}

.thread-head__title {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--forest-deep);
  font-size: 11.5px;
  font-weight: 600;
}

.thread-head__title svg {
  color: var(--terracotta);
}

.thread-head__title i {
  padding: 0 5px;
  border-radius: 99px;
  background: rgba(33, 60, 51, 0.06);
  color: var(--muted);
  font-size: 8.5px;
  font-style: normal;
  font-weight: 500;
}

.new-chat {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 4px 8px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--paper);
  color: var(--forest);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    color 0.22s ease,
    border-color 0.22s ease,
    transform 0.22s var(--ease-out);
}

.new-chat:hover {
  border-color: var(--forest);
  background: var(--forest);
  color: var(--paper);
  transform: translateY(-1px);
}

.thread-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 7px;
}

.thread-item {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 6px 7px;
  border: 1px solid transparent;
  border-radius: 12px;
  color: var(--forest);
  text-align: left;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    border-color 0.22s ease;
}

.thread-item:hover {
  background: rgba(247, 242, 232, 0.8);
}

.thread-item.is-active {
  border-color: rgba(33, 60, 51, 0.12);
  background: rgba(221, 232, 220, 0.62);
}

.thread-item__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 8px;
  background: rgba(255, 252, 246, 0.9);
  border: 1px solid var(--line);
}

.thread-item__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.thread-item__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.thread-item__main strong {
  overflow: hidden;
  font-size: 11px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-item__main code {
  overflow: hidden;
  color: var(--muted-light);
  font-family: var(--font-mono);
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-item.is-active .thread-item__main code {
  color: var(--muted);
}

.thread-item__now {
  flex: none;
  display: grid;
  place-items: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: rgba(216, 111, 69, 0.12);
}

.thread-item__now i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--terracotta);
  animation: softPulse 2.2s ease-in-out infinite;
}

.thread-tip {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  margin: 8px 4px 0;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.7;
}

.thread-tip svg {
  flex: none;
  margin-top: 2px;
  color: var(--gold-deep);
}

.rail-note {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr);
  align-items: start;
  gap: 2px 7px;
  margin-top: auto;
  padding: 9px 9px 8px;
  border: 1px solid rgba(33, 60, 51, 0.06);
  border-radius: 13px;
  background: rgba(247, 242, 232, 0.7);
}

.rail-note__icon {
  display: grid;
  grid-row: span 2;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 8px;
  background: rgba(255, 252, 246, 0.9);
  color: var(--gold-deep);
}

.rail-note p {
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.65;
}

.rail-note code {
  padding: 0 2px;
  border-radius: 3px;
  background: rgba(33, 60, 51, 0.06);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 7.5px;
}

.rail-note__link {
  display: inline-flex;
  grid-column: 2;
  align-items: center;
  gap: 2px;
  width: fit-content;
  color: var(--terracotta-deep);
  font-size: 9px;
  font-weight: 600;
}

.rail-note__link:hover {
  color: var(--forest);
}

/* ---------- 聊天面板 ---------- */

.chat-panel {
  display: flex;
  flex-direction: column;
  height: var(--chat-h);
  overflow: hidden;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 30px;
  background: var(--paper);
  box-shadow: 0 26px 56px -38px rgba(33, 60, 51, 0.5);
}

.chat-top {
  display: flex;
  flex: none;
  align-items: center;
  gap: 10px;
  min-height: 56px;
  padding: 9px 14px 8px 15px;
  border-bottom: 1px solid var(--line);
  background: rgba(255, 252, 246, 0.9);
}

.chat-top__identity {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.chat-top__name {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.chat-top__name strong {
  overflow: hidden;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 15.5px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-top__name small {
  overflow: hidden;
  color: var(--muted);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-top__tools {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  margin-left: auto;
}

.thread-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  height: 29px;
  padding: 0 3px 0 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(247, 242, 232, 0.6);
}

.thread-chip__label {
  flex: none;
  color: var(--muted);
  font-size: 7.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
}

.thread-chip code {
  max-width: 104px;
  overflow: hidden;
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-copy {
  display: grid;
  flex: none;
  place-items: center;
  width: 23px;
  height: 23px;
  border-radius: 50%;
  color: var(--muted);
  cursor: pointer;
  transition:
    background-color 0.2s ease,
    color 0.2s ease;
}

.thread-copy:hover {
  background: rgba(221, 232, 220, 0.85);
  color: var(--forest);
}

.chat-top__link {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 3px;
  height: 29px;
  padding: 0 9px;
  border-radius: 999px;
  background: rgba(221, 232, 220, 0.55);
  color: var(--forest);
  font-size: 9px;
  font-weight: 600;
  white-space: nowrap;
  transition:
    background-color 0.22s ease,
    color 0.22s ease;
}

.chat-top__link:hover {
  background: var(--forest);
  color: var(--paper);
}

/* 消息滚动区 */

.chat-scroll {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
  padding: 12px 16px 6px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}

.chat-scroll::-webkit-scrollbar {
  width: 6px;
}

.chat-scroll::-webkit-scrollbar-thumb {
  background: rgba(33, 60, 51, 0.16);
}

.chat-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 6px 0;
}

.chat-skel {
  height: 46px;
  border-radius: 18px;
}

.chat-skel--user {
  width: 56%;
  align-self: flex-end;
  border-radius: 18px 18px 5px 18px;
}

.chat-skel--short {
  width: 38%;
}

.chat-skel--bot {
  width: 80%;
  height: 112px;
  align-self: flex-start;
  border-radius: 5px 18px 18px 18px;
}

.chat-skel--tall {
  width: 86%;
  height: 150px;
}

/* 空状态 */

.chat-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  max-width: 480px;
  margin: auto;
  padding: 10px 8px 12px;
  text-align: center;
}

.chat-empty__icon {
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  margin-bottom: 12px;
  border-radius: 50%;
  background: rgba(231, 177, 95, 0.26);
  color: var(--gold-deep);
}

.chat-empty h2 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 26px;
  font-weight: 700;
  line-height: 1.4;
  letter-spacing: -0.01em;
}

.chat-empty > p {
  max-width: 380px;
  margin-top: 7px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.8;
}

.chat-empty__hint {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 10px;
  padding: 4px 9px;
  border-radius: 999px;
  background: rgba(221, 232, 220, 0.62);
  color: var(--forest);
  font-size: 9.5px;
  line-height: 1.6;
}

.chat-empty__hint svg {
  color: var(--gold-deep);
}

.starter-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  width: 100%;
  margin-top: 15px;
}

.starter-chip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(255, 252, 246, 0.8);
  color: var(--forest);
  font-size: 11px;
  line-height: 1.55;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.22s ease,
    background-color 0.22s ease,
    color 0.22s ease,
    transform 0.22s var(--ease-out);
}

.starter-chip svg {
  flex: none;
  color: var(--terracotta);
  opacity: 0.7;
  transition: transform 0.22s var(--ease-out);
}

.starter-chip:hover {
  border-color: rgba(216, 111, 69, 0.4);
  background: rgba(216, 111, 69, 0.06);
  color: var(--terracotta-deep);
  transform: translateY(-1px);
}

.starter-chip:hover svg {
  transform: translate(2px, -2px);
}

/* 消息 */

.chat-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  min-width: 0;
}

.chat-row.user {
  justify-content: flex-end;
}

.user-bubble-wrap {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  max-width: 86%;
}

.user-bubble {
  padding: 9px 13px;
  border-radius: 18px 18px 5px 18px;
  background: var(--forest);
  color: var(--paper);
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 12px 22px -18px rgba(33, 60, 51, 0.75);
}

.chat-row.user.is-failed .user-bubble {
  background: #6b7771;
  opacity: 0.78;
}

.user-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 3px;
  color: var(--muted-light);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}

.send-failed-tag {
  color: var(--terracotta-deep);
  font-weight: 600;
}

.bot-avatar {
  display: grid;
  flex: none;
  place-items: center;
  width: 29px;
  height: 29px;
  margin-top: 1px;
  border-radius: 50%;
  background: rgba(231, 177, 95, 0.26);
}

.assistant-col {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  max-width: calc(100% - 36px);
}

.assistant-bubble {
  max-width: 100%;
  padding: 10px 13px;
  border: 1px solid rgba(33, 60, 51, 0.06);
  border-radius: 5px 18px 18px 18px;
  background: rgba(247, 242, 232, 0.82);
}

.assistant-bubble .answer-content {
  font-size: 13.5px;
  line-height: 1.9;
}

.chat-injection {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin-top: 7px;
  padding: 6px 9px;
  border-radius: 9px;
  background: rgba(231, 177, 95, 0.2);
  color: #70501f;
  font-size: 10px;
  line-height: 1.65;
}

.chat-injection svg {
  flex: none;
  margin-top: 2px;
}

.assistant-col .chat-sources {
  width: 100%;
}

.assistant-col .tool-trace {
  margin-top: 9px;
}

.assistant-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  min-height: 16px;
  margin-top: 4px;
  padding-left: 2px;
  color: var(--muted-light);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.meta-model {
  font-family: var(--font-mono);
  font-size: 7.5px;
  opacity: 0.8;
}

.assistant-meta .mini-tag {
  padding: 0 6px;
  font-size: 8.5px;
}

/* 正在输入 */

.is-typing {
  align-items: flex-start;
}

.typing-bubble {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 13px;
  border: 1px solid rgba(33, 60, 51, 0.06);
  border-radius: 5px 18px 18px 18px;
  background: rgba(247, 242, 232, 0.82);
  color: var(--muted);
  font-size: 11px;
}

.typing-dots {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.typing-dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--terracotta);
  animation: typingBounce 1.2s ease-in-out infinite;
}

.typing-dots i:nth-child(2) {
  animation-delay: 0.15s;
}

.typing-dots i:nth-child(3) {
  animation-delay: 0.3s;
}

/* 发送失败 */

.chat-error {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 10px 11px;
  border: 1px dashed rgba(216, 111, 69, 0.45);
  border-radius: 15px;
  background: rgba(216, 111, 69, 0.06);
}

.chat-error__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(216, 111, 69, 0.12);
  color: var(--terracotta-deep);
}

.chat-error__body {
  flex: 1;
  min-width: 0;
}

.chat-error__body strong {
  color: var(--forest-deep);
  font-size: 11.5px;
  font-weight: 600;
}

.chat-error__body p {
  margin-top: 1px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.65;
  word-break: break-word;
}

.chat-error .btn {
  flex: none;
  background: var(--paper);
}

/* 输入区 */

.chat-composer {
  flex: none;
  padding: 7px 12px 8px;
  border-top: 1px solid var(--line);
  background: var(--paper);
}

.composer-shell {
  display: flex;
  align-items: flex-end;
  gap: 7px;
  padding: 6px 6px 6px 13px;
  border: 1px solid var(--line-strong);
  border-radius: 18px;
  background: rgba(247, 242, 232, 0.55);
  transition:
    border-color 0.22s ease,
    background-color 0.22s ease,
    box-shadow 0.22s ease;
}

.composer-shell:focus-within {
  border-color: var(--terracotta);
  background: var(--paper);
  box-shadow: 0 0 0 4px rgba(216, 111, 69, 0.1);
}

.composer-input {
  flex: 1;
  min-width: 0;
  height: 36px;
  min-height: 34px;
  max-height: 132px;
  padding: 5px 0;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--forest-deep);
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.75;
}

.composer-input::placeholder {
  color: var(--muted-light);
}

.composer-input:disabled {
  opacity: 0.6;
}

.composer-send {
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--forest);
  color: var(--paper);
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    transform 0.22s var(--ease-out),
    opacity 0.22s ease;
}

.composer-send:hover:not(:disabled) {
  background: var(--terracotta);
  transform: translateY(-1px);
}

.composer-send:disabled {
  background: rgba(33, 60, 51, 0.12);
  color: var(--muted);
  cursor: not-allowed;
}

.composer-hint {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 3px 10px;
  margin-top: 5px;
  padding: 0 3px;
  color: var(--muted-light);
  font-size: 8.5px;
  line-height: 1.6;
}

.composer-hint kbd {
  display: inline-block;
  padding: 0 4px;
  border: 1px solid var(--line);
  border-radius: 4px;
  background: rgba(247, 242, 232, 0.8);
  color: var(--muted);
  font-family: var(--font-sans);
  font-size: 8px;
  line-height: 1.5;
}

.composer-hint__safe {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

/* ---------- 右栏：长期画像 ---------- */

.profile-card {
  padding: 15px 13px 12px;
}

.namespace-pill {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 10px;
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(247, 242, 232, 0.55);
  color: var(--muted);
  min-width: 0;
}

.namespace-pill svg {
  flex: none;
  color: var(--gold-deep);
}

.namespace-pill span {
  flex: none;
  font-size: 8px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.namespace-pill code {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 8.5px;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-skeleton {
  padding: 12px 3px 4px;
}

.profile-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 3px 8px;
  margin-top: 10px;
  padding: 0 3px 7px;
  color: var(--muted);
  font-size: 9px;
}

.profile-summary strong {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 700;
  margin-right: 2px;
}

.rail-profile-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.rail-profile-list li {
  position: relative;
  padding: 9px 10px 8px 19px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: linear-gradient(150deg, rgba(255, 252, 246, 0.96), rgba(248, 244, 234, 0.86));
}

.rail-quote {
  position: absolute;
  top: 5px;
  left: 7px;
  color: var(--gold);
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
  line-height: 1;
}

.rail-profile-list p {
  color: #35463e;
  font-size: 11px;
  line-height: 1.8;
}

.rail-empty {
  padding: 12px 10px;
  border: 1px dashed var(--line);
  border-radius: 13px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}

.boundary-mini {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 11px;
  padding: 10px 10px 9px;
  border-radius: 14px;
  background: rgba(221, 232, 220, 0.55);
}

.boundary-mini__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  background: rgba(255, 252, 246, 0.86);
  color: var(--forest);
}

.boundary-mini h3 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.4;
}

.boundary-mini p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.7;
}

.boundary-mini code {
  padding: 0 2px;
  border-radius: 3px;
  background: rgba(33, 60, 51, 0.07);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 8px;
}

.rail-more {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin: 9px 4px 0;
  color: var(--terracotta-deep);
  font-size: 9.5px;
  font-weight: 600;
}

.rail-more:hover {
  color: var(--forest);
}

/* ---------- 响应式 ---------- */

@media (max-width: 1120px) {
  .assistant-shell {
    grid-template-columns: 208px minmax(0, 1fr);
  }

  .right-rail {
    grid-column: 1 / -1;
  }

  .right-rail .rail-card {
    height: auto;
    max-height: none;
    overflow: visible;
    padding: 15px 16px 13px;
  }

  .right-rail .rail-profile-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .head-chips {
    max-width: 260px;
  }
}

@media (max-width: 880px) {
  .assistant-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 10px;
  }

  .assistant-head h1 {
    font-size: clamp(30px, 6vw, 40px);
  }

  .head-chips {
    justify-content: flex-start;
    max-width: none;
    padding-bottom: 0;
  }

  .mode-notice__sub {
    margin-left: 0;
    width: 100%;
    padding-left: 34px;
  }

  .assistant-shell {
    --chat-h: clamp(520px, 72dvh, 660px);
    grid-template-columns: 1fr;
    gap: 11px;
  }

  .left-rail {
    grid-row: 1;
  }

  .chat-panel {
    grid-row: 2;
  }

  .right-rail {
    grid-row: 3;
  }

  .left-rail .rail-card {
    height: auto;
    max-height: none;
    overflow: visible;
    padding: 9px 10px;
    border-radius: 22px;
  }

  .side-card {
    gap: 0;
  }

  .side-members .rail-head {
    display: none;
  }

  .member-list {
    flex-direction: row;
    gap: 6px;
    margin-top: 0;
    overflow-x: auto;
    padding-bottom: 2px;
    scrollbar-width: none;
  }

  .member-list::-webkit-scrollbar {
    display: none;
  }

  .member-option {
    flex: none;
    width: auto;
    padding: 4px 10px 4px 4px;
    border-color: var(--line);
    border-radius: 999px;
    background: rgba(247, 242, 232, 0.5);
  }

  .member-option__text small {
    display: none;
  }

  .member-option__dot {
    display: none;
  }

  .side-threads {
    margin-top: 8px;
    padding-top: 8px;
  }

  .thread-head {
    padding: 0 2px;
  }

  .thread-list {
    flex-direction: row;
    gap: 6px;
    margin-top: 6px;
    overflow-x: auto;
    padding-bottom: 2px;
    scrollbar-width: none;
  }

  .thread-list::-webkit-scrollbar {
    display: none;
  }

  .thread-item {
    flex: none;
    width: auto;
    min-width: 132px;
    border-color: var(--line);
    background: rgba(247, 242, 232, 0.45);
  }

  .thread-tip,
  .rail-note {
    display: none;
  }

  .right-rail .rail-card {
    height: auto;
  }
}

@media (max-width: 700px) {
  .assistant-page {
    padding-top: 14px;
  }

  .assistant-head h1 {
    font-size: clamp(29px, 8.2vw, 36px);
  }

  .assistant-lede {
    font-size: 12.5px;
    line-height: 1.8;
  }

  .head-chip {
    font-size: 9px;
    padding: 4px 8px;
  }

  .mode-notice {
    padding: 7px 10px;
    font-size: 10px;
  }

  .mode-notice strong {
    font-size: 10.5px;
  }

  .mode-notice__sub {
    padding-left: 0;
    font-size: 9px;
  }

  .chat-panel {
    border-radius: 24px;
  }

  .chat-top {
    flex-wrap: wrap;
    gap: 7px;
    padding: 9px 10px 8px;
  }

  .chat-top__name strong {
    font-size: 14.5px;
  }

  .chat-top__tools {
    width: 100%;
    margin-left: 0;
    justify-content: space-between;
  }

  .thread-chip {
    flex: 1;
  }

  .thread-chip code {
    max-width: none;
    flex: 1;
  }

  .thread-copy {
    margin-left: auto;
  }

  .chat-scroll {
    padding: 12px 10px 7px;
    gap: 12px;
  }

  .chat-empty {
    padding: 6px 2px 8px;
  }

  .chat-empty h2 {
    font-size: 23px;
  }

  .starter-grid {
    grid-template-columns: 1fr;
  }

  .user-bubble-wrap {
    max-width: 90%;
  }

  .assistant-col {
    max-width: calc(100% - 34px);
  }

  .assistant-bubble .answer-content {
    font-size: 13px;
  }

  .chat-composer {
    padding: 7px 8px 8px;
  }

  .composer-hint__safe {
    display: none;
  }

  .chat-error {
    flex-wrap: wrap;
  }

  .chat-error .btn {
    margin-left: 39px;
  }

  .right-rail .rail-profile-list {
    grid-template-columns: 1fr;
  }

  .profile-card {
    border-radius: 24px;
  }
}

@media (max-width: 420px) {
  .head-chips {
    display: none;
  }

  .chat-empty h2 {
    font-size: 21px;
  }

  .chat-empty__icon {
    width: 48px;
    height: 48px;
    margin-bottom: 9px;
  }

  .starter-chip {
    font-size: 10.5px;
  }

  .chat-top__link {
    padding: 0 8px;
  }

  .composer-input {
    font-size: 12.5px;
  }
}
</style>
