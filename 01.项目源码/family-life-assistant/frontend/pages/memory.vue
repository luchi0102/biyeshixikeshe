<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  Brain,
  Database,
  History,
  Layers,
  MessageCircle,
  MessagesSquare,
  ShieldCheck,
  Sparkles
} from 'lucide-vue-next'
import type {
  ChatHistoryResponse,
  FamilyMember,
  HealthResponse,
  MemoryResponse
} from '~/types/api'
import { useFamilyApi } from '~/composables/useFamilyApi'
import { toResult } from '~/utils/api'
import { formatDateTime, shortThreadId } from '~/utils/format'

useSeoMeta({
  title: '记忆中心',
  description:
    '拾光家的三种记忆：InMemorySaver 进程内短期会话、PostgresSaver 按 thread_id 保存完整对话、PostgresStore + langmem 按 namespace 保存长期画像。长记忆不替代完整对话。'
})

const api = useFamilyApi()
const route = useRoute()
const router = useRouter()

/* ---------------- 引导数据：成员 + 健康状态 ---------------- */

const {
  data: bootRes,
  pending: bootPending,
  refresh: refreshBoot
} = await useAsyncData('memory-boot', async () => {
  const [membersResult, healthResult] = await Promise.all([
    toResult(() => api.members()),
    toResult(() => api.health())
  ])
  if (!membersResult.ok) {
    return { ok: false as const, message: membersResult.message }
  }
  return {
    ok: true as const,
    data: {
      members: membersResult.data.members,
      health: healthResult.ok ? healthResult.data : null,
      healthMessage: healthResult.ok ? '' : healthResult.message
    }
  }
})

const members = computed<FamilyMember[]>(() => (bootRes.value?.ok ? bootRes.value.data.members : []))
const health = computed<HealthResponse | null>(() => (bootRes.value?.ok ? bootRes.value.data.health : null))
const healthMessage = computed(() => (bootRes.value?.ok ? bootRes.value.data.healthMessage : ''))
const bootError = computed(() => (bootRes.value && !bootRes.value.ok ? bootRes.value.message : ''))

function sanitizeThread(raw: unknown): string {
  const value = String(Array.isArray(raw) ? raw[0] || '' : raw || '').trim()
  return /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/.test(value) ? value : ''
}

function defaultThreadFor(memberId: string): string {
  const member = members.value.find((item) => item.id === memberId)
  return member?.thread_id || member?.id || memberId
}

function pickInitialMember(): string {
  const raw = String(Array.isArray(route.query.member) ? route.query.member[0] || '' : route.query.member || '')
  if (raw && members.value.some((member) => member.id === raw)) return raw
  return members.value[0]?.id || 'dad'
}

function inferMemberId(threadId: string): string | null {
  const value = String(threadId || '')
  const hit = members.value.find((member) => {
    const defaultId = member.thread_id || member.id
    return value === member.id || value === defaultId || value.startsWith(`${member.id}-`) || value.startsWith(`${defaultId}-`)
  })
  return hit?.id || null
}

const activeMember = ref<string>(pickInitialMember())
const activeThread = ref<string>(sanitizeThread(route.query.thread) || defaultThreadFor(activeMember.value))

const extraThreads = ref<string[]>([])
const defaultThreads = members.value.map((member) => member.thread_id || member.id)
if (activeThread.value && !defaultThreads.includes(activeThread.value)) {
  extraThreads.value.push(activeThread.value)
}

const activeMemberInfo = computed<FamilyMember | null>(
  () => members.value.find((member) => member.id === activeMember.value) || null
)

/* ---------------- 长期画像 ---------------- */

const {
  data: profileRes,
  pending: profilePending,
  refresh: refreshProfile
} = await useAsyncData('memory-profile', () => toResult(() => api.memory(activeMember.value)), {
  watch: [activeMember]
})

const profile = computed<MemoryResponse | null>(() => (profileRes.value?.ok ? profileRes.value.data : null))
const profileError = computed(() => (profileRes.value && !profileRes.value.ok ? profileRes.value.message : ''))

/* ---------------- 完整对话存档 ---------------- */

const {
  data: historyRes,
  pending: historyPending,
  refresh: refreshThread
} = await useAsyncData(
  'memory-thread',
  () => toResult(() => api.chatHistory(activeThread.value, inferMemberId(activeThread.value) || undefined)),
  { watch: [activeThread] }
)

const history = computed<ChatHistoryResponse | null>(() => (historyRes.value?.ok ? historyRes.value.data : null))
const historyError = computed(() => (historyRes.value && !historyRes.value.ok ? historyRes.value.message : ''))

const historyMember = computed<FamilyMember | null>(() => {
  const id = history.value?.member_id || inferMemberId(activeThread.value)
  return members.value.find((member) => member.id === id) || null
})

const threadOptions = computed<{ id: string; role: string; color: string }[]>(() => {
  const options: { id: string; role: string; color: string }[] = []
  const seen = new Set<string>()
  for (const member of members.value) {
    const id = member.thread_id || member.id
    if (seen.has(id)) continue
    seen.add(id)
    options.push({ id, role: member.role, color: member.color || '#D86F45' })
  }
  for (const id of extraThreads.value) {
    if (seen.has(id)) continue
    seen.add(id)
    const matched = members.value.find((member) => member.id === inferMemberId(id))
    options.push({ id, role: matched?.role || '自定义', color: matched?.color || '#B9A88D' })
  }
  if (activeThread.value && !seen.has(activeThread.value)) {
    const matched = members.value.find((member) => member.id === inferMemberId(activeThread.value))
    options.push({ id: activeThread.value, role: matched?.role || '当前会话', color: matched?.color || '#B9A88D' })
  }
  return options
})

const threadMode = computed(() => {
  const messages = history.value?.messages || []
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message && message.role === 'assistant' && message.mode) return message.mode
  }
  return ''
})

/* ---------------- 记忆后端状态（来自 /api/health） ---------------- */

