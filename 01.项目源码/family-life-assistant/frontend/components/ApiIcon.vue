<script setup lang="ts">
import { computed, type Component } from 'vue'
import {
  BookOpen,
  CalendarDays,
  CloudRain,
  CloudSun,
  Mail,
  Pill,
  ReceiptText,
  Snowflake,
  Sparkles,
  Sun,
  Umbrella
} from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    name?: string
    size?: number
    strokeWidth?: number
  }>(),
  { name: 'sparkles', size: 18, strokeWidth: 1.8 }
)

const ICONS: Record<string, Component> = {
  sunny: Sun,
  cloudy: CloudSun,
  rain: CloudRain,
  snow: Snowflake,
  umbrella: Umbrella,
  pill: Pill,
  book: BookOpen,
  receipt: ReceiptText,
  sparkles: Sparkles,
  mail: Mail,
  calendar: CalendarDays
}

const icon = computed<Component>(() => ICONS[props.name] || Sparkles)
</script>

<template>
  <component :is="icon" :size="size" :stroke-width="strokeWidth" aria-hidden="true" />
</template>
