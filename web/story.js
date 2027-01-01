// Fills the numbers in the text, draws the small bars, and ties the globe to the scroll position.
{
  const { name, billions, TAIWAN } = Trade;

  // --- Numbers in the text: data-num="exports FROM TO YEAR", "imports FROM YEAR" or "share TO YEAR". * = all ---
  const code = id => id === 'TWN' ? TAIWAN : id;
  const pickValue = (data, id) => id === '*' ? data.total : data.of(code(id));
  const NUMBERS = {
    exports: (from, to, year) => billions(pickValue(Trade.exports(+year, from === '*' ? undefined : [from]), to)),
    imports: (from, year) => billions(pickValue(Trade.imports(+year), from)),
    others: year => billions(everyoneElse(+year)),
    share: (to, year) => {
      const data = Trade.exports(+year), usd = data.of(code(to));
      return usd == null ? 'n/a' : Trade.percent(usd / data.total);
    }
  };
  $('batch').textContent = Trade.meta.batch;
  $('rowCount').textContent = Trade.number(Trade.rowCount, 0);

  // --- Small bars next to the story ---
  const buyer = year => id => Trade.exports(year).of(id);
  const toChina = year => seller => Trade.exports(year, [seller]).of('CHN');
  const origin = year => id => Trade.imports(year).of(id);
  const fourSellers = year => Trade.sum(Trade.exporters.map(origin(year)));
  const everyoneElse = year => {
    const four = fourSellers(year), { total } = Trade.imports(year);
    return four == null || total == null ? null : total - four;
  };
  for (const node of document.querySelectorAll('[data-num]')) {
    const [kind, ...args] = node.dataset.num.split(' ');
    node.textContent = NUMBERS[kind](...args);
  }
  const sold = year => seller => Trade.exports(year, [seller]).total;
  // Rows for several countries, one or two years. Countries the slide is about get the colour of their role.
  const rows = (ids, measure, years, tone, subject = ids) => ids.map(id => ({ label: name(id), values: years.map(y => measure(y)(id)), tone: subject.includes(id) ? tone : PALE }));
  // Not in the project's data: read by hand from UN Comtrade (China, exports, HS 848620, World) on 2026-12-31.
  const CHINA_SOLD_2025 = 1424304677;
  const BARS = {
    sell: { note: 'Sell, 2025, $ billion', rows: rows(['NLD', 'JPN', 'USA', 'KOR'], sold, [2025], SELLS) },
    buy: { note: 'Buy from these four, 2025, $ billion', rows: rows(['CHN', TAIWAN, 'KOR', 'USA'], buyer, [2025], BUYS) },
    china: {
      note: "China's own records, 2025, $ billion",
      rows: [{ label: 'Buys', values: [Trade.imports(2025).total], tone: BUYS }, { label: 'Sells', values: [CHINA_SOLD_2025], tone: SELLS }]
    },
    y22: { note: 'Buyers in 2022, $ billion', rows: rows([TAIWAN, 'CHN', 'KOR', 'USA'], buyer, [2022], BUYS, [TAIWAN]) },
    y24: { note: 'Buyers, 2022 → 2024, $ billion', rows: rows(['CHN', 'KOR', TAIWAN], buyer, [2022, 2024], BUYS, ['CHN']) },
    nl: { note: 'Sellers to China, 2022 → 2024, $ billion', rows: rows(['NLD', 'JPN', 'USA', 'KOR'], toChina, [2022, 2024], SELLS, ['NLD']) },
    y25: { note: 'Buyers, 2024 → 2025, $ billion', rows: rows(['CHN', TAIWAN, 'KOR'], buyer, [2024, 2025], BUYS, [TAIWAN]) },
    imp: {
      note: "China's imports, 2024 → 2025, $ billion",
      rows: [
        { label: 'From these four countries', values: [2024, 2025].map(fourSellers), tone: PALE },
        { label: 'From everyone else', values: [2024, 2025].map(everyoneElse), tone: SELLS },
        { label: 'Total', values: [2024, 2025].map(y => Trade.imports(y).total), tone: PALE }
      ]
    },
    sea: { note: 'Made in, bought by China, 2024 → 2025, $ billion', rows: rows(['MYS', 'SGP', 'JPN', 'USA'], origin, [2024, 2025], SELLS, ['MYS', 'SGP']) }
  };
  for (const box of document.querySelectorAll('[data-bars]')) {
    const { note, rows } = BARS[box.dataset.bars], max = Math.max(...rows.flatMap(r => r.values.map(v => v || 0)));
    box.append(el('small', { textContent: note }), ...rows.map(({ label, values, tone }) => {
      const lines = values.map((usd, i) => {
        const line = el('i', { className: i === values.length - 1 ? 'now' : 'before' });
        line.style.width = (usd || 0) / max * 100 + '%';
        if (line.className === 'now') line.style.background = tone;
        return line;
      });
      return el('div', {}, el('span', { textContent: label }), el('b', { textContent: values.map(billions).join(' → ') }), ...lines);
    }));
  }

  // --- What the globe shows in each part. ox/oy shift it off centre to leave room for text ---
  const beside = (lat, lon, d) => ({ lat, lon, d, ox: isWide() ? -.19 : 0, oy: isWide() ? 0 : .29, sway: 0 });
  const below = () => ({ lat: 26, lon: 88, d: 3.4, ox: 0, oy: isWide() ? -.52 : -.36, sway: 1 });
  const opening = { year: Trade.lastYear, focus: ['CHN'], quiet: true, view: below };
  const STEPS = {
    hero: opening,
    about: opening,
    path: opening,
    who: { year: 2025, view: () => beside(38, 84, 3.6) },
    china: { year: 2025, flow: 'imports', view: () => beside(30, 100, 3.5) },
    y22: { year: 2022, focus: [TAIWAN], view: () => beside(36, 92, 3.5) },
    y24: { year: 2024, focus: ['CHN'], view: () => beside(34, 106, 2.9) },
    nl: { year: 2024, sellers: ['NLD'], focus: ['CHN'], view: () => beside(46, 62, 3.1) },
    y25: { year: 2025, focus: [TAIWAN], view: () => beside(27, 117, 2.7) },
    imp: { year: 2025, flow: 'imports', view: () => beside(34, 92, 3.3) },
    sea: { year: 2025, flow: 'imports', focus: ['SGP', 'MYS'], view: () => isWide() ? beside(19, 110, 2.6) : beside(14, 110, 3.5) },
    explore: { view: () => beside(34, 100, 3.4) }
  };

  // --- Card for a country clicked while reading ---
  function closeCard() { $('card').hidden = true; }
  function openCard(id) {
    const selection = Scene.selection();
    if (!id || selection.flow === 'imports' && id === 'CHN') return closeCard();
    const more = el('button', { type: 'button', textContent: 'Explore this country', onclick: () => { Explore.open(id, selection); goTo(sections.findIndex(s => s.id === 'explore')); } });
    const close = el('button', { type: 'button', textContent: 'Close', onclick: closeCard });
    $('card').replaceChildren(...Explore.history(id, selection), el('div', { className: 'chips' }, more, close));
    $('card').hidden = false;
  }

  // --- Scrolling drives everything: camera, fading text, progress line ---
  const smooth = t => t * t * (3 - 2 * t);
  const sections = [...document.querySelectorAll('[data-slide]')].map(node => ({ node, id: node.dataset.slide, step: STEPS[node.dataset.slide] }));
  const onGlobe = sections.filter(s => s.step);
  let current = null, lastScroll = scrollY;

  // While the middle of the screen is between from and to, a section is fully in view and the globe rests.
  function measure() {
    for (const s of sections) {
      const { top, bottom } = s.node.getBoundingClientRect(), half = innerHeight / 2;
      s.from = top + scrollY + half;
      s.to = Math.max(s.from, bottom + scrollY - half);
    }
  }

  // How dark the globe gets behind the text: veil = all of it, side = only under the text column.
  const shade = s => s.step !== opening ? { veil: 0, side: 1 } : { veil: s.id === 'hero' ? 0 : 1, side: 0 };

  function enter(section) {
    if (section === current) return;
    current?.id === 'explore' && Explore.leave();
    current = section;
    closeCard();
    if (section.id === 'explore') return Explore.enter();
    Scene.onPick = openCard;
    Scene.show(section.step);
  }

  function update(jump) {
    const middle = scrollY + innerHeight / 2;
    const i = Math.max(0, onGlobe.findLastIndex(s => s.from <= middle)), here = onGlobe[i], next = onGlobe[i + 1];
    const t = next && middle > here.to ? smooth((middle - here.to) / (next.from - here.to)) : 0;
    const a = here.step.view(), b = next ? next.step.view() : a;
    Scene.setView(Object.fromEntries(Object.keys(a).map(k => [k, a[k] + (b[k] - a[k]) * t])), jump === true);
    const from = shade(here), to = next ? shade(next) : from;
    for (const k of ['veil', 'side']) $('sky').style.setProperty(k === 'side' ? '--shade' : '--veil', (from[k] + (to[k] - from[k]) * t).toFixed(3));
    // Travelling between two parts hands the globe back to the story, bit by bit.
    if (t) Scene.letGo(Math.exp(-Math.abs(scrollY - lastScroll) / (innerHeight * .3)));
    lastScroll = scrollY;
    enter(t < .5 ? here : next);

    for (const s of onGlobe) if (s.id !== 'explore') {
      const away = Math.max(s.from - middle, middle - s.to, 0) / innerHeight;
      s.node.style.opacity = 1 - smooth(Math.max(0, Math.min(1, (away - .2) / .35)));
    }
    $('progress').style.transform = `scaleX(${scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight)})`;
  }

  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  function goTo(i) {
    const s = sections[i];
    if (s) scrollTo({ top: s.from - innerHeight / 2, behavior: calm.matches ? 'auto' : 'smooth' });
  }
  // Left and right arrows still jump between parts, for presenting.
  addEventListener('keydown', e => {
    if (e.key === 'Escape') closeCard();
    if (e.altKey || e.ctrlKey || e.metaKey || e.target.matches?.('input')) return; // the year slider uses arrows itself
    const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    const middle = scrollY + innerHeight / 2 + 2;
    goTo(Math.max(0, sections.findLastIndex(s => s.from <= middle) + by));
  });
  addEventListener('scroll', update, { passive: true });
  new ResizeObserver(() => { measure(); update(); }).observe(document.querySelector('main'));
  addEventListener('resize', () => { measure(); update(); });
  measure();
  update(true);
}