const checkpointer = computed(() => health.value?.memory?.checkpointer || '')
const postgresActive = computed(() => /postgres/i.test(checkpointer.value))
const inMemoryActive = computed(() => !!checkpointer.value && !postgresActive.value)
const longTermActive = computed(() => /postgres/i.test(health.value?.memory?.long_term || ''))

/* ---------------- 交互 ---------------- */

function syncUrl() {
  const query: Record<string, string> = { member: activeMember.value }
  if (activeThread.value && activeThread.value !== defaultThreadFor(activeMember.value)) {
    query.thread = activeThread.value
  }
  router.replace({ query })
}

function selectMember(id: string) {
  if (id === activeMember.value) return
  activeMember.value = id
  syncUrl()
}

function selectThread(id: string) {
  if (!id || id === activeThread.value) return
  if (!threadOptions.value.some((option) => option.id === id)) extraThreads.value.push(id)
  activeThread.value = id
  syncUrl()
}

const customThread = ref('')
const customThreadError = ref('')

function submitCustomThread() {
  const raw = customThread.value.trim()
  if (!raw) {
    customThreadError.value = '请输入要查看的 thread_id。'
    return
  }
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/.test(raw)) {
    customThreadError.value = 'thread_id 只能包含字母、数字、下划线、短横线、点或冒号，长度 1–64。'
    return
  }
  customThreadError.value = ''
  customThread.value = ''
  if (!threadOptions.value.some((option) => option.id === raw)) extraThreads.value.push(raw)
  if (activeThread.value === raw) {
    refreshThread()
    return
  }
  activeThread.value = raw
  syncUrl()
}

async function retryBoot() {
  await refreshBoot()
  if (!bootRes.value?.ok) return
  const routeMember = String(Array.isArray(route.query.member) ? route.query.member[0] || '' : route.query.member || '')
  if (routeMember && members.value.some((member) => member.id === routeMember) && activeMember.value !== routeMember) {
    activeMember.value = routeMember
  }
  const routeThread = sanitizeThread(route.query.thread)
  if (routeThread && activeThread.value !== routeThread) {
    activeThread.value = routeThread
    if (!threadOptions.value.some((option) => option.id === routeThread)) extraThreads.value.push(routeThread)
  }
  await Promise.all([refreshProfile(), refreshThread()])
}
</script>

