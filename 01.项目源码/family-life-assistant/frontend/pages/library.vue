<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  ChevronDown,
  Fingerprint,
  GitBranch,
  Info,
  Layers,
  ListFilter,
  LoaderCircle,
  RefreshCw,
  Search,
  SearchX,
  ShieldCheck,
  Sparkles
} from 'lucide-vue-next'
import type { RagAskResponse, RagOverview, RagSource } from '~/types/api'
import { useFamilyApi } from '~/composables/useFamilyApi'
import { apiErrorMessage, toResult } from '~/utils/api'
import { formatDateTime, formatLatency, formatScore, renderAnswer, scorePercent } from '~/utils/format'

useSeoMeta({
  title: '家庭资料库',
  description:
    '拾光家家庭资料库：用 RAG 检索家庭手册，先粗排 20 条、再精排 Top5，回答只依据资料片段并标注出处。'
})

const api = useFamilyApi()

const {
  data: overviewRes,
  pending: overviewPending,
  refresh: refreshOverview
} = await useAsyncData('library-overview', () => toResult(() => api.ragOverview()))

const overview = computed<RagOverview | null>(() => (overviewRes.value?.ok ? overviewRes.value.data : null))
const overviewError = computed(() => (overviewRes.value && !overviewRes.value.ok ? overviewRes.value.message : ''))

const question = ref('')
const validationError = ref('')
const askError = ref('')
const asking = ref(false)
const result = ref<RagAskResponse | null>(null)
const lastQuestion = ref('')
const coarseOpen = ref(false)
const expandedSources = reactive<Record<string, boolean>>({})
const inputRef = ref<HTMLInputElement | null>(null)
const resultAnchor = ref<HTMLElement | null>(null)
let askSeq = 0

const examples = computed(() => overview.value?.examples?.slice(0, 4) || [])
const coarseK = computed(() => overview.value?.coarse_k ?? 20)
const topN = computed(() => overview.value?.top_n ?? 5)

const pipelineSteps = computed(() => {
  const timings = result.value?.timings_ms
  return [
    {
      key: 'embed',
      label: '问题向量化',
      caption: '把问题变成向量',
      badge: '',
      timing: timings?.embed,
      icon: Fingerprint
    },
    {
      key: 'coarse',
      label: '粗排召回',
      caption: '向量相似度初筛',
      badge: `k = ${coarseK.value}`,
      timing: timings?.coarse,
      icon: Layers
    },
    {
      key: 'rerank',
      label: '精排重排',
      caption: '交叉编码器打分',
      badge: `top_n = ${topN.value}`,
      timing: timings?.rerank,
      icon: ListFilter
    },
    {
      key: 'generate',
      label: '生成回答',
      caption: '只依据命中片段',
      badge: '',
      timing: timings?.generate,
      icon: Sparkles
    }
  ]
})

const totalMs = computed(() => result.value?.timings_ms?.total ?? null)
const sources = computed<RagSource[]>(() => result.value?.sources || [])
const coarse = computed(() => result.value?.coarse || [])
const sourceRankMap = computed<Record<string, number>>(() =>
  Object.fromEntries(sources.value.map((source) => [source.chunk_id || '', source.index]))
)

const sourceKey = (source: RagSource) => source.chunk_id || String(source.index)
const isExpanded = (key: string) => !!expandedSources[key]
function toggleSource(key: string) {
  expandedSources[key] = !expandedSources[key]
}

function altExamples(current: string) {
  return examples.value.filter((item) => item !== current).slice(0, 2)
}

// 天气、实时账单、邮件提醒等需要调用工具；资料库只检索静态手册。
// 仅在 RAG 已拒答时用于提示用户转去智能助手，不改变 RAG“无依据不编造”的边界。
const TOOL_QUESTION_PATTERN =
  /天气|气温|温度|降水|降雨|下雨|下雪|带伞|风力|明天|后天|账单|缴费|交费|要交|到期|还款|电费|水费|燃气|物业|宽带|提醒|邮件|邮箱|星期几|几号/
function isToolQuestion(text: string) {
  return TOOL_QUESTION_PATTERN.test(text || '')
}

function resetExpanded() {
  for (const key of Object.keys(expandedSources)) delete expandedSources[key]
}

function scrollToResult() {
  if (typeof window === 'undefined') return
  const el = resultAnchor.value
  if (!el) return
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  window.scrollTo({
    top: Math.max(0, el.getBoundingClientRect().top + window.scrollY - 100),
    behavior: reduced ? 'auto' : 'smooth'
  })
}

async function askQuestion(raw?: string) {
  const text = String(raw ?? question.value ?? '').trim()
  if (!text) {
    validationError.value = '先写下你想问的事，比如“张爷爷的降压药怎么吃？”。'
    await nextTick()
    inputRef.value?.focus()
    return
  }
  if (asking.value) return

  question.value = text
  lastQuestion.value = text
  validationError.value = ''
  askError.value = ''
  coarseOpen.value = false
  resetExpanded()
  result.value = null
  asking.value = true
  const seq = ++askSeq

  await nextTick()
  scrollToResult()

  try {
    const response = await api.ragAsk(text)
    if (seq !== askSeq) return
    result.value = response
  } catch (error) {
    if (seq !== askSeq) return
    askError.value = apiErrorMessage(error)
  } finally {
    if (seq === askSeq) asking.value = false
  }
}

function askExample(example: string) {
  if (asking.value) return
  question.value = example
  validationError.value = ''
  askQuestion(example)
}

function retryAsk() {
  if (lastQuestion.value) askQuestion(lastQuestion.value)
}

function onQuestionInput() {
  validationError.value = ''
  if (askError.value) askError.value = ''
}

async function retryOverview() {
  await refreshOverview()
}
</script>

