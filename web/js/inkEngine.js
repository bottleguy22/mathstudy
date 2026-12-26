const SVG_NS = "http://www.w3.org/2000/svg";

function pointsToSvgPath(points) {
  if (!points || points.length === 0) return "";
  if (points.length === 1) {
    const p = points[0];
    return `M ${p.x.toFixed(1)} ${p.y.toFixed(1)} l 0.1 0`;
  }
  let d = `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  for (let i = 1; i < points.length - 1; i++) {
    const mx = (points[i].x + points[i + 1].x) / 2;
    const my = (points[i].y + points[i + 1].y) / 2;
    d += ` Q ${points[i].x.toFixed(1)} ${points[i].y.toFixed(1)} ${mx.toFixed(1)} ${my.toFixed(1)}`;
  }
  const last = points[points.length - 1];
  d += ` L ${last.x.toFixed(1)} ${last.y.toFixed(1)}`;
  return d;
}

function pointHitsStroke(pt, stroke, radius) {
  const pad = radius + stroke.width * 0.6;
  // Rejeição rápida por bounding box antes de testar ponto a ponto
  if (stroke._bbox) {
    const b = stroke._bbox;
    if (pt.x < b.minX - pad || pt.x > b.maxX + pad || pt.y < b.minY - pad || pt.y > b.maxY + pad) {
      return false;
    }
  }
  const r2 = pad * pad;
  for (const p of stroke.points) {
    const dx = p.x - pt.x;
    const dy = p.y - pt.y;
    if (dx * dx + dy * dy <= r2) return true;
  }
  return false;
}

function computeBBox(points) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const p of points) {
    if (p.x < minX) minX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.x > maxX) maxX = p.x;
    if (p.y > maxY) maxY = p.y;
  }
  return { minX, minY, maxX, maxY };
}

export function createInkEngine({ svgEl, paperEl, baseWidth, state, getPoint, onMutate }) {
  let activeStroke = null;
  let activePathEl = null;
  let erasingNow = false;
  let erasedBatch = [];

  function buildPathElement(stroke, isHighlighted = false) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", pointsToSvgPath(stroke.points));
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", stroke.color);
    path.setAttribute("stroke-width", String(stroke.width));
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("stroke-opacity", String(stroke.alpha));
    if (stroke.tool === "highlighter") {
      path.style.mixBlendMode = "multiply";
    }
    if (isHighlighted) {
      path.style.filter = "drop-shadow(0 0 4px #5E6B9C)";
    }
    return path;
  }

  function syncSize() {
    if (!svgEl || !paperEl) return;
    const h = Math.max(paperEl.scrollHeight, paperEl.offsetHeight, 1123);
    svgEl.setAttribute("viewBox", `0 0 ${baseWidth} ${h}`);
    svgEl.setAttribute("width", String(baseWidth));
    svgEl.setAttribute("height", String(h));
  }

  function redraw(highlightSet = null) {
    if (!svgEl) return;
    syncSize();
    const frag = document.createDocumentFragment();
    for (const stroke of state.inkStrokes) {
      if (!stroke.points || stroke.points.length === 0) continue;
      stroke._bbox = computeBBox(stroke.points);
      frag.appendChild(buildPathElement(stroke, Boolean(highlightSet && highlightSet.has(stroke))));
    }
    svgEl.replaceChildren(frag);
  }

  function eraseAtPoint(pt) {
    const kept = [];
    let removedAny = false;
    for (const st of state.inkStrokes) {
      if (pointHitsStroke(pt, st, 12)) {
        erasedBatch.push(st);
        removedAny = true;
      } else {
        kept.push(st);
      }
    }
    if (removedAny) {
      state.inkStrokes = kept;
      redraw();
    }
  }

  svgEl.addEventListener("pointerdown", e => {
    if (e.button !== 0) return;
    const pt = getPoint(e);
    svgEl.setPointerCapture(e.pointerId);

    if (state.nbTool === "eraser") {
      erasingNow = true;
      erasedBatch = [];
      eraseAtPoint(pt);
      return;
    }

    if (state.nbTool === "pen" || state.nbTool === "highlighter") {
      const isHi = state.nbTool === "highlighter";
      activeStroke = {
        tool: state.nbTool,
        color: isHi ? "#F4CE45" : state.penColor,
        width: isHi ? Math.max(14, state.penWidth * 5) : state.penWidth,
        alpha: isHi ? 0.42 : 0.95,
        points: [{ x: Math.round(pt.x * 10) / 10, y: Math.round(pt.y * 10) / 10 }],
      };
      state.inkStrokes.push(activeStroke);
      activePathEl = buildPathElement(activeStroke, false);
      svgEl.appendChild(activePathEl);
    }
  });

  svgEl.addEventListener("pointermove", e => {
    const pt = getPoint(e);
    if (erasingNow) {
      eraseAtPoint(pt);
      return;
    }
    if (!activeStroke || !activePathEl) return;
    const prev = activeStroke.points[activeStroke.points.length - 1];
    if (!prev || Math.hypot(pt.x - prev.x, pt.y - prev.y) >= 1.8) {
      activeStroke.points.push({
        x: Math.round(pt.x * 10) / 10,
        y: Math.round(pt.y * 10) / 10,
      });
      activePathEl.setAttribute("d", pointsToSvgPath(activeStroke.points));
    }
  });

  function finishGesture() {
    let changed = false;
    if (activeStroke) {
      activeStroke._bbox = computeBBox(activeStroke.points);
      state.undoStack.push({ type: "add_stroke", stroke: activeStroke });
      activeStroke = null;
      activePathEl = null;
      changed = true;
    }
    if (erasingNow) {
      if (erasedBatch.length > 0) {
        state.undoStack.push({ type: "erase_strokes", strokes: erasedBatch.slice() });
        changed = true;
      }
      erasingNow = false;
      erasedBatch = [];
    }
    if (changed && typeof onMutate === "function") onMutate();
  }

  svgEl.addEventListener("pointerup", finishGesture);
  svgEl.addEventListener("pointercancel", finishGesture);

  function serializeStrokes() {
    return state.inkStrokes.map(({ tool, color, width, alpha, points }) => ({
      tool,
      color,
      width,
      alpha,
      points,
    }));
  }

  return { syncSize, redraw, serializeStrokes };
}
