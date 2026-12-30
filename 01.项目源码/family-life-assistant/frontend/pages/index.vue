<script setup lang="ts">
import { computed } from 'vue'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Brain,
  Check,
  Clock3,
  Layers,
  Quote,
  ReceiptText,
  Users
} from 'lucide-vue-next'
import type { FamilyMember, HealthResponse, HomeResponse } from '~/types/api'
import { useFamilyApi } from '~/composables/useFamilyApi'
import { toResult } from '~/utils/api'
import { formatDateTime, formatMoney, staggerDelay } from '~/utils/format'

useSeoMeta({
  title: '家庭首页',
  description:
    '拾光家 · 张先生一家的家庭生活小助手。今天的小事、家人、待缴账单和家庭记忆，都收在这里。'
})

const api = useFamilyApi()

// 首页数据与健康状态并行加载，互不阻塞：健康检查失败不影响首页内容
const {
  data: homeRes,
  pending: homePending,
  refresh: refreshHome
} = await useAsyncData('home-data', () => toResult(() => api.home()))

const {
  data: healthRes,
  pending: healthPending,
  refresh: refreshHealth
} = await useAsyncData('home-health', () => toResult(() => api.health()))

const home = computed<HomeResponse | null>(() => (homeRes.value?.ok ? homeRes.value.data : null))
const health = computed<HealthResponse | null>(() => (healthRes.value?.ok ? healthRes.value.data : null))
const homeError = computed(() => (homeRes.value && !homeRes.value.ok ? homeRes.value.message : ''))
const healthError = computed(() => (healthRes.value && !healthRes.value.ok ? healthRes.value.message : ''))

const members = computed<FamilyMember[]>(() => home.value?.members || [])
const schedule = computed(() => home.value?.today_schedule || [])
const upcoming = computed(() => home.value?.upcoming || [])
const quickPrompts = computed(() => home.value?.quick_prompts || [])
const recentNotes = computed(() => home.value?.recent_notes || [])

const memberMap = computed<Record<string, FamilyMember>>(() =>
  Object.fromEntries(members.value.map((member) => [member.id, member]))
)

const todoCount = computed(() => schedule.value.filter((item) => item.status !== 'done').length)
const doneCount = computed(() => schedule.value.filter((item) => item.status === 'done').length)

const statDefs = [
  { key: 'members' as const, label: '家庭成员', unit: '位', icon: Users },
  { key: 'chunks' as const, label: '资料片段', unit: '段', icon: Layers },
  { key: 'sections' as const, label: '知识小节', unit: '节', icon: BookOpen },
  { key: 'memories' as const, label: '长期记忆', unit: '条', icon: Brain }
]

const healthState = computed<'online' | 'degraded' | 'pending' | 'down'>(() => {
  if (health.value) return health.value.status === 'ok' ? 'online' : 'degraded'
  if (healthPending.value && !healthRes.value) return 'pending'
  return 'down'
})

const healthLabel = computed(() => {
  if (healthState.value === 'online') return '服务在线'
  if (healthState.value === 'degraded') return '服务已连接'
  if (healthState.value === 'pending') return '正在确认服务'
  return '服务状态未知'
})

const healthModeLabel = computed(() => {
  if (!health.value) return ''
  return health.value.mode === 'scripted' ? '离线演示模式' : '在线大模型'
})

const healthDetail = computed(() => {
  if (health.value) {
    return `拾光家 v${health.value.version} · 数据库 ${health.value.database?.kind || '—'} · 模型 ${health.value.model || '—'}`
  }
  return healthError.value || '健康检查暂不可用'
})

async function retryAll() {
  await Promise.all([refreshHome(), refreshHealth()])
}

function memberFor(id: string, fallbackRole?: string): FamilyMember {
  return (
    memberMap.value[id] || {
      id,
      role: fallbackRole || '家人',
      name: fallbackRole || '家人',
      avatar: (fallbackRole || '家').slice(0, 1),
      color: '#D86F45'
    }
  )
}
</script>

