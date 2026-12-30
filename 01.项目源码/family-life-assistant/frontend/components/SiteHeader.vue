<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BookOpen, Brain, House, Menu, Sparkles, Users, X } from 'lucide-vue-next'

const route = useRoute()
const menuOpen = ref(false)

const navItems = [
  { to: '/', label: '首页', icon: House },
  { to: '/assistant', label: '智能助手', icon: Sparkles },
  { to: '/library', label: '家庭资料库', icon: BookOpen },
  { to: '/memory', label: '记忆中心', icon: Brain }
]

function isActive(to: string) {
  return to === '/' ? route.path === '/' : route.path.startsWith(to)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') menuOpen.value = false
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
  }
)
</script>

<template>
  <header class="site-header">
    <div class="container nav-shell">
      <NuxtLink to="/" class="brand" aria-label="拾光家 · 返回家庭首页" @click="menuOpen = false">
        <BrandMark :size="42" />
        <span class="brand-text">
          <span class="brand-name">拾光家</span>
          <span class="brand-sub">SHIGUANG HOME</span>
        </span>
      </NuxtLink>

      <nav class="nav-links" aria-label="主导航">
        <NuxtLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          :class="{ 'is-active': isActive(item.to) }"
          :aria-current="isActive(item.to) ? 'page' : undefined"
        >
          <component :is="item.icon" :size="16" :stroke-width="1.8" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </NuxtLink>
      </nav>

      <div class="nav-actions">
        <span class="family-pill" title="张先生一家 · 这个家的日常都收在这里">
          <span class="family-pill__icon"><Users :size="14" :stroke-width="1.8" aria-hidden="true" /></span>
          <span class="family-pill__name">张先生一家</span>
          <span class="family-pill__dot" aria-hidden="true" />
        </span>
        <button
          class="nav-toggle"
          type="button"
          :aria-label="menuOpen ? '关闭导航菜单' : '打开导航菜单'"
          :aria-expanded="menuOpen"
          aria-controls="mobile-nav"
          @click="menuOpen = !menuOpen"
        >
          <X v-if="menuOpen" :size="20" :stroke-width="1.8" />
          <Menu v-else :size="20" :stroke-width="1.8" />
        </button>
      </div>
    </div>

    <Transition name="drop">
      <nav v-if="menuOpen" id="mobile-nav" class="mobile-nav" aria-label="移动端导航">
        <NuxtLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="mobile-nav-link"
          :class="{ 'is-active': isActive(item.to) }"
          :aria-current="isActive(item.to) ? 'page' : undefined"
          @click="menuOpen = false"
        >
          <component :is="item.icon" :size="17" :stroke-width="1.8" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </NuxtLink>
        <p class="mobile-nav__foot">把琐碎交给助手，把时间留给家人。</p>
      </nav>
    </Transition>
  </header>
</template>