<template>
  <div class="page memory-page">
    <div class="container">
      <!-- 页头 -->
      <header class="memory-head reveal">
        <div>
          <p class="eyebrow">MEMORY &amp; CONTEXT</p>
          <h1 class="page-title">记得住，<br class="only-wide" />也分得清。</h1>
          <p class="page-lede">
            拾光家用三种记忆接住一次对话：进程内的短期检查点、按 thread_id 保存的完整对话，以及按成员沉淀的长期画像。
            <strong>长记忆不替代完整对话</strong>——画像让新会话更懂你家，完整记录让每一句话都有迹可循。
          </p>
        </div>

        <aside class="memory-head-card reveal" style="--delay: 120ms">
          <div class="memory-head-card__row">
            <span class="memory-head-card__num">01</span>
            <span class="memory-head-card__label">短期会话</span>
            <code>InMemorySaver</code>
          </div>
          <div class="memory-head-card__row">
            <span class="memory-head-card__num">02</span>
            <span class="memory-head-card__label">完整对话</span>
            <code>PostgresSaver</code>
          </div>
          <div class="memory-head-card__row is-accent">
            <span class="memory-head-card__num">03</span>
            <span class="memory-head-card__label">长期画像</span>
            <code>PostgresStore + langmem</code>
          </div>
          <p class="memory-head-card__note">
            <ShieldCheck :size="14" :stroke-width="1.8" aria-hidden="true" />
            画像只带偏好与事实，不替代完整对话。
          </p>
        </aside>
      </header>

      <!-- 三种记忆 -->
      <section class="memory-models" aria-labelledby="memory-models-title">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">THREE LAYERS OF MEMORY</p>
            <h2 id="memory-models-title" class="section-title">三种记忆，各管一段。</h2>
            <p class="section-lede">
              前两种是 checkpointer 的两种后端，按 thread_id 存取完整对话；第三种是跨会话的长期画像，按成员命名空间单独存放。
            </p>
          </div>
        </div>

        <div class="model-grid">
          <article class="model-card model-card--memory reveal">
            <div class="model-top">
              <span class="model-num">01</span>
              <span class="model-kind">Short-term · 进程内</span>
              <span class="model-badge" :class="{ 'is-on': inMemoryActive }">
                {{ inMemoryActive ? '当前启用' : '本地备选' }}
              </span>
            </div>
            <h3>InMemorySaver</h3>
            <p class="model-sub">短期会话 · 进程内 checkpointer</p>
            <p class="model-desc">
              把消息留在 Python 进程的内存里，开发与自动化测试时轻巧方便。服务一旦重启，这段会话就随之消失。
            </p>
            <dl class="model-specs">
              <div>
                <dt>存什么</dt>
                <dd>当前进程中的对话消息</dd>
              </div>
              <div>
                <dt>怎么找</dt>
                <dd>按 <code>thread_id</code> 查找</dd>
              </div>
              <div>
                <dt>边界</dt>
                <dd>重启即失，仅适合本地开发与测试</dd>
              </div>
            </dl>
          </article>

          <article class="model-card model-card--forest reveal" style="--delay: 70ms">
            <div class="model-top">
              <span class="model-num">02</span>
              <span class="model-kind">Persistent · 持久化</span>
              <span class="model-badge" :class="{ 'is-on': postgresActive }">
                {{ postgresActive ? '当前启用' : '可切换' }}
              </span>
            </div>
            <h3>PostgresSaver</h3>
            <p class="model-sub">完整对话 · 按 thread_id 持久化</p>
            <p class="model-desc">
              每条用户消息、助手回答、工具执行轨迹和引用来源，都随 thread_id 存进 Postgres。
              重启不丢，同一 thread 再次对话时会自动带入上下文；不同 thread 彼此隔离。
            </p>
            <dl class="model-specs">
              <div>
                <dt>存什么</dt>
                <dd>完整消息 + 工具轨迹 + 引用来源</dd>
              </div>
              <div>
                <dt>怎么找</dt>
                <dd>按 <code>thread_id</code> 取回完整对话</dd>
              </div>
              <div>
                <dt>边界</dt>
                <dd>同一 thread 才自动带入，不跨 thread 共享</dd>
              </div>
            </dl>
          </article>

          <article class="model-card model-card--gold reveal" style="--delay: 140ms">
            <div class="model-top">
              <span class="model-num">03</span>
              <span class="model-kind">Long-term · 画像</span>
              <span class="model-badge" :class="{ 'is-on': longTermActive }">
                {{ longTermActive ? '当前启用' : '长期记忆' }}
              </span>
            </div>
            <h3>PostgresStore + langmem</h3>
            <p class="model-sub">长期画像 · 按 namespace 存取</p>
            <p class="model-desc">
              从对话中提炼稳定的偏好与重要事实，写进
              <code class="inline-code">("family_profiles", member_id)</code>
              命名空间。只要 member_id 相同，换一个新的 thread 也能被带回。
            </p>
            <dl class="model-specs">
              <div>
                <dt>存什么</dt>
                <dd>提炼后的偏好与重要事实，不是原始对话</dd>
              </div>
              <div>
                <dt>怎么找</dt>
                <dd>按 <code>namespace</code> + <code>member_id</code></dd>
              </div>
              <div>
                <dt>边界</dt>
                <dd>只带画像，不替代完整对话与工具轨迹</dd>
              </div>
            </dl>
          </article>
        </div>

        <div class="health-strip reveal" role="status">
          <span class="health-strip__dot" :class="{ 'is-on': !!health }" aria-hidden="true" />
          <template v-if="health">
            <span class="health-strip__label">当前记忆后端</span>
            <code>checkpointer = {{ health.memory.checkpointer }}</code>
            <code>long_term = {{ health.memory.long_term }}</code>
            <code>mode = {{ health.mode }}</code>
            <code>short_term_ready = {{ health.memory.short_term_ready }}</code>
            <code>long_term_ready = {{ health.memory.long_term_ready }}</code>
          </template>
          <template v-else>
            <span>未读取到记忆后端状态{{ healthMessage ? `：${healthMessage}` : '，当前配置未知。' }}</span>
          </template>
          <span class="health-strip__src">来自 /api/health</span>
        </div>
      </section>

      <!-- 记忆边界 -->
      <section class="boundary-panel reveal" aria-labelledby="boundary-title">
        <div class="boundary-main">
          <p class="eyebrow eyebrow--light">THE BOUNDARY</p>
          <h2 id="boundary-title">长记忆不替代完整对话。</h2>
          <p>
            长期画像只保留提炼后的稳定事实，帮新会话快速认识一位家人；完整的消息、工具轨迹和引用来源仍在
            checkpointer 里，按 thread_id 取回。一个记住“你是谁”，一个记住“我们聊过什么”，两者互补，不互相覆盖。
          </p>
          <p class="boundary-quote">
            <Sparkles :size="15" :stroke-width="1.8" aria-hidden="true" />
            新会话不会清空画像；换 thread 也不会丢掉这位家人的长期记忆。
          </p>
        </div>
        <div class="boundary-compare">
          <div class="compare-col compare-col--gold">
            <span class="compare-tag">长期画像 · PostgresStore</span>
            <h3>记住“你是谁”</h3>
            <ul>
              <li>提炼后的稳定偏好与重要事实</li>
              <li>按 <code>namespace ("family_profiles", member_id)</code> 存取</li>
              <li>跨 thread 复用，新会话也会带着</li>
              <li>不保存完整对话，也不记录每次措辞</li>
            </ul>
          </div>
          <div class="compare-col">
            <span class="compare-tag">完整对话 · Checkpointer</span>
            <h3>记住“我们聊过什么”</h3>
            <ul>
              <li>完整消息、工具执行轨迹与引用来源</li>
              <li>按 <code>thread_id</code> 存取，同一 thread 自动带入</li>
              <li>不同 thread 相互隔离，不自动共享</li>
              <li>PostgresSaver 持久化后，重启仍在</li>
            </ul>
          </div>
        </div>
      </section>

      <!-- 实际数据 -->
      <section class="workspace-section" aria-labelledby="workspace-title">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">MEMORY IN PRACTICE</p>
            <h2 id="workspace-title" class="section-title">看看记忆里，实际存了什么。</h2>
            <p class="section-lede">
              左边是按成员存放的长期画像；右边是按 thread_id 取回的完整对话存档。数据全部来自真实接口，可切换成员与会话查看。
            </p>
          </div>
          <span class="workspace-legend" aria-hidden="true">
            <span><i class="legend-dot legend-dot--gold" />长期画像</span>
            <span><i class="legend-dot legend-dot--forest" />完整对话</span>
          </span>
        </div>

        <div v-if="bootPending && !bootRes" class="memory-boot-loading" role="status">
          <span class="loader-ring" aria-hidden="true" />
          <span>正在整理家里的记忆…</span>
        </div>

        <ErrorNotice
          v-else-if="bootRes && !bootRes.ok"
          title="暂时读不到家庭记忆"
          :message="bootError"
          retry-label="重新连接"
          :retrying="bootPending"
          @retry="retryBoot"
        />

        <div v-else class="memory-workspace">
          <!-- 长期画像 -->
          <article class="panel profile-panel reveal">
            <header class="panel-head">
              <div>
                <p class="eyebrow eyebrow--plain">LONG-TERM PROFILE</p>
                <h3>按成员看长期画像</h3>
              </div>
              <span class="panel-icon panel-icon--gold">
                <Brain :size="19" :stroke-width="1.7" aria-hidden="true" />
              </span>
            </header>

            <div class="member-tabs" role="tablist" aria-label="选择家庭成员查看长期画像">
              <button
                v-for="member in members"
                :key="member.id"
                type="button"
                role="tab"
                class="member-tab"
                :class="{ 'is-active': member.id === activeMember }"
                :aria-selected="member.id === activeMember"
                @click="selectMember(member.id)"
              >
                <MemberAvatar :member="member" size="xs" :solid="member.id === activeMember" />
                <span>{{ member.role }}</span>
              </button>
            </div>

            <div v-if="profilePending" class="panel-skeleton" aria-hidden="true">
              <div class="skeleton" style="height: 72px; border-radius: 18px" />
              <div class="skeleton" style="height: 32px; width: 68%; border-radius: 10px" />
              <div class="skeleton" style="height: 64px; border-radius: 16px" />
              <div class="skeleton" style="height: 64px; border-radius: 16px" />
            </div>

            <ErrorNotice
              v-else-if="profileRes && !profileRes.ok"
              compact
              title="这份画像暂时取不回来"
              :message="profileError"
              retry-label="重新读取"
              :retrying="profilePending"
              @retry="refreshProfile()"
            />

            <template v-else-if="profile">
              <div class="profile-member">
                <MemberAvatar
                  :member="activeMemberInfo || profile.member"
                  size="xl"
                />
                <div class="profile-member__info">
                  <span class="profile-member__role">{{ activeMemberInfo?.role || profile.member.role }} · 长期画像</span>
                  <h4>{{ activeMemberInfo?.name || profile.member.name }}</h4>
                  <p v-if="activeMemberInfo?.tagline">{{ activeMemberInfo.tagline }}</p>
                </div>
              </div>

              <div class="namespace-row">
                <span class="namespace-row__icon"><Database :size="14" :stroke-width="1.8" aria-hidden="true" /></span>
                <span class="namespace-row__label">namespace</span>
                <code class="namespace-row__value">{{ profile.namespace.length ? profile.namespace.join(' / ') : `family_profiles / ${profile.member.id}` }}</code>
                <span class="namespace-row__count">{{ profile.count }} 条</span>
              </div>

              <div class="profile-count-row">
                <span>由 langmem 从对话中提炼，只保留稳定事实</span>
                <span>更新于 {{ formatDateTime(profile.updated_at, '较早') }}</span>
              </div>

              <ol v-if="profile.profile.length" class="profile-list">
                <li v-for="(item, index) in profile.profile" :key="item.memory_id || index" class="profile-item">
                  <span class="profile-item__num">{{ String(index + 1).padStart(2, '0') }}</span>
                  <div class="profile-item__body">
                    <p>{{ item.content }}</p>
                    <small>记录于 {{ formatDateTime(item.created_at || item.updated_at, '较早') }}</small>
                  </div>
                </li>
              </ol>
              <div v-else class="panel-empty">
                <span class="empty-icon"><Brain :size="22" :stroke-width="1.7" aria-hidden="true" /></span>
                <h4>还没有提炼出长期画像</h4>
                <p>和这位家人多聊几次，助手会慢慢记住稳定的偏好与重要事实。</p>
              </div>

              <footer class="panel-foot">
                <p>
                  <Sparkles :size="13" :stroke-width="1.8" aria-hidden="true" />
                  换一个新会话，这些画像仍会按 member_id 被带回。
                </p>
                <NuxtLink
                  :to="{ path: '/assistant', query: { member: profile.member.id } }"
                  class="btn btn--primary btn--sm"
                >
                  去和{{ activeMemberInfo?.role || profile.member.role }}聊聊
                  <ArrowUpRight :size="14" :stroke-width="1.8" aria-hidden="true" />
                </NuxtLink>
              </footer>
            </template>
          </article>

          <!-- 完整对话存档 -->
          <article class="panel transcript-panel reveal" style="--delay: 90ms">
            <header class="panel-head">
              <div>
                <p class="eyebrow eyebrow--plain">CONVERSATION ARCHIVE</p>
                <h3>完整对话，按 thread_id 取回</h3>
              </div>
              <span class="panel-icon">
                <MessagesSquare :size="19" :stroke-width="1.7" aria-hidden="true" />
              </span>
            </header>

            <div class="thread-chips" role="group" aria-label="选择要查看的 thread">
              <button
                v-for="option in threadOptions"
                :key="option.id"
                type="button"
                class="thread-chip"
                :class="{ 'is-active': option.id === activeThread }"
                :aria-pressed="option.id === activeThread"
                :title="`thread_id: ${option.id}`"
                @click="selectThread(option.id)"
              >
                <span class="thread-chip__dot" :style="{ background: option.color }" aria-hidden="true" />
                <span class="thread-chip__role">{{ option.role }}</span>
                <code>{{ shortThreadId(option.id, 18) }}</code>
              </button>
            </div>

            <form class="thread-form" @submit.prevent="submitCustomThread">
              <label class="sr-only" for="custom-thread">输入要查看的 thread_id</label>
              <div class="thread-form__input-wrap">
                <History :size="14" :stroke-width="1.8" class="thread-form__icon" aria-hidden="true" />
                <input
                  id="custom-thread"
                  v-model="customThread"
                  type="text"
                  placeholder="或输入其他 thread_id，例如 dad-m4x2k9"
                  maxlength="64"
                  autocomplete="off"
                  :aria-invalid="!!customThreadError"
                  @input="customThreadError = ''"
                />
              </div>
              <button class="btn btn--outline btn--sm" type="submit">
                <ArrowRight :size="13" :stroke-width="1.9" aria-hidden="true" />
                查看
              </button>
            </form>
            <p v-if="customThreadError" class="thread-form__error" role="alert">
              <AlertCircle :size="13" :stroke-width="1.8" aria-hidden="true" />
              {{ customThreadError }}
            </p>

            <div v-if="historyPending" class="panel-skeleton" aria-hidden="true">
              <div class="skeleton" style="height: 38px; border-radius: 12px" />
              <div class="skeleton" style="height: 58px; width: 78%; border-radius: 16px" />
              <div class="skeleton" style="height: 100px; border-radius: 16px" />
              <div class="skeleton" style="height: 58px; width: 66%; border-radius: 16px" />
            </div>

            <ErrorNotice
              v-else-if="historyRes && !historyRes.ok"
              compact
              title="这段对话暂时取不回来"
              :message="historyError"
              retry-label="重新读取"
              :retrying="historyPending"
              @retry="refreshThread()"
            />

            <template v-else-if="history">
              <div class="thread-meta">
                <div class="thread-meta__id">
                  <span>thread_id</span>
                  <code>{{ activeThread }}</code>
                </div>
                <div class="thread-meta__tags">
                  <span class="tag tag--soft">{{ history.messages.length }} 条消息</span>
                  <span v-if="historyMember" class="tag tag--sage">
                    <MemberAvatar :member="historyMember" size="xs" />
                    {{ historyMember.role }}
                  </span>
                  <span v-if="threadMode === 'scripted'" class="tag tag--gold">离线演示</span>
                </div>
              </div>

              <div v-if="history.messages.length" class="archive-list">
                <ArchiveMessage
                  v-for="(message, index) in history.messages"
                  :key="message.id || `${activeThread}-${index}`"
                  :message="message"
                  :member="historyMember"
                  :index="index"
                />
              </div>

              <div v-else class="panel-empty panel-empty--transcript">
                <span class="empty-icon"><MessageCircle :size="23" :stroke-width="1.7" aria-hidden="true" /></span>
                <h4>这个 thread 还没有对话记录</h4>
                <p>
                  每一段新会话都有自己的 thread_id；同一成员在不同 thread 里仍会共享长期画像。
                  去助手页新建一个会话，再回到这里输入它的 thread_id 就能看到完整记录。
                </p>
                <NuxtLink
                  :to="{ path: '/assistant', query: { member: activeMember, ...(activeThread ? { thread: activeThread } : {}) } }"
                  class="btn btn--outline btn--sm"
                >
                  去开启这段对话
                  <ArrowUpRight :size="14" :stroke-width="1.8" aria-hidden="true" />
                </NuxtLink>
              </div>

              <footer v-if="history.messages.length" class="panel-foot panel-foot--archive">
                <p>
                  <ShieldCheck :size="13" :stroke-width="1.8" aria-hidden="true" />
                  这段对话按 <code>{{ shortThreadId(activeThread, 28) }}</code> 存在 checkpointer 中，不会自动进入其他 thread。
                </p>
                <NuxtLink
                  :to="{ path: '/assistant', query: { member: historyMember?.id || activeMember, thread: activeThread } }"
                  class="btn btn--ghost btn--sm"
                >
                  在助手中继续
                  <ArrowRight :size="14" :stroke-width="1.8" aria-hidden="true" />
                </NuxtLink>
              </footer>
            </template>
          </article>
        </div>
      </section>

      <!-- CTA -->
      <section class="memory-cta reveal" aria-label="去和智能助手聊聊">
        <div class="memory-cta__main">
          <p class="eyebrow">KEEP THE LITTLE THINGS</p>
          <h2>带着画像，去聊一件小事。</h2>
          <p>爸爸的清淡口味、小雨的钢琴课、爷爷奶奶的用药提醒——助手都记得，也会继续认真听你说。</p>
          <div class="memory-cta__avatars" aria-hidden="true">
            <MemberAvatar v-for="member in members" :key="member.id" :member="member" size="sm" />
            <span>{{ members.length }} 位家人的长期画像已收好</span>
          </div>
        </div>
        <div class="memory-cta__actions">
          <NuxtLink
            :to="{ path: '/assistant', query: { member: activeMember } }"
            class="btn btn--primary btn--lg"
          >
            去和{{ activeMemberInfo?.role || '家人' }}聊聊
            <ArrowUpRight :size="17" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
          <NuxtLink to="/library" class="btn btn--outline btn--lg">
            翻翻家庭资料库
            <ArrowRight :size="16" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 页头 ---------- */