<template>
  <div class="page home-page">
    <!-- Hero -->
    <section class="container hero">
      <div class="hero-copy reveal">
        <p class="eyebrow">FAMILY LIFE, SIMPLIFIED</p>
        <h1 class="hero-title">
          家里的每件小事，<br />
          <span class="hero-title__mark">都值得被好好记住。</span>
        </h1>
        <p class="hero-lede">
          资料、日程、账单和偏好，收进一个会记事、会查资料、也会帮你办事的家庭小助手。
        </p>

        <div class="hero-actions">
          <NuxtLink to="/assistant" class="btn btn--primary btn--lg">
            问问家庭助手
            <ArrowUpRight :size="17" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
          <NuxtLink to="/library" class="btn btn--outline btn--lg">
            <BookOpen :size="17" :stroke-width="1.8" aria-hidden="true" />
            翻翻家庭资料库
          </NuxtLink>
        </div>

        <div class="hero-meta">
          <span class="health-badge" :class="`is-${healthState}`" :title="healthDetail">
            <span class="health-dot" aria-hidden="true" />
            <span class="health-label">{{ healthLabel }}</span>
            <template v-if="health">
              <span class="health-divider" aria-hidden="true" />
              <span class="health-mode">{{ healthModeLabel }}</span>
            </template>
          </span>
          <span class="hero-family">
            <span v-if="members.length" class="hero-avatars" aria-hidden="true">
              <MemberAvatar v-for="m in members.slice(0, 4)" :key="m.id" :member="m" size="xs" />
            </span>
            <span>{{ home?.family_name || '张先生一家' }} · {{ home?.stats?.members ?? '—' }} 位成员</span>
          </span>
        </div>
      </div>

      <div class="hero-art reveal" style="--delay: 140ms">
        <HeroIllustration />

        <div v-if="home" class="hero-weather">
          <span class="hero-weather__tape" aria-hidden="true" />
          <div class="hero-weather__top">
            <span class="hero-weather__icon">
              <ApiIcon :name="home.today_weather.icon" :size="20" />
            </span>
            <div class="hero-weather__place">
              <span class="hero-weather__city">{{ home.today_weather.city }} · 今日</span>
              <span class="hero-weather__cond">{{ home.today_weather.condition }}</span>
            </div>
            <span class="hero-weather__temp">
              <strong>{{ home.today_weather.temp_high }}°</strong>
              <small>{{ home.today_weather.temp_low }}°</small>
            </span>
          </div>
          <p class="hero-weather__advice">{{ home.today_weather.advice }}</p>
        </div>
        <div v-else-if="homePending" class="hero-weather hero-weather--loading" aria-hidden="true">
          <div class="skeleton" style="width: 38px; height: 38px; border-radius: 50%" />
          <div style="flex: 1">
            <div class="skeleton" style="width: 55%; height: 12px; margin-bottom: 8px" />
            <div class="skeleton" style="width: 38%; height: 10px" />
          </div>
        </div>

        <p class="hero-art__caption">拾光里 3 号楼 502 · 今天也要好好过</p>
      </div>
    </section>

    <!-- 家庭数据 -->
    <section v-if="homeRes?.ok && home" class="container home-stats" aria-label="家庭数据一览">
      <div class="stats-ledger reveal" style="--delay: 200ms">
        <div class="stats-intro">
          <p class="eyebrow">FAMILY LEDGER</p>
          <p>一个家的日常，<br />都收在这里。</p>
        </div>
        <dl class="stats-list">
          <div v-for="stat in statDefs" :key="stat.key" class="stat-item">
            <dt>
              <component :is="stat.icon" :size="14" :stroke-width="1.8" aria-hidden="true" />
              {{ stat.label }}
            </dt>
            <dd>
              <span class="stat-value">{{ home.stats[stat.key] ?? '—' }}</span>
              <span class="stat-unit">{{ stat.unit }}</span>
            </dd>
          </div>
        </dl>
        <NuxtLink
          to="/assistant"
          class="stats-bills"
          :title="`${home.stats.bills_due_soon} 笔账单临近，去问问助手`"
        >
          <span class="stats-bills__icon">
            <ReceiptText :size="17" :stroke-width="1.8" aria-hidden="true" />
          </span>
          <span class="stats-bills__text">
            <span><strong>{{ home.stats.bills_due_soon }}</strong> 笔账单临近</span>
            <small>提前看一眼，心里有数</small>
          </span>
          <ArrowUpRight :size="16" :stroke-width="1.8" aria-hidden="true" />
        </NuxtLink>
      </div>
    </section>

    <div v-if="homePending && !homeRes" class="container home-state">
      <div class="home-state__card" role="status">
        <span class="loader-ring" aria-hidden="true" />
        <span>正在打开家里的记事本…</span>
      </div>
    </div>

    <div v-else-if="homeRes && !homeRes.ok" class="container home-state">
      <ErrorNotice
        title="家里的记事本暂时打不开"
        :message="homeError"
        retry-label="重新打开"
        :retrying="homePending"
        @retry="retryAll"
      />
    </div>

    <template v-else-if="home">
      <!-- 家庭成员 -->
      <section class="container home-section home-members">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">THE FAMILY</p>
            <h2 class="section-title">一家五口，<br class="only-wide" />各有各的小习惯。</h2>
            <p class="section-lede">点开任意一位家人，助手会带着 TA 的长期画像来聊天。</p>
          </div>
          <NuxtLink to="/memory" class="text-link">
            看看家庭记忆
            <ArrowRight :size="15" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
        </div>

        <div v-if="members.length" class="member-grid">
          <NuxtLink
            v-for="(member, index) in members"
            :key="member.id"
            :to="{ path: '/assistant', query: { member: member.id } }"
            class="member-card lift-card reveal"
            :style="{ '--member-color': member.color || '#D86F45', '--delay': staggerDelay(index, 60) }"
          >
            <div class="member-card__top">
              <MemberAvatar :member="member" size="lg" />
              <span class="member-card__role">{{ member.role }}</span>
            </div>
            <h3 class="member-card__name">{{ member.name }}</h3>
            <p class="member-card__tagline">{{ member.tagline || '这个家的日常，也有 TA 的一份。' }}</p>
            <span class="member-card__action">
              和{{ member.role }}聊聊
              <ArrowUpRight :size="14" :stroke-width="1.8" aria-hidden="true" />
            </span>
          </NuxtLink>
        </div>
        <div v-else class="empty-card">成员名单还在路上，稍后再来看看。</div>
      </section>

      <!-- 今日安排 & 待缴费 -->
      <section class="container home-section home-today">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">TODAY · {{ home.date_label }}</p>
            <h2 class="section-title">{{ home.greeting }}</h2>
            <p class="section-lede">
              今天有 {{ todoCount }} 件小事等着，也有 {{ doneCount }} 件已经安顿好了。
            </p>
          </div>
          <NuxtLink to="/assistant" class="text-link">
            让助手帮着安排
            <ArrowRight :size="15" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
        </div>

        <div class="today-grid">
          <article class="card schedule-card reveal">
            <header class="card-head">
              <div class="card-title-group">
                <span class="card-icon"><Clock3 :size="18" :stroke-width="1.8" aria-hidden="true" /></span>
                <h3 class="card-title">今日安排</h3>
              </div>
              <span class="card-count">{{ schedule.length }} 件</span>
            </header>

            <ol v-if="schedule.length" class="schedule-list">
              <li
                v-for="(item, index) in schedule"
                :key="`${item.time}-${item.title}-${index}`"
                class="schedule-item"
                :class="{ 'is-done': item.status === 'done' }"
              >
                <time class="schedule-time" :datetime="item.time">{{ item.time }}</time>
                <span class="schedule-rail" aria-hidden="true">
                  <span class="schedule-dot">
                    <Check v-if="item.status === 'done'" :size="10" :stroke-width="3" />
                  </span>
                </span>
                <div class="schedule-main">
                  <p class="schedule-title">{{ item.title }}</p>
                  <div class="schedule-meta">
                    <span class="tag tag--soft">{{ item.tag }}</span>
                    <span v-if="memberMap[item.member_id]" class="schedule-member">
                      <MemberAvatar :member="memberMap[item.member_id]" size="xs" />
                      {{ memberMap[item.member_id].role }}
                    </span>
                  </div>
                </div>
                <span class="schedule-state" :class="item.status === 'done' ? 'is-done' : 'is-todo'">
                  {{ item.status === 'done' ? '已完成' : '待办' }}
                </span>
              </li>
            </ol>
            <div v-else class="empty-inline">今天没有特别的安排，慢慢来。</div>
          </article>

          <article class="card upcoming-card reveal" style="--delay: 90ms">
            <header class="card-head">
              <div class="card-title-group">
                <span class="card-icon card-icon--gold">
                  <ReceiptText :size="18" :stroke-width="1.8" aria-hidden="true" />
                </span>
                <h3 class="card-title">待缴费与日程</h3>
              </div>
              <span class="card-count">{{ upcoming.length }} 项</span>
            </header>

            <ul v-if="upcoming.length" class="upcoming-list">
              <li
                v-for="item in upcoming"
                :key="`${item.date}-${item.title}`"
                class="upcoming-item"
                :class="{ 'is-soon': item.urgency === 'soon' }"
              >
                <div class="upcoming-date">
                  <strong>{{ item.date_label }}</strong>
                  <span>
                    {{ item.days_left > 0 ? `${item.days_left} 天后` : item.days_left === 0 ? '今天截止' : '已过期' }}
                  </span>
                </div>
                <div class="upcoming-main">
                  <p class="upcoming-title">{{ item.title }}</p>
                  <div class="upcoming-meta">
                    <span class="tag" :class="item.urgency === 'soon' ? 'tag--terracotta' : 'tag--sage'">
                      {{ item.tag }}
                    </span>
                    <span v-if="item.urgency === 'soon'" class="upcoming-urgent">临近截止</span>
                  </div>
                </div>
                <span v-if="item.amount !== undefined && item.amount !== null" class="upcoming-amount">
                  {{ formatMoney(item.amount) }}
                </span>
              </li>
            </ul>
            <div v-else class="empty-inline">近期没有待缴账单，安心。</div>
          </article>
        </div>
      </section>

      <!-- 快捷提问 -->
      <section v-if="quickPrompts.length" class="container home-section home-quick">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">ASK ANYTHING</p>
            <h2 class="section-title">家里的事，问一句就好。</h2>
            <p class="section-lede">
              不用组织措辞。点一个问题，助手会查资料、调工具，再带着出处回答你。
            </p>
          </div>
          <NuxtLink to="/assistant" class="text-link">
            打开智能助手
            <ArrowRight :size="15" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
        </div>

        <div class="prompt-grid">
          <NuxtLink
            v-for="(item, index) in quickPrompts"
            :key="item.label"
            :to="{ path: '/assistant', query: { prompt: item.prompt, member: item.member_id } }"
            class="prompt-card lift-card reveal"
            :style="{
              '--member-color': memberMap[item.member_id]?.color || '#D86F45',
              '--delay': staggerDelay(index, 60)
            }"
          >
            <div class="prompt-card__top">
              <span class="prompt-card__icon"><ApiIcon :name="item.icon" :size="22" /></span>
              <span class="prompt-card__hint">{{ item.hint }}</span>
              <span class="prompt-card__arrow" aria-hidden="true">
                <ArrowUpRight :size="16" :stroke-width="1.8" />
              </span>
            </div>
            <h3 class="prompt-card__title">{{ item.label }}</h3>
            <p class="prompt-card__prompt">“{{ item.prompt }}”</p>
            <div class="prompt-card__foot">
              <span class="prompt-card__who">
                <MemberAvatar v-if="memberMap[item.member_id]" :member="memberMap[item.member_id]" size="xs" />
                去问{{ memberMap[item.member_id]?.role || '助手' }}
              </span>
              <span class="prompt-card__go">
                直接提问
                <ArrowRight :size="12" :stroke-width="1.9" aria-hidden="true" />
              </span>
            </div>
          </NuxtLink>
        </div>
      </section>

      <!-- 最近家庭画像 -->
      <section class="container home-section home-notes">
        <div class="section-head reveal">
          <div>
            <p class="eyebrow">FAMILY MEMORY</p>
            <h2 class="section-title">最近，家里记住了这些。</h2>
            <p class="section-lede">
              长期画像只记稳定的偏好与重要事实，让下一次对话更懂你家。
            </p>
          </div>
          <NuxtLink to="/memory" class="text-link">
            打开记忆中心
            <ArrowRight :size="15" :stroke-width="1.8" aria-hidden="true" />
          </NuxtLink>
        </div>

        <div class="notes-grid">
          <div class="notes-list">
            <template v-if="recentNotes.length">
              <article
                v-for="(note, index) in recentNotes"
                :key="`${note.member_id}-${index}`"
                class="note-card reveal"
                :style="{ '--delay': staggerDelay(index, 60) }"
              >
                <Quote :size="22" :stroke-width="1.6" class="note-card__quote" aria-hidden="true" />
                <p class="note-card__content">{{ note.content }}</p>
                <footer class="note-card__foot">
                  <span class="note-card__who">
                    <MemberAvatar :member="memberFor(note.member_id, note.role)" size="sm" />
                    <span>
                      <strong>{{ note.role }}</strong>
                      <small>长期画像 · {{ formatDateTime(note.updated_at, '已记录') }}</small>
                    </span>
                  </span>
                  <NuxtLink
                    :to="{ path: '/assistant', query: { member: note.member_id } }"
                    class="note-card__link"
                    :aria-label="`和${note.role}聊聊`"
                  >
                    <ArrowUpRight :size="15" :stroke-width="1.8" aria-hidden="true" />
                  </NuxtLink>
                </footer>
              </article>
            </template>
            <div v-else class="empty-card">
              还没有记下新的家庭画像。去和助手聊聊，它会慢慢记住你家的习惯。
            </div>
          </div>

          <aside class="memory-aside reveal" style="--delay: 140ms">
            <p class="eyebrow eyebrow--light">LONG-TERM MEMORY</p>
            <p class="memory-aside__number">
              {{ home.stats.memories }}
              <span>条长期画像</span>
            </p>
            <h3 class="memory-aside__title">被记住的，<br />都是要紧的小事。</h3>
            <p class="memory-aside__text">
              画像只保留稳定的偏好与重要事实；完整的对话仍在 thread 记录里。
              <strong>长记忆不替代完整对话</strong>，两者互补，才让每一次对话更懂你家。
            </p>
            <NuxtLink to="/memory" class="btn btn--gold">
              走进记忆中心
              <ArrowUpRight :size="16" :stroke-width="1.8" aria-hidden="true" />
            </NuxtLink>
          </aside>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
