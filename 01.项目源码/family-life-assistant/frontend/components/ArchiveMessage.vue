<script setup lang="ts">
import { computed } from 'vue'
import { Clock3 } from 'lucide-vue-next'
import type { FamilyMember, HistoryMessage } from '~/types/api'
import { formatDateTime, formatLatency, renderAnswer } from '~/utils/format'

const props = defineProps<{
  message: HistoryMessage
  member?: FamilyMember | null
  index?: number
}>()

const isUser = computed(() => props.message.role === 'user')
const timeLabel = computed(() => {
  if (props.message.created_at) return formatDateTime(props.message.created_at)
  return typeof props.index === 'number' ? `第 ${props.index + 1} 条` : '历史存档'
})
</script>

<template>
  <article class="archive-msg" :class="isUser ? 'is-user' : 'is-assistant'">
    <header class="archive-msg__head">
      <div class="archive-msg__who">
        <span v-if="isUser" class="archive-msg__avatar">
          <MemberAvatar v-if="member" :member="member" size="xs" />
          <span v-else class="archive-msg__you">我</span>
        </span>
        <span v-else class="archive-msg__avatar archive-msg__avatar--bot">
          <BrandMark :size="24" />
        </span>
        <span class="archive-msg__role">{{ isUser ? '提问' : '拾光家' }}</span>
        <span v-if="!isUser && message.mode === 'scripted'" class="mini-tag">离线演示</span>
      </div>
      <span class="archive-msg__time">{{ timeLabel }}</span>
    </header>

    <div class="archive-msg__body">
      <div v-if="isUser" class="archive-msg__user-bubble">{{ message.content }}</div>
      <template v-else>
        <div class="archive-msg__answer answer-content" v-html="renderAnswer(message.content)" />
        <ChatSources v-if="message.sources?.length" :sources="message.sources" title="引用来源" />
        <ToolTrace v-if="message.tool_calls?.length" :calls="message.tool_calls" />
        <div v-if="message.latency_ms != null || message.mode" class="archive-msg__meta">
          <span v-if="message.latency_ms != null">
            <Clock3 :size="12" :stroke-width="1.8" aria-hidden="true" />
            回应耗时 {{ formatLatency(message.latency_ms) }}
          </span>
          <span v-if="message.mode">mode: {{ message.mode }}</span>
        </div>
      </template>
    </div>
  </article>
</template>
