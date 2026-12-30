<script setup lang="ts">
/**
 * 首页手绘感 hero 插画：拱形窗里的小屋、太阳、绿植，
 * 以及三张随风轻轻飘起的家庭便签（降压药 / 带伞 / 钢琴课）。
 * 全部为 inline SVG，无外网图片依赖。
 */
</script>

<template>
  <div class="hero-illustration" aria-hidden="true">
    <svg
      class="hero-svg"
      viewBox="0 0 560 540"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      focusable="false"
    >
      <defs>
        <linearGradient id="heroArch" x1="292" y1="42" x2="292" y2="502" gradientUnits="userSpaceOnUse">
          <stop stop-color="#EEF2E8" />
          <stop offset="1" stop-color="#D8E5D6" />
        </linearGradient>
        <linearGradient id="heroWindow" x1="220" y1="350" x2="286" y2="420" gradientUnits="userSpaceOnUse">
          <stop stop-color="#FCEBCF" />
          <stop offset="1" stop-color="#F1CA89" />
        </linearGradient>
      </defs>

      <!-- 拱形背景 -->
      <path d="M108 502V252C108 128 192 42 292 42s184 86 184 210v250Z" fill="url(#heroArch)" />
      <path
        d="M129 495V255C129 143 204 65 292 65s163 78 163 190v240"
        stroke="#C6D8C4"
        stroke-width="1.4"
        stroke-dasharray="1 10"
        stroke-linecap="round"
        opacity=".9"
      />

      <!-- 升起的太阳 -->
      <g class="hero-sun">
        <circle cx="412" cy="122" r="56" fill="#E7B15F" opacity=".18" />
        <circle cx="412" cy="122" r="38" fill="#E7B15F" />
        <g stroke="#E7B15F" stroke-width="4" stroke-linecap="round">
          <path d="M412 66v-12" />
          <path d="M412 178v12" />
          <path d="M356 122h-12" />
          <path d="M468 122h12" />
          <path d="M372 82l-9-9" />
          <path d="M452 162l9 9" />
          <path d="M452 82l9-9" />
          <path d="M372 162l-9 9" />
        </g>
      </g>

      <!-- 两只小鸟 -->
      <g stroke="#5D776C" stroke-width="2" stroke-linecap="round" opacity=".55">
        <path d="M318 92c5-5 9-5 13 0 4-5 8-5 13 0" />
        <path d="M344 108c4-4 7-4 10 0 3-4 6-4 10 0" />
      </g>

      <!-- 地面与草丛 -->
      <ellipse cx="292" cy="486" rx="180" ry="24" fill="#C7D8C4" />
      <ellipse cx="292" cy="484" rx="128" ry="15" fill="#213C33" opacity=".08" />
      <g>
        <circle cx="154" cy="478" r="25" fill="#A7BFA9" />
        <circle cx="181" cy="469" r="29" fill="#B6CCB5" />
        <circle cx="211" cy="480" r="22" fill="#93B09E" />
        <path d="M166 466c3-10 12-16 22-16M196 458c6-7 15-10 24-8" stroke="#5F7F6E" stroke-width="2" stroke-linecap="round" opacity=".7" />
      </g>
      <g>
        <circle cx="379" cy="480" r="22" fill="#93B09E" />
        <circle cx="405" cy="469" r="29" fill="#B6CCB5" />
        <circle cx="434" cy="479" r="25" fill="#A7BFA9" />
        <path d="M392 460c7-8 16-11 26-10M424 466c4-8 12-13 22-14" stroke="#5F7F6E" stroke-width="2" stroke-linecap="round" opacity=".7" />
      </g>

      <!-- 烟囱与炊烟 -->
      <path d="M371 200c-9-12 8-17 0-29s9-16 4-29" stroke="#FFFCF6" stroke-width="5" stroke-linecap="round" opacity=".85" />
      <rect x="358" y="212" width="24" height="66" rx="3" fill="#28453B" />
      <rect x="353" y="206" width="34" height="10" rx="4" fill="#D86F45" />

      <!-- 小屋 -->
      <rect x="180" y="306" width="224" height="174" rx="10" fill="#FFFCF6" stroke="#213C33" stroke-width="3" />

      <!-- 常春藤 -->
      <g>
        <path d="M195 333c11 22-5 34 5 53s-3 28 7 45" stroke="#6C8C7C" stroke-width="2.4" stroke-linecap="round" />
        <ellipse cx="203" cy="350" rx="7" ry="3.8" transform="rotate(-32 203 350)" fill="#8EAB97" />
        <ellipse cx="195" cy="369" rx="7" ry="3.8" transform="rotate(26 195 369)" fill="#A1BAA5" />
        <ellipse cx="205" cy="389" rx="7" ry="3.8" transform="rotate(-34 205 389)" fill="#86A392" />
        <ellipse cx="197" cy="410" rx="7" ry="3.8" transform="rotate(24 197 410)" fill="#9DB8A5" />
      </g>

      <!-- 小窗 -->
      <rect x="214" y="346" width="78" height="76" rx="14" fill="url(#heroWindow)" stroke="#213C33" stroke-width="3" />
      <path d="M253 346v76M214 384h78" stroke="#213C33" stroke-width="2.6" />
      <path d="M228 368l16-11M232 379l26-18" stroke="#FFFCF6" stroke-width="3" stroke-linecap="round" opacity=".7" />
      <rect x="208" y="421" width="90" height="9" rx="4.5" fill="#E7B15F" stroke="#213C33" stroke-width="1.2" stroke-opacity=".2" />

      <!-- 门边小灯 -->
      <path d="M301 374v13" stroke="#213C33" stroke-width="2.4" stroke-linecap="round" />
      <circle cx="301" cy="399" r="12" fill="#E7B15F" opacity=".22" />
      <path d="M291 391h20l-4.5 13h-11Z" fill="#E7B15F" stroke="#213C33" stroke-width="1.8" stroke-linejoin="round" />

      <!-- 赤陶橙小门 -->
      <path d="M310 480V394c0-19 14-34 33-34s33 15 33 34v86Z" fill="#D86F45" stroke="#213C33" stroke-width="3" stroke-linejoin="round" />
      <path d="M320 480V396c0-13 10-25 23-25s23 12 23 25v84" stroke="#FFFCF6" stroke-width="2" stroke-linecap="round" opacity=".38" />
      <text x="343" y="421" text-anchor="middle" font-size="10" font-weight="600" fill="#FFFCF6" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif" letter-spacing="1">502</text>
      <circle cx="364" cy="440" r="4.2" fill="#F5D9A8" stroke="#213C33" stroke-width="1.5" />
      <rect x="300" y="476" width="86" height="11" rx="5.5" fill="#CDBD9F" />

      <!-- 森林绿屋顶 -->
      <path d="M140 316 292 184l152 132Z" fill="#2C483E" stroke="#213C33" stroke-width="3" stroke-linejoin="round" />
      <path d="M199 300 292 220l93 80" stroke="#456456" stroke-width="2.4" stroke-linecap="round" opacity=".85" />
      <path d="M252 300l40-34 40 34" stroke="#456456" stroke-width="2" stroke-linecap="round" opacity=".55" />
      <path d="M148 316h288" stroke="#E7B15F" stroke-width="3" stroke-linecap="round" opacity=".88" />

      <!-- 左侧盆栽 -->
      <g>
        <path d="M134 448c-5-25 0-44 10-60M134 448c-8-17-18-30-30-40M134 448c10-20 23-32 38-38" stroke="#4F7263" stroke-width="2.6" stroke-linecap="round" />
        <ellipse cx="145" cy="398" rx="13" ry="7" transform="rotate(-38 145 398)" fill="#86A392" />
        <ellipse cx="111" cy="412" rx="13" ry="7" transform="rotate(28 111 412)" fill="#A1BAA5" />
        <ellipse cx="164" cy="414" rx="14" ry="7" transform="rotate(-22 164 414)" fill="#6F917F" />
        <ellipse cx="130" cy="430" rx="11" ry="6" transform="rotate(38 130 430)" fill="#9DB8A5" />
        <path d="M106 456h56l-8 40h-40Z" fill="#D86F45" stroke="#213C33" stroke-width="2.5" stroke-linejoin="round" />
        <rect x="102" y="448" width="64" height="13" rx="6" fill="#E08A65" stroke="#213C33" stroke-width="2.5" />
      </g>

      <!-- 右侧小花 -->
      <g>
        <path d="M444 464c0-14 4-24 10-34M444 464c-5-11-12-18-20-22M444 464c8-12 17-18 26-21" stroke="#6D8B79" stroke-width="2.2" stroke-linecap="round" />
        <circle cx="455" cy="426" r="5.5" fill="#E7B15F" />
        <circle cx="455" cy="426" r="2" fill="#D86F45" />
        <circle cx="424" cy="440" r="5" fill="#D86F45" />
        <circle cx="424" cy="440" r="1.8" fill="#FFFCF6" />
        <circle cx="470" cy="440" r="5" fill="#E7B15F" />
        <path d="M428 464h34l-5 26h-24Z" fill="#E7B15F" stroke="#213C33" stroke-width="2.2" stroke-linejoin="round" />
        <rect x="424" y="458" width="42" height="10" rx="5" fill="#F1C880" stroke="#213C33" stroke-width="2.2" />
      </g>

      <!-- 便签 A：降压药 -->
      <g transform="rotate(-6 82 291)">
        <g class="hero-note hero-note--a">
          <rect x="21" y="263" width="132" height="78" rx="15" fill="#213C33" opacity=".1" />
          <rect x="14" y="252" width="132" height="78" rx="14" fill="#FFFCF6" stroke="#213C33" stroke-opacity=".12" />
          <rect x="26" y="264" width="42" height="17" rx="8.5" fill="#F6DCC6" />
          <text x="47" y="276" text-anchor="middle" font-size="9.5" font-weight="600" fill="#B95730" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif">07:30</text>
          <circle cx="131" cy="266" r="3.4" fill="#D86F45" />
          <text x="26" y="302" font-size="13.5" font-weight="600" fill="#213C33" font-family="'Noto Serif SC', 'SimSun', serif">早餐后 · 降压药</text>
          <text x="26" y="320" font-size="10" fill="#6B766F" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif">1 片 · 温水送服</text>
        </g>
      </g>

      <!-- 便签 B：带伞 -->
      <g transform="rotate(5 491 232)">
        <g class="hero-note hero-note--b">
          <rect x="441" y="209" width="118" height="64" rx="14" fill="#213C33" opacity=".1" />
          <rect x="434" y="198" width="118" height="64" rx="14" fill="#FFFCF6" stroke="#213C33" stroke-opacity=".12" />
          <circle cx="540" cy="211" r="3.2" fill="#E7B15F" />
          <path d="M446 224c2-9 9-14 17-14s15 5 17 14Z" fill="#D86F45" />
          <path d="M463 224v15c0 5 8 5 8-1" stroke="#213C33" stroke-width="2" stroke-linecap="round" />
          <text x="486" y="222" font-size="13" font-weight="600" fill="#213C33" font-family="'Noto Serif SC', 'SimSun', serif">出门带伞</text>
          <text x="486" y="240" font-size="10" fill="#6B766F" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif">明天有小雨</text>
        </g>
      </g>

      <!-- 便签 C：钢琴课 -->
      <g transform="rotate(-4 482 371)">
        <g class="hero-note hero-note--c">
          <rect x="425" y="343" width="128" height="76" rx="14" fill="#213C33" opacity=".1" />
          <rect x="418" y="332" width="128" height="76" rx="14" fill="#FFFCF6" stroke="#213C33" stroke-opacity=".12" />
          <rect x="430" y="344" width="38" height="17" rx="8.5" fill="#F4E7CC" />
          <text x="449" y="356" text-anchor="middle" font-size="9.5" font-weight="600" fill="#9A6B25" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif">周三</text>
          <circle cx="533" cy="346" r="3.4" fill="#D86F45" />
          <text x="430" y="381" font-size="13.5" font-weight="600" fill="#213C33" font-family="'Noto Serif SC', 'SimSun', serif">钢琴课 · 小雨</text>
          <text x="430" y="399" font-size="10" fill="#6B766F" font-family="'Noto Sans SC', 'Microsoft YaHei', sans-serif">17:30 · 博雅琴行</text>
          <g transform="translate(522 366)" fill="#D86F45">
            <circle cx="0" cy="8" r="3.2" />
            <rect x="2.6" y="-5" width="1.8" height="13" rx=".9" />
            <path d="M4.4-5c5 0 8 2 8 6" stroke="#D86F45" stroke-width="1.8" fill="none" stroke-linecap="round" />
          </g>
        </g>
      </g>

      <!-- 零星的小星光 -->
      <g stroke="#D86F45" stroke-width="2" stroke-linecap="round" opacity=".75">
        <path d="M496 92v14M489 99h14" />
        <path d="M72 216v10M67 221h10" />
      </g>
      <circle cx="72" cy="390" r="4" fill="#E7B15F" />
      <circle cx="512" cy="302" r="3" fill="#E7B15F" opacity=".8" />
      <circle cx="92" cy="146" r="2.4" fill="#D86F45" opacity=".6" />
      <path d="M60 470c12 10 27 12 42 6" stroke="#D86F45" stroke-width="2" stroke-linecap="round" stroke-dasharray="1 8" opacity=".6" />
    </svg>
  </div>
</template>

<style scoped>
.hero-illustration {
  position: relative;
  width: 100%;
  max-width: 560px;
  margin-left: auto;
}

.hero-svg {
  width: 100%;
  height: auto;
  overflow: visible;
}

.hero-note {
  animation: noteFloat 7.2s ease-in-out infinite;
  will-change: transform;
}

.hero-note--b {
  animation-duration: 8.4s;
  animation-delay: -2.4s;
}

.hero-note--c {
  animation-duration: 7.7s;
  animation-delay: -4.8s;
}

.hero-sun {
  transform-box: fill-box;
  transform-origin: center;
  animation: sunBreath 7s ease-in-out infinite;
}

@keyframes noteFloat {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-7px);
  }
}

@keyframes sunBreath {
  0%,
  100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.045);
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-note,
  .hero-sun {
    animation: none;
  }
}

@media (max-width: 720px) {
  .hero-illustration {
    max-width: 480px;
    margin-inline: auto;
  }
}
</style>