/* ---------- Hero ---------- */

.hero {
  display: grid;
  grid-template-columns: minmax(0, 1.04fr) minmax(0, 0.96fr);
  align-items: center;
  gap: 24px;
  padding-top: 24px;
  padding-bottom: 6px;
}

.hero-copy {
  padding: 18px 0;
}

.hero-title {
  margin: 22px 0 0;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(42px, 5.1vw, 70px);
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: -0.022em;
}

.hero-title__mark {
  position: relative;
  z-index: 0;
  display: inline-block;
  isolation: isolate;
}

.hero-title__mark::after {
  content: "";
  position: absolute;
  right: -2px;
  bottom: 5px;
  left: 2px;
  z-index: -1;
  height: 13px;
  border-radius: 999px;
  background: linear-gradient(90deg, rgba(231, 177, 95, 0.72), rgba(231, 177, 95, 0.24));
  transform: rotate(-1.2deg);
}

.hero-lede {
  max-width: 488px;
  margin: 22px 0 0;
  color: var(--muted);
  font-size: 16.5px;
  line-height: 1.9;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 30px;
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 20px;
  margin-top: 30px;
}

.health-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: 999px;
  background: rgba(255, 252, 246, 0.68);
  color: var(--forest);
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.6;
}

.health-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 3px rgba(63, 110, 89, 0.14);
}