.memory-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 312px;
  align-items: end;
  gap: 36px;
  padding-top: 16px;
  margin-bottom: 34px;
}

.page-title {
  margin: 16px 0 0;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(40px, 4.8vw, 62px);
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: -0.02em;
}

.page-lede {
  max-width: 650px;
  margin: 16px 0 0;
  color: var(--muted);
  font-size: 15px;
  line-height: 1.9;
}

.page-lede strong {
  color: var(--forest);
  font-weight: 600;
}

.memory-head-card {
  padding: 16px 18px 14px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: 24px;
  background: linear-gradient(155deg, rgba(255, 252, 246, 0.96), rgba(248, 244, 235, 0.9));
  box-shadow: var(--shadow-card);
}

.memory-head-card__row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1px dashed var(--line);
}

.memory-head-card__row.is-accent {
  border-bottom: 0;
}

.memory-head-card__num {
  flex: none;
  width: 20px;
  color: var(--terracotta);
  font-family: var(--font-serif);
  font-size: 10.5px;
  font-weight: 700;
}

.memory-head-card__label {
  color: var(--forest-deep);
  font-size: 11.5px;
  font-weight: 600;
}

.memory-head-card__row code {
  margin-left: auto;
  padding: 2px 6px;
  border-radius: 6px;
  background: rgba(33, 60, 51, 0.055);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9px;
  white-space: nowrap;
}