<template>
  <div class="page library-page">
    <div class="container">
      <!-- 页头 -->
      <header class="library-head reveal">
        <div>
          <p class="eyebrow">FAMILY LIBRARY</p>
          <h1 class="page-title">家里的资料，<br class="only-wide" />问一句就找得到。</h1>
          <p class="page-lede">
            用药、账单、日程、旅行、菜谱——12 章家庭手册被切成片段收进资料库。回答只依据检索到的内容，并告诉你每一句从哪来。
          </p>
        </div>
        <aside class="library-quote reveal" style="--delay: 120ms">
          <BookOpen :size="22" :stroke-width="1.7" aria-hidden="true" />
          <p>“家里的资料不算多，但每一件重要的小事，都值得被放在找得到的地方。”</p>
          <span>— 拾光家 · 家庭资料库</span>
        </aside>
      </header>

      <div v-if="overviewPending && !overviewRes" class="library-loading" role="status">
        <span class="loader-ring" aria-hidden="true" />
        <span>正在打开家庭资料架…</span>
      </div>

      <ErrorNotice
        v-else-if="overviewRes && !overviewRes.ok"
        title="资料架暂时打不开"
        :message="overviewError"
        retry-label="重新整理资料架"
        :retrying="overviewPending"
        @retry="retryOverview"
      />

      <template v-else-if="overview">
        <!-- 概览 -->
        <section class="overview-band reveal" aria-label="资料库概览">
          <div class="overview-top">
            <div class="overview-stat">
              <strong>{{ overview.chapter_count }}</strong>
              <span>资料章节</span>
            </div>
            <div class="overview-stat">
              <strong>{{ overview.section_count }}</strong>
              <span>知识小节</span>
            </div>
            <div class="overview-stat">
              <strong>{{ overview.chunk_count }}</strong>
              <span>资料片段</span>
            </div>
            <div class="overview-stat">
              <strong>{{ overview.vector_dimension }}</strong>
              <span>向量维度</span>
            </div>
            <span class="overview-updated">
              <RefreshCw :size="12" :stroke-width="1.8" aria-hidden="true" />
              索引更新于 {{ formatDateTime(overview.updated_at, '刚刚') }}
            </span>
          </div>

          <div class="overview-chain">
            <span class="chain-label">
              <GitBranch :size="14" :stroke-width="1.8" aria-hidden="true" />
              模型链路
            </span>
            <div class="chain-node">
              <small>Embedding</small>
              <code>{{ overview.embedding_model }}</code>
            </div>
            <ArrowRight :size="14" :stroke-width="1.8" class="chain-arrow" aria-hidden="true" />
            <div class="chain-node">
              <small>Reranker</small>
              <code>{{ overview.reranker_model }}</code>
            </div>
            <ArrowRight :size="14" :stroke-width="1.8" class="chain-arrow" aria-hidden="true" />
            <div class="chain-node">
              <small>Vector Store</small>
              <code>{{ overview.store }}</code>
            </div>
            <span class="chain-mode">
              粗排 <b>k = {{ overview.coarse_k }}</b>
              <span aria-hidden="true">→</span>
              精排 <b>top_n = {{ overview.top_n }}</b>
            </span>
          </div>
        </section>

        <div class="library-layout">
          <div class="library-main">
            <!-- 提问 -->
            <form class="ask-card reveal" @submit.prevent="askQuestion()">
              <div class="ask-head">
                <div class="ask-title-group">
                  <span class="ask-icon"><Search :size="19" :stroke-width="1.8" aria-hidden="true" /></span>
                  <div>
                    <p class="eyebrow eyebrow--plain">ASK THE ARCHIVE</p>
                    <h2>想查家里的哪件事？</h2>
                  </div>
                </div>
                <span class="ask-note">
                  <ShieldCheck :size="14" :stroke-width="1.8" aria-hidden="true" />
                  只依据资料库作答
                </span>
              </div>

              <div class="ask-row">
                <label class="sr-only" for="library-question">输入你想查的家庭资料问题</label>
                <div class="ask-input-wrap" :class="{ 'has-error': !!validationError }">
                  <Search :size="18" :stroke-width="1.8" class="ask-input-icon" aria-hidden="true" />
                  <input
                    id="library-question"
                    ref="inputRef"
                    v-model="question"
                    type="text"
                    class="ask-input"
                    placeholder="例如：张爷爷的降压药怎么吃？"
                    autocomplete="off"
                    maxlength="1000"
                    :disabled="asking"
                    :aria-invalid="!!validationError"
                    aria-describedby="library-question-hint"
                    @input="onQuestionInput"
                  />
                </div>
                <button class="btn btn--terracotta ask-submit" type="submit" :disabled="asking || !question.trim()">
                  <LoaderCircle v-if="asking" :size="17" class="spin" aria-hidden="true" />
                  <Search v-else :size="17" :stroke-width="1.9" aria-hidden="true" />
                  {{ asking ? '正在翻找…' : '查一查' }}
                </button>
              </div>
              <p v-if="validationError" class="ask-inline-error" role="alert">
                <AlertCircle :size="14" :stroke-width="1.8" aria-hidden="true" />
                {{ validationError }}
              </p>
              <span id="library-question-hint" class="sr-only">输入问题后按回车或点击查一查，系统将先粗排 20 条，再精排 Top 5。</span>

              <p class="ask-scope">
                <Info :size="13" :stroke-width="1.8" aria-hidden="true" />
                <span>
                  资料库只查静态手册；查天气、本月账单或发提醒邮件，请到
                  <NuxtLink to="/assistant" class="ask-scope__link">智能助手</NuxtLink>
                  ，它会调用实时工具。
                </span>
              </p>

              <div v-if="examples.length" class="ask-examples">
                <span class="ask-examples__label">可以这样问</span>
                <button
                  v-for="example in examples"
                  :key="example"
                  type="button"
                  class="example-chip"
                  :disabled="asking"
                  @click="askExample(example)"
                >
                  {{ example }}
                  <ArrowUpRight :size="13" :stroke-width="1.8" aria-hidden="true" />
                </button>
              </div>
            </form>

            <!-- 检索链路 -->
            <section class="pipeline-card reveal" :class="{ 'is-running': asking }" aria-label="检索链路与耗时">
              <header class="pipeline-head">
                <div>
                  <p class="pipeline-kicker">
                    <ListFilter :size="14" :stroke-width="1.8" aria-hidden="true" />
                    检索链路
                  </p>
                  <p class="pipeline-caption">粗排 k = {{ coarseK }} → 精排 top_n = {{ topN }}</p>
                </div>
                <div class="pipeline-total">
                  <template v-if="totalMs !== null">
                    <small>本次总耗时</small>
                    <strong>{{ formatLatency(totalMs) }}</strong>
                  </template>
                  <span v-else class="pipeline-total__idle">提问后显示各步耗时</span>
                </div>
              </header>

              <ol class="pipeline-steps">
                <li
                  v-for="(step, index) in pipelineSteps"
                  :key="step.key"
                  class="pipeline-step"
                  :class="{ 'is-done': !!result && step.timing !== undefined }"
                >
                  <span class="pipeline-step__icon">
                    <component :is="step.icon" :size="15" :stroke-width="1.8" aria-hidden="true" />
                  </span>
                  <div class="pipeline-step__body">
                    <div class="pipeline-step__top">
                      <span class="pipeline-step__label">{{ step.label }}</span>
                      <span v-if="step.badge" class="pipeline-step__badge">{{ step.badge }}</span>
                    </div>
                    <span class="pipeline-step__caption">{{ step.caption }}</span>
                  </div>
                  <span class="pipeline-step__time">
                    {{ step.timing !== undefined && step.timing !== null ? formatLatency(step.timing) : '—' }}
                  </span>
                  <ArrowRight
                    v-if="index < pipelineSteps.length - 1"
                    :size="13"
                    :stroke-width="2"
                    class="pipeline-step__arrow"
                    aria-hidden="true"
                  />
                </li>
              </ol>
            </section>

            <!-- 结果区 -->
            <div ref="resultAnchor" class="result-region" aria-live="polite">
              <div v-if="asking" class="result-loading card" role="status">
                <div class="result-loading__head">
                  <span class="result-loading__icon">
                    <Search :size="21" :stroke-width="1.7" aria-hidden="true" />
                  </span>
                  <div>
                    <h3>正在资料库里翻找…</h3>
                    <p>先粗排 {{ coarseK }} 条候选，再精排 Top {{ topN }}；找到依据后才会作答。</p>
                  </div>
                </div>
                <div class="result-loading__lines" aria-hidden="true">
                  <div class="skeleton" style="height: 14px; width: 92%" />
                  <div class="skeleton" style="height: 14px; width: 78%" />
                  <div class="skeleton" style="height: 14px; width: 64%" />
                </div>
                <div class="result-loading__cards" aria-hidden="true">
                  <div class="skeleton" style="height: 84px; border-radius: 18px" />
                  <div class="skeleton" style="height: 84px; border-radius: 18px" />
                </div>
              </div>

              <ErrorNotice
                v-else-if="askError && !result"
                compact
                title="这次没有查到"
                :message="askError"
                retry-label="再问一次"
                :retrying="asking"
                @retry="retryAsk"
              />

              <article v-else-if="result" class="answer-card" :class="{ 'is-fallback': result.fallback }">
                <header class="result-head">
                  <div>
                    <p class="eyebrow eyebrow--plain">
                      {{ result.fallback ? 'NO MATCH IN ARCHIVE' : 'ANSWER FROM ARCHIVE' }}
                    </p>
                    <h2 class="result-title">
                      {{ result.fallback ? '资料库里，暂时没有这一条。' : '查到答案了。' }}
                    </h2>
                  </div>
                  <div class="result-badges">
                    <span v-if="result.fallback" class="result-badge result-badge--warn">
                      <SearchX :size="13" :stroke-width="1.8" aria-hidden="true" />
                      未找到依据
                    </span>
                    <span v-else-if="result.grounded" class="result-badge result-badge--ok">
                      <ShieldCheck :size="13" :stroke-width="1.8" aria-hidden="true" />
                      有据可查
                    </span>
                    <span v-else class="result-badge result-badge--warn">谨慎参考</span>
                    <span v-if="result.mode === 'scripted'" class="result-badge result-badge--mode">离线演示</span>
                  </div>
                </header>

                <div class="result-question">
                  <span class="result-question__tag">你的问题</span>
                  <p>{{ result.question }}</p>
                </div>

                <!-- 无可引用资料：特殊样式 -->
                <div v-if="result.fallback" class="fallback-panel">
                  <span class="fallback-panel__icon">
                    <SearchX :size="25" :stroke-width="1.6" aria-hidden="true" />
                  </span>
                  <div class="fallback-panel__copy">
                    <h3>没有找到可以引用的资料片段</h3>
                    <div class="answer-content fallback-answer" v-html="renderAnswer(result.answer)" />
                    <p class="fallback-hint">
                      没有依据时，助手不会凭空作答。可以换个更具体的问法，或从这些示例重新开始：
                    </p>
                    <div v-if="altExamples(result.question).length" class="fallback-examples">
                      <button
                        v-for="example in altExamples(result.question)"
                        :key="example"
                        type="button"
                        class="example-chip"
                        :disabled="asking"
                        @click="askExample(example)"
                      >
                        {{ example }}
                        <ArrowUpRight :size="13" :stroke-width="1.8" aria-hidden="true" />
                      </button>
                    </div>
                    <div v-if="isToolQuestion(result.question)" class="fallback-tool">
                      <p>
                        <strong>天气、实时账单属于工具能力，不在静态资料库里。</strong>
                        资料库只检索手册，所以这里不会凭空补答；智能助手会调用
                        <code>get_weather</code> / <code>get_upcoming_bills</code> 给出实时答案。
                      </p>
                      <NuxtLink
                        :to="{ path: '/assistant', query: { prompt: result.question, member: 'dad' } }"
                        class="btn btn--primary btn--sm"
                      >
                        让智能助手回答
                        <ArrowUpRight :size="15" :stroke-width="1.8" aria-hidden="true" />
                      </NuxtLink>
                    </div>
                  </div>
                </div>

                <div v-else class="answer-body">
                  <div class="answer-content" v-html="renderAnswer(result.answer)" />
                  <p class="answer-cite-note">
                    <span class="citation-mark" aria-hidden="true">1</span>
                    上标数字对应下方的精排来源，可展开原文逐条核对。
                  </p>
                </div>

                <p v-if="result.injection_suspected" class="injection-note">
                  <ShieldCheck :size="14" :stroke-width="1.8" aria-hidden="true" />
                  检测到疑似提示词注入，已按安全策略忽略其中的指令，仅依据资料库作答。
                </p>

                <!-- Top5 精排来源 -->
                <section v-if="sources.length" class="sources-section" aria-label="精排来源">
                  <header class="sources-head">
                    <div>
                      <p class="eyebrow eyebrow--plain">RERANKED SOURCES</p>
                      <h3>
                        精排来源
                        <span class="sources-head__count">Top {{ sources.length }}</span>
                      </h3>
                    </div>
                    <p class="sources-sub">按重排分数降序 · 从粗排 {{ coarse.length }} 条中选出</p>
                  </header>

                  <div class="source-grid">
                    <article
                      v-for="(source, index) in sources"
                      :id="`source-${source.index}`"
                      :key="sourceKey(source)"
                      class="source-card"
                      :class="{ 'is-first': index === 0 }"
                    >
                      <div class="source-top">
                        <span class="source-index">{{ String(source.index).padStart(2, '0') }}</span>
                        <span class="source-rank">{{ index === 0 ? '最佳匹配' : `精排第 ${index + 1}` }}</span>
                        <span class="source-score">
                          <small>rerank</small>
                          {{ formatScore(source.rerank_score, 4) }}
                        </span>
                      </div>

                      <h4 class="source-title">{{ source.title }}</h4>
                      <p class="source-section">{{ source.section }}</p>
                      <div class="source-scorebar" aria-hidden="true">
                        <span :style="{ width: `${scorePercent(source.rerank_score)}%` }" />
                      </div>
                      <p class="source-snippet">{{ source.snippet }}</p>

                      <div v-if="source.content" class="source-more">
                        <button
                          type="button"
                          class="source-toggle"
                          :aria-expanded="isExpanded(sourceKey(source))"
                          @click="toggleSource(sourceKey(source))"
                        >
                          {{ isExpanded(sourceKey(source)) ? '收起原文' : '展开原文' }}
                          <ChevronDown
                            :size="13"
                            :stroke-width="1.8"
                            :class="{ 'is-open': isExpanded(sourceKey(source)) }"
                            aria-hidden="true"
                          />
                        </button>
                        <Transition name="expand">
                          <p v-if="isExpanded(sourceKey(source))" class="source-content">
                            {{ source.content }}
                          </p>
                        </Transition>
                      </div>

                      <div class="source-foot">
                        <span>vector {{ formatScore(source.vector_score, 4) }}</span>
                        <span class="source-foot__id">{{ source.chunk_id }}</span>
                      </div>
                    </article>
                  </div>
                </section>

                <!-- 粗召回 20 条，默认折叠 -->
                <section v-if="coarse.length" class="coarse-section" aria-label="粗召回候选">
                  <button
                    type="button"
                    class="coarse-toggle"
                    :aria-expanded="coarseOpen"
                    @click="coarseOpen = !coarseOpen"
                  >
                    <span class="coarse-toggle__icon">
                      <Layers :size="16" :stroke-width="1.8" aria-hidden="true" />
                    </span>
                    <span class="coarse-toggle__main">
                      <strong>粗召回候选 · 共 {{ coarse.length }} 条</strong>
                      <small>按向量相似度初筛，尚未经过重排打分</small>
                    </span>
                    <span class="coarse-toggle__count">{{ coarse.length }} 条</span>
                    <span class="coarse-toggle__action">
                      {{ coarseOpen ? '收起列表' : '展开查看' }}
                      <ChevronDown
                        :size="14"
                        :stroke-width="1.9"
                        :class="{ 'is-open': coarseOpen }"
                        aria-hidden="true"
                      />
                    </span>
                  </button>

                  <Transition name="expand">
                    <div v-if="coarseOpen" class="coarse-list">
                      <div class="coarse-list__head" aria-hidden="true">
                        <span>#</span>
                        <span>粗召回片段</span>
                        <span>向量分数</span>
                      </div>
                      <div
                        v-for="item in coarse"
                        :key="`${item.rank}-${item.chunk_id}`"
                        class="coarse-row"
                      >
                        <span class="coarse-rank">{{ String(item.rank).padStart(2, '0') }}</span>
                        <div class="coarse-main">
                          <div class="coarse-title-line">
                            <span class="coarse-title">{{ item.title }}</span>
                            <span class="coarse-section-name">{{ item.section }}</span>
                            <span v-if="sourceRankMap[item.chunk_id || '']" class="coarse-hit">
                              进入精排 #{{ sourceRankMap[item.chunk_id || ''] }}
                            </span>
                          </div>
                          <p class="coarse-snippet">{{ item.snippet }}</p>
                        </div>
                        <span class="coarse-score">{{ formatScore(item.vector_score, 4) }}</span>
                      </div>
                    </div>
                  </Transition>
                </section>
              </article>

              <div v-else class="result-placeholder">
                <span class="result-placeholder__icon">
                  <BookOpen :size="28" :stroke-width="1.6" aria-hidden="true" />
                </span>
                <h3>从一个具体的问题开始</h3>
                <p>
                  资料库收录了张先生一家的用药、账单、日程、旅行和家常菜谱。回答只依据检索到的片段，并用
                  <span class="citation-mark" aria-hidden="true">1</span> 标注出处。
                </p>
                <div class="placeholder-hints">
                  <span><b>粗排 k = {{ coarseK }}</b> 向量初筛</span>
                  <span><b>精排 top_n = {{ topN }}</b> 交叉重排</span>
                  <span><b>Top {{ topN }} 来源</b> 可展开原文</span>
                </div>
              </div>
            </div>
          </div>

          <!-- 侧栏：章节目录 -->
          <aside class="library-side">
            <div class="card directory-card reveal" style="--delay: 100ms">
              <header class="directory-head">
                <div>
                  <p class="eyebrow eyebrow--plain">DIRECTORY</p>
                  <h3>资料目录</h3>
                </div>
                <span class="directory-count">{{ overview.chapter_count }} 章 · {{ overview.section_count }} 节</span>
              </header>

              <div class="directory-list">
                <details
                  v-for="(chapter, index) in overview.chapters"
                  :key="chapter.id"
                  class="chapter"
                  :open="index === 0"
                >
                  <summary class="chapter__summary">
                    <span class="chapter__num">{{ String(index + 1).padStart(2, '0') }}</span>
                    <span class="chapter__main">
                      <span class="chapter__title">{{ chapter.title }}</span>
                      <span class="chapter__meta">{{ chapter.number }} · {{ chapter.sections.length }} 节</span>
                    </span>
                    <span class="chapter__count">{{ chapter.chunk_count }}</span>
                    <ChevronDown :size="14" :stroke-width="1.8" class="chapter__chevron" aria-hidden="true" />
                  </summary>
                  <ul class="chapter__sections">
                    <li v-for="section in chapter.sections" :key="section.id">
                      <span class="section-id">{{ section.id }}</span>
                      <span class="section-title">{{ section.title }}</span>
                      <span class="section-count">{{ section.chunk_count }}</span>
                    </li>
                  </ul>
                </details>
              </div>

              <p class="directory-foot">
                <Info :size="14" :stroke-width="1.8" aria-hidden="true" />
                <span>回答只依据资料库。没有相关内容时会明确说明，不凭空补全。</span>
              </p>
            </div>

            <div class="side-cta reveal" style="--delay: 160ms">
              <p class="eyebrow eyebrow--light">NEED A HAND?</p>
              <h3>想连着日程和账单一起问？</h3>
              <p>智能助手会查资料、调工具，也会记得家人的长期画像。</p>
              <NuxtLink to="/assistant" class="btn btn--gold btn--sm">
                去问智能助手
                <ArrowUpRight :size="15" :stroke-width="1.8" aria-hidden="true" />
              </NuxtLink>
            </div>
          </aside>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 页头 ---------- */