.health-badge.is-online .health-dot {
  animation: softPulse 2.8s ease-in-out infinite;
}

.health-badge.is-down .health-dot {
  background: var(--terracotta);
  box-shadow: 0 0 0 3px rgba(216, 111, 69, 0.15);
}

.health-badge.is-degraded .health-dot {
  background: var(--gold);
  box-shadow: 0 0 0 3px rgba(231, 177, 95, 0.2);
}

.health-badge.is-pending .health-dot {
  background: var(--gold);
  box-shadow: 0 0 0 3px rgba(231, 177, 95, 0.2);
}

.health-label {
  font-weight: 600;
}

.health-divider {
  width: 1px;
  height: 10px;
  background: var(--line-strong);
}

.health-mode {
  color: var(--terracotta-deep);
  font-weight: 600;
}

.hero-family {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-size: 12px;
}

.hero-avatars {
  display: inline-flex;
  align-items: center;
  padding-left: 6px;
}

.hero-avatars :deep(.member-avatar) {
  margin-left: -7px;
  box-shadow:
    0 0 0 2px var(--cream),
    inset 0 0 0 1px color-mix(in srgb, var(--member-color) 32%, transparent);
}

.hero-art {
  position: relative;
  min-width: 0;
  padding-top: 8px;
}

.hero-weather {
  position: absolute;
  top: 2px;
  left: 0;
  z-index: 2;
  width: 240px;
  padding: 15px 16px 12px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: 20px;
  background: rgba(255, 252, 246, 0.96);
  box-shadow: 0 24px 48px -26px rgba(33, 60, 51, 0.48);
}

