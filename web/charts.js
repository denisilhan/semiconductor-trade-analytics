// The two chart sections below the globe: buyers by year, and export rules next to sales.
{
  const { years, name, billions, money, percent } = Trade;

  // --- Buyers by year. China sits on the baseline, so its bars are the easiest to compare ---
  const GROUPS = [
    { label: 'China', id: 'CHN', color: BUYS, ink: '#0e0f11' },
    { label: 'Taiwan*', id: Trade.TAIWAN, color: '#f2f2f3', ink: '#0e0f11' },
    { label: 'South Korea', id: 'KOR', color: '#a3a6ac', ink: '#0e0f11' },
    { label: 'All other buyers', id: null, color: '#565960', ink: '#fff' }
  ];
  const table = years.map(year => {
    const data = Trade.exports(year), named = GROUPS.filter(g => g.id).map(g => data.of(g.id));
    const rest = data.total == null || Trade.sum(named) == null ? null : data.total - Trade.sum(named);
    return { year, total: data.total, values: [...named, rest] };
  });
  const peak = Math.max(...table.map(d => d.total || 0));

  $('key').append(...GROUPS.map(g => {
    const swatch = el('i');
    swatch.style.background = g.color;
    return el('span', {}, swatch, g.label);
  }));
  $('chart').append(...table.map(({ year, total, values }) => {
    const parts = GROUPS.map((g, i) => {
      const usd = values[i];
      if (usd == null) return '';
      const part = el('div', { textContent: usd / peak > .07 ? billions(usd) : '', title: `${g.label}, ${year}: ${money(usd)} (${percent(usd / total)})` });
      Object.assign(part.style, { height: usd / peak * 92 + '%', background: g.color, color: g.ink });
      return part;
    });
    return el('div', { className: year === Trade.sameEdition[0] ? 'col gap' : 'col' },
      el('div', { className: 'tot', textContent: billions(total) }), el('div', { className: 'bar' }, ...parts.reverse()), String(year));
  }));

  const tableRow = (tag, cells) => el('tr', {}, ...cells.map((text, i) => el(i ? tag : 'th', { textContent: text })));
  $('table').append(
    el('thead', {}, tableRow('th', ['Year', ...GROUPS.map(g => g.label), 'Total', "China's share"])),
    el('tbody', {}, ...table.map(({ year, total, values }) =>
      tableRow('td', [year, ...values.map(billions), billions(total), total && values[0] != null ? percent(values[0] / total) : 'n/a']))));

  const totals = table.filter(d => Trade.sameEdition.includes(d.year) && d.total != null).map(d => d.total / 1e9);
  $('range').textContent = `$${Trade.number(Math.min(...totals), 0)}bn and $${Trade.number(Math.max(...totals), 0)}bn`;

  // --- Each country's rules next to its sales to China ---
  const RULERS = ['NLD', 'JPN', 'USA'];
  const toChina = (seller, year) => Trade.exports(year, [seller]).of('CHN');
  const top = Math.max(...RULERS.flatMap(s => Trade.sameEdition.map(y => toChina(s, y) || 0)));
  const longDate = iso => new Date(iso + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
  $('rules').append(...RULERS.map(seller => el('div', {},
    el('h3', { textContent: name(seller) }),
    el('div', { className: 'mini' }, ...Trade.sameEdition.map(year => {
      const usd = toChina(seller, year), bar = el('i');
      bar.style.height = (usd || 0) / top * 115 + 'px';
      return el('div', {}, billions(usd), bar, String(year));
    })),
    el('ol', {}, ...Trade.controls.filter(c => c.country === seller).map(c => el('li', {},
      el('time', { dateTime: c.date, textContent: longDate(c.date) }),
      el('a', { href: c.source_url, textContent: c.title }),
      el('p', { textContent: c.summary }))))
  )));
}