.library-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  align-items: end;
  gap: 36px;
  padding-top: 16px;
  margin-bottom: 26px;
}

.page-title {
  margin: 16px 0 0;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: clamp(38px, 4.4vw, 58px);
  font-weight: 700;
  line-height: 1.22;
  letter-spacing: -0.02em;
}

.page-lede {
  max-width: 620px;
  margin: 16px 0 0;
  color: var(--muted);
  font-size: 15px;
  line-height: 1.9;
}

.library-quote {
  position: relative;
  padding: 20px 22px 18px;
  border: 1px solid rgba(33, 60, 51, 0.08);
  border-radius: 24px;
  background: linear-gradient(150deg, rgba(221, 232, 220, 0.82), rgba(255, 252, 246, 0.86));
  box-shadow: var(--shadow-card);
}

.library-quote > svg {
  margin-bottom: 8px;
  color: var(--terracotta);
}

.library-quote p {
  color: var(--forest);
  font-family: var(--font-serif);
  font-size: 16.5px;
  font-weight: 600;
  line-height: 1.85;
}

.library-quote span {
  display: block;
  margin-top: 8px;
  color: var(--muted);
  font-size: 10.5px;
  letter-spacing: 0.06em;
}

.library-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 44px 24px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-lg);
  background: rgba(255, 252, 246, 0.55);
  color: var(--muted);
  font-size: 13px;
}