.hero-weather__tape {
  position: absolute;
  top: -8px;
  left: 28px;
  width: 48px;
  height: 16px;
  border-radius: 3px;
  background: rgba(231, 177, 95, 0.6);
  transform: rotate(-3deg);
}

.hero-weather__top {
  display: flex;
  align-items: center;
  gap: 9px;
}

.hero-weather__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: rgba(231, 177, 95, 0.26);
  color: var(--gold-deep);
}

.hero-weather__place {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  line-height: 1.3;
}

.hero-weather__city {
  color: var(--muted);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.hero-weather__cond {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 16px;
  font-weight: 700;
}

.hero-weather__temp {
  display: flex;
  align-items: baseline;
  gap: 4px;
  margin-left: auto;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-variant-numeric: tabular-nums;
}

.hero-weather__temp strong {
  font-size: 25px;
  font-weight: 700;
  line-height: 1;
}

.hero-weather__temp small {
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 500;
}

.hero-weather__advice {
  margin: 9px 0 0;
  padding-top: 8px;
  border-top: 1px dashed var(--line);
  color: var(--muted);
  font-size: 11px;
  line-height: 1.65;
}

.hero-weather--loading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.hero-art__caption {
  margin: 2px 16px 0 0;
  color: var(--muted-light);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  text-align: right;
}

/* ---------- 家庭数据 ---------- */

.home-stats {
  margin-top: 30px;
}

.stats-ledger {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr) 204px;
  align-items: center;
  gap: 26px;
  padding: 25px 30px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: var(--radius-lg);
  background: linear-gradient(135deg, rgba(255, 252, 246, 0.97), rgba(251, 247, 238, 0.92));
  box-shadow: var(--shadow-card);
}

.stats-intro p:last-child {
  margin-top: 7px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 16.5px;
  font-weight: 600;
  line-height: 1.55;
}

.stats-list {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.stat-item {
  padding: 2px 10px 2px 20px;
  border-left: 1px solid var(--line);
}

.stat-item dt {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 4px;
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
}

.stat-item dt svg {
  color: var(--terracotta);
  opacity: 0.8;
}

.stat-item dd {
  display: flex;
  align-items: baseline;
  gap: 5px;
}

.stat-value {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(30px, 3.1vw, 40px);
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}

.stat-unit {
  color: var(--muted);
  font-size: 11px;
}

.stats-bills {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 13px;
  border: 1px solid rgba(33, 60, 51, 0.06);
  border-radius: 18px;
  background: rgba(221, 232, 220, 0.68);
  color: var(--forest);
  transition:
    transform 0.3s var(--ease-out),
    background-color 0.25s ease,
    box-shadow 0.3s ease;
}

.stats-bills:hover {
  transform: translateY(-2px);
  background: var(--sage);
  box-shadow: 0 16px 26px -22px rgba(33, 60, 51, 0.55);
}

.stats-bills__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--paper);
  color: var(--terracotta-deep);
}

.stats-bills__text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.4;
  font-size: 12px;
  font-weight: 500;
}

.stats-bills__text strong {
  color: var(--terracotta-deep);
  font-family: var(--font-serif);
  font-size: 22px;
  font-weight: 700;
  margin-right: 2px;
}

.stats-bills__text small {
  color: var(--muted);
  font-size: 10px;
  white-space: nowrap;
}

.stats-bills > svg {
  margin-left: auto;
  color: var(--forest);
  opacity: 0.6;
  transition: transform 0.25s var(--ease-out);
}

.stats-bills:hover > svg {
  transform: translate(2px, -2px);
  opacity: 1;
}

/* ---------- 状态块 ---------- */

.home-state {
  margin-top: 32px;
}

.home-state__card {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 38px 24px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-lg);
  background: rgba(255, 252, 246, 0.55);
  color: var(--muted);
  font-size: 13px;
}

.loader-ring {
  width: 22px;
  height: 22px;
  border: 2px solid rgba(33, 60, 51, 0.14);
  border-top-color: var(--terracotta);
  border-radius: 50%;
  animation: spin 0.9s linear infinite;
}

/* ---------- 通用 section 间距 ---------- */

.home-section {
  margin-top: 78px;
}

/* ---------- 成员 ---------- */

.member-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.member-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 228px;
  overflow: hidden;
  padding: 22px 20px 17px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 26px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
}

.member-card::before {
  content: "";
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  height: 3px;
  background: linear-gradient(90deg, var(--member-color), color-mix(in srgb, var(--member-color) 25%, transparent));
}

.member-card::after {
  content: "";
  position: absolute;
  top: -40px;
  right: -34px;
  width: 104px;
  height: 104px;
  border-radius: 50%;
  background: color-mix(in srgb, var(--member-color) 10%, transparent);
  pointer-events: none;
  transition: transform 0.45s var(--ease-out);
}

