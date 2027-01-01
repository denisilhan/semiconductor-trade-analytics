// Draws the 3D globe and nothing else. scene.js decides what it shows.
// Usage: const g = createGlobe({ canvas, labels, onPick, onHover }); g.setRoutes([...]); g.setView({...});
window.createGlobe = function ({ canvas, labels, onPick, onHover }) {
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setClearColor(0x0e0f11);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.05, 60);

  // Latitude/longitude to a point on a sphere of radius 1.
  const point = (lat, lon, r = 1) => {
    const a = lat * Math.PI / 180, b = lon * Math.PI / 180;
    return new THREE.Vector3(Math.cos(a) * Math.cos(b) * r, Math.sin(a) * r, -Math.cos(a) * Math.sin(b) * r);
  };

  // --- Matte globe: land and sea are two greys. Colour is kept for the data ---
  // Country shapes are drawn on a flat map, which is then wrapped around the sphere.
  const flat = (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h });
  const trace = (c, rings) => {
    const { width: w, height: h } = c.canvas;
    c.beginPath();
    for (const r of rings) {
      for (let i = 0; i < r.length; i += 2) c[i ? 'lineTo' : 'moveTo']((r[i] + 180) / 360 * w, (90 - r[i + 1]) / 180 * h);
      c.closePath();
    }
  };
  const texture = cv => {
    const t = new THREE.CanvasTexture(cv);
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  };
  const base = flat(4096, 2048), bc = base.getContext('2d');
  bc.fillStyle = '#17191c'; bc.fillRect(0, 0, 4096, 2048);
  bc.fillStyle = '#3b3e43';
  for (const [, rings] of window.LAND) { trace(bc, rings); bc.fill('evenodd'); }

  // Highlighted countries sit on their own layer. Two layers take turns, so changes can fade.
  const layer = [0, 1].map(() => { const cv = flat(2048, 1024); return { cv, tex: texture(cv) }; });
  let front = 0, tint = '';
  const earthMat = new THREE.ShaderMaterial({
    uniforms: { map: { value: texture(base) }, a: { value: layer[0].tex }, b: { value: layer[1].tex }, m: { value: 0 } },
    vertexShader: `varying vec2 u; varying vec3 n, v;
      void main(){ u=uv; n=normalize(normalMatrix*normal); vec4 p=modelViewMatrix*vec4(position,1.); v=normalize(-p.xyz); gl_Position=projectionMatrix*p; }`,
    fragmentShader: `uniform sampler2D map,a,b; uniform float m; varying vec2 u; varying vec3 n, v;
      void main(){
        vec4 h=mix(texture2D(a,u),texture2D(b,u),m);
        vec3 c=mix(texture2D(map,u).rgb,h.rgb,h.a);
        float light=.62+.5*max(dot(n,normalize(vec3(-.45,.6,.8))),0.);
        float rim=pow(1.-max(dot(n,v),0.),3.5);
        gl_FragColor=vec4(c*light+vec3(.42,.44,.47)*rim*.5,1.);
      }`
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1, 128, 96), earthMat));

  // colors: { ISO3: colour }
  function setCountries(colors) {
    const key = JSON.stringify(colors);
    if (key === tint) return;
    tint = key; front = 1 - front;
    const c = layer[front].cv.getContext('2d');
    c.clearRect(0, 0, 2048, 1024);
    for (const [id, rings] of window.LAND) if (colors[id]) { c.fillStyle = colors[id]; trace(c, rings); c.fill('evenodd'); }
    layer[front].tex.needsUpdate = true;
  }

  // --- Country borders ---
  function borderLines(countries, radius) {
    const corners = [];
    for (const [, rings] of countries) for (const l of rings) for (let i = 0; i + 3 < l.length; i += 2) {
      // Skip the straight cuts along the date line and the south pole: they are not borders.
      if (Math.abs(l[i]) > 179.9 && Math.abs(l[i + 2]) > 179.9 || l[i + 1] < -89.9 && l[i + 3] < -89.9) continue;
      corners.push(...point(l[i + 1], l[i], radius).toArray(), ...point(l[i + 3], l[i + 2], radius).toArray());
    }
    return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(corners, 3));
  }
  scene.add(new THREE.LineSegments(borderLines(window.LAND, 1.0012), new THREE.LineBasicMaterial({ color: 0x0f1012, transparent: true, opacity: .55, depthWrite: false })));

  // --- Routes: one tube per seller-buyer pair. The shader sets the width, so geometry is built once ---
  const arcs = new Map(), clock = { value: 0 };
  const ARC_VERTEX = `uniform float width; varying float t; varying vec3 n;
    void main(){
      t=uv.x; n=normalize(normalMatrix*normal);
      float taper=.28+.72*pow(sin(3.14159*clamp(t,.0,1.)),.55);   // slim at both ends, full width in the middle
      vec3 center=position-normal;                                 // tube radius is 1 in the geometry
      gl_Position=projectionMatrix*modelViewMatrix*vec4(center+normal*max(width*taper,.0009),1.);
    }`;
  const ARC_FRAGMENT = `uniform float time,alpha,span,phase; uniform vec3 seller,buyer; varying float t; varying vec3 n;
    void main(){
      float edge=smoothstep(0.,.7,n.z);                            // soft sides instead of a hard tube
      vec3 color=mix(seller,buyer,smoothstep(.3,.7,t));             // blue where it leaves, red where it arrives
      float head=fract(time*.16/max(span,.4)+phase)*1.5-.1, behind=head-t;
      float spark=behind>0. ? exp(-behind/.13) : exp(-pow(behind/.012,2.)); // a light with a tail, travelling to the buyer
      gl_FragColor=vec4(mix(color,vec3(1.),spark*.75), alpha*mix(.45,1.,edge)*min(1.,.72+spark*.28));
    }`;
  function makeArc(route) {
    const a = point(route.fromAt.lat, route.fromAt.lon), b = point(route.toAt.lat, route.toAt.lon);
    const span = a.angleTo(b), axis = new THREE.Vector3().crossVectors(a, b).normalize();
    const lift = .015 + .2 * Math.sin(span / 2), bow = .07 * span; // bow: slight sideways curve, so lines fan out
    const points = Array.from({ length: 65 }, (_, i) => {
      const t = i / 64, rise = Math.sin(Math.PI * t);
      return a.clone().applyAxisAngle(axis, span * t).addScaledVector(axis, bow * rise).normalize().multiplyScalar(1.003 + lift * rise);
    });
    const mesh = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 128, 1, 12),
      new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, vertexShader: ARC_VERTEX, fragmentShader: ARC_FRAGMENT,
        uniforms: { time: clock, span: { value: span }, phase: { value: arcs.size * .618 % 1 }, width: { value: 0 }, alpha: { value: 0 }, seller: { value: new THREE.Color() }, buyer: { value: new THREE.Color() } }
      }));
    mesh.frustumCulled = false; // the shader changes the size, so the built-in bounds are wrong
    scene.add(mesh);
    return { mesh, uniforms: mesh.material.uniforms, width: 0, alpha: 0, ends: [route.from, route.to] }; // width/alpha: targets
  }

  // routes: [{ from, to, fromAt, toAt, usd, colors: [seller end, buyer end], alpha }]
  function setRoutes(routes) {
    for (const arc of arcs.values()) { arc.width = 0; arc.alpha = 0; }
    for (const r of routes) {
      const key = r.from + r.to;
      if (!arcs.has(key)) arcs.set(key, makeArc(r));
      const arc = arcs.get(key);
      arc.width = r.usd / 1e9 * .0018; // proportional to value; the shader keeps tiny ones visible
      arc.alpha = r.alpha;
      ['seller', 'buyer'].forEach((end, i) => arc.uniforms[end].value.setStyle(r.colors[i], THREE.LinearSRGBColorSpace));
      arc.mesh.renderOrder = r.alpha > .5 ? 2 : 1;
    }
  }

  // --- Dots and labels ---
  let marks = [];
  const dotGeo = new THREE.SphereGeometry(1, 16, 12);
  const dots = new THREE.InstancedMesh(dotGeo, new THREE.MeshBasicMaterial(), 160);
  dots.frustumCulled = false; dots.count = 0; scene.add(dots);
  // items: [{id,lat,lon,size,color,label,rank}]  no label means dot only
  function setMarks(items) {
    marks = items.map(m => ({ ...m, pos: point(m.lat, m.lon, 1.004) }));
    dots.count = marks.length;
    const m4 = new THREE.Matrix4(), c = new THREE.Color();
    marks.forEach((m, i) => {
      dots.setMatrixAt(i, m4.makeScale(m.size, m.size, m.size).setPosition(m.pos));
      dots.setColorAt(i, c.set(m.color));
    });
    dots.instanceMatrix.needsUpdate = true;
    if (dots.instanceColor) dots.instanceColor.needsUpdate = true;
    labels.replaceChildren();
    for (const m of marks) if (m.label) {
      m.el = document.createElement('span'); if (m.strong) m.el.className = 'strong'; m.el.textContent = m.label; labels.append(m.el);
      m.w = m.el.offsetWidth; m.h = m.el.offsetHeight;
    }
    marks.sort((a, b) => a.rank - b.rank);
  }

  // --- Camera. goal comes from the page's scroll position, user is what the visitor added by hand ---
  const goal = { lat: 20, lon: 60, d: 4, ox: 0, oy: 0, sway: 0 }; // sway: how much the globe swings by itself
  const user = { lat: 0, lon: 0, zoom: 1 };
  const view = { ...goal };
  const clamp = (x, low, high) => Math.max(low, Math.min(high, x));
  let W = 1, H = 1, visible = true, grab = null, speed = 0, swing = 0;

  const target = () => ({
    ...goal,
    lat: clamp(goal.lat + user.lat, -80, 80),
    lon: goal.lon + user.lon + goal.sway * 9 * Math.sin(swing),
    d: clamp(1 + (goal.d - 1) * user.zoom, 1.5, 6)
  });
  function setView(next, jump) {
    Object.assign(goal, next);
    if (jump) Object.assign(view, target());
  }
  // Turn by hand to a place, the short way round.
  function turnTo({ lat, lon }) {
    speed = 0;
    user.lat = lat - goal.lat;
    user.lon = ((lon - goal.lon + 540) % 360 + 360) % 360 - 180;
  }
  // Give back control to the page: keep = 1 changes nothing, 0 forgets everything the visitor did.
  function letGo(keep) {
    speed *= keep;
    user.lat *= keep;
    user.lon *= keep;
    user.zoom = user.zoom ** keep;
  }
  const zoom = factor => { user.zoom = clamp(user.zoom * factor, .3, 2.5); };

  function resize() {
    W = canvas.clientWidth; H = canvas.clientHeight;
    renderer.setSize(W, H, false);
    camera.aspect = W / H;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();
  new IntersectionObserver(e => { visible = e[0].isIntersecting; }).observe(canvas);

  const onScreen = new THREE.Vector3();
  function project(mark) {
    const front = mark.pos.dot(camera.position) > 1.02; // points behind the globe are hidden
    onScreen.copy(mark.pos).project(camera);
    return { front, x: (onScreen.x + 1) / 2 * W, y: (1 - onScreen.y) / 2 * H };
  }
  // Tries four spots around each dot, most important mark first. No free spot means no label.
  function placeLabels() {
    const taken = [], left = view.ox < -.05 ? W * .36 : 0, floor = view.oy > .05 ? H * .37 : H;
    const ceiling = view.oy > .05 ? 66 : 4; // on phones the note about the year is up there
    const free = (x, y, m) => x > left && x + m.w < W - 4 && y > ceiling
      && !taken.some(b => x < b.x + b.w + 4 && x + m.w + 4 > b.x && y < b.y + b.h && y + m.h > b.y);
    for (const m of marks) {
      if (!m.el) continue;
      const p = project(m), beside = p.y - m.h / 2, centred = p.x - m.w / 2;
      const spots = [[p.x + 11, beside], [p.x - 11 - m.w, beside], [centred, p.y - m.h - 11], [centred, p.y + 11]];
      const spot = p.front && p.x > left && p.y < floor && spots.find(([x, y]) => free(x, y, m));
      m.el.style.visibility = spot ? 'visible' : 'hidden';
      if (!spot) continue;
      const [x, y] = spot;
      taken.push({ x, y, w: m.w, h: m.h });
      m.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    }
  }

  // --- Which country is under the pointer? ---
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), ball = new THREE.Sphere(undefined, 1), hit = new THREE.Vector3();
  // A ray to the right that crosses the border an odd number of times starts inside the country.
  const inside = (rings, x, y) => {
    let odd = false;
    for (const r of rings) for (let i = 0, j = r.length - 2; i < r.length; j = i, i += 2)
      if (r[i + 1] > y !== r[j + 1] > y && x < (r[j] - r[i]) * (y - r[i + 1]) / (r[j + 1] - r[i + 1]) + r[i]) odd = !odd;
    return odd;
  };
  function countryAt(x, y) {
    let nearest = null, distance = 12; // small places such as Singapore are found by their dot
    for (const m of marks) {
      const p = project(m), d = Math.hypot(p.x - x, p.y - y);
      if (p.front && d < distance) { distance = d; nearest = m.id; }
    }
    if (nearest) return nearest;
    ray.setFromCamera(mouse.set(x / W * 2 - 1, 1 - y / H * 2), camera);
    if (!ray.ray.intersectSphere(ball, hit)) return null;
    const lat = Math.asin(hit.y) * 180 / Math.PI, lon = Math.atan2(-hit.z, hit.x) * 180 / Math.PI;
    return window.LAND.find(([id, rings]) => id && inside(rings, lon, lat))?.[0] || null;
  }

  // --- Hover: outline the country, bring its lines forward, show the tooltip ---
  const outline = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: .9, depthWrite: false }));
  outline.visible = false;
  scene.add(outline);
  let hovered = null, tip = null;
  function hover(id, x, y) {
    const text = id && onHover(id);
    if (!text) id = null;
    if (id !== hovered) {
      hovered = id;
      outline.visible = !!id;
      if (id) {
        outline.geometry.dispose();
        outline.geometry = borderLines(window.LAND.filter(([iso]) => iso === id), 1.002);
      }
      canvas.classList.toggle('over', !!id);
    }
    if (!id) { tip?.remove(); tip = null; return; }
    tip ||= Object.assign(document.createElement('div'), { className: 'tip' });
    if (!tip.isConnected) canvas.parentElement.append(tip);
    tip.textContent = text;
    tip.style.transform = `translate(${clamp(x + 16, 4, W - tip.offsetWidth - 8)}px,${clamp(y + 14, 4, H - tip.offsetHeight - 8)}px)`;
  }

  // --- Drag to turn, with a little momentum. Click to pick ---
  const at = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.addEventListener('pointerdown', e => {
    grab = { x: e.clientX, y: e.clientY, startX: e.clientX, startY: e.clientY, time: e.timeStamp, dragging: false };
    speed = 0;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', e => {
    if (!grab) { hover(countryAt(...at(e)), ...at(e)); return; }
    if (!grab.dragging) { // a shaky click is still a click
      if (Math.hypot(e.clientX - grab.startX, e.clientY - grab.startY) < 6) return;
      Object.assign(grab, { x: e.clientX, y: e.clientY, time: e.timeStamp, dragging: true });
      canvas.classList.add('drag');
      hover(null);
      return;
    }
    const dx = e.clientX - grab.x, dy = e.clientY - grab.y, degrees = 55 * (view.d - 1) / H;
    const seconds = Math.max(.008, (e.timeStamp - grab.time) / 1000);
    Object.assign(grab, { x: e.clientX, y: e.clientY, time: e.timeStamp });
    user.lon -= dx * degrees;
    user.lat = clamp(user.lat + dy * degrees, -80 - goal.lat, 80 - goal.lat);
    speed = speed * .6 + clamp(-dx * degrees / seconds, -60, 60) * .4;
  });
  function release(e) {
    if (!grab) return;
    const clicked = e.type === 'pointerup' && !grab.dragging;
    if (still || e.timeStamp - grab.time > 80) speed = 0; // the pointer had stopped before letting go
    grab = null;
    canvas.classList.remove('drag');
    if (!clicked) return;
    const id = countryAt(...at(e));
    hover(id, ...at(e));
    onPick(id);
  }
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('pointerleave', () => hover(null));

  // --- Animation loop ---
  const ease = (dt, rate) => still ? 1 : 1 - Math.exp(-dt * rate);
  let last = performance.now();
  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min(.05, (now - last) / 1000);
    last = now;
    if (!visible) return;
    if (!still) clock.value += dt;
    if (!grab) {
      if (!still) swing += dt * .12; // a press pauses the swing where it is, so the globe never jumps
      user.lon += speed * dt;
      speed *= Math.exp(-dt * 4);
    }

    const wanted = target(), follow = ease(dt, grab ? 22 : 7);
    for (const p of ['lat', 'lon', 'd', 'ox', 'oy']) view[p] += (wanted[p] - view[p]) * follow;
    const fit = W < H ? 1 + (H / W - 1) * .72 : 1; // fit the globe on narrow screens
    camera.position.copy(point(view.lat, view.lon, 1 + (view.d - 1) * fit));
    camera.lookAt(0, 0, 0);
    camera.setViewOffset(W, H, view.ox * W, view.oy * H, W, H);
    camera.updateMatrixWorld();

    const change = ease(dt, 4), fade = earthMat.uniforms.m;
    const touched = hovered && [...arcs.values()].some(a => a.alpha && a.ends.includes(hovered));
    for (const { mesh, uniforms, width, alpha, ends } of arcs.values()) {
      const shown = !touched || !alpha ? alpha : ends.includes(hovered) ? 1 : alpha * .3;
      uniforms.width.value += (width - uniforms.width.value) * change;
      uniforms.alpha.value += (shown - uniforms.alpha.value) * change;
      mesh.visible = uniforms.alpha.value > .01;
    }
    fade.value += (front - fade.value) * change;
    renderer.render(scene, camera);
    placeLabels();
  }
  requestAnimationFrame(frame);
  return { setRoutes, setMarks, setCountries, setView, turnTo, letGo, zoom };
};
