<script setup lang="ts">
import { computed, ref } from 'vue'
import { AlertCircle, ChevronDown, CircleCheck, Wrench } from 'lucide-vue-next'
import type { ToolCall } from '~/types/api'
import { formatJson, formatLatency } from '~/utils/format'

const props = withDefaults(
  defineProps<{
    calls: ToolCall[]
    defaultOpen?: boolean
  }>(),
  { defaultOpen: false }
)

const open = ref(props.defaultOpen)

const totalMs = computed(() =>
  props.calls.reduce((sum, call) => sum + (Number(call.duration_ms) || 0), 0)
)
const errorCount = computed(() => props.calls.filter((call) => call.status === 'error').length)
</script>

<template>
  <div class="tool-trace" :class="{ 'is-open': open }">
    <button
      class="tool-trace__toggle"
      type="button"
      :aria-expanded="open"
      @click="open = !open"
    >
      <span class="tool-trace__icon"><Wrench :size="13" :stroke-width="1.8" aria-hidden="true" /></span>
      <span class="tool-trace__title">工具执行轨迹</span>
      <span class="tool-trace__meta">
        {{ calls.length }} 步<span v-if="totalMs"> · {{ formatLatency(totalMs) }}</span>
        <span v-if="errorCount" class="tool-trace__err"> · {{ errorCount }} 步出错</span>
      </span>
      <ChevronDown :size="15" :stroke-width="1.8" class="tool-trace__chevron" aria-hidden="true" />
    </button>

    <Transition name="expand">
      <div v-if="open" class="tool-trace__body">
        <div
          v-for="(call, idx) in calls"
          :key="`${call.name}-${idx}`"
          class="tool-call"
          :class="{ 'is-error': call.status === 'error' }"
        >
          <div class="tool-call__head">
            <span class="tool-call__status">
              <AlertCircle v-if="call.status === 'error'" :size="15" :stroke-width="1.8" aria-hidden="true" />
              <CircleCheck v-else :size="15" :stroke-width="1.8" aria-hidden="true" />
            </span>
            <span class="tool-call__label">{{ call.label || call.name }}</span>
            <code class="tool-call__name">{{ call.name }}</code>
            <span v-if="call.duration_ms !== undefined && call.duration_ms !== null" class="tool-call__duration">
              {{ formatLatency(call.duration_ms) }}
            </span>
          </div>
          <div class="tool-call__row">
            <span class="tool-call__key">入参</span>
            <code class="tool-call__args">{{ formatJson(call.arguments) }}</code>
          </div>
          <div v-if="call.result" class="tool-call__row">
            <span class="tool-call__key">结果</span>
            <pre class="tool-call__result">{{ call.result }}</pre>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>