.member-card:hover::after {
  transform: scale(1.3);
}

.member-card__top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.member-card__role {
  padding: 4px 10px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--member-color) 10%, var(--paper));
  color: color-mix(in srgb, var(--member-color) 72%, var(--forest-deep));
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.12em;
}

.member-card__name {
  position: relative;
  z-index: 1;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 22px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: 0.02em;
}

.member-card__tagline {
  position: relative;
  z-index: 1;
  flex: 1;
  margin: 8px 0 14px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.75;
}

.member-card__action {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--forest);
  font-size: 11.5px;
  font-weight: 600;
  opacity: 0.72;
  transition:
    color 0.25s ease,
    gap 0.25s var(--ease-out),
    opacity 0.25s ease;
}

.member-card:hover .member-card__action {
  gap: 7px;
  color: var(--terracotta-deep);
  opacity: 1;
}

/* ---------- 今日 ---------- */

.today-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.42fr) minmax(0, 1fr);
  align-items: start;
  gap: 20px;
}

.schedule-card,
.upcoming-card {
  padding: 25px 27px 22px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.card-title-group {
  display: flex;
  align-items: center;
  gap: 10px;
}

.card-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 12px;
  background: var(--sage);
  color: var(--forest);
}

.card-icon--gold {
  background: rgba(231, 177, 95, 0.28);
  color: var(--gold-deep);
}

.card-title {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.3;
}

.card-count {
  flex: none;
  padding: 4px 10px;
  border-radius: 99px;
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.schedule-item {
  display: grid;
  grid-template-columns: 54px 20px minmax(0, 1fr) auto;
  align-items: start;
  column-gap: 12px;
  padding: 13px 0;
}

.schedule-item + .schedule-item {
  border-top: 1px dashed rgba(33, 60, 51, 0.09);
}

.schedule-time {
  padding-top: 1px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 15.5px;
  font-weight: 700;
  line-height: 1.5;
  letter-spacing: 0.02em;
  font-variant-numeric: tabular-nums;
}

.schedule-rail {
  position: relative;
  display: flex;
  align-self: stretch;
  justify-content: center;
}

.schedule-item:not(:last-child) .schedule-rail::before {
  content: "";
  position: absolute;
  top: 23px;
  bottom: -20px;
  width: 1.5px;
  border-radius: 99px;
  background: linear-gradient(var(--line-strong), transparent);
}

.schedule-dot {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  margin-top: 3px;
  border: 1.5px solid var(--terracotta);
  border-radius: 50%;
  background: var(--paper);
  color: var(--paper);
}

.schedule-item.is-done .schedule-dot {
  border-color: var(--forest);
  background: var(--forest);
}

.schedule-title {
  color: var(--forest-deep);
  font-size: 14.5px;
  font-weight: 500;
  line-height: 1.6;
}

.schedule-item.is-done .schedule-title {
  color: var(--muted);
}

.schedule-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 10px;
  margin-top: 5px;
}

.schedule-member {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--muted);
  font-size: 11.5px;
}

.schedule-state {
  flex: none;
  margin-top: 2px;
  padding: 2px 8px;
  border-radius: 99px;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.6;
  white-space: nowrap;
}

.schedule-state.is-done {
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
}

.schedule-state.is-todo {
  background: var(--terracotta-soft);
  color: var(--terracotta-deep);
}

.upcoming-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.upcoming-item {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 11px 11px;
  border: 1px solid transparent;
  border-radius: 18px;
  background: rgba(247, 242, 232, 0.62);
  transition:
    background-color 0.25s ease,
    border-color 0.25s ease;
}

.upcoming-item:hover {
  border-color: var(--line);
  background: rgba(247, 242, 232, 0.95);
}

.upcoming-item.is-soon {
  border-color: rgba(216, 111, 69, 0.12);
  background: rgba(216, 111, 69, 0.06);
}

.upcoming-date {
  display: flex;
  flex: none;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 60px;
  padding: 5px 7px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--paper);
  line-height: 1.4;
}

.upcoming-date strong {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 12.5px;
  font-weight: 700;
  white-space: nowrap;
}

.upcoming-date span {
  color: var(--muted);
  font-size: 9.5px;
  white-space: nowrap;
}

.upcoming-item.is-soon .upcoming-date {
  border-color: rgba(216, 111, 69, 0.28);
}

.upcoming-item.is-soon .upcoming-date span {
  color: var(--terracotta-deep);
  font-weight: 600;
}

.upcoming-main {
  flex: 1;
  min-width: 0;
}

.upcoming-title {
  color: var(--forest-deep);
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.5;
}

.upcoming-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 7px;
  margin-top: 4px;
}

.upcoming-urgent {
  color: var(--terracotta-deep);
  font-size: 10px;
  font-weight: 500;
}

.upcoming-amount {
  flex: none;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 15px;
  font-weight: 700;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

/* ---------- 快捷提问 ---------- */

.prompt-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.prompt-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 232px;
  overflow: hidden;
  padding: 21px 21px 17px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 26px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
}

.prompt-card::after {
  content: "";
  position: absolute;
  right: -46px;
  bottom: -58px;
  width: 150px;
  height: 150px;
  border-radius: 50%;
  background: color-mix(in srgb, var(--member-color) 8%, transparent);
  pointer-events: none;
  transition: transform 0.5s var(--ease-out);
}