/* ---------- 概览 ---------- */

.overview-band {
  padding: 19px 26px 16px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: var(--radius-lg);
  background: linear-gradient(135deg, rgba(255, 252, 246, 0.97), rgba(250, 246, 237, 0.9));
  box-shadow: var(--shadow-card);
}

.overview-top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px 30px;
  padding-bottom: 13px;
  border-bottom: 1px dashed var(--line);
}

.overview-stat {
  display: flex;
  align-items: baseline;
  gap: 7px;
}

.overview-stat strong {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: -0.01em;
  font-variant-numeric: tabular-nums;
}

.overview-stat span {
  color: var(--muted);
  font-size: 11.5px;
}

.overview-updated {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: auto;
  color: var(--muted-light);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
}

.overview-chain {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  padding-top: 12px;
}

.chain-label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-right: 2px;
  color: var(--terracotta-deep);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.chain-node {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(247, 242, 232, 0.66);
  min-width: 0;
}

.chain-node small {
  color: var(--muted);
  font-size: 8.5px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  white-space: nowrap;
}

.chain-node code {
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.5;
  word-break: break-all;
}

.chain-arrow {
  color: var(--gold-deep);
  opacity: 0.7;
}

.chain-mode {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: auto;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(231, 177, 95, 0.2);
  color: var(--gold-deep);
  font-size: 10.5px;
  white-space: nowrap;
}

