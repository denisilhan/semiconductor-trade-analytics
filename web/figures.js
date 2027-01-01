// The four small drawings of chip making. Each one is the same block of silicon, cut open at the front.
{
  const LINES = 5, LINE = 24, GAP = 14, WIDTH = LINES * LINE + (LINES - 1) * GAP; // film lines and the gaps between them
  const DEPTH = [44, -28], FILM = 84, SILICON = 94, BOTTOM = 126, MASK = 34;     // heights on the drawing, top to bottom
  const lines = Array.from({ length: LINES }, (_, i) => [i * (LINE + GAP), i * (LINE + GAP) + LINE]);
  const gaps = lines.slice(1).map(([start]) => [start - GAP, start]);

  const shape = (points, fill, opacity = 1) => `<polygon points="${points.map(p => p.join()).join(' ')}" fill="${fill}" opacity="${opacity}"/>`;
  const back = ([x, y]) => [x + DEPTH[0], y + DEPTH[1]];
  const topOf = (x1, x2, y) => [[x1, y], [x2, y], back([x2, y]), back([x1, y])];
  // A solid bar running from the front to the back: top, right side, front.
  const bar = (x1, x2, y1, y2, [top, side, front]) => shape(topOf(x1, x2, y1), top)
    + shape([[x2, y1], back([x2, y1]), back([x2, y2]), [x2, y2]], side) + shape([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], front);

  const silicon = bar(0, WIDTH, SILICON, BOTTOM, ['#43464c', '#212326', '#2e3034']);
  const FILM_TONES = ['#b4b7bc', '#6b6e74', '#8b8e94'];
  const film = bar(0, WIDTH, FILM, SILICON, FILM_TONES);
  const pattern = lines.map(([a, b]) => bar(a, b, FILM, SILICON, FILM_TONES)).join('');
  // Fixed scatter: looks random, but is the same on every visit.
  const dots = (count, place) => Array.from({ length: count }, (_, i) => {
    const [x, y, opacity] = place(i * .7549 % 1, i * .5698 % 1);
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="1.1" fill="#fff" opacity="${opacity.toFixed(2)}"/>`;
  }).join('');

  const FIGURES = {
    deposit: silicon + film + dots(70, (u, v) => [16 + u * (WIDTH + 12), 4 + v * 66, .2 + .7 * v]),
    print: silicon + film + gaps.map(([a, b]) => shape(topOf(a, b, FILM), '#fff', .95)).join('')
      + gaps.map(([a, b]) => shape([[a, MASK], [b, MASK], [b, FILM], [a, FILM]], 'url(#beam)')).join('')
      + lines.map(([a, b]) => bar(a, b, MASK - 3, MASK, ['#5b5e64', '#3a3c41', '#777a80'])).join(''),
    etch: silicon + pattern,
    dope: silicon + pattern + gaps.map(([a, b]) => `<path d="M${a - 3} ${SILICON}h${b - a + 6}q0 17-${(b - a) / 2 + 3} 17t-${(b - a) / 2 + 3}-17z" fill="url(#doped)"/>`).join('')
      + gaps.map(([a, b]) => dots(9, (u, v) => [a + u * (b - a), SILICON + 2 + v * 11, .9 - v * .4])).join('')
  };
  const shades = `<defs><linearGradient id="beam" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity=".12"/></linearGradient>
    <linearGradient id="doped" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity=".08"/></linearGradient></defs>`;
  // Only fixed drawings above, no data, so innerHTML is safe here.
  for (const svg of document.querySelectorAll('[data-figure]')) svg.innerHTML = shades + FIGURES[svg.dataset.figure];
}
