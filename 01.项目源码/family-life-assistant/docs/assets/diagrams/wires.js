/* ==========================================================================
   拾光家 · 信息图连接线绘制器  /  wires.js
   Draws crisp orthogonal connectors between HTML elements after fonts settle.
   Usage:
     createWiring([
       { from: '#a', to: '#b', fromSide: 'right', toSide: 'left',
         color: 'terra', label: '1 : N', crow: false, both: false }
     ]);
   Endpoints are measured live, so connectors follow the layout when edited.
   ========================================================================== */
(function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var COLORS = {
    terra: '#D86F45',
    forest: '#213C33',
    gold: '#B9863C',
    muted: '#8B958D',
    sage: '#8DA391'
  };

  function svgEl(tag, attrs) {
    var el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (attrs[k] !== undefined && attrs[k] !== null) el.setAttribute(k, attrs[k]);
      });
    }
    return el;
  }

  function rectOf(selector, canvas) {
    var el = typeof selector === 'string' ? document.querySelector(selector) : selector;
    if (!el) throw new Error('wires.js: element not found: ' + selector);
    var r = el.getBoundingClientRect();
    var c = canvas.getBoundingClientRect();
    return { x: r.left - c.left, y: r.top - c.top, w: r.width, h: r.height };
  }

  function anchor(r, side, t) {
    t = (typeof t === 'number') ? t : 0.5;
    if (side === 'right') return { x: r.x + r.w, y: r.y + r.h * t };
    if (side === 'left') return { x: r.x, y: r.y + r.h * t };
    if (side === 'top') return { x: r.x + r.w * t, y: r.y };
    return { x: r.x + r.w * t, y: r.y + r.h }; // bottom
  }

  function dist(a, b) { return Math.hypot(b.x - a.x, b.y - a.y); }

  function dedupe(points) {
    var out = [];
    points.forEach(function (p) {
      if (!out.length || dist(out[out.length - 1], p) > 0.8) out.push({ x: p.x, y: p.y });
    });
    return out;
  }

  function roundPath(points, radius) {
    var pts = dedupe(points);
    if (pts.length < 2) return '';
    var d = 'M ' + pts[0].x.toFixed(2) + ' ' + pts[0].y.toFixed(2);
    for (var i = 1; i < pts.length - 1; i++) {
      var prev = pts[i - 1], cur = pts[i], next = pts[i + 1];
      var l1 = dist(prev, cur), l2 = dist(cur, next);
      if (l1 < 0.5 || l2 < 0.5) continue;
      var rr = Math.min(radius, l1 / 2, l2 / 2);
      var a = { x: cur.x + (prev.x - cur.x) / l1 * rr, y: cur.y + (prev.y - cur.y) / l1 * rr };
      var b = { x: cur.x + (next.x - cur.x) / l2 * rr, y: cur.y + (next.y - cur.y) / l2 * rr };
      d += ' L ' + a.x.toFixed(2) + ' ' + a.y.toFixed(2) +
           ' Q ' + cur.x.toFixed(2) + ' ' + cur.y.toFixed(2) + ' ' + b.x.toFixed(2) + ' ' + b.y.toFixed(2);
    }
    var last = pts[pts.length - 1];
    d += ' L ' + last.x.toFixed(2) + ' ' + last.y.toFixed(2);
    return d;
  }

  /* Orthogonal routing between two anchors. */
  function route(w, p0, p1) {
    var s0 = w.fromSide || 'right', s1 = w.toSide || 'left';
    var pts;
    if (w.via && w.via.length) {
      pts = [p0].concat(w.via.map(function (p) { return { x: p[0], y: p[1] }; })).concat([p1]);
      return dedupe(pts);
    }
    var dx = p1.x - p0.x, dy = p1.y - p0.y;
    var midX = (p0.x + p1.x) / 2, midY = (p0.y + p1.y) / 2;

    if (s0 === 'right' && s1 === 'left') {
      if (p1.x > p0.x + 12) {
        if (Math.abs(dy) < 2.5) return [p0, p1];
        return [p0, { x: midX, y: p0.y }, { x: midX, y: p1.y }, p1];
      }
    }
    if (s0 === 'left' && s1 === 'right') {
      if (p0.x > p1.x + 12) {
        if (Math.abs(dy) < 2.5) return [p0, p1];
        return [p0, { x: midX, y: p0.y }, { x: midX, y: p1.y }, p1];
      }
    }
    if (s0 === 'bottom' && s1 === 'top') {
      if (p1.y > p0.y + 8) {
        if (Math.abs(dx) < 2.5) return [p0, p1];
        return [p0, { x: p0.x, y: midY }, { x: p1.x, y: midY }, p1];
      }
    }
    if (s0 === 'top' && s1 === 'bottom') {
      if (p0.y > p1.y + 8) {
        if (Math.abs(dx) < 2.5) return [p0, p1];
        return [p0, { x: p0.x, y: midY }, { x: p1.x, y: midY }, p1];
      }
    }
    if (s0 === 'bottom' && s1 === 'bottom') {
      var bendY = (w.bend !== undefined ? w.bend : Math.max(p0.y, p1.y) + 16);
      return [p0, { x: p0.x, y: bendY }, { x: p1.x, y: bendY }, p1];
    }
    if (s0 === 'top' && s1 === 'top') {
      var bendY2 = (w.bend !== undefined ? w.bend : Math.min(p0.y, p1.y) - 16);
      return [p0, { x: p0.x, y: bendY2 }, { x: p1.x, y: bendY2 }, p1];
    }
    if (s0 === 'right' && s1 === 'top') {
      return [p0, { x: p1.x, y: p0.y }, p1];
    }
    if (s0 === 'right' && s1 === 'bottom') {
      return [p0, { x: p0.x + 16, y: p0.y }, { x: p0.x + 16, y: p1.y }, p1];
    }
    if (s0 === 'bottom' && s1 === 'left') {
      return [p0, { x: p0.x, y: p1.y }, p1];
    }
    if (s0 === 'left' && s1 === 'top') {
      return [p0, { x: p1.x, y: p0.y }, p1];
    }
    if (s0 === 'left' && s1 === 'bottom') {
      return [p0, { x: p1.x, y: p0.y }, { x: p1.x, y: p1.y }, p1];
    }
    return [p0, p1];
  }

  function drawOne(svg, canvas, w) {
    var color = COLORS[w.color || 'terra'] || w.color || COLORS.terra;
    var r0 = rectOf(w.from, canvas), r1 = rectOf(w.to, canvas);
    var p0 = anchor(r0, w.fromSide || 'right', w.fromT);
    var p1 = anchor(r1, w.toSide || 'left', w.toT);
    var pts = route(w, p0, p1);
    if (pts.length < 2) return;

    var start = pts[0], end = pts[pts.length - 1];
    var arrowsEnd = w.arrow !== 'none' && !w.crow;
    var arrowsStart = w.both || w.arrow === 'both';

    // Direction at the end of the path (pointing into the target).
    var lastA = pts[pts.length - 2], lastB = pts[pts.length - 1];
    var lenEnd = dist(lastA, lastB) || 1;
    var dEnd = { x: (lastB.x - lastA.x) / lenEnd, y: (lastB.y - lastA.y) / lenEnd };
    var dirStart = { x: -((pts[1].x - pts[0].x) / (dist(pts[0], pts[1]) || 1)), y: -((pts[1].y - pts[0].y) / (dist(pts[0], pts[1]) || 1)) };

    // Trim the stroke so it does not poke through the arrow head.
    var drawPts = pts.map(function (p) { return { x: p.x, y: p.y }; });
    if (w.crow) {
      drawPts[drawPts.length - 1] = { x: end.x - dEnd.x * 12, y: end.y - dEnd.y * 12 };
    } else if (arrowsEnd) {
      drawPts[drawPts.length - 1] = { x: end.x - dEnd.x * 7.5, y: end.y - dEnd.y * 7.5 };
    }
    if (arrowsStart && !w.crow) {
      drawPts[0] = { x: start.x + dirStart.x * 7.5, y: start.y + dirStart.y * 7.5 };
    }

    var path = svgEl('path', {
      d: roundPath(drawPts, w.radius === undefined ? 9 : w.radius),
      fill: 'none',
      stroke: color,
      'stroke-width': w.width || 1.7,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      'stroke-dasharray': w.dashed ? (w.dash || '5 5') : null,
      opacity: w.opacity || 0.95
    });
    svg.appendChild(path);

    function arrowHead(tip, dir) {
      var perp = { x: -dir.y, y: dir.x };
      var base = { x: tip.x - dir.x * 9.5, y: tip.y - dir.y * 9.5 };
      var a = { x: base.x + perp.x * 4.1, y: base.y + perp.y * 4.1 };
      var b = { x: base.x - perp.x * 4.1, y: base.y - perp.y * 4.1 };
      svg.appendChild(svgEl('path', {
        d: 'M ' + a.x.toFixed(2) + ' ' + a.y.toFixed(2) +
           ' L ' + tip.x.toFixed(2) + ' ' + tip.y.toFixed(2) +
           ' L ' + b.x.toFixed(2) + ' ' + b.y.toFixed(2) + ' Z',
        fill: color
      }));
    }

    if (arrowsEnd) arrowHead(end, dEnd);
    if (arrowsStart) arrowHead(start, dirStart);

    if (w.crow) {
      // "one" bar at the start of the relationship
      var lenStart = dist(pts[0], pts[1]) || 1;
      var d0 = { x: (pts[1].x - pts[0].x) / lenStart, y: (pts[1].y - pts[0].y) / lenStart };
      var perp0 = { x: -d0.y, y: d0.x };
      var bar = { x: start.x + d0.x * 11, y: start.y + d0.y * 11 };
      svg.appendChild(svgEl('path', {
        d: 'M ' + (bar.x + perp0.x * 6).toFixed(2) + ' ' + (bar.y + perp0.y * 6).toFixed(2) +
           ' L ' + (bar.x - perp0.x * 6).toFixed(2) + ' ' + (bar.y - perp0.y * 6).toFixed(2),
        stroke: color, 'stroke-width': w.width || 1.7, 'stroke-linecap': 'round', fill: 'none'
      }));
      // crow's foot at the end ("many")
      var perpE = { x: -dEnd.y, y: dEnd.x };
      var foot = { x: end.x - dEnd.x * 12, y: end.y - dEnd.y * 12 };
      [-7, 0, 7].forEach(function (off) {
        svg.appendChild(svgEl('path', {
          d: 'M ' + foot.x.toFixed(2) + ' ' + foot.y.toFixed(2) +
             ' L ' + (end.x + perpE.x * off).toFixed(2) + ' ' + (end.y + perpE.y * off).toFixed(2),
          stroke: color, 'stroke-width': w.width || 1.7, 'stroke-linecap': 'round', fill: 'none'
        }));
      });
    }

    if (w.label) {
      var lx = w.labelX !== undefined ? w.labelX : (p0.x + p1.x) / 2;
      var ly = w.labelY !== undefined ? w.labelY : (p0.y + p1.y) / 2;
      if (w.labelAt === 'longest') {
        var bestLen = -1, bestIdx = 0;
        for (var pi = 0; pi < pts.length - 1; pi++) {
          var pl = dist(pts[pi], pts[pi + 1]);
          if (pl > bestLen) { bestLen = pl; bestIdx = pi; }
        }
        if (bestLen > 0) {
          lx = (pts[bestIdx].x + pts[bestIdx + 1].x) / 2;
          ly = (pts[bestIdx].y + pts[bestIdx + 1].y) / 2;
        }
      }
      if (w.labelDx) lx += w.labelDx;
      if (w.labelDy) ly += w.labelDy;
      var t = svgEl('text', {
        x: lx, y: ly,
        'text-anchor': 'middle',
        'dominant-baseline': 'central',
        'font-family': '"Noto Sans SC", sans-serif',
        'font-size': w.labelSize || 10.5,
        'font-weight': 600,
        'letter-spacing': '0.03em',
        fill: w.labelColor || color
      });
      t.textContent = w.label;
      svg.appendChild(t);
      var bb = t.getBBox();
      var bg = svgEl('rect', {
        x: bb.x - 5, y: bb.y - 2.5, width: bb.width + 10, height: bb.height + 5, rx: 5,
        fill: w.labelBg || '#F7F2E8'
      });
      svg.insertBefore(bg, t);
    }
  }

  window.createWiring = function (wires, opts) {
    opts = opts || {};
    function draw() {
      var canvas = document.querySelector(opts.canvas || '.canvas');
      if (!canvas) return;
      var old = canvas.querySelector(':scope > svg.wires');
      if (old) old.remove();
      var c = canvas.getBoundingClientRect();
      var svg = svgEl('svg', {
        'class': 'wires',
        width: c.width,
        height: c.height,
        viewBox: '0 0 ' + c.width + ' ' + c.height
      });
      canvas.appendChild(svg);
      wires.forEach(function (w) {
        try { drawOne(svg, canvas, w); }
        catch (err) { console.warn('wires.js:', err); }
      });
      window.__wiresReady = true;
    }
    function go() {
      var run = function () {
        requestAnimationFrame(function () { requestAnimationFrame(draw); });
      };
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(run);
      else run();
    }
    if (document.readyState === 'complete') go();
    else window.addEventListener('load', go);
  };
})();
