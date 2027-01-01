// "Explore the data": year slider, seller buttons, ranked list, one-country detail.
const Explore = (() => {
  const LIST_SIZE = 6;
  const start = () => ({ flow: 'exports', year: Trade.lastYear, sellers: new Set(Trade.exporters), picked: null });
  let state = start(), timer = 0, active = false;

  const press = (button, on) => button.setAttribute('aria-pressed', on);
  const flowButtons = [...$('flow').children];
  const sellerButtons = Trade.exporters.map(id => el('button', { type: 'button', textContent: Trade.name(id), onclick: () => toggleSeller(id) }));
  $('exporters').append(...sellerButtons);
  const slider = $('year');
  slider.min = Trade.years[0];
  slider.max = Trade.lastYear;

  function toggleSeller(id) {
    const { sellers } = state;
    if (!sellers.delete(id)) sellers.add(id);
    if (!sellers.size) sellers.add(id); // at least one seller stays on
    render();
  }

  function pick(id) {
    if (!id || state.flow === 'imports' && id === 'CHN') return; // China is the buyer there, not an origin
    state.picked = state.picked === id ? null : id;
    render();
  }

  function setFlow(flow) {
    state.flow = flow;
    if (flow === 'imports' && state.picked === 'CHN') state.picked = null;
    render();
  }

  function stop() {
    clearInterval(timer);
    timer = 0;
    $('play').textContent = 'Play';
  }
  function play() {
    if (timer) return stop();
    if (state.year === Trade.lastYear) state.year = Trade.years[0];
    render();
    $('play').textContent = 'Pause';
    timer = setInterval(() => {
      state.year++;
      render();
      if (state.year === Trade.lastYear) stop();
    }, 1600);
  }

  function row([id, usd], largest) {
    const bar = el('i');
    bar.style.width = usd == null ? 0 : Math.max(1, usd / largest * 100) + '%';
    bar.style.background = toneOf(state.flow, id, state.picked && [state.picked]);
    const button = el('button', { type: 'button', onclick: () => { pick(id); if (state.picked) Scene.turnTo(id); } },
      el('span', { textContent: Trade.name(id) }), el('span', {}, bar), el('b', { textContent: Trade.money(usd) }));
    press(button, state.picked === id);
    return button;
  }

  // One country over all years. Also used by the card in the story.
  function history(id, { flow, sellers, year: current }) {
    const values = Trade.years.map(year => [year, Trade.read(flow, year, sellers).of(id)]);
    const peak = Math.max(...values.map(([, usd]) => usd || 0));
    return [
      el('div', { textContent: `${Trade.name(id)}, ${flow === 'imports' ? 'sold to China' : 'bought from the sellers'} by year. Peak ${Trade.money(peak || null)}` }),
      el('div', { className: 'mini' }, ...values.map(([year, usd]) => {
        const bar = el('i');
        bar.style.height = usd == null ? 0 : usd / peak * 62 + 'px';
        bar.style.background = toneOf(flow, id, [id]);
        const classes = [year === Trade.sameEdition[0] && 'gap', year === current && 'on'].filter(Boolean).join(' ');
        return el('div', { title: `${year}: ${Trade.money(usd)}`, className: classes }, usd == null ? '–' : '', bar, String(year).slice(2));
      }))
    ];
  }

  function render() {
    const { flow, year, picked } = state, imports = flow === 'imports';
    const sellers = [...state.sellers], data = Trade.read(flow, year, sellers);
    slider.value = year;
    $('yearOut').textContent = year;
    flowButtons.forEach(b => press(b, b.dataset.flow === flow));
    sellerButtons.forEach((b, i) => press(b, state.sellers.has(Trade.exporters[i])));
    $('exporters').hidden = imports;
    $('sum').textContent = data.total == null ? 'No data for this selection.'
      : `Total ${Trade.money(data.total)} ${imports ? 'from' : 'to'} ${data.list.length} countries. Largest ${imports ? 'suppliers' : 'buyers'}:`;

    let rows = data.list.slice(0, LIST_SIZE);
    if (picked && !rows.some(([id]) => id === picked)) rows = [...rows.slice(0, LIST_SIZE - 1), [picked, data.of(picked)]];
    $('list').replaceChildren(...rows.map(r => row(r, data.list[0][1])));
    $('detail').hidden = !picked;
    $('detail').replaceChildren(...(picked ? history(picked, { flow, sellers, year }) : []));
    if (active) Scene.show({ flow, year, sellers, focus: picked && [picked], allDots: true });
  }

  flowButtons.forEach(b => { b.onclick = () => setFlow(b.dataset.flow); });
  $('play').onclick = play;
  slider.oninput = () => { stop(); state.year = +slider.value; render(); };
  $('zin').onclick = () => Scene.zoom(.75);
  $('zout').onclick = () => Scene.zoom(1.33);
  $('reset').onclick = () => { stop(); state = start(); render(); Scene.letGo(0); };
  render();

  return {
    history,
    enter() {
      active = true;
      Scene.onPick = pick;
      if (state.picked) Scene.turnTo(state.picked);
      render();
    },
    leave() { active = false; stop(); },
    // Prepare the panel for a country chosen elsewhere on the page.
    open(id, { flow, year, sellers }) { state = { flow, year, sellers: new Set(sellers), picked: id }; render(); }
  };
})();
