<script setup lang="ts">
import { AlertCircle, RefreshCw } from 'lucide-vue-next'

withDefaults(
  defineProps<{
    title?: string
    message?: string
    retryLabel?: string
    retrying?: boolean
    compact?: boolean
  }>(),
  {
    title: '暂时没有连上家庭服务',
    message: '',
    retryLabel: '再试一次',
    retrying: false,
    compact: false
  }
)

const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="error-notice" :class="{ 'is-compact': compact }" role="alert">
    <div class="error-notice__icon">
      <AlertCircle :size="compact ? 18 : 24" :stroke-width="1.8" />
    </div>
    <div class="error-notice__body">
      <h3 class="error-notice__title">{{ title }}</h3>
      <p class="error-notice__message">{{ message || '请检查网络后再试。' }}</p>
      <button
        class="btn btn--outline btn--sm error-notice__retry"
        type="button"
        :disabled="retrying"
        @click="emit('retry')"
      >
        <RefreshCw :size="14" :class="{ spin: retrying }" />
        {{ retrying ? '正在重试…' : retryLabel }}
      </button>
    </div>
  </div>
</template>
