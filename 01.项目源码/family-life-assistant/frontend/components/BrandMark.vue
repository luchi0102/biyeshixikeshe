<script setup lang="ts">
/**
 * 拾光家品牌标记：屋顶 + 升起的太阳 + 一扇小窗。
 * 赤陶橙太阳、森林绿线条；tone="light" 用于深色页脚。
 */
withDefaults(
  defineProps<{
    size?: number
    tone?: 'dark' | 'light'
  }>(),
  { size: 40, tone: 'dark' }
)
</script>

<template>
  <svg
    class="brand-mark"
    :width="size"
    :height="size"
    viewBox="0 0 56 56"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <!-- 升起的太阳 -->
    <circle cx="43" cy="12" r="4.8" fill="#D86F45" />
    <g
      :stroke="tone === 'light' ? '#F3DDB8' : '#D86F45'"
      stroke-width="1.7"
      stroke-linecap="round"
    >
      <path d="M43 3.6v1.8" />
      <path d="M52 12h-1.8" />
      <path d="M49.4 5.6 48.1 6.9" />
      <path d="M49.4 18.4l-1.3-1.3" />
    </g>
    <!-- 屋顶 -->
    <path
      d="M7.5 30 28 11l20.5 19"
      :stroke="tone === 'light' ? '#FFFCF6' : '#213C33'"
      stroke-width="3.3"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <!-- 屋身 -->
    <path
      d="M13 27.5v19h30v-19"
      :stroke="tone === 'light' ? '#FFFCF6' : '#213C33'"
      stroke-width="3.3"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <!-- 小窗 -->
    <rect
      x="24"
      y="32.5"
      width="9"
      height="9.5"
      rx="2.2"
      fill="#E7B15F"
      :stroke="tone === 'light' ? '#FFFCF6' : '#213C33'"
      stroke-width="2"
    />
    <path d="M28.5 32.5v9.5M24 37.2h9" stroke="#213C33" stroke-width="1.6" />
    <!-- 地面 -->
    <path
      d="M9 47.5h38"
      :stroke="tone === 'light' ? '#87A393' : '#8FA999'"
      stroke-width="2.4"
      stroke-linecap="round"
      opacity=".85"
    />
  </svg>
</template>