.prompt-card:hover::after {
  transform: scale(1.25);
}

.prompt-card__top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 18px;
}

.prompt-card__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 15px;
  background: color-mix(in srgb, var(--member-color) 13%, var(--paper));
  color: color-mix(in srgb, var(--member-color) 78%, var(--forest-deep));
}

.prompt-card__hint {
  color: var(--muted);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
}

.prompt-card__arrow {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  margin-left: auto;
  border: 1px solid var(--line);
  border-radius: 50%;
  color: var(--forest);
  transition:
    transform 0.3s var(--ease-out),
    background-color 0.25s ease,
    border-color 0.25s ease,
    color 0.25s ease;
}

.prompt-card:hover .prompt-card__arrow {
  border-color: var(--forest);
  background: var(--forest);
  color: var(--paper);
  transform: rotate(8deg);
}

.prompt-card__title {
  position: relative;
  z-index: 1;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.45;
  letter-spacing: -0.01em;
}

.prompt-card__prompt {
  position: relative;
  z-index: 1;
  display: -webkit-box;
  flex: 1;
  margin: 7px 0 15px;
  overflow: hidden;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.75;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.prompt-card__foot {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 11px;
  border-top: 1px dashed var(--line);
}

.prompt-card__who {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--forest);
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
}

.prompt-card__go {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--terracotta-deep);
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
  opacity: 0;
  transform: translateX(-4px);
  transition:
    opacity 0.25s ease,
    transform 0.3s var(--ease-out);
}

.prompt-card:hover .prompt-card__go {
  opacity: 1;
  transform: translateX(0);
}

/* ---------- 最近家庭画像 ---------- */

.notes-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.68fr) minmax(0, 0.82fr);
  align-items: stretch;
  gap: 16px;
}

.notes-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: start;
  gap: 14px;
}

.note-card {
  display: flex;
  flex-direction: column;
  padding: 21px 21px 16px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 24px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
  transition:
    transform 0.35s var(--ease-out),
    box-shadow 0.35s var(--ease-out),
    border-color 0.3s ease;
}

.note-card:hover {
  transform: translateY(-2px);
  border-color: rgba(33, 60, 51, 0.18);
  box-shadow: var(--shadow-soft);
}

.note-card__quote {
  margin-bottom: 6px;
  color: var(--gold);
  opacity: 0.92;
}

.note-card__content {
  flex: 1;
  margin: 0 0 16px;
  color: #33443c;
  font-size: 14.5px;
  line-height: 1.85;
}

.note-card__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 11px;
  border-top: 1px dashed var(--line);
}