.memory-head-card__row.is-accent code {
  background: rgba(231, 177, 95, 0.24);
  color: var(--gold-deep);
}

.memory-head-card__note {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 9px;
  padding-top: 9px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 10.5px;
}

.memory-head-card__note svg {
  color: var(--terracotta);
}

/* ---------- 三种记忆 ---------- */

.model-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.model-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 348px;
  overflow: hidden;
  padding: 22px 22px 19px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 28px;
  box-shadow: var(--shadow-card);
}

.model-card::after {
  content: "";
  position: absolute;
  right: -48px;
  bottom: -62px;
  width: 160px;
  height: 160px;
  border: 1px dashed rgba(33, 60, 51, 0.17);
  border-radius: 50%;
  pointer-events: none;
}

.model-card--memory {
  background: linear-gradient(155deg, rgba(221, 232, 220, 0.92), rgba(255, 252, 246, 0.94));
}

.model-card--forest {
  border-color: rgba(255, 252, 246, 0.08);
  background-color: var(--forest-deep);
  background-image:
    radial-gradient(430px 280px at 100% 0%, rgba(231, 177, 95, 0.22), transparent 70%),
    radial-gradient(320px 260px at 0 100%, rgba(216, 111, 69, 0.2), transparent 72%);
  box-shadow: 0 28px 54px -34px rgba(23, 35, 31, 0.62);
}

