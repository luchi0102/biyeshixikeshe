<script setup lang="ts">
import { ArrowUpRight } from 'lucide-vue-next'

const year = new Date().getFullYear()
</script>

<template>
  <footer class="site-footer">
    <div class="container">
      <div class="footer-panel">
        <div class="footer-top">
          <div class="footer-brand-col">
            <div class="footer-brand">
              <BrandMark :size="46" tone="light" />
              <div>
                <p class="footer-name">拾光家</p>
                <p class="footer-sub">SHIGUANG FAMILY ASSISTANT</p>
              </div>
            </div>
            <p class="footer-slogan">把琐碎交给助手，<br />把时间留给家人。</p>
            <p class="footer-desc">
              基于 LangChain 与 RAG 的家庭生活小助手。为张先生一家收好资料、日程、账单和记忆，
              也为每一次“家里的小事”留个可靠的答案。
            </p>
            <NuxtLink to="/assistant" class="btn btn--gold">
              问问家庭助手
              <ArrowUpRight :size="16" :stroke-width="1.8" aria-hidden="true" />
            </NuxtLink>
          </div>

          <div class="footer-cols">
            <div class="footer-col">
              <p class="footer-col-title">四处看看</p>
              <NuxtLink to="/">家庭首页</NuxtLink>
              <NuxtLink to="/assistant">智能助手</NuxtLink>
              <NuxtLink to="/library">家庭资料库</NuxtLink>
              <NuxtLink to="/memory">记忆中心</NuxtLink>
            </div>
            <div class="footer-col">
              <p class="footer-col-title">关于这个小家</p>
              <p>5 位家人 · 12 章家庭资料 · 3 层记忆</p>
              <p>会查资料，也会记事；<br />没有依据时，不凭空作答。</p>
              <p class="footer-motto">FAMILY LIFE, SIMPLIFIED.</p>
            </div>
          </div>
        </div>

        <div class="footer-bottom">
          <span>© {{ year }} 拾光家 · 课程设计演示作品</span>
          <span>人物、电话、地址、医疗与订单信息均为虚构 · 邮箱使用 example.com</span>
        </div>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.footer-brand-col {
  min-width: 0;
}

.footer-motto {
  color: var(--gold) !important;
  font-size: 10.5px !important;
  font-weight: 600;
  letter-spacing: 0.18em;
}

@media (max-width: 920px) {
  .footer-cols {
    padding-top: 0;
  }
}
</style>