.note-card__who {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.note-card__who > span:last-child {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.45;
}

.note-card__who strong {
  color: var(--forest-deep);
  font-size: 12.5px;
  font-weight: 600;
}

.note-card__who small {
  color: var(--muted-light);
  font-size: 10px;
  white-space: nowrap;
}

.note-card__link {
  display: grid;
  flex: none;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(33, 60, 51, 0.05);
  color: var(--forest);
  transition:
    transform 0.3s var(--ease-out),
    background-color 0.25s ease,
    color 0.25s ease;
}

.note-card__link:hover {
  background: var(--forest);
  color: var(--paper);
  transform: rotate(8deg);
}

.memory-aside {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  min-height: 300px;
  overflow: hidden;
  padding: 27px;
  border-radius: 28px;
  background-color: var(--forest-deep);
  background-image:
    radial-gradient(500px 300px at 100% 0%, rgba(231, 177, 95, 0.25), transparent 68%),
    radial-gradient(380px 280px at 0 100%, rgba(216, 111, 69, 0.25), transparent 70%);
  color: rgba(255, 252, 246, 0.7);
  box-shadow: 0 30px 60px -36px rgba(23, 35, 31, 0.6);
}

.memory-aside::before {
  content: "";
  position: absolute;
  top: -44px;
  right: -44px;
  width: 180px;
  height: 180px;
  border: 1px dashed rgba(231, 177, 95, 0.32);
  border-radius: 50%;
  pointer-events: none;
}

.memory-aside__number {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 16px 0 4px;
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: 66px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}

.memory-aside__number span {
  color: rgba(255, 252, 246, 0.55);
  font-family: var(--font-sans);
  font-size: 11.5px;
  font-weight: 500;
  letter-spacing: 0.06em;
}

.memory-aside__title {
  margin: 10px 0 12px;
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: 24px;
  font-weight: 600;
  line-height: 1.45;
}

.memory-aside__text {
  margin: 0 0 20px;
  color: rgba(255, 252, 246, 0.65);
  font-size: 12.5px;
  line-height: 1.9;
}

.memory-aside__text strong {
  color: var(--gold);
  font-weight: 600;
}

.memory-aside .btn {
  align-self: flex-start;
}

.empty-card {
  grid-column: 1 / -1;
  padding: 28px;
  border: 1px dashed var(--line-strong);
  border-radius: 24px;
  background: rgba(255, 252, 246, 0.6);
  color: var(--muted);
  font-size: 13.5px;
  text-align: center;
}

/* ---------- 响应式 ---------- */

@media (max-width: 1180px) {
  .member-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .member-card {
    min-height: 212px;
  }

  .prompt-card {
    min-height: 198px;
  }
}

@media (max-width: 1120px) {
  .stats-ledger {
    grid-template-columns: minmax(0, 1fr) 204px;
    gap: 16px 24px;
  }

  .stats-intro {
    display: flex;
    grid-column: 1 / -1;
    align-items: center;
    gap: 14px;
  }

  .stats-intro p:last-child {
    margin-top: 0;
  }

  .stats-intro br {
    display: none;
  }

  .stats-list {
    grid-column: 1;
  }

  .stats-bills {
    grid-column: 2;
  }
}

@media (max-width: 1040px) {
  .hero {
    grid-template-columns: 1fr;
    gap: 8px;
    padding-top: 26px;
  }

  .hero-copy {
    max-width: 680px;
    padding-bottom: 6px;
  }

  .hero-art {
    width: 100%;
    max-width: 560px;
    margin: 0 auto;
    padding-top: 20px;
  }

  .hero-title {
    font-size: clamp(42px, 7vw, 64px);
  }

  .notes-grid {
    grid-template-columns: 1fr;
  }

  .memory-aside {
    min-height: 0;
    padding: 30px;
  }

  .memory-aside__title br {
    display: none;
  }
}

@media (max-width: 960px) {
  .today-grid {
    grid-template-columns: 1fr;
  }

  .home-section {
    margin-top: 62px;
  }
}

@media (max-width: 900px) {
  .prompt-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .prompt-card {
    min-height: 0;
  }
}

@media (max-width: 700px) {
  .hero {
    padding-top: 18px;
  }

  .hero-title {
    font-size: clamp(36px, 10.4vw, 48px);
    margin-top: 18px;
    line-height: 1.24;
  }

  .hero-title__mark::after {
    height: 9px;
    bottom: 3px;
  }

  .hero-lede {
    margin-top: 18px;
    font-size: 15px;
  }

  .hero-actions {
    margin-top: 24px;
  }

  .hero-actions .btn {
    flex: 1 1 auto;
    padding-inline: 18px;
    font-size: 13.5px;
  }

  .hero-meta {
    margin-top: 22px;
  }

  .hero-art {
    padding-top: 16px;
  }

  .hero-weather {
    width: 218px;
    padding: 12px 13px 10px;
    border-radius: 18px;
  }

  .hero-weather__temp strong {
    font-size: 22px;
  }

  .hero-weather__advice {
    font-size: 10.5px;
  }

  .hero-art__caption {
    font-size: 9.5px;
    margin-right: 4px;
  }

  .home-stats {
    margin-top: 20px;
  }

  .stats-ledger {
    grid-template-columns: 1fr;
    gap: 16px;
    padding: 20px 18px;
    border-radius: 24px;
  }

  .stats-intro {
    flex-direction: column;
    align-items: flex-start;
    gap: 5px;
  }

  .stats-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    row-gap: 15px;
  }

  .stat-item {
    padding-left: 16px;
  }

  .stat-item:nth-child(odd) {
    padding-left: 0;
    border-left: 0;
  }

  .stats-bills {
    grid-column: 1;
    width: 100%;
  }

  .stats-bills__text {
    flex: 1;
  }

  .member-grid {
    display: flex;
    gap: 12px;
    margin-inline: calc(var(--gutter) * -1);
    padding: 4px var(--gutter) 14px;
    overflow-x: auto;
    scroll-snap-type: x mandatory;
    scrollbar-width: none;
  }

  .member-grid::-webkit-scrollbar {
    display: none;
  }

  .member-card {
    flex: 0 0 222px;
    scroll-snap-align: start;
  }

  .prompt-grid {
    grid-template-columns: 1fr;
  }

  .prompt-card {
    min-height: 0;
  }

  .prompt-card__go {
    opacity: 1;
    transform: none;
  }

  .notes-list {
    grid-template-columns: 1fr;
  }

  .schedule-card,
  .upcoming-card {
    padding: 20px 17px 16px;
    border-radius: 24px;
  }

  .schedule-item {
    grid-template-columns: 46px 18px minmax(0, 1fr);
    column-gap: 9px;
  }

  .schedule-time {
    font-size: 14px;
  }

  .schedule-state {
    display: none;
  }

  .upcoming-item {
    padding: 10px 9px;
    gap: 9px;
  }

  .upcoming-date {
    min-width: 54px;
    padding: 4px 5px;
  }

  .upcoming-amount {
    font-size: 13.5px;
  }

  .memory-aside {
    padding: 24px 20px;
    border-radius: 24px;
  }

  .memory-aside__number {
    font-size: 54px;
  }

  .memory-aside__title {
    font-size: 21px;
  }

  .home-section {
    margin-top: 52px;
  }
}

@media (max-width: 420px) {
  .hero-weather {
    width: 198px;
  }

  .hero-weather__city {
    font-size: 9px;
  }

  .hero-weather__cond {
    font-size: 14.5px;
  }

  .hero-weather__icon {
    width: 31px;
    height: 31px;
  }

  .hero-weather__advice {
    padding-top: 7px;
    margin-top: 7px;
  }

  .hero-weather__temp strong {
    font-size: 20px;
  }

  .upcoming-title {
    font-size: 12.5px;
  }

  .upcoming-date strong {
    font-size: 11.5px;
  }

  .note-card {
    padding: 18px 17px 14px;
  }
}
</style>