.model-card--forest::after {
  border-color: rgba(231, 177, 95, 0.28);
}

.model-card--gold {
  background: linear-gradient(155deg, rgba(250, 238, 217, 0.95), rgba(255, 252, 246, 0.96));
}

.model-top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 7px;
}

.model-num {
  color: var(--terracotta);
  font-family: var(--font-serif);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.model-kind {
  color: var(--muted);
  font-size: 8.5px;
  font-weight: 600;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  white-space: nowrap;
}

.model-badge {
  flex: none;
  margin-left: auto;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(33, 60, 51, 0.07);
  color: var(--muted);
  font-size: 9px;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.model-badge.is-on {
  background: var(--gold);
  color: var(--forest-deep);
}

.model-card--forest .model-num {
  color: var(--gold);
}

.model-card--forest .model-kind {
  color: rgba(255, 252, 246, 0.48);
}

.model-card--forest .model-badge {
  background: rgba(255, 252, 246, 0.1);
  color: rgba(255, 252, 246, 0.62);
}

.model-card--forest .model-badge.is-on {
  background: var(--gold);
  color: var(--forest-deep);
}

.model-card h3 {
  position: relative;
  z-index: 1;
  margin-top: 17px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(22px, 2.2vw, 27px);
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.01em;
}

.model-card--forest h3 {
  color: var(--paper);
}

.model-sub {
  position: relative;
  z-index: 1;
  margin-top: 4px;
  color: var(--terracotta-deep);
  font-size: 11.5px;
  font-weight: 600;
}

.model-card--forest .model-sub {
  color: var(--gold);
}

.model-desc {
  position: relative;
  z-index: 1;
  flex: 1;
  margin: 11px 0 14px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.9;
}

.model-card--forest .model-desc {
  color: rgba(255, 252, 246, 0.7);
}

.inline-code {
  padding: 1px 5px;
  border-radius: 5px;
  background: rgba(33, 60, 51, 0.07);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 10px;
  white-space: nowrap;
}

.model-specs {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
}

.model-card--forest .model-specs {
  border-top-color: rgba(255, 252, 246, 0.15);
}

.model-specs > div {
  display: flex;
  gap: 8px;
  font-size: 11px;
  line-height: 1.65;
}

.model-specs dt {
  flex: none;
  width: 42px;
  color: var(--muted-light);
}

.model-specs dd {
  flex: 1;
  min-width: 0;
  color: #4a5a52;
}

.model-card--forest .model-specs dt {
  color: rgba(255, 252, 246, 0.42);
}

.model-card--forest .model-specs dd {
  color: rgba(255, 252, 246, 0.8);
}

.model-specs code {
  padding: 0 4px;
  border-radius: 5px;
  background: rgba(33, 60, 51, 0.06);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9.5px;
  white-space: nowrap;
}

.model-card--forest .model-specs code {
  background: rgba(255, 252, 246, 0.1);
  color: var(--gold-soft);
}

.health-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 8px;
  margin-top: 12px;
  padding: 9px 13px;
  border: 1px dashed var(--line);
  border-radius: 14px;
  background: rgba(255, 252, 246, 0.55);
  color: var(--muted);
  font-size: 10px;
  line-height: 1.6;
}

.health-strip__dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--muted-light);
}

.health-strip__dot.is-on {
  background: var(--success);
  box-shadow: 0 0 0 3px rgba(63, 110, 89, 0.13);
}

.health-strip__label {
  color: var(--forest);
  font-weight: 600;
}

.health-strip code {
  padding: 1px 6px;
  border-radius: 5px;
  background: rgba(33, 60, 51, 0.055);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9px;
  white-space: nowrap;
}

.health-strip__src {
  margin-left: auto;
  color: var(--muted-light);
  font-size: 9px;
  letter-spacing: 0.04em;
}

/* ---------- 边界 ---------- */

.boundary-panel {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 0.82fr) minmax(0, 1.18fr);
  align-items: center;
  gap: 36px;
  margin-top: 30px;
  overflow: hidden;
  padding: 32px 34px 30px;
  border-radius: var(--radius-xl);
  background-color: var(--forest-deep);
  background-image:
    radial-gradient(560px 360px at 100% 0%, rgba(231, 177, 95, 0.22), transparent 70%),
    radial-gradient(420px 300px at 0 100%, rgba(216, 111, 69, 0.2), transparent 74%);
  color: rgba(255, 252, 246, 0.7);
  box-shadow: 0 30px 62px -38px rgba(23, 35, 31, 0.62);
}

.boundary-panel::before {
  content: "";
  position: absolute;
  top: -84px;
  right: -46px;
  width: 230px;
  height: 230px;
  border: 1px dashed rgba(231, 177, 95, 0.24);
  border-radius: 50%;
  pointer-events: none;
}

.boundary-main {
  position: relative;
  z-index: 1;
}

.boundary-main h2 {
  margin: 13px 0 11px;
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: clamp(28px, 3vw, 38px);
  font-weight: 600;
  line-height: 1.35;
  letter-spacing: -0.01em;
}

.boundary-main > p:not(.eyebrow) {
  color: rgba(255, 252, 246, 0.66);
  font-size: 12.5px;
  line-height: 1.95;
}

.boundary-quote {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 13px;
  padding: 9px 11px;
  border-radius: 12px;
  background: rgba(231, 177, 95, 0.12);
  color: #f2dcb6 !important;
  font-size: 11px !important;
  line-height: 1.7 !important;
}

.boundary-quote svg {
  flex: none;
  margin-top: 2px;
  color: var(--gold);
}

.boundary-compare {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 11px;
}

.compare-col {
  min-width: 0;
  padding: 16px 15px 14px;
  border: 1px solid rgba(255, 252, 246, 0.12);
  border-radius: 20px;
  background: rgba(255, 252, 246, 0.06);
}

