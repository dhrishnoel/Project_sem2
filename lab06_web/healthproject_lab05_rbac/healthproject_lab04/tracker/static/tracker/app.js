/* Small front-end helpers: theme cookie, mobile menu, count-up numbers, charts. */

/* ---------- Cookies in JavaScript (client side) ---------- */
const Cookies = {
    // READ: document.cookie is one long string "a=1; b=2" - we split it up.
    get(name) {
        const hit = document.cookie.split('; ').find(c => c.startsWith(name + '='));
        return hit ? decodeURIComponent(hit.split('=')[1]) : null;
    },
    // CREATE / UPDATE: assigning to document.cookie adds ONE cookie (it does not replace the others).
    set(name, value, days) {
        let c = `${name}=${encodeURIComponent(value)}; path=/; SameSite=Lax`;
        if (days) c += `; max-age=${days * 86400}`;
        document.cookie = c;
    },
    // DELETE: set the same cookie with max-age=0 (already expired).
    remove(name) { document.cookie = `${name}=; path=/; max-age=0; SameSite=Lax`; },
    all() { return document.cookie ? document.cookie.split('; ') : []; },
};

document.addEventListener('DOMContentLoaded', () => {
    /* theme toggle -> stores the choice in the "theme" cookie for one year */
    const root = document.documentElement;
    const tbtn = document.getElementById('theme-toggle');
    if (tbtn) tbtn.addEventListener('click', () => {
        const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
        root.dataset.theme = next;
        Cookies.set('theme', next, 365);
        if (window.redrawCharts) window.redrawCharts();
    });

    /* mobile menu */
    const nt = document.getElementById('nav-toggle'), links = document.getElementById('nav-links');
    if (nt && links) nt.addEventListener('click', () => {
        const open = links.classList.toggle('open');
        nt.setAttribute('aria-expanded', open);
    });

    /* count-up animation for big numbers */
    document.querySelectorAll('[data-count]').forEach(el => {
        const target = +el.dataset.count, dur = 900, t0 = performance.now();
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = target.toLocaleString(); return; }
        const tick = now => {
            const p = Math.min(1, (now - t0) / dur);
            el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3))).toLocaleString();
            if (p < 1) requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
    });

    /* confirm dialogs for dangerous buttons */
    document.querySelectorAll('form[data-confirm]').forEach(f => f.addEventListener('submit', e => {
        if (!confirm(f.dataset.confirm)) e.preventDefault();
    }));

    /* cookie centre: show what JavaScript can see */
    const jsView = document.getElementById('js-cookies');
    if (jsView) {
        const all = Cookies.all();
        jsView.textContent = all.length ? all.join('\n') : '(no cookies visible to JavaScript)';
    }
});

/* ---------- Charts (Chart.js, shipped locally in static/tracker/vendor) ---------- */
const COLORS = () => {
    const s = getComputedStyle(document.documentElement);
    const v = n => s.getPropertyValue(n).trim();
    return { steps: v('--steps'), water: v('--water'), sleep: v('--sleep'), calIn: v('--cal-in'),
             calOut: v('--cal-out'), ink: v('--ink-soft'), line: v('--line'), brand: v('--brand'), surface: v('--surface') };
};

const _charts = [];
function buildChart(id, make) {
    const el = document.getElementById(id);
    if (!el || !window.Chart) return;
    const draw = () => {
        const c = COLORS();
        Chart.defaults.font.family = "'Plus Jakarta Sans', system-ui, sans-serif";
        Chart.defaults.color = c.ink;
        Chart.defaults.borderColor = c.line;
        const old = Chart.getChart(el); if (old) old.destroy();
        const cfg = make(c);
        cfg.options = Object.assign({ responsive: true, maintainAspectRatio: false }, cfg.options || {});
        new Chart(el, cfg);
    };
    draw();
    _charts.push(draw);
}
window.redrawCharts = () => _charts.forEach(f => f());

function lineBarOpts(extra = {}) {
    return Object.assign({
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: false }, tooltip: { padding: 10, cornerRadius: 8 } },
        scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10 } },
                  y: { beginAtZero: true, grid: { color: getComputedStyle(document.documentElement).getPropertyValue('--line') } } },
    }, extra);
}

/* a bar chart with a dashed goal line */
function goalBar(id, rows, key, color, goal, unit) {
    buildChart(id, c => ({
        type: 'bar',
        data: { labels: rows.map(r => r.label), datasets: [
            { label: unit, data: rows.map(r => r[key]), backgroundColor: c[color], borderRadius: 6, maxBarThickness: 28, order: 2 },
            { type: 'line', label: 'Goal', data: rows.map(() => goal), borderColor: c.ink, borderDash: [6, 5], borderWidth: 1.5, pointRadius: 0, order: 1 },
        ] },
        options: lineBarOpts({ plugins: { legend: { display: true, position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } } } }),
    }));
}
function goalLine(id, rows, key, color, goal, unit) {
    buildChart(id, c => ({
        type: 'line',
        data: { labels: rows.map(r => r.label), datasets: [
            { label: unit, data: rows.map(r => r[key]), borderColor: c[color], backgroundColor: c[color] + '22', fill: true, tension: .35, pointRadius: 3, borderWidth: 2.5 },
            { label: 'Goal', data: rows.map(() => goal), borderColor: c.ink, borderDash: [6, 5], borderWidth: 1.5, pointRadius: 0, fill: false },
        ] },
        options: lineBarOpts({ plugins: { legend: { display: true, position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } } } }),
    }));
}
function caloriesChart(id, rows) {
    buildChart(id, c => ({
        type: 'bar',
        data: { labels: rows.map(r => r.label), datasets: [
            { label: 'Calories eaten', data: rows.map(r => r.calories_in), backgroundColor: c.calIn, borderRadius: 5, maxBarThickness: 18 },
            { label: 'Calories burned', data: rows.map(r => r.calories_burned), backgroundColor: c.calOut, borderRadius: 5, maxBarThickness: 18 },
        ] },
        options: lineBarOpts({ plugins: { legend: { display: true, position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } } } }),
    }));
}
function macroDonut(id, carbs, protein, fat) {
    buildChart(id, c => ({
        type: 'doughnut',
        data: { labels: ['Carbs', 'Protein', 'Fat'], datasets: [{ data: [carbs, protein, fat],
            backgroundColor: [c.calIn, c.steps, c.calOut], borderColor: c.surface, borderWidth: 3 }] },
        options: { cutout: '66%', plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 10 } },
            tooltip: { callbacks: { label: x => ` ${x.label}: ${x.raw} g` } } } },
    }));
}
