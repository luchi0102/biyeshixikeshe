<script setup lang="ts">
import { computed } from 'vue'
import type { FamilyMember } from '~/types/api'

const props = withDefaults(
  defineProps<{
    member: Pick<FamilyMember, 'avatar' | 'name' | 'role' | 'color'> & Partial<FamilyMember>
    size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl'
    solid?: boolean
  }>(),
  { size: 'md', solid: false }
)

const initial = computed(() => {
  const raw = String(props.member.avatar || props.member.name || props.member.role || '家').trim()
  return raw.slice(0, 1) || '家'
})

const avatarStyle = computed(() => ({
  '--member-color': props.member.color || '#D86F45'
}))
</script>

<template>
  <span
    class="member-avatar"
    :class="[`member-avatar--${size}`, { 'is-solid': solid }]"
    :style="avatarStyle"
    aria-hidden="true"
  >
    {{ initial }}
  </span>
</template>