.compare-col--gold {
  border-color: rgba(231, 177, 95, 0.3);
  background: rgba(231, 177, 95, 0.08);
}

.compare-tag {
  color: var(--gold);
  font-size: 8.5px;
  font-weight: 600;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}

.compare-col h3 {
  margin: 6px 0 8px;
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: 18px;
  font-weight: 600;
  line-height: 1.45;
}

.compare-col ul {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.compare-col li {
  position: relative;
  padding-left: 12px;
  color: rgba(255, 252, 246, 0.72);
  font-size: 11px;
  line-height: 1.7;
}

.compare-col li::before {
  content: "";
  position: absolute;
  top: 7px;
  left: 0;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--gold);
}

.compare-col code {
  padding: 0 3px;
  border-radius: 4px;
  background: rgba(255, 252, 246, 0.1);
  color: var(--gold-soft);
  font-family: var(--font-mono);
  font-size: 9.5px;
  word-break: break-word;
}

/* ---------- 数据区 ---------- */

.workspace-section {
  margin-top: 68px;
}

.workspace-legend {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 14px;
  color: var(--muted);
  font-size: 10.5px;
  white-space: nowrap;
}

.workspace-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.legend-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.legend-dot--gold {
  background: var(--gold);
}

.legend-dot--forest {
  background: var(--forest);
}

.memory-boot-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 42px 24px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-lg);
  background: rgba(255, 252, 246, 0.55);
  color: var(--muted);
  font-size: 13px;
}

.memory-workspace {
  display: grid;
  grid-template-columns: minmax(0, 0.88fr) minmax(0, 1.12fr);
  align-items: start;
  gap: 16px;
}

.panel {
  min-width: 0;
  padding: 21px 21px 17px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 28px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.panel-head h3 {
  margin-top: 4px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 23px;
  font-weight: 700;
  line-height: 1.35;
}

.panel-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: var(--sage);
  color: var(--forest);
}

.panel-icon--gold {
  background: rgba(231, 177, 95, 0.28);
  color: var(--gold-deep);
}

.member-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 13px;
  padding-bottom: 13px;
  border-bottom: 1px dashed var(--line);
}

.member-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px 4px 4px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(247, 242, 232, 0.5);
  color: var(--forest);
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.5;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    color 0.22s ease,
    border-color 0.22s ease,
    transform 0.22s var(--ease-out);
}

.member-tab:hover {
  border-color: var(--line-strong);
  background: var(--paper);
  transform: translateY(-1px);
}

.member-tab.is-active {
  border-color: var(--forest);
  background: var(--forest);
  color: var(--paper);
  font-weight: 600;
}

.panel-skeleton {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 0 8px;
}

.profile-member {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  padding: 13px 14px;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: rgba(247, 242, 232, 0.6);
}

.profile-member__info {
  min-width: 0;
}

.profile-member__role {
  color: var(--terracotta-deep);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.profile-member__info h4 {
  margin: 2px 0 2px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 22px;
  font-weight: 700;
  line-height: 1.3;
}

.profile-member__info p {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.65;
}

.namespace-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 11px;
  padding: 7px 9px;
  border-radius: 11px;
  background: rgba(33, 60, 51, 0.045);
  min-width: 0;
}

.namespace-row__icon {
  display: inline-flex;
  color: var(--gold-deep);
}

.namespace-row__label {
  flex: none;
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.05em;
}

.namespace-row__value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.namespace-row__count {
  flex: none;
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(231, 177, 95, 0.26);
  color: var(--gold-deep);
  font-size: 9px;
  font-weight: 600;
}

.profile-count-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 10px;
  margin-top: 9px;
  color: var(--muted-light);
  font-size: 9.5px;
}

.profile-list {
  margin-top: 6px;
}

.profile-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 0;
  border-bottom: 1px dashed var(--line);
}

.profile-item:last-child {
  border-bottom: 0;
}

.profile-item__num {
  flex: none;
  padding-top: 2px;
  color: var(--terracotta);
  font-family: var(--font-serif);
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.profile-item__body {
  min-width: 0;
}

.profile-item__body p {
  color: #33443c;
  font-size: 13.5px;
  line-height: 1.85;
}

.profile-item__body small {
  display: block;
  margin-top: 5px;
  color: var(--muted-light);
  font-size: 9.5px;
}

.panel-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 26px 12px 22px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.8;
  text-align: center;
}

.panel-empty .empty-icon {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background: var(--sage);
  color: var(--forest);
}

.panel-empty h4 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 18px;
  font-weight: 700;
}

.panel-empty p {
  max-width: 360px;
}

.panel-empty .btn {
  margin-top: 8px;
}

.panel-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 9px;
  margin-top: 10px;
  padding-top: 12px;
  border-top: 1px dashed var(--line);
}

.panel-foot p {
  display: flex;
  flex: 1;
  align-items: flex-start;
  gap: 5px;
  min-width: 160px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.7;
}

.panel-foot p svg {
  flex: none;
  margin-top: 2px;
  color: var(--gold-deep);
}

.panel-foot p code {
  padding: 0 3px;
  border-radius: 4px;
  background: rgba(33, 60, 51, 0.055);
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9px;
}

/* ---------- 对话存档 ---------- */

.thread-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 13px;
}

.thread-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(247, 242, 232, 0.52);
  color: var(--forest);
  font-size: 10.5px;
  font-weight: 500;
  line-height: 1.6;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    color 0.22s ease,
    border-color 0.22s ease;
}

.thread-chip:hover {
  border-color: var(--line-strong);
  background: var(--paper);
}

.thread-chip.is-active {
  border-color: var(--forest);
  background: var(--forest);
  color: var(--paper);
}

.thread-chip__dot {
  flex: none;
  width: 5px;
  height: 5px;
  border-radius: 50%;
}

.thread-chip__role {
  white-space: nowrap;
}