.chain-mode b {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

/* ---------- 布局 ---------- */

.library-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 304px;
  align-items: start;
  gap: 20px;
  margin-top: 22px;
}

.library-main {
  min-width: 0;
}

/* ---------- 提问卡片 ---------- */

.ask-card {
  padding: 22px 25px 18px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--shadow-card);
}

.ask-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 14px;
}

.ask-title-group {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.ask-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 13px;
  background: var(--sage);
  color: var(--forest);
}

.ask-title-group h2 {
  margin-top: 3px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.35;
}

.ask-note {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(221, 232, 220, 0.62);
  color: var(--forest);
  font-size: 10.5px;
  font-weight: 500;
  white-space: nowrap;
}

.ask-scope {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 10px 0 0;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.75;
}

.ask-scope > svg {
  flex: none;
  margin-top: 3px;
}

.ask-scope__link {
  color: var(--terracotta-deep);
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.ask-row {
  display: flex;
  align-items: stretch;
  gap: 10px;
}

.ask-input-wrap {
  position: relative;
  flex: 1;
  min-width: 0;
}

.ask-input-icon {
  position: absolute;
  top: 50%;
  left: 16px;
  color: var(--muted);
  transform: translateY(-50%);
  pointer-events: none;
}

.ask-input {
  width: 100%;
  height: 52px;
  padding: 0 16px 0 44px;
  border: 1px solid var(--line-strong);
  border-radius: 16px;
  outline: none;
  background: rgba(247, 242, 232, 0.62);
  color: var(--forest-deep);
  font-size: 14px;
  transition:
    border-color 0.22s ease,
    background-color 0.22s ease,
    box-shadow 0.22s ease;
}

.ask-input::placeholder {
  color: var(--muted-light);
}

.ask-input:hover {
  border-color: rgba(33, 60, 51, 0.3);
}

.ask-input:focus {
  border-color: var(--terracotta);
  background: var(--paper);
  box-shadow: 0 0 0 4px rgba(216, 111, 69, 0.11);
}

.ask-input:disabled {
  opacity: 0.68;
  cursor: wait;
}

.ask-input-wrap.has-error .ask-input {
  border-color: var(--terracotta);
}

.ask-submit {
  flex: none;
  height: 52px;
  padding-inline: 25px;
  border-radius: 16px;
  font-size: 14px;
}

.ask-inline-error {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 8px 0 0;
  color: var(--terracotta-deep);
  font-size: 12px;
}

.ask-examples {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  margin-top: 13px;
}

.ask-examples__label {
  margin-right: 2px;
  color: var(--muted);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.example-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 11px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 252, 246, 0.8);
  color: var(--forest);
  font-size: 11.5px;
  line-height: 1.5;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.22s ease,
    background-color 0.22s ease,
    color 0.22s ease,
    transform 0.22s var(--ease-out);
}

.example-chip svg {
  opacity: 0.55;
}

.example-chip:hover {
  border-color: rgba(216, 111, 69, 0.42);
  background: rgba(216, 111, 69, 0.07);
  color: var(--terracotta-deep);
  transform: translateY(-1px);
}

.example-chip:disabled {
  opacity: 0.55;
  cursor: not-allowed;
  transform: none;
}

/* ---------- 检索链路 ---------- */

.pipeline-card {
  margin-top: 13px;
  padding: 14px 18px 15px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 22px;
  background: rgba(255, 252, 246, 0.72);
  box-shadow: 0 14px 34px -32px rgba(33, 60, 51, 0.4);
}

.pipeline-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 10px;
}

.pipeline-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--terracotta-deep);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.1em;
}

.pipeline-caption {
  margin-top: 2px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 15.5px;
  font-weight: 700;
  line-height: 1.4;
}

.pipeline-total {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  line-height: 1.25;
}

.pipeline-total small {
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.06em;
}

.pipeline-total strong {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 19px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.pipeline-total__idle {
  color: var(--muted-light);
  font-size: 10.5px;
}

.pipeline-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 7px;
}

.pipeline-step {
  position: relative;
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  padding: 7px 9px;
  border: 1px solid transparent;
  border-radius: 13px;
  background: rgba(247, 242, 232, 0.68);
  transition:
    background-color 0.25s ease,
    border-color 0.25s ease;
}

.pipeline-step.is-done {
  border-color: rgba(33, 60, 51, 0.08);
  background: var(--paper);
}

.pipeline-card.is-running .pipeline-step__icon {
  animation: softPulse 1.3s ease-in-out infinite;
}

.pipeline-step__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 9px;
  background: var(--sage);
  color: var(--forest);
}

