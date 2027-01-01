// All numbers on the page come from here. Reads assets/trade.js, never changes it.
// Missing data is null, never zero.
const Trade = (() => {
  const T = window.TRADE;
  const TAIWAN = 'S19'; // Comtrade code for "Other Asia, nes"
  const LABELS = { [TAIWAN]: 'Taiwan*' }; // the note at the end of the page explains the star

  const exportsBy = new Map(T.exports.map(([year, from, to, usd]) => [`${year} ${from} ${to}`, usd]));
  const exportTotals = new Map(T.world.map(([year, from, usd]) => [`${year} ${from}`, usd]));
  const importsBy = new Map(T.imports.map(([year, origin, usd]) => [`${year} ${origin}`, usd]));
  const importTotals = new Map(T.import_world);

  // One missing part makes the whole sum unknown.
  const sum = values => values.length && values.every(v => v != null) ? values.reduce((a, b) => a + b, 0) : null;
  const ranked = valueOf => Object.keys(T.countries).map(id => [id, valueOf(id)])
    .filter(([, usd]) => usd != null).sort((a, b) => b[1] - a[1]);

  // Exports reported by the chosen sellers. The total is the source's own World row.
  function exports(year, sellers = T.exporters) {
    const total = sum(sellers.map(s => exportTotals.get(`${year} ${s}`)));
    // Comtrade lists only pairs that traded, so a buyer needs one row, not one per seller.
    const of = id => total == null ? null
      : sum(sellers.map(s => exportsBy.get(`${year} ${s} ${id}`)).filter(v => v != null));
    return { total, of, list: ranked(of) };
  }

  // China's own import records, by country of origin. Never added to exports:
  // the same machine can appear in both.
  function imports(year) {
    const of = id => importsBy.get(`${year} ${id}`) ?? null;
    return { total: importTotals.get(year) ?? null, of, list: ranked(of).filter(([id]) => id !== 'CHN') };
  }

  // Single seller-to-buyer rows, largest first.
  const routes = (year, sellers) => T.exports
    .filter(([y, from, to]) => y === year && sellers.includes(from) && from !== to).sort((a, b) => b[3] - a[3]);

  const number = (n, digits = 1) => n.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return {
    ...T, TAIWAN, rowCount: T.exports.length + T.imports.length, sum, exports, imports, routes, number,
    read: (flow, year, sellers) => flow === 'imports' ? imports(year) : exports(year, sellers),
    lastYear: T.years.at(-1),
    // The product code changed edition in 2022; earlier years are not compared with later ones.
    sameEdition: T.years.filter(y => T.meta.revision[y] === T.meta.revision[T.years.at(-1)]),
    name: id => LABELS[id] || T.countries[id]?.name || id,
    billions: usd => usd == null ? 'n/a' : number(usd / 1e9),
    percent: ratio => number(ratio * 100, 0) + '%',
    money: usd => usd == null ? 'no record' : usd >= 1e9 ? `$${number(usd / 1e9)}bn` : usd >= 1e6 ? `$${number(usd / 1e6, 0)}m` : 'under $1m'
  };
})();

const $ = id => document.getElementById(id);
// Text goes in as textContent, so values from the data are never read as HTML.
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const BREAKPOINT = 820; // same as in style.css
const isWide = () => innerWidth > BREAKPOINT;
// Colour is the role in the trade: blue sells, red buys. Grey is there for comparison.
const SELLS = '#2f9fd8', BUYS = '#f0563f', PALE = '#d9dbde';
// The ranked countries are buyers in the sellers' exports, and suppliers in China's imports.
const toneOf = (flow, id, focus) => focus && !focus.includes(id) ? PALE : flow === 'imports' ? SELLS : BUYS;
