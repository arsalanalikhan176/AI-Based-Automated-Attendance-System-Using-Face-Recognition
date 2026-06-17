/* Tiny dependency-free SVG charts (offline-safe). Soft palette to match the UI. */
const CHART_COLORS = {
    onTime: '#2f9e6b',   // green
    late:   '#d6a84a',   // amber
    absent: '#d9655f',   // red
    accent: '#5b6ee0',   // indigo
    track:  '#eceef5',
    text:   '#36415a',
    muted:  '#8b94a8',
};

/* Donut/ring showing a single percentage. */
function donutChart(elId, percent, opts = {}) {
    const el = document.getElementById(elId);
    if (!el) return;
    const size = opts.size || 170, stroke = opts.stroke || 16;
    const r = (size - stroke) / 2, c = 2 * Math.PI * r;
    const pct = Math.max(0, Math.min(100, Math.round(percent)));
    const off = c * (1 - pct / 100);
    const color = opts.color || CHART_COLORS.accent;
    el.innerHTML = `
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
        <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none"
                stroke="${CHART_COLORS.track}" stroke-width="${stroke}"/>
        <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none"
                stroke="${color}" stroke-width="${stroke}" stroke-linecap="round"
                stroke-dasharray="${c}" stroke-dashoffset="${off}"
                transform="rotate(-90 ${size / 2} ${size / 2})"
                style="transition:stroke-dashoffset .6s ease"/>
        <text x="50%" y="47%" text-anchor="middle" dominant-baseline="middle"
              font-size="${size * 0.2}" font-weight="800" fill="${CHART_COLORS.text}">${pct}%</text>
        <text x="50%" y="64%" text-anchor="middle"
              font-size="${size * 0.085}" fill="${CHART_COLORS.muted}">${opts.label || ''}</text>
    </svg>`;
}

/* Stacked bars per day: each datum = {date, on_time, late, absent}. */
function stackedBarChart(elId, data, opts = {}) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!data || !data.length) { el.innerHTML = '<p class="muted">No data yet.</p>'; return; }

    const w = opts.width || el.clientWidth || 640, h = opts.height || 230;
    const padL = 28, padB = 26, padT = 10, padR = 8;
    const plotH = h - padB - padT, plotW = w - padL - padR;
    const maxTotal = Math.max(1, ...data.map(d => d.on_time + d.late + d.absent));
    const step = plotW / data.length;
    const bw = Math.min(34, step * 0.6);
    const y = v => padT + plotH * (1 - v / maxTotal);

    let bars = '', labels = '';
    data.forEach((d, i) => {
        const cx = padL + step * i + step / 2;
        const x = cx - bw / 2;
        let acc = 0;
        [['absent', d.absent], ['late', d.late], ['on_time', d.on_time]].forEach(([k, v]) => {
            if (v <= 0) return;
            const yTop = y(acc + v), yBot = y(acc);
            const color = k === 'on_time' ? CHART_COLORS.onTime
                        : k === 'late' ? CHART_COLORS.late : CHART_COLORS.absent;
            bars += `<rect x="${x}" y="${yTop}" width="${bw}" height="${Math.max(0, yBot - yTop)}"
                       fill="${color}" rx="2"><title>${d.date} · ${k.replace('_',' ')}: ${v}</title></rect>`;
            acc += v;
        });
        const short = d.date.slice(5); // MM-DD
        labels += `<text x="${cx}" y="${h - 8}" text-anchor="middle"
                     font-size="10" fill="${CHART_COLORS.muted}">${short}</text>`;
    });
    // gridline at top
    el.innerHTML = `
    <svg width="100%" height="${h}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet">
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="${CHART_COLORS.track}"/>
        <line x1="${padL}" y1="${padT + plotH}" x2="${w - padR}" y2="${padT + plotH}" stroke="${CHART_COLORS.track}"/>
        <text x="6" y="${padT + 6}" font-size="10" fill="${CHART_COLORS.muted}">${maxTotal}</text>
        ${bars}${labels}
    </svg>`;
}

/* A per-day status timeline (one cell per day) for a single student. */
function statusTimeline(elId, trend) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!trend || !trend.length) { el.innerHTML = '<p class="muted">No data yet.</p>'; return; }
    const cell = (d) => {
        const c = d.status === 'Late' ? CHART_COLORS.late
                : d.status === 'Absent' ? CHART_COLORS.absent : CHART_COLORS.onTime;
        return `<div title="${d.date}: ${d.status}"
                  style="flex:1;min-width:14px;height:34px;border-radius:5px;background:${c}"></div>`;
    };
    el.innerHTML = `<div style="display:flex;gap:5px;align-items:center">${trend.map(cell).join('')}</div>
        <div style="display:flex;justify-content:space-between;margin-top:6px">
            <span class="muted" style="font-size:11px">${trend[0].date.slice(5)}</span>
            <span class="muted" style="font-size:11px">${trend[trend.length-1].date.slice(5)}</span>
        </div>`;
}

/* Reusable legend markup. */
function chartLegend() {
    const dot = (c, t) => `<span style="display:inline-flex;align-items:center;gap:6px;margin-right:14px">
        <span style="width:11px;height:11px;border-radius:3px;background:${c};display:inline-block"></span>
        <span class="muted" style="font-size:12px">${t}</span></span>`;
    return dot(CHART_COLORS.onTime, 'On-time') + dot(CHART_COLORS.late, 'Late') + dot(CHART_COLORS.absent, 'Absent');
}