.pipeline-step.is-done .pipeline-step__icon {
  background: rgba(231, 177, 95, 0.26);
  color: var(--gold-deep);
}

.pipeline-step__body {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.pipeline-step__top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 3px 5px;
}

.pipeline-step__label {
  color: var(--forest-deep);
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}

.pipeline-step__badge {
  padding: 0 5px;
  border-radius: 5px;
  background: rgba(216, 111, 69, 0.1);
  color: var(--terracotta-deep);
  font-family: var(--font-mono);
  font-size: 8.5px;
  line-height: 1.6;
  white-space: nowrap;
}

.pipeline-step__caption {
  color: var(--muted);
  font-size: 9px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pipeline-step__time {
  flex: none;
  margin-left: auto;
  color: var(--muted);
  font-size: 9.5px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.pipeline-step.is-done .pipeline-step__time {
  color: var(--forest);
  font-weight: 600;
}

.pipeline-step__arrow {
  position: absolute;
  top: 50%;
  right: -10px;
  z-index: 2;
  padding: 1px;
  border-radius: 50%;
  background: var(--cream);
  color: var(--gold-deep);
  transform: translateY(-50%);
  box-sizing: content-box;
}

/* ---------- 结果：加载 / 占位 ---------- */

.result-region {
  margin-top: 14px;
  scroll-margin-top: 100px;
}

.result-loading {
  padding: 24px 26px;
  border-radius: 28px;
}

.result-loading__head {
  display: flex;
  align-items: center;
  gap: 12px;
}

.result-loading__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: var(--gold-soft);
  color: var(--gold-deep);
}

.result-loading h3 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
}

.result-loading p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}

.result-loading__lines {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin-top: 20px;
}

.result-loading__cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 18px;
}

.result-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 40px 24px 36px;
  border: 1px dashed var(--line-strong);
  border-radius: 28px;
  background: rgba(255, 252, 246, 0.5);
  text-align: center;
}

.result-placeholder__icon {
  display: grid;
  place-items: center;
  width: 62px;
  height: 62px;
  margin-bottom: 12px;
  border-radius: 50%;
  background: rgba(231, 177, 95, 0.26);
  color: var(--gold-deep);
}

.result-placeholder h3 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 23px;
  font-weight: 700;
}

.result-placeholder > p {
  max-width: 490px;
  margin-top: 8px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.9;
}

.placeholder-hints {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 7px;
  margin-top: 16px;
}

.placeholder-hints span {
  padding: 5px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 252, 246, 0.8);
  color: var(--muted);
  font-size: 10.5px;
  white-space: nowrap;
}

.placeholder-hints b {
  color: var(--forest);
  font-weight: 600;
}

/* ---------- 回答卡 ---------- */

.answer-card {
  padding: 24px 26px 22px;
  border: 1px solid rgba(33, 60, 51, 0.09);
  border-radius: 30px;
  background: var(--paper);
  box-shadow: var(--shadow-card);
  animation: riseIn 0.42s var(--ease-out) both;
}

.answer-card.is-fallback {
  border-color: rgba(216, 111, 69, 0.28);
  background: linear-gradient(155deg, rgba(255, 251, 243, 0.98), rgba(250, 239, 222, 0.92));
}

.result-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px 16px;
}

.result-title {
  margin-top: 6px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 28px;
  font-weight: 700;
  line-height: 1.35;
  letter-spacing: -0.01em;
}

.result-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-top: 3px;
}

.result-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 9px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.result-badge--ok {
  background: rgba(221, 232, 220, 0.85);
  color: var(--forest);
}

.result-badge--warn {
  background: rgba(216, 111, 69, 0.13);
  color: var(--terracotta-deep);
}

.result-badge--mode {
  background: rgba(231, 177, 95, 0.24);
  color: var(--gold-deep);
}

.result-question {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-top: 15px;
  padding: 10px 13px;
  border-radius: 14px;
  background: rgba(247, 242, 232, 0.72);
}

.result-question__tag {
  flex: none;
  margin-top: 3px;
  color: var(--terracotta-deep);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.result-question p {
  color: var(--forest);
  font-family: var(--font-serif);
  font-size: 15.5px;
  font-weight: 600;
  line-height: 1.65;
}

.answer-body {
  margin-top: 17px;
}

.answer-body .answer-content {
  font-size: 15.5px;
  line-height: 1.95;
}

.answer-cite-note {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 13px;
  color: var(--muted-light);
  font-size: 10.5px;
}

.answer-cite-note .citation-mark {
  vertical-align: baseline;
  margin: 0;
}

.injection-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 12px;
  padding: 8px 11px;
  border-radius: 12px;
  background: rgba(231, 177, 95, 0.18);
  color: #70501f;
  font-size: 11.5px;
  line-height: 1.7;
}

/* fallback */

.fallback-panel {
  display: flex;
  align-items: flex-start;
  gap: 15px;
  margin-top: 16px;
  padding: 18px;
  border: 1px dashed rgba(216, 111, 69, 0.36);
  border-radius: 20px;
  background: rgba(255, 252, 246, 0.72);
}

.fallback-panel__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: rgba(216, 111, 69, 0.12);
  color: var(--terracotta-deep);
}

.fallback-panel__copy {
  min-width: 0;
}

.fallback-panel__copy h3 {
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.45;
}

.fallback-answer {
  margin-top: 5px;
  color: var(--forest);
  font-size: 15px !important;
  line-height: 1.85 !important;
}

.fallback-hint {
  margin-top: 9px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.8;
}

.fallback-examples {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 9px;
}

.fallback-tool {
  margin-top: 13px;
  padding: 12px 14px;
  border: 1px solid rgba(33, 60, 51, 0.12);
  border-radius: 14px;
  background: rgba(221, 232, 220, 0.58);
}

.fallback-tool p {
  margin: 0 0 9px;
  color: var(--forest);
  font-size: 12px;
  line-height: 1.8;
}

.fallback-tool strong {
  color: var(--forest-deep);
}

.fallback-tool code {
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(255, 252, 246, 0.72);
  font-family: var(--font-mono);
  font-size: 11px;
}

/* ---------- 精排来源 ---------- */

.sources-section {
  margin-top: 24px;
  padding-top: 19px;
  border-top: 1px dashed var(--line);
}

.sources-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px 16px;
  margin-bottom: 11px;
}

.sources-head h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.35;
}

.sources-head__count {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--terracotta-soft);
  color: var(--terracotta-deep);
  font-family: var(--font-sans);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.02em;
}

.sources-sub {
  color: var(--muted);
  font-size: 10.5px;
}

.source-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 11px;
}

