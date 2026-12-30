<script setup lang="ts">
import { BookMarked } from 'lucide-vue-next'
import type { Source } from '~/types/api'
import { formatScore } from '~/utils/format'

withDefaults(
  defineProps<{
    sources: Source[]
    title?: string
  }>(),
  { title: '参考来源' }
)
</script>

<template>
  <section class="chat-sources" aria-label="引用来源">
    <header class="chat-sources__head">
      <BookMarked :size="14" :stroke-width="1.8" aria-hidden="true" />
      <span>{{ title }}</span>
      <span class="chat-sources__count">{{ sources.length }} 条</span>
    </header>
    <div class="chat-sources__grid">
      <article
        v-for="source in sources"
        :key="`${source.index}-${source.chunk_id || source.title}`"
        class="chat-source"
      >
        <div class="chat-source__top">
          <span class="chat-source__index">{{ String(source.index).padStart(2, '0') }}</span>
          <span v-if="source.rerank_score !== undefined && source.rerank_score !== null" class="chat-source__score">
            精排 {{ formatScore(source.rerank_score) }}
          </span>
        </div>
        <h4 class="chat-source__title">{{ source.title }}</h4>
        <p class="chat-source__section">{{ source.section }}</p>
        <p class="chat-source__snippet">{{ source.snippet }}</p>
      </article>
    </div>
  </section>
</template>
