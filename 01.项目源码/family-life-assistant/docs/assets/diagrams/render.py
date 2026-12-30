# -*- coding: utf-8 -*-
"""重新渲染拾光家 5 张信息图（HTML/CSS → 2x PNG），并做版面自检。

用法（在本目录执行）：
    python render.py                  # 渲染全部 5 张并自检
    python render.py architecture     # 只渲染指定图（可多个）

依赖：pip install playwright pillow；本机使用 Microsoft Edge（Chromium 内核）无头渲染，
不需要另外下载浏览器。Windows 下默认查找 Edge，其他平台回退到 Playwright 自带 Chromium。

自检内容：
  1. 画布宽度 1150 CSS px，导出 2300 px 宽（2x）；
  2. Noto Serif SC / Noto Sans SC 字体已加载；
  3. 无元素越出画布、无被 overflow 裁掉的文本、无同级卡片实质重叠。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
NAMES = ["architecture", "rag_flow", "agent_flow", "memory_architecture", "database_er"]
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

AUDIT_JS = r"""
() => {
  const canvas = document.querySelector('.canvas');
  const cr = canvas.getBoundingClientRect();
  const issues = [];
  const describe = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    if (el.className && typeof el.className === 'string') s += '.' + el.className.trim().split(/\s+/).slice(0, 3).join('.');
    const txt = (el.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 32);
    return s + (txt ? ' "' + txt + '"' : '');
  };
  const all = Array.from(document.querySelectorAll('.canvas *'));
  for (const el of all) {
    if (el.closest('svg')) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 0.5 || r.height < 0.5) continue;
    if (r.left < cr.left - 1 || r.right > cr.right + 0.5 || r.top < cr.top - 0.5 || r.bottom > cr.bottom + 0.5) {
      issues.push({ type: 'outside-canvas', el: describe(el) });
    }
    if (el.clientWidth > 0 && el.clientHeight > 0) {
      const ox = cs.overflowX, oy = cs.overflowY;
      if ((ox === 'hidden' || ox === 'clip' || ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 2) {
        issues.push({ type: 'clipped-x', el: describe(el) });
      }
      if ((oy === 'hidden' || oy === 'clip' || oy === 'auto' || oy === 'scroll') && el.scrollHeight > el.clientHeight + 2) {
        issues.push({ type: 'clipped-y', el: describe(el) });
      }
    }
  }
  const overlaps = [];
  for (const el of all) {
    if (el.closest('svg')) continue;
    const isBox = el.matches('.card, .step, .panel, .flat, .band, .chip, .pill, .badge, .kw, .flow-arrow');
    if (!isBox) continue;
    const r = el.getBoundingClientRect();
    for (const o of Array.from(el.parentElement.children)) {
      if (o === el || !o.matches('.card, .step, .panel, .flat, .band, .chip, .pill, .badge, .kw, .flow-arrow')) continue;
      const q = o.getBoundingClientRect();
      const ix = Math.min(r.right, q.right) - Math.max(r.left, q.left);
      const iy = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
      if (ix > 3 && iy > 3 && ix * iy > 12) overlaps.push(describe(el) + ' × ' + describe(o));
    }
  }
  if (overlaps.length) issues.push({ type: 'sibling-overlap', items: [...new Set(overlaps)].slice(0, 10) });
  return {
    width: Math.round(cr.width), height: Math.round(cr.height),
    bodyScrollW: document.body.scrollWidth,
    fonts: {
      serif: document.fonts.check('700 24px "Noto Serif SC"'),
      sans: document.fonts.check('400 14px "Noto Sans SC"')
    },
    issues
  };
}
"""


def main(names: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    names = names or NAMES
    edge = next((p for p in EDGE_CANDIDATES if Path(p).exists()), None)
    failed = False
    with sync_playwright() as p:
        if edge:
            browser = p.chromium.launch(executable_path=edge, headless=True,
                                        args=["--force-color-profile=srgb", "--disable-lcd-text"])
        else:
            browser = p.chromium.launch(headless=True)
        for name in names:
            html = HERE / f"{name}.html"
            if not html.exists():
                print(f"[skip] {html.name} 不存在")
                continue
            page = browser.new_page(viewport={"width": 1150, "height": 1000}, device_scale_factor=2)
            page.goto(html.as_uri(), wait_until="load")
            try:
                page.wait_for_function("window.__wiresReady === true", timeout=5000)
            except Exception:
                pass
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(400)
            audit = page.evaluate(AUDIT_JS)
            png_path = HERE / f"{name}.png"
            page.locator(".canvas").screenshot(path=str(png_path), animations="disabled")
            page.close()
            try:
                from PIL import Image
                w, h = Image.open(png_path).size
                kb = round(png_path.stat().st_size / 1024)
                size = f"{w}x{h} ({kb} KB)"
            except Exception:
                size = "(Pillow 未安装，未读取尺寸)"
            ok = not audit["issues"] and audit["bodyScrollW"] <= 1150 and audit["fonts"]["serif"] and audit["fonts"]["sans"]
            failed = failed or not ok
            print(f"[{'PASS' if ok else 'CHECK'}] {name}.png  {size}  css={audit['width']}x{audit['height']}  "
                  f"NotoSerif={audit['fonts']['serif']} NotoSans={audit['fonts']['sans']}")
            for it in audit["issues"]:
                print("       -", json.dumps(it, ensure_ascii=False))
        browser.close()
    print("\n完成：全部通过。" if not failed else "\n完成：存在需要人工复核的条目，见上。")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