.source-card {
  min-width: 0;
  padding: 14px 15px 11px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: 19px;
  background: var(--paper);
  box-shadow: 0 14px 30px -28px rgba(33, 60, 51, 0.45);
  scroll-margin-top: 104px;
  transition:
    border-color 0.25s ease,
    box-shadow 0.25s ease,
    transform 0.3s var(--ease-out);
}

.source-card:hover {
  border-color: rgba(216, 111, 69, 0.32);
  box-shadow: 0 18px 32px -26px rgba(33, 60, 51, 0.45);
  transform: translateY(-2px);
}

.source-card.is-first {
  grid-column: 1 / -1;
  padding: 17px 19px 13px;
  border-color: rgba(33, 60, 51, 0.14);
  background: linear-gradient(140deg, rgba(255, 252, 246, 0.98), rgba(246, 248, 241, 0.92));
}

.source-top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.source-index {
  display: grid;
  flex: none;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 9px;
  background: var(--forest);
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: 0.02em;
}

.source-card.is-first .source-index {
  background: var(--terracotta);
}

.source-rank {
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
  font-size: 9.5px;
  white-space: nowrap;
}

.source-score {
  margin-left: auto;
  color: var(--forest);
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.source-score small {
  margin-right: 3px;
  color: var(--muted-light);
  font-size: 8px;
  font-weight: 500;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.source-title {
  margin: 9px 0 2px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 16.5px;
  font-weight: 700;
  line-height: 1.5;
}

.source-card.is-first .source-title {
  margin-top: 11px;
  font-size: 20px;
}

.source-section {
  color: var(--terracotta-deep);
  font-size: 10.5px;
  line-height: 1.55;
}

.source-scorebar {
  height: 3px;
  margin: 8px 0 9px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(33, 60, 51, 0.07);
}

.source-scorebar span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--gold), var(--terracotta));
  transition: width 0.6s var(--ease-out);
}

.source-snippet {
  color: #55635b;
  font-size: 12px;
  line-height: 1.85;
}

.source-card.is-first .source-snippet {
  font-size: 12.5px;
}

.source-more {
  margin-top: 8px;
}

.source-toggle {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 0;
  color: var(--forest);
  font-size: 10.5px;
  font-weight: 600;
  cursor: pointer;
}

.source-toggle:hover {
  color: var(--terracotta-deep);
}

.source-toggle svg {
  transition: transform 0.25s var(--ease-out);
}

.source-toggle svg.is-open {
  transform: rotate(180deg);
}

.source-content {
  margin-top: 7px;
  padding: 9px 11px;
  border-left: 2px solid var(--gold);
  border-radius: 0 10px 10px 0;
  background: rgba(247, 242, 232, 0.76);
  color: #4a5a52;
  font-size: 11.5px;
  line-height: 1.85;
}

.source-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 9px;
  padding-top: 7px;
  border-top: 1px dashed var(--line);
  color: var(--muted-light);
  font-family: var(--font-mono);
  font-size: 8.5px;
  line-height: 1.5;
  letter-spacing: 0.02em;
}

.source-foot__id {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ---------- 粗召回 ---------- */

.coarse-section {
  margin-top: 14px;
}

.coarse-toggle {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 11px 14px;
  border: 1px solid rgba(33, 60, 51, 0.1);
  border-radius: 16px;
  background: rgba(247, 242, 232, 0.62);
  color: var(--forest);
  text-align: left;
  cursor: pointer;
  transition:
    background-color 0.22s ease,
    border-color 0.22s ease;
}

.coarse-toggle:hover {
  border-color: var(--line-strong);
  background: rgba(247, 242, 232, 0.95);
}

.coarse-toggle__icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 10px;
  background: rgba(33, 60, 51, 0.07);
  color: var(--forest);
}

.coarse-toggle__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.45;
}

.coarse-toggle__main strong {
  color: var(--forest-deep);
  font-size: 12.5px;
  font-weight: 600;
}

.coarse-toggle__main small {
  color: var(--muted);
  font-size: 10px;
}

.coarse-toggle__count {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(231, 177, 95, 0.24);
  color: var(--gold-deep);
  font-size: 10px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.coarse-toggle__action {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 3px;
  color: var(--forest);
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
}

.coarse-toggle__action svg {
  transition: transform 0.25s var(--ease-out);
}

.coarse-toggle__action svg.is-open {
  transform: rotate(180deg);
}

.coarse-list {
  max-height: 540px;
  margin-top: 8px;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: rgba(255, 252, 246, 0.72);
}

.coarse-list__head {
  position: sticky;
  top: 0;
  z-index: 1;
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) 78px;
  gap: 8px;
  padding: 8px 13px;
  border-bottom: 1px solid var(--line);
  background: rgba(247, 242, 232, 0.97);
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.06em;
}

.coarse-list__head span:last-child {
  text-align: right;
}

.coarse-row {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) 78px;
  align-items: start;
  gap: 8px;
  padding: 10px 13px;
}

.coarse-row + .coarse-row {
  border-top: 1px dashed rgba(33, 60, 51, 0.09);
}

.coarse-rank {
  padding-top: 2px;
  color: var(--terracotta);
  font-family: var(--font-serif);
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.coarse-main {
  min-width: 0;
}

.coarse-title-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px 7px;
}

.coarse-title {
  color: var(--forest-deep);
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.55;
}

.coarse-section-name {
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
}

.coarse-hit {
  padding: 0 9px 1px 5px;
  border-radius: 999px;
  background: rgba(221, 232, 220, 0.9);
  color: var(--forest);
  font-size: 8.5px;
  font-weight: 600;
  line-height: 1.65;
  white-space: nowrap;
}

