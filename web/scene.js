// Turns a selection of trade data into lines, dots, labels and country fills on the globe.
const Scene = (() => {
  const MAX_ROUTES = 24, MAX_LABELS = 7;
  const place = id => ({ lat: Trade.countries[id].lat, lon: Trade.countries[id].lon });
  const dotSize = usd => .004 + .011 * Math.sqrt(usd / 25e9);
  let globe = null, current = null;

  // Some countries do both. With nothing chosen, the larger side decides their colour.
  const mostlySells = (id, year, bought) => (Trade.exports(year, [id]).total || 0) > (bought || 0);

  // selection: { flow, year, sellers, focus: [ISO3] or null, quiet: no country labels, allDots }
  function show(selection) {
    current = { flow: 'exports', sellers: Trade.exporters, focus: null, ...selection };
    if (!globe) return;
    const { flow, year, sellers, focus, quiet, allDots } = current;
    const imports = flow === 'imports', data = Trade.read(flow, year, sellers);
    const top = data.list.slice(0, MAX_LABELS).map(([id]) => id), stressed = focus || top;
    const sells = id => imports ? id !== 'CHN' : sellers.includes(id) && !focus?.includes(id) && (!!focus || mostlySells(id, year, data.of(id)));

    const pairs = imports ? data.list.map(([id, usd]) => ({ from: id, to: 'CHN', partner: id, usd }))
      : Trade.routes(year, sellers).map(([, from, to, usd]) => ({ from, to, partner: to, usd }));
    const routes = pairs.filter((r, i) => i < MAX_ROUTES || focus?.includes(r.partner));
    globe.setRoutes(routes.map(r => {
      const on = !focus || focus.includes(r.partner);
      return {
        ...r, fromAt: place(r.from), toAt: place(r.to),
        colors: on ? [SELLS, BUYS] : [PALE, PALE],
        alpha: on ? (focus ? 1 : .85) : quiet ? .3 : .13
      };
    }));

    const marks = new Map();
    data.list.forEach(([id, usd], i) => {
      const on = stressed.includes(id);
      if (!on && !allDots || !imports && sells(id)) return;
      marks.set(id, {
        id, ...place(id), size: dotSize(usd), color: toneOf(flow, id, focus),
        label: !on ? '' : imports ? `From ${Trade.name(id)} ${Trade.billions(usd)}` : `${Trade.name(id)} buys ${Trade.billions(usd)}`,
        rank: on ? i : 99, strong: on && !!focus
      });
    });
    if (imports) marks.set('CHN', { id: 'CHN', ...place('CHN'), size: .014, color: BUYS, label: `China buys ${Trade.billions(data.total)}`, rank: -1, strong: true });
    else for (const id of sellers) if (sells(id)) {
      const total = Trade.exports(year, [id]).total;
      // Next to one buyer, the seller's total would look like the amount sold to that buyer.
      marks.set(id, { id, ...place(id), size: dotSize(total), color: SELLS, label: `${Trade.name(id)} sells${focus ? '' : ' ' + Trade.billions(total)}`, rank: focus ? 50 : -1 });
    }
    globe.setMarks([...marks.values()].map(m => quiet ? { ...m, label: '' } : m));

    const fill = {};
    for (const id of stressed) fill[id] = sells(id) ? '#2a6485' : '#8f3426';
    if (imports) fill.CHN = '#8f3426';
    else for (const id of sellers) if (sells(id)) fill[id] = '#2a6485';
    globe.setCountries(fill);

    const role = (color, text) => el('span', {}, Object.assign(el('i'), { style: `background:${color}` }), text);
    $('where').replaceChildren(
      el('b', {}, role(SELLS, imports ? 'Made here' : 'Sells'), role(BUYS, 'Buys')),
      quiet ? '' : `${year}, $ billion · ${imports ? "China's imports, by country of origin" : 'as reported by sellers'}`);
  }

  function describe(id) {
    if (!current || !Trade.countries[id]) return '';
    const { flow, year, sellers } = current, data = Trade.read(flow, year, sellers);
    const title = `${Trade.name(id)}, ${year}\n`;
    if (flow === 'imports') return title + (id === 'CHN' ? `Total imports: ${Trade.money(data.total)}` : `China bought from here: ${Trade.money(data.of(id))}`);
    return title + `Bought: ${Trade.money(data.of(id))}` + (sellers.includes(id) ? `\nSold: ${Trade.money(Trade.exports(year, [id]).total)}` : '');
  }

  const api = {
    show, place,
    selection: () => current,
    onPick: null, // set by explore.js and story.js, called with a country or null
    setView: (view, jump) => globe?.setView(view, jump),
    letGo: keep => globe?.letGo(keep),
    turnTo: id => globe?.turnTo({ lat: Math.max(-50, Math.min(55, place(id).lat + 6)), lon: place(id).lon - 8 }),
    zoom: factor => globe?.zoom(factor)
  };
  try {
    globe = createGlobe({ canvas: $('globe'), labels: $('labels'), onPick: id => api.onPick?.(Trade.countries[id] ? id : null), onHover: describe });
  } catch (error) {
    console.error(error);
    $('where').textContent = 'The 3D globe needs WebGL, which this browser could not start. All numbers are still on the page.';
  }
  return api;
})();
