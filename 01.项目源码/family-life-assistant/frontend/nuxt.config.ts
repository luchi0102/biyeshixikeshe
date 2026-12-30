// 拾光家 · Nuxt 4 配置
// 采用项目根目录作为 srcDir（app.vue / pages / layouts / components 等均在根目录），
// 与 Nuxt 4 的 app/ 目录结构等价，便于课程设计文档对照页面文件。
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  ssr: true,
  srcDir: '.',
  telemetry: false,
  devtools: { enabled: false },

  css: ['~/assets/css/main.css'],

  runtimeConfig: {
    public: {
      // 可用 NUXT_PUBLIC_API_BASE 覆盖；默认指向本地 FastAPI
      apiBase: process.env.NUXT_PUBLIC_API_BASE || 'http://127.0.0.1:8000'
    }
  },

  app: {
    head: {
      htmlAttrs: { lang: 'zh-CN' },
      title: '家庭生活小助手',
      titleTemplate: '%s · 拾光家',
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1, viewport-fit=cover' },
        {
          name: 'description',
          content:
            '拾光家——基于 LangChain 与 RAG 的家庭生活小助手。把资料、日程、账单和家人的偏好收进一处，会记事、会查资料，也会帮你办事。'
        },
        { name: 'theme-color', content: '#F7F2E8' },
        { name: 'color-scheme', content: 'light' },
        { property: 'og:title', content: '拾光家 · 家庭生活小助手' },
        {
          property: 'og:description',
          content: '把琐碎交给助手，把时间留给家人。'
        },
        { property: 'og:type', content: 'website' },
        { property: 'og:locale', content: 'zh_CN' }
      ],
      link: [
        { rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' },
        { rel: 'mask-icon', href: '/favicon.svg', color: '#D86F45' }
      ]
    },
    pageTransition: { name: 'page', mode: 'out-in' }
  },

  nitro: {
    compressPublicAssets: true
  }
})