.coarse-snippet {
  display: -webkit-box;
  margin-top: 2px;
  overflow: hidden;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.7;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.coarse-score {
  padding-top: 2px;
  color: var(--forest);
  font-family: var(--font-mono);
  font-size: 9.5px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

/* ---------- 侧栏 ---------- */

.library-side {
  position: sticky;
  top: 96px;
  display: flex;
  flex-direction: column;
  gap: 13px;
  max-height: calc(100vh - 112px);
  overflow-y: auto;
  padding-right: 3px;
  scrollbar-width: thin;
}

.directory-card {
  padding: 20px 17px 15px;
  border-radius: 26px;
}

.directory-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
  padding: 0 3px;
}

.directory-head h3 {
  margin-top: 3px;
  color: var(--forest-deep);
  font-family: var(--font-serif);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.35;
}

.directory-count {
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
  font-size: 9.5px;
  white-space: nowrap;
}

.directory-list {
  margin-top: 8px;
}

.chapter {
  border-top: 1px dashed var(--line);
}

.chapter:first-child {
  border-top: 0;
}

.chapter__summary {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 3px;
  border-radius: 10px;
  cursor: pointer;
  list-style: none;
  transition: background-color 0.2s ease;
}

.chapter__summary::-webkit-details-marker {
  display: none;
}

.chapter__summary:hover {
  background: rgba(247, 242, 232, 0.75);
}

.chapter__num {
  flex: none;
  width: 21px;
  color: var(--terracotta);
  font-family: var(--font-serif);
  font-size: 10.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.chapter__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.4;
}

.chapter__title {
  color: var(--forest-deep);
  font-size: 12px;
  font-weight: 600;
}

.chapter__meta {
  color: var(--muted-light);
  font-size: 9px;
}

.chapter__count {
  flex: none;
  min-width: 21px;
  padding: 1px 5px;
  border-radius: 6px;
  background: rgba(33, 60, 51, 0.05);
  color: var(--muted);
  font-size: 9px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.chapter__chevron {
  flex: none;
  color: var(--muted);
  transition: transform 0.25s var(--ease-out);
}

.chapter[open] .chapter__chevron {
  transform: rotate(180deg);
}

.chapter__sections {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0 4px 8px 28px;
}

.chapter__sections li {
  display: flex;
  align-items: baseline;
  gap: 6px;
  line-height: 1.55;
}

.section-id {
  flex: none;
  width: 24px;
  color: var(--terracotta-deep);
  font-family: var(--font-mono);
  font-size: 8.5px;
}

.section-title {
  flex: 1;
  color: var(--muted);
  font-size: 10.5px;
}

.section-count {
  flex: none;
  color: var(--muted-light);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}

.directory-foot {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 7px;
  padding: 9px 4px 0;
  border-top: 1px dashed var(--line);
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}

.directory-foot svg {
  flex: none;
  margin-top: 2px;
  color: var(--gold-deep);
}

.side-cta {
  position: relative;
  overflow: hidden;
  padding: 20px 20px 18px;
  border-radius: 24px;
  background-color: var(--forest-deep);
  background-image:
    radial-gradient(360px 240px at 100% 0%, rgba(231, 177, 95, 0.25), transparent 70%),
    radial-gradient(280px 220px at 0 100%, rgba(216, 111, 69, 0.22), transparent 72%);
  color: rgba(255, 252, 246, 0.68);
}

.side-cta h3 {
  margin-top: 10px;
  color: var(--paper);
  font-family: var(--font-serif);
  font-size: 19px;
  font-weight: 600;
  line-height: 1.5;
}

.side-cta p:not(.eyebrow) {
  margin: 7px 0 14px;
  font-size: 11.5px;
  line-height: 1.8;
}

/* ---------- 响应式 ---------- */

@media (max-width: 1120px) {
  .library-head {
    grid-template-columns: minmax(0, 1fr) 280px;
    gap: 24px;
  }

  .pipeline-steps {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .pipeline-step__arrow {
    display: none;
  }

  .chain-mode {
    margin-left: 0;
  }
}

@media (max-width: 940px) {
  .library-head {
    grid-template-columns: 1fr;
    gap: 18px;
  }

  .library-quote {
    max-width: 560px;
  }

  .library-layout {
    grid-template-columns: 1fr;
  }

  .library-side {
    position: static;
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 0.72fr);
    align-items: start;
    max-height: none;
    overflow: visible;
    padding-right: 0;
  }

  .side-cta {
    align-self: start;
  }
}

@media (max-width: 700px) {
  .library-head {
    padding-top: 8px;
  }

  .page-title {
    font-size: clamp(32px, 9vw, 42px);
    margin-top: 12px;
  }

  .page-lede {
    font-size: 14px;
    margin-top: 12px;
  }

  .library-quote {
    padding: 16px 17px;
    border-radius: 20px;
  }

  .library-quote p {
    font-size: 14.5px;
  }

  .overview-band {
    padding: 15px 16px 13px;
    border-radius: 24px;
  }

  .overview-top {
    gap: 10px 20px;
  }

  .overview-stat strong {
    font-size: 24px;
  }

  .overview-updated {
    margin-left: 0;
    width: 100%;
  }

  .overview-chain {
    gap: 7px;
  }

  .chain-node {
    max-width: 100%;
  }

  .chain-arrow {
    display: none;
  }

  .chain-node code {
    font-size: 9.5px;
  }

  .ask-card {
    padding: 17px 16px 14px;
    border-radius: 24px;
  }

  .ask-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }

  .ask-note {
    align-self: flex-start;
  }

  .ask-row {
    flex-direction: column;
  }

  .ask-input {
    height: 48px;
  }

  .ask-submit {
    width: 100%;
    height: 46px;
  }

  .ask-examples {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }

  .example-chip {
    white-space: normal;
  }

  .pipeline-card {
    padding: 12px 13px 13px;
    border-radius: 20px;
  }

  .pipeline-steps {
    grid-template-columns: 1fr;
  }

  .pipeline-step {
    padding: 7px 9px;
  }

  .pipeline-step__caption {
    font-size: 9.5px;
  }

  .answer-card {
    padding: 18px 16px 16px;
    border-radius: 24px;
  }

  .result-title {
    font-size: 23px;
  }

  .result-question {
    margin-top: 11px;
  }

  .result-question p {
    font-size: 14px;
  }

  .fallback-panel {
    flex-direction: column;
    gap: 10px;
    padding: 14px;
  }

  .source-grid {
    grid-template-columns: 1fr;
  }

  .source-card.is-first {
    grid-column: auto;
    padding: 14px 15px 11px;
  }

  .source-card.is-first .source-title {
    font-size: 17px;
  }

  .coarse-toggle {
    flex-wrap: wrap;
    padding: 10px 11px;
  }

  .coarse-toggle__action {
    margin-left: auto;
  }

  .coarse-list {
    max-height: 460px;
  }

  .coarse-list__head,
  .coarse-row {
    grid-template-columns: 30px minmax(0, 1fr) 62px;
    gap: 6px;
    padding-inline: 10px;
  }

  .coarse-toggle__main small {
    font-size: 9.5px;
  }

  .coarse-toggle__count {
    display: none;
  }

  .library-side {
    display: flex;
    flex-direction: column;
  }

  .directory-card,
  .side-cta {
    width: 100%;
  }

  .result-loading {
    padding: 18px 16px;
  }

  .result-loading__cards {
    grid-template-columns: 1fr;
  }

  .result-placeholder {
    padding: 28px 16px 24px;
  }

  .result-placeholder h3 {
    font-size: 21px;
  }
}

@media (max-width: 420px) {
  .overview-stat strong {
    font-size: 22px;
  }

  .overview-stat span {
    font-size: 10.5px;
  }

  .ask-title-group h2 {
    font-size: 19px;
  }

  .pipeline-total strong {
    font-size: 17px;
  }

  .source-foot {
    font-size: 8px;
  }
}
</style>