.thread-chip code {
  max-width: 106px;
  overflow: hidden;
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 8.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-chip.is-active code {
  color: var(--gold-soft);
}

.thread-form {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}

.thread-form__input-wrap {
  position: relative;
  flex: 1;
  min-width: 0;
}

.thread-form__icon {
  position: absolute;
  top: 50%;
  left: 10px;
  color: var(--muted-light);
  transform: translateY(-50%);
  pointer-events: none;
}

.thread-form input {
  width: 100%;
  height: 34px;
  padding: 0 10px 0 29px;
  border: 1px solid var(--line);
  border-radius: 11px;
  outline: none;
  background: rgba(247, 242, 232, 0.45);
  color: var(--forest-deep);
  font-family: var(--font-mono);
  font-size: 10px;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background-color 0.2s ease;
}

.thread-form input::placeholder {
  color: var(--muted-light);
  font-family: var(--font-sans);
  font-size: 10.5px;
}

.thread-form input:focus {
  border-color: var(--terracotta);
  background: var(--paper);
  box-shadow: 0 0 0 3px rgba(216, 111, 69, 0.1);
}

.thread-form .btn {
  flex: none;
  height: 34px;
  padding: 0 11px;
  border-radius: 11px;
  font-size: 10.5px;
}

.thread-form__error {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 6px;
  color: var(--terracotta-deep);
  font-size: 10.5px;
}

.thread-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 7px;
  margin-top: 11px;
  padding: 8px 10px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  background: rgba(247, 242, 232, 0.48);
}

.thread-meta__id {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.thread-meta__id span {
  flex: none;
  color: var(--muted-light);
  font-size: 8.5px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.thread-meta__id code {
  overflow: hidden;
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-meta__tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.thread-meta__tags .tag {
  font-size: 9.5px;
  padding: 2px 8px;
}

.thread-meta__tags .tag svg {
  display: inline-block;
}

.archive-list {
  margin-top: 3px;
}

/* CTA */

.memory-cta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
  margin-top: 40px;
  padding: 28px 32px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(460px 280px at 100% 0%, rgba(231, 177, 95, 0.34), transparent 68%),
    linear-gradient(135deg, rgba(255, 252, 246, 0.96), rgba(238, 243, 233, 0.92));
  box-shadow: var(--shadow-card);
}

.memory-cta__main {
  min-width: 0;
}

.memory-cta h2 {
  margin: 9px 0 6px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(25px, 2.8vw, 34px);
  font-weight: 700;
  line-height: 1.4;
  letter-spacing: -0.01em;
}

.memory-cta p:not(.eyebrow) {
  max-width: 560px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.9;
}

.memory-cta__avatars {
  display: flex;
  align-items: center;
  gap: 0;
  margin-top: 13px;
  color: var(--muted);
  font-size: 10.5px;
}

.memory-cta__avatars :deep(.member-avatar) {
  margin-right: -7px;
  box-shadow: 0 0 0 2px var(--paper);
}

.memory-cta__avatars > span {
  margin-left: 16px;
}

.memory-cta__actions {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  gap: 9px;
}

/* ---------- 响应式 ---------- */

@media (max-width: 1120px) {
  .memory-head {
    grid-template-columns: minmax(0, 1fr) 286px;
    gap: 26px;
  }

  .model-grid {
    grid-template-columns: 1fr;
  }

  .model-card {
    min-height: 0;
  }

  .model-card h3 {
    font-size: 25px;
  }

  .boundary-panel {
    grid-template-columns: 1fr;
    gap: 22px;
  }

  .boundary-main > p:not(.eyebrow) {
    max-width: 720px;
  }
}

@media (max-width: 980px) {
  .memory-head {
    grid-template-columns: 1fr;
    gap: 18px;
    margin-bottom: 28px;
  }

  .memory-head-card {
    max-width: 480px;
  }

  .memory-workspace {
    grid-template-columns: 1fr;
  }

  .memory-cta {
    align-items: flex-start;
    flex-direction: column;
    gap: 18px;
  }
}

@media (max-width: 700px) {
  .memory-head {
    padding-top: 8px;
  }

  .page-title {
    font-size: clamp(34px, 10vw, 44px);
    margin-top: 12px;
  }

  .page-lede {
    font-size: 14px;
    margin-top: 12px;
  }

  .memory-head-card {
    padding: 12px 14px 11px;
    border-radius: 20px;
  }

  .memory-head-card__row {
    flex-wrap: wrap;
    gap: 4px 7px;
  }

  .memory-head-card__row code {
    margin-left: 0;
    width: fit-content;
  }

  .model-grid {
    gap: 11px;
  }

  .model-card {
    padding: 18px 17px 16px;
    border-radius: 24px;
  }

  .model-top {
    flex-wrap: wrap;
  }

  .health-strip {
    align-items: flex-start;
  }

  .health-strip__src {
    margin-left: 0;
    width: 100%;
  }

  .boundary-panel {
    padding: 24px 18px 20px;
    border-radius: 26px;
    margin-top: 22px;
  }

  .boundary-main h2 {
    font-size: 27px;
  }

  .boundary-compare {
    grid-template-columns: 1fr;
  }

  .workspace-section {
    margin-top: 48px;
  }

  .workspace-legend {
    display: none;
  }

  .panel {
    padding: 17px 14px 13px;
    border-radius: 24px;
  }

  .panel-head h3 {
    font-size: 20px;
  }

  .profile-member {
    padding: 11px 12px;
  }

  .profile-member__info h4 {
    font-size: 20px;
  }

  .thread-chip code {
    max-width: 84px;
  }

  .memory-cta {
    margin-top: 28px;
    padding: 22px 18px;
    border-radius: 24px;
  }

  .memory-cta__actions {
    width: 100%;
  }

  .memory-cta__actions .btn {
    flex: 1 1 auto;
    padding-inline: 14px;
    font-size: 13px;
  }

  .panel-foot .btn {
    width: 100%;
  }
}

@media (max-width: 400px) {
  .member-tab {
    padding-right: 7px;
    font-size: 10.5px;
  }

  .thread-form {
    align-items: stretch;
    flex-direction: column;
  }

  .thread-form .btn {
    width: 100%;
  }

  .memory-cta__actions {
    flex-direction: column;
  }

  .memory-cta__actions .btn {
    width: 100%;
  }
}
</style>
