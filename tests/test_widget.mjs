import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WIDGET_DIR = path.resolve(__dirname, '..', 'widget');
const VARIANTS = [
  { file: 'widget_tasks.html', source: 'all', groupBy: 'auto', title: 'Tarefas' },
  { file: 'widget_azure.html', source: 'azure', groupBy: 'auto', title: 'Azure DevOps' },
  { file: 'widget_google.html', source: 'google', groupBy: 'list', title: 'Google Tarefas' },
];

function readWidget(file) {
  return fs.readFileSync(path.join(WIDGET_DIR, file), 'utf8');
}

function extractScript(html) {
  const match = html.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(match, 'Widget HTML deve conter bloco <script>');
  return match[1];
}

function extractStyle(html) {
  const match = html.match(/<style>([\s\S]*?)<\/style>/);
  assert.ok(match, 'Widget HTML deve conter bloco <style>');
  return match[1];
}

// === DOM & FakeClock mínimos para executar o script real em node:vm ===

class FakeClassList {
  constructor(el) {
    this.el = el;
  }
  _parts() {
    return this.el.className ? this.el.className.split(/\s+/).filter(Boolean) : [];
  }
  add(...names) {
    const set = new Set(this._parts());
    for (const n of names) if (n) set.add(n);
    this.el.className = Array.from(set).join(' ');
  }
  remove(...names) {
    const drop = new Set(names);
    this.el.className = this._parts().filter((n) => !drop.has(n)).join(' ');
  }
  contains(name) {
    return this._parts().includes(name);
  }
}

class FakeElement {
  constructor(tagName) {
    this.tagName = String(tagName).toUpperCase();
    this.id = '';
    this.className = '';
    this.classList = new FakeClassList(this);
    this.children = [];
    this.attributes = Object.create(null);
    this.listeners = Object.create(null);
    this.disabled = false;
    this.type = '';
    this._textContent = '';
    this._rect = { top: 0, height: 28 };
    this.capturedPointerId = null;
    this.scrollTop = 0;
    this.scrollLeft = 0;
    this.clientWidth = 300;
  }
  scrollTo(opts) {
    if (opts && typeof opts.left === 'number') this.scrollLeft = opts.left;
    if (opts && typeof opts.top === 'number') this.scrollTop = opts.top;
  }
  getBoundingClientRect() {
    return this._rect;
  }
  setPointerCapture(pid) {
    this.capturedPointerId = pid;
  }
  releasePointerCapture(pid) {
    if (this.capturedPointerId === pid) this.capturedPointerId = null;
  }
  dispatch(type, ev = {}) {
    let prevented = false;
    const eventObj = {
      preventDefault() { prevented = true; },
      stopPropagation() {},
      ...ev,
      get defaultPrevented() { return prevented; },
    };
    for (const fn of this.listeners[type] || []) fn(eventObj);
    return eventObj;
  }
  get firstChild() {
    return this.children[0] || null;
  }
  get textContent() {
    if (this.children.length === 0) return this._textContent;
    return this.children.map((c) => c.textContent).join('');
  }
  set textContent(val) {
    this.children = [];
    this._textContent = String(val);
  }
  appendChild(child) {
    this.children.push(child);
    return child;
  }
  removeChild(child) {
    const idx = this.children.indexOf(child);
    if (idx >= 0) this.children.splice(idx, 1);
    return child;
  }
  setAttribute(name, val) {
    this.attributes[name] = String(val);
  }
  getAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
  }
  addEventListener(type, fn) {
    (this.listeners[type] = this.listeners[type] || []).push(fn);
  }
  click() {
    let stopped = false;
    const ev = {
      stopPropagation() {
        stopped = true;
      },
      get propagationStopped() {
        return stopped;
      },
    };
    for (const fn of this.listeners.click || []) fn(ev);
    return ev;
  }
  querySelector(selector) {
    if (selector && selector.startsWith('.')) {
      const cls = selector.slice(1);
      return findAll(this, (el) => el !== this && el.classList.contains(cls))[0] || null;
    }
    return null;
  }
  querySelectorAll(selector) {
    if (selector && selector.startsWith('.')) {
      const cls = selector.slice(1);
      return findAll(this, (el) => el !== this && el.classList.contains(cls));
    }
    return [];
  }
}

function findAll(node, predicate, acc = []) {
  if (predicate(node)) acc.push(node);
  for (const child of node.children) findAll(child, predicate, acc);
  return acc;
}

function byClass(root, cls) {
  return findAll(root, (el) => el.classList.contains(cls));
}

class FakeClock {
  constructor(startMs = 1_700_000_000_000) {
    this.nowMs = startMs;
    this.nextId = 1;
    this.timers = new Map();
    this.intervalDelays = [];
  }
  now() {
    return this.nowMs;
  }
  setTimeout(fn, delay = 0) {
    const id = this.nextId++;
    this.timers.set(id, { id, fn, at: this.nowMs + Number(delay), interval: null });
    return id;
  }
  clearTimeout(id) {
    this.timers.delete(id);
  }
  setInterval(fn, delay = 0) {
    const d = Number(delay);
    this.intervalDelays.push(d);
    const id = this.nextId++;
    this.timers.set(id, { id, fn, at: this.nowMs + d, interval: d });
    return id;
  }
  clearInterval(id) {
    this.timers.delete(id);
  }
  advance(ms) {
    const target = this.nowMs + ms;
    while (true) {
      let next = null;
      for (const t of this.timers.values()) {
        if (t.at <= target && (!next || t.at < next.at || (t.at === next.at && t.id < next.id))) {
          next = t;
        }
      }
      if (!next) break;
      this.nowMs = next.at;
      if (next.interval !== null) {
        next.at = this.nowMs + next.interval;
      } else {
        this.timers.delete(next.id);
      }
      next.fn();
    }
    this.nowMs = target;
  }
}

function mountWidget(file, { initialPush = undefined, fireOnSubscribe = true, startMs = 1_700_000_000_000, localStorage = undefined } = {}) {
  const html = readWidget(file);
  const script = extractScript(html);
  const clock = new FakeClock(startMs);
  const root = new FakeElement('div');
  root.id = 'rt-root';
  root.className = 'rt-root';

  const createdTags = [];
  const document = {
    getElementById(id) {
      return id === 'rt-root' ? root : null;
    },
    createElement(tag) {
      createdTags.push(String(tag).toLowerCase());
      return new FakeElement(tag);
    },
  };

  const subs = Object.create(null);
  const runCalls = [];
  const pushData = initialPush !== undefined ? { minhas_tarefas: initialPush } : {};

  const phonebox = {
    data: { push: pushData },
    on(kind, fn) {
      (subs[kind] = subs[kind] || []).push(fn);
      if (fireOnSubscribe && kind === 'push') fn(pushData);
    },
    run(id, val) {
      runCalls.push({ id, val, at: clock.now() });
    },
  };

  const FakeDate = class extends Date {
    constructor(...args) {
      if (args.length === 0) super(clock.now());
      else super(...args);
    }
    static now() {
      return clock.now();
    }
  };

  const windowObj = { phonebox };
  if (localStorage !== undefined) {
    Object.defineProperty(windowObj, 'localStorage', {
      get: typeof localStorage === 'function' ? localStorage : () => localStorage,
      configurable: true,
    });
  }
  const context = vm.createContext({
    window: windowObj,
    document,
    Date: FakeDate,
    setTimeout: (fn, d) => clock.setTimeout(fn, d),
    clearTimeout: (id) => clock.clearTimeout(id),
    setInterval: (fn, d) => clock.setInterval(fn, d),
    clearInterval: (id) => clock.clearInterval(id),
    Number,
    String,
    Array,
    Object,
    Math,
    isFinite,
  });

  new vm.Script(script, { filename: file }).runInContext(context);

  function push(map) {
    phonebox.data.push = map;
    for (const fn of subs.push || []) fn(map);
  }

  return { root, clock, phonebox, runCalls, createdTags, push };
}

function makePayload(nowMs, overrides = {}) {
  return {
    at: nowMs,
    expiresAt: null,
    data: {
      schema_version: 1,
      generated_at: new Date(nowMs).toISOString(),
      generated_at_ms: nowMs,
      sync_interval_s: 120,
      sources: {
        azure: { status: 'ok', count: 2 },
        google: { status: 'ok', count: 2 },
      },
      truncated: false,
      omitted_count: 0,
      items: [
        { seq_id: 10, source: 'azure', group: 'Task', title: 'Revisar pipeline CI', subtitle: 'Active · Projeto A' },
        { seq_id: 20, source: 'google', list_title: 'Pessoal', group: 'Pessoal', title: 'Comprar café', subtitle: 'Pessoal' },
        { seq_id: 30, source: 'azure', group: 'Bug', title: 'Corrigir timeout', subtitle: 'New · Projeto A' },
        { seq_id: 40, source: 'google', list_title: 'Estudos', group: 'Estudos', title: 'Ler RFC HTTP', subtitle: 'Estudos' },
      ],
      ...overrides,
    },
  };
}

// === 1. Checagens estáticas e consistência entre variantes ===

test('todas as 3 variantes são fragmentos HTML válidos, seguros e consistentes', () => {
  const normalizedBodies = [];

  for (const variant of VARIANTS) {
    const html = readWidget(variant.file);
    const css = extractStyle(html);
    const js = extractScript(html);

    // Sintaxe JS válida
    assert.doesNotThrow(() => new vm.Script(js, { filename: variant.file }));

    // Fragmento sem documento duplicado
    assert.doesNotMatch(html, /<!DOCTYPE/i, `${variant.file}: não pode ter DOCTYPE`);
    assert.doesNotMatch(html, /<\s*html\b/i, `${variant.file}: não pode ter <html>`);
    assert.doesNotMatch(html, /<\s*head\b/i, `${variant.file}: não pode ter <head>`);
    assert.doesNotMatch(html, /<\s*body\b/i, `${variant.file}: não pode ter <body>`);

    // Zero APIs inseguras / XSS (INV-2, AD-9)
    assert.doesNotMatch(html, /\binnerHTML\b/, `${variant.file}: proibido innerHTML`);
    assert.doesNotMatch(html, /\bouterHTML\b/, `${variant.file}: proibido outerHTML`);
    assert.doesNotMatch(html, /\binsertAdjacentHTML\b/, `${variant.file}: proibido insertAdjacentHTML`);
    assert.doesNotMatch(html, /\bdocument\.write\b/, `${variant.file}: proibido document.write`);
    assert.doesNotMatch(js, /\beval\s*\(/, `${variant.file}: proibido eval`);
    assert.doesNotMatch(js, /\bnew\s+Function\b/, `${variant.file}: proibido new Function`);
    assert.doesNotMatch(html, /\bon[a-z]+\s*=/i, `${variant.file}: proibido handler inline on*`);

    // Zero APIs incorretas do PhoneBox
    assert.doesNotMatch(html, /phonebox:data/, `${variant.file}: evento phonebox:data não existe`);
    assert.doesNotMatch(html, /window\.PhoneBox/, `${variant.file}: global correta é window.phonebox`);
    assert.doesNotMatch(html, /abrir_tarefa|concluir_tarefa/, `${variant.file}: IDs devem usar hífen`);

    // Requisitos obrigatórios de CSS e JS
    assert.match(css, /overflow-y:\s*auto/, `${variant.file}: deve sobrescrever overflow-y: auto`);
    assert.match(css, /touch-action:\s*pan-y/, `${variant.file}: deve definir touch-action: pan-y`);
    assert.match(css, /touch-action:\s*none/, `${variant.file}: handle de arraste deve definir touch-action: none`);
    assert.match(css, /pan-x pan-y/, `${variant.file}: deve comentar ajuste para swipe: true`);
    assert.match(css, /flex:\s*0\s+0\s+44px/, `${variant.file}: checkbox deve ter flex: 0 0 44px`);
    assert.match(css, /min-width:\s*44px/, `${variant.file}: checkbox min-width 44px`);
    assert.match(css, /min-height:\s*44px/, `${variant.file}: checkbox min-height 44px`);
    assert.match(css, /overflow-wrap:\s*anywhere/, `${variant.file}: títulos devem quebrar sem empurrar checkbox`);

    // Proibido draggable="true" e botões visuais ↑/↓
    assert.doesNotMatch(html, /\bdraggable\b/i, `${variant.file}: proibido draggable="true"`);
    assert.doesNotMatch(html, /\brt-sec-move\b/, `${variant.file}: botões ↑/↓ devem ser substituídos por .rt-sec-drag`);

    assert.match(js, /PUSH_KEY\s*=\s*'minhas_tarefas'/);
    assert.match(js, /\.on\(\s*'push'/);
    assert.match(js, /'abrir-tarefa'/);
    assert.match(js, /'concluir-tarefa'/);
    assert.match(js, /'reordenar-categoria'/);

    // Normaliza apenas o bloco WIDGET_CONFIG para provar corpo 100% idêntico
    const stripped = html.replace(/var WIDGET_CONFIG = \{[\s\S]*?\};/, 'var WIDGET_CONFIG = __CONFIG__;');
    normalizedBodies.push(stripped);
  }

  assert.equal(normalizedBodies[0], normalizedBodies[1], 'widget_azure.html deve compartilhar corpo exato com widget_tasks.html');
  assert.equal(normalizedBodies[0], normalizedBodies[2], 'widget_google.html deve compartilhar corpo exato com widget_tasks.html');
});

// === 2. Unwrap defensivo e inicialização ===

test('estado inicial carregando, leitura de data.push e unwrap defensivo sem exceções', () => {
  const { root, push, clock } = mountWidget('widget_tasks.html', { fireOnSubscribe: false });

  assert.equal(byClass(root, 'rt-skel').length, 3);
  assert.match(root.textContent, /Aguardando primeira sincronização…/);

  // Envelopes nulos/malformados não lançam exceção
  for (const bad of [null, undefined, {}, { minhas_tarefas: null }, { minhas_tarefas: { data: null } }, { minhas_tarefas: 'x' }]) {
    assert.doesNotThrow(() => push(bad));
    assert.equal(byClass(root, 'rt-skel').length, 3);
  }

  // Push válido desembrulha entry.data
  push({ minhas_tarefas: makePayload(clock.now()) });
  assert.equal(byClass(root, 'rt-row').length, 4);
  assert.equal(byClass(root, 'rt-count')[0].textContent, '4');

  // Inicialização direta via window.phonebox.data.push quando on('push') não dispara de imediato
  const mounted2 = mountWidget('widget_tasks.html', {
    initialPush: makePayload(clock.now()),
    fireOnSubscribe: false,
  });
  assert.equal(byClass(mounted2.root, 'rt-row').length, 4);
});

// === 3. Filtragem por source e isolamento de banners ===

test('filtragem por WIDGET_CONFIG.source isola itens e banners de erro entre variantes', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    sources: {
      azure: { status: 'ok', count: 2 },
      google: { status: 'auth_expired', error_summary: 'invalid_grant', count: 2 },
    },
  });

  // Unificado: mostra todos (4) e banner do Google
  const all = mountWidget('widget_tasks.html', { initialPush: entry, startMs: now });
  assert.equal(byClass(all.root, 'rt-title')[0].textContent, 'Tarefas');
  assert.equal(byClass(all.root, 'rt-row').length, 4);
  assert.equal(byClass(all.root, 'rt-badge').length, 4);
  assert.equal(byClass(all.root, 'rt-banner').length, 1);
  assert.match(byClass(all.root, 'rt-banner')[0].textContent, /Google: token expirado/);

  // Só Azure: mostra apenas 2 itens Azure e ZERO banners de erro do Google
  const az = mountWidget('widget_azure.html', { initialPush: entry, startMs: now });
  assert.equal(byClass(az.root, 'rt-title')[0].textContent, 'Azure DevOps');
  assert.equal(byClass(az.root, 'rt-row').length, 2);
  assert.equal(byClass(az.root, 'rt-banner').length, 0);

  // Só Google: mostra apenas 2 itens Google agrupados por lista + banner do Google
  const gt = mountWidget('widget_google.html', { initialPush: entry, startMs: now });
  assert.equal(byClass(gt.root, 'rt-title')[0].textContent, 'Google Tarefas');
  assert.equal(byClass(gt.root, 'rt-row').length, 2);
  assert.equal(byClass(gt.root, 'rt-sec-head').length, 2);
  assert.equal(byClass(gt.root, 'rt-banner').length, 1);
});

// === 4. Cabeçalhos de seção colapsáveis ===

test('cabeçalhos de seção colapsáveis recolhem e expandem tarefas ao toque', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    items: [
      { seq_id: 1, source: 'google', list_title: 'Estudos', group: 'Estudos', title: 'Tarefa E1', subtitle: 'Estudos' },
      { seq_id: 2, source: 'google', list_title: 'Estudos', group: 'Estudos', title: 'Tarefa E2', subtitle: 'Estudos' },
      { seq_id: 3, source: 'google', list_title: 'Pessoal', group: 'Pessoal', title: 'Tarefa P1', subtitle: 'Pessoal' },
    ],
  });

  const { root } = mountWidget('widget_google.html', { initialPush: entry, startMs: now });
  let headers = byClass(root, 'rt-sec-head');
  assert.equal(headers.length, 2);
  assert.equal(byClass(root, 'rt-row').length, 3);
  assert.equal(headers[0].getAttribute('aria-expanded'), 'true');
  assert.match(headers[0].textContent, /▾ Estudos\(2\)/);

  // Recolhe "Estudos"
  headers[0].click();
  headers = byClass(root, 'rt-sec-head');
  assert.equal(headers[0].getAttribute('aria-expanded'), 'false');
  assert.match(headers[0].textContent, /▸ Estudos\(2\)/);
  assert.equal(byClass(root, 'rt-row').length, 1);

  // Expande novamente
  headers[0].click();
  assert.equal(byClass(root, 'rt-row').length, 3);
});

// === 5. Fila FIFO 350 ms, cooldown 600 ms, seq_id=0 e validação estrita ===

test('fila FIFO 350 ms preserva dois cliques rápidos em checkboxes diferentes', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    items: [
      { seq_id: 42, source: 'azure', title: 'Task 42', subtitle: 'Active' },
      { seq_id: 43, source: 'azure', title: 'Task 43', subtitle: 'Active' },
    ],
  });

  const { root, clock, runCalls } = mountWidget('widget_tasks.html', { initialPush: entry, startMs: now });

  // Clique 1 em t=0
  const ev1 = byClass(root, 'rt-check')[0].click();
  assert.equal(ev1.propagationStopped, true);
  assert.equal(runCalls.length, 1);
  assert.deepEqual(runCalls[0], { id: 'concluir-tarefa', val: 42, at: now });

  // Clique 2 em t=20ms
  clock.advance(20);
  byClass(root, 'rt-check')[1].click();
  assert.equal(runCalls.length, 1, 'segundo clique deve aguardar fila FIFO de 350 ms');

  // Em t=349ms ainda não disparou
  clock.advance(329);
  assert.equal(runCalls.length, 1);

  // Em t=350ms dispara o segundo
  clock.advance(1);
  assert.equal(runCalls.length, 2);
  assert.deepEqual(runCalls[1], { id: 'concluir-tarefa', val: 43, at: now + 350 });
});

test('cooldown 600 ms no abrir-tarefa, suporte a seq_id=0 e rejeição de seq_id inválido', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    items: [
      { seq_id: 0, source: 'azure', title: 'Task zero', subtitle: 'Active' },
      { seq_id: -1, source: 'azure', title: 'Negativo', subtitle: 'Active' },
      { seq_id: 1.5, source: 'azure', title: 'Float', subtitle: 'Active' },
      { seq_id: 1000000, source: 'azure', title: 'Acima do limite', subtitle: 'Active' },
      { seq_id: '42', source: 'azure', title: 'String', subtitle: 'Active' },
      { seq_id: Number.NaN, source: 'azure', title: 'NaN', subtitle: 'Active' },
    ],
  });

  const { root, clock, runCalls } = mountWidget('widget_tasks.html', { initialPush: entry, startMs: now });

  // seq_id = 0 é válido (mesmo sendo falsy em JS)
  const bodies = byClass(root, 'rt-body');
  bodies[0].click();
  assert.equal(runCalls.length, 1);
  assert.deepEqual(runCalls[0], { id: 'abrir-tarefa', val: 0, at: now });

  // Duplo clique em 100 ms é ignorado
  clock.advance(100);
  bodies[0].click();
  assert.equal(runCalls.length, 1);

  // Após 600 ms (t=650 ms) permite novamente
  clock.advance(550);
  bodies[0].click();
  assert.equal(runCalls.length, 2);
  assert.equal(runCalls[1].val, 0);

  // Todos os seq_id inválidos são bloqueados tanto em abrir-tarefa quanto em concluir-tarefa
  for (let i = 1; i < bodies.length; i++) {
    bodies[i].click();
    byClass(root, 'rt-check')[i].click();
  }
  assert.equal(runCalls.length, 2, 'nenhum seq_id inválido deve acionar phonebox.run');
  assert.equal(byClass(root, 'completing').length, 0, 'seq_id inválido não deve entrar em completing');
});

// === 6. Trava otimista 15 s + reversão e confirmação ===

test('conclusão otimista trava por 15 s, reverte se não confirmada e limpa se removida pelo push', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    items: [
      { seq_id: 42, source: 'azure', title: 'Concluir com timeout', subtitle: 'Active' },
      { seq_id: 43, source: 'azure', title: 'Concluir com confirmação', subtitle: 'Active' },
    ],
  });

  const { root, clock, runCalls, push } = mountWidget('widget_tasks.html', { initialPush: entry, startMs: now });

  // Dispara concluir em 42
  byClass(root, 'rt-check')[0].click();
  assert.equal(byClass(root, 'completing').length, 1);
  assert.equal(byClass(root, 'rt-check')[0].disabled, true);
  assert.equal(byClass(root, 'rt-body')[0].disabled, true);
  assert.match(byClass(root, 'rt-check')[0].getAttribute('aria-label'), /^Concluindo:/);

  // Clique no corpo enquanto pendingDone não chama abrir-tarefa
  byClass(root, 'rt-body')[0].click();
  assert.equal(runCalls.length, 1);

  // Avança 15 s sem push removendo 42 -> reverte e exibe banner
  clock.advance(15_000);
  assert.equal(byClass(root, 'completing').length, 0);
  assert.equal(byClass(root, 'rt-check')[0].disabled, false);
  const banners = byClass(root, 'rt-banner');
  assert.equal(banners.length, 1);
  assert.equal(banners[0].textContent, 'Sem confirmação para concluir — tente novamente.');

  // Clicar no banner dispensável fecha o aviso
  banners[0].click();
  assert.equal(byClass(root, 'rt-banner').length, 0);

  // Agora testa confirmação via push antes de 15 s no item 43
  byClass(root, 'rt-check')[1].click();
  assert.equal(byClass(root, 'completing').length, 1);
  clock.advance(1000);
  push({
    minhas_tarefas: makePayload(clock.now(), {
      items: [{ seq_id: 42, source: 'azure', title: 'Concluir com timeout', subtitle: 'Active' }],
    }),
  });
  assert.equal(byClass(root, 'rt-row').length, 1);
  clock.advance(20_000);
  assert.equal(byClass(root, 'rt-banner').length, 0, 'timer de 43 deve ter sido cancelado após confirmação');
});

// === 7. Estados vazio, erro total, stale, intervalo >= 30 s e truncamento ===

test('estados vazio (Tudo em dia), erro total, stale e rodapé de truncamento', () => {
  const now = 1_700_000_000_000;
  const { root, clock, push } = mountWidget('widget_tasks.html', { startMs: now });

  // Intervalo de atualização de idade >= 30 s (NFR-5)
  assert.ok(clock.intervalDelays.length >= 1);
  for (const d of clock.intervalDelays) {
    assert.ok(d >= 30_000, `setInterval deve ser >= 30000 ms, encontrado ${d}`);
  }

  // Vazio saudável -> Tudo em dia
  push({ minhas_tarefas: makePayload(now, { items: [] }) });
  assert.match(root.textContent, /Tudo em dia/);

  // Vazio com ambas as fontes em erro/auth_expired -> Sem conexão (nunca Tudo em dia)
  push({
    minhas_tarefas: makePayload(now, {
      items: [],
      sources: {
        azure: { status: 'error', error_summary: 'timeout 20s' },
        google: { status: 'auth_expired' },
      },
    }),
  });
  assert.match(root.textContent, /Sem conexão com as fontes/);
  assert.doesNotMatch(root.textContent, /Tudo em dia/);

  // Stale por idade (> 3 * sync_interval_s = 360 s)
  const oldMs = now - 400_000;
  push({ minhas_tarefas: makePayload(oldMs) });
  assert.match(byClass(root, 'rt-age')[0].textContent, /· antigo/);
  assert.match(root.textContent, /Dados podem estar desatualizados\./);

  // Stale por expiresAt vencido
  const expiring = makePayload(now);
  expiring.expiresAt = now - 1;
  push({ minhas_tarefas: expiring });
  assert.match(byClass(root, 'rt-age')[0].textContent, /· antigo/);

  // Truncamento singular e plural
  push({ minhas_tarefas: makePayload(now, { truncated: true, omitted_count: 1 }) });
  assert.equal(byClass(root, 'rt-footer')[0].textContent, '+1 tarefa omitida');

  push({ minhas_tarefas: makePayload(now, { truncated: true, omitted_count: 7 }) });
  assert.equal(byClass(root, 'rt-footer')[0].textContent, '+7 tarefas omitidas');
});

// === 8. XSS hostil renderizado estritamente como texto ===

test('strings hostis em title, subtitle, group e error_summary são renderizadas só via textContent', () => {
  const now = 1_700_000_000_000;
  const xssTitle = '<img src=x onerror=alert(1)> Tarefa hostil';
  const xssSub = '<script>window.phonebox.run("abrir-tarefa",0)</script>';
  const xssGroup = '<svg onload=alert(2)>Lista';
  const xssErr = '<iframe src="javascript:alert(3)"></iframe>';

  const entry = makePayload(now, {
    sources: {
      azure: { status: 'ok' },
      google: { status: 'error', error_summary: xssErr },
    },
    items: [
      { seq_id: 91, source: 'google', list_title: xssGroup, group: xssGroup, title: xssTitle, subtitle: xssSub },
    ],
  });

  const { root, createdTags, runCalls } = mountWidget('widget_google.html', { initialPush: entry, startMs: now });

  // Nenhum elemento perigoso criado
  for (const forbidden of ['img', 'script', 'svg', 'iframe']) {
    assert.equal(createdTags.includes(forbidden), false, `elemento proibido <${forbidden}> não pode ser criado`);
  }
  assert.equal(runCalls.length, 0);

  // Strings aparecem literalmente como texto
  assert.equal(byClass(root, 'rt-item-title')[0].textContent, xssTitle);
  assert.equal(byClass(root, 'rt-sub')[0].textContent, xssSub);
  assert.match(byClass(root, 'rt-sec-label')[0].textContent, /<svg onload=alert\(2\)>Lista/);
  assert.match(byClass(root, 'rt-banner')[0].textContent, /<iframe src="javascript:alert\(3\)"><\/iframe>/);
});

// === 9. Regressões Ponytail (scrollTop, stale via interval, fonte desabilitada, truncamento filtrado) ===

test('preserva scrollTop, transita para stale no interval, trata fonte desabilitada e truncamento filtrado', () => {
  const now = 1_700_000_000_000;
  const { root, clock, push } = mountWidget('widget_tasks.html', { startMs: now });

  // 1) Preserva scrollTop após clique/re-render
  push({
    minhas_tarefas: makePayload(now, {
      items: [
        { seq_id: 1, source: 'azure', title: 'T1', subtitle: 'Active' },
        { seq_id: 2, source: 'azure', title: 'T2', subtitle: 'Active' },
      ],
    }),
  });
  const listBefore = byClass(root, 'rt-list')[0];
  listBefore.scrollTop = 180;
  byClass(root, 'rt-check')[0].click();
  assert.equal(byClass(root, 'rt-list')[0].scrollTop, 180);

  // 2) Transição automática para stale via setInterval sem novo push (> 360 s; próximo tick em 390 s)
  assert.doesNotMatch(byClass(root, 'rt-age')[0].textContent, /· antigo/);
  clock.advance(390_000);
  assert.match(byClass(root, 'rt-age')[0].textContent, /· antigo/);

  // 3) entry.at recente com generated_at_ms antigo ainda detecta stale
  const diverged = makePayload(clock.now(), { generated_at_ms: clock.now() - 400_000 });
  push({ minhas_tarefas: diverged });
  assert.match(byClass(root, 'rt-age')[0].textContent, /· antigo/);

  // 4) Fonte desabilitada/ausente -> ponto off e Sem conexão quando a única ativa falha
  push({
    minhas_tarefas: makePayload(clock.now(), {
      items: [],
      sources: {
        azure: { status: 'error', error_summary: 'cli_error' },
      },
    }),
  });
  assert.equal(byClass(root, 'off').length, 1);
  assert.match(root.textContent, /Sem conexão com as fontes/);
  assert.doesNotMatch(root.textContent, /Tudo em dia/);

  // 5) Variante filtrada (widget_azure.html) não mostra omissão da outra fonte
  const azMounted = mountWidget('widget_azure.html', { startMs: now });
  azMounted.push({
    minhas_tarefas: makePayload(now, {
      truncated: true,
      omitted_count: 15,
      sources: {
        azure: { status: 'ok', count: 1 },
        google: { status: 'ok', count: 60 },
      },
      items: [{ seq_id: 10, source: 'azure', title: 'A1', subtitle: 'Active' }],
    }),
  });
  assert.equal(byClass(azMounted.root, 'rt-footer').length, 0);
});

// === 10. Reordenação de categorias via drag-and-drop (Pointer Events) e category_order ===

function assignRowRects(root) {
  const rows = byClass(root, 'rt-sec-row');
  rows.forEach((row, i) => {
    row._rect = { top: i * 100, height: 28 };
  });
  return rows;
}

test('drag-and-drop Pointer Events reordena otimisticamente, envia reordenar-categoria e limpa no push', () => {
  const now = 1_700_000_000_000;
  const baseItems = [
    { seq_id: 1, source: 'google', list_title: 'Estudos', group: 'Estudos', title: 'Tarefa E1', subtitle: 'Estudos' },
    { seq_id: 2, source: 'google', list_title: 'Pessoal', group: 'Pessoal', title: 'Tarefa P1', subtitle: 'Pessoal' },
    { seq_id: 3, source: 'google', list_title: 'Casa', group: 'Casa', title: 'Tarefa C1', subtitle: 'Casa' },
  ];

  const { root, push, runCalls } = mountWidget('widget_google.html', {
    initialPush: makePayload(now, { items: baseItems }),
    startMs: now,
  });

  const labels = () => byClass(root, 'rt-sec-label').map((el) => el.textContent);
  const handles = () => byClass(root, 'rt-sec-drag');

  assert.deepEqual(labels(), ['▾ Estudos', '▾ Pessoal', '▾ Casa']);
  assert.equal(handles().length, 3);
  assert.equal(handles()[0].textContent, '⋮⋮');

  // R1: Arrasta categoria idx=2 ("Casa") para cima até idx=0 ("Estudos")
  const rows = assignRowRects(root);
  const handle2 = handles()[2];
  handle2.dispatch('pointerdown', { pointerId: 7, button: 0, clientY: 214 });
  assert.equal(rows[2].classList.contains('dragging'), true);

  handle2.dispatch('pointermove', { pointerId: 7, clientY: 10 });
  assert.equal(rows[0].classList.contains('drop-before'), true);
  assert.equal(rows[1].classList.contains('drop-before'), false);

  handle2.dispatch('pointerup', { pointerId: 7, clientY: 10 });

  // Ordem otimista aplicada imediatamente + shortcut google (2) * 10000 + 2 * 100 + 0 = 20200
  assert.deepEqual(labels(), ['▾ Casa', '▾ Estudos', '▾ Pessoal']);
  assert.equal(runCalls.length, 1);
  assert.deepEqual(runCalls[0], { id: 'reordenar-categoria', val: 20200, at: now });

  // Novo push com category_order confirmado + nova categoria (R6)
  push({
    minhas_tarefas: makePayload(now + 1000, {
      category_order: { google: ['Casa', 'Estudos', 'Pessoal'] },
      items: [
        ...baseItems,
        { seq_id: 4, source: 'google', list_title: 'Viagem', group: 'Viagem', title: 'Tarefa V1', subtitle: 'Viagem' },
      ],
    }),
  });
  assert.deepEqual(labels(), ['▾ Casa', '▾ Estudos', '▾ Pessoal', '▾ Viagem']);

  // Arraste para baixo: idx=0 ("Casa") -> idx=2 ("Pessoal") => 20002
  const rowsDown = assignRowRects(root);
  const handle0 = handles()[0];
  handle0.dispatch('pointerdown', { pointerId: 8, button: 0, clientY: 14 });
  handle0.dispatch('pointermove', { pointerId: 8, clientY: 220 });
  assert.equal(rowsDown[2].classList.contains('drop-after'), true);
  handle0.dispatch('pointerup', { pointerId: 8, clientY: 220 });
  assert.deepEqual(labels(), ['▾ Estudos', '▾ Pessoal', '▾ Casa', '▾ Viagem']);
});

test('R2 e R5: soltar na mesma posição, pointercancel, teclado e categoria única', () => {
  const now = 1_700_000_000_000;
  const baseItems = [
    { seq_id: 1, source: 'azure', list_title: 'Entrega A', group: 'Entrega A', title: 'T1', subtitle: 'Active' },
    { seq_id: 2, source: 'azure', list_title: 'Entrega B', group: 'Entrega B', title: 'T2', subtitle: 'Active' },
  ];

  const { root, push, runCalls, clock } = mountWidget('widget_azure.html', {
    initialPush: makePayload(now, { items: baseItems }),
    startMs: now,
  });

  const labels = () => byClass(root, 'rt-sec-label').map((el) => el.textContent);
  const handles = () => byClass(root, 'rt-sec-drag');

  // R2a: soltar na mesma posição não chama phonebox.run
  let rows = assignRowRects(root);
  handles()[0].dispatch('pointerdown', { pointerId: 1, button: 0, clientY: 14 });
  handles()[0].dispatch('pointermove', { pointerId: 1, clientY: 20 });
  handles()[0].dispatch('pointerup', { pointerId: 1, clientY: 20 });
  assert.deepEqual(labels(), ['▾ Entrega A', '▾ Entrega B']);
  assert.equal(runCalls.length, 0);
  assert.equal(rows[0].classList.contains('dragging'), false);

  // R2b: pointercancel restaura visual sem alterar ordem nem chamar phonebox.run
  rows = assignRowRects(root);
  handles()[1].dispatch('pointerdown', { pointerId: 2, button: 0, clientY: 114 });
  handles()[1].dispatch('pointermove', { pointerId: 2, clientY: 5 });
  assert.equal(rows[0].classList.contains('drop-before'), true);
  handles()[1].dispatch('pointercancel', { pointerId: 2 });
  assert.equal(rows[1].classList.contains('dragging'), false);
  assert.equal(rows[0].classList.contains('drop-before'), false);
  assert.deepEqual(labels(), ['▾ Entrega A', '▾ Entrega B']);
  assert.equal(runCalls.length, 0);

  // Acessibilidade via teclado no handle (ArrowUp em idx=1 -> idx=0; azure=1 => 10100)
  handles()[1].dispatch('keydown', { key: 'ArrowUp' });
  assert.deepEqual(labels(), ['▾ Entrega B', '▾ Entrega A']);
  assert.equal(runCalls.length, 1);
  assert.deepEqual(runCalls[0], { id: 'reordenar-categoria', val: 10100, at: now });

  // Timeout otimista reverte se nenhum push atualizado chegar em 15s e mostra banner
  clock.advance(15_000);
  assert.deepEqual(labels(), ['▾ Entrega A', '▾ Entrega B']);
  assert.match(byClass(root, 'rt-banner')[0].textContent, /reordenar-categoria/);
  byClass(root, 'rt-banner')[0].click();
  assert.equal(byClass(root, 'rt-banner').length, 0);

  // R5: Com apenas 1 categoria, handle ⋮⋮ não é renderizado
  push({
    minhas_tarefas: makePayload(clock.now(), { items: [baseItems[0]] }),
  });
  assert.equal(byClass(root, 'rt-sec-drag').length, 0);
});

test('R4/R6: ordem recebida em payload.category_order sobrevive a remontagem sem localStorage', () => {
  const now = 1_700_000_000_000;
  const entry = makePayload(now, {
    category_order: { google: ['B', 'A'] },
    items: [
      { seq_id: 1, source: 'google', list_title: 'A', group: 'A', title: 'T1', subtitle: 'A' },
      { seq_id: 2, source: 'google', list_title: 'B', group: 'B', title: 'T2', subtitle: 'B' },
      { seq_id: 3, source: 'google', list_title: 'C', group: 'C', title: 'T3', subtitle: 'C' },
    ],
  });

  const mounted = mountWidget('widget_google.html', {
    initialPush: entry,
    startMs: now,
    localStorage() {
      throw new Error('SecurityError');
    },
  });
  assert.deepEqual(
    byClass(mounted.root, 'rt-sec-label').map((el) => el.textContent),
    ['▾ B', '▾ A', '▾ C']
  );
});

test('rollback push com generated_at_ms mais novo limpa pendingOrder e lostpointercapture cancela arraste', () => {
  const now = 1_700_000_000_000;
  const baseItems = [
    { seq_id: 1, source: 'google', list_title: 'Estudos', group: 'Estudos', title: 'T1', subtitle: 'Estudos' },
    { seq_id: 2, source: 'google', list_title: 'Pessoal', group: 'Pessoal', title: 'T2', subtitle: 'Pessoal' },
    { seq_id: 3, source: 'google', list_title: 'Casa', group: 'Casa', title: 'T3', subtitle: 'Casa' },
  ];

  const { root, push, runCalls } = mountWidget('widget_google.html', {
    initialPush: makePayload(now, { items: baseItems, category_order: { google: ['Estudos', 'Pessoal', 'Casa'] } }),
    startMs: now,
  });

  const labels = () => byClass(root, 'rt-sec-label').map((el) => el.textContent);
  const handles = () => byClass(root, 'rt-sec-drag');

  // 1) lostpointercapture durante arraste cancela sem alterar ordem nem chamar phonebox.run
  const rows = assignRowRects(root);
  handles()[2].dispatch('pointerdown', { pointerId: 9, button: 0, clientY: 214 });
  handles()[2].dispatch('pointermove', { pointerId: 9, clientY: 10 });
  assert.equal(rows[2].classList.contains('dragging'), true);
  assert.equal(rows[0].classList.contains('drop-before'), true);

  handles()[2].dispatch('lostpointercapture', { pointerId: 9 });
  assert.equal(rows[2].classList.contains('dragging'), false);
  assert.equal(rows[0].classList.contains('drop-before'), false);
  assert.deepEqual(labels(), ['▾ Estudos', '▾ Pessoal', '▾ Casa']);
  assert.equal(runCalls.length, 0);

  // 2) Reorder otimista -> rollback push com generated_at_ms mais novo e category_order inalterado limpa pendingOrder
  handles()[2].dispatch('keydown', { key: 'ArrowUp' });
  assert.deepEqual(labels(), ['▾ Estudos', '▾ Casa', '▾ Pessoal']);
  assert.equal(runCalls.length, 1);

  push({
    minhas_tarefas: makePayload(now + 500, {
      items: baseItems,
      category_order: { google: ['Estudos', 'Pessoal', 'Casa'] },
    }),
  });
  assert.deepEqual(labels(), ['▾ Estudos', '▾ Pessoal', '▾ Casa']);
});

test('widget_azure oculta barra de projetos quando há apenas 1 projeto ativo e widget_google nunca exibe', () => {
  const now = 1_700_000_000_000;
  const singleProj = makePayload(now, {
    items: [
      { seq_id: 1, source: 'azure', project: 'Projeto Alpha', list_title: 'Fase 1', group: 'Fase 1', title: 'T1', subtitle: 'Azure #1 · Active' },
      { seq_id: 2, source: 'azure', project: 'Projeto Alpha', list_title: 'Fase 2', group: 'Fase 2', title: 'T2', subtitle: 'Azure #2 · Active' },
    ],
  });
  const az = mountWidget('widget_azure.html', { initialPush: singleProj, startMs: now });
  assert.equal(byClass(az.root, 'rt-tabs').length, 0);
  assert.equal(byClass(az.root, 'rt-pager').length, 0);
  assert.equal(byClass(az.root, 'rt-row').length, 2);

  const googlePayload = makePayload(now, {
    items: [
      { seq_id: 10, source: 'google', project: 'Proj A', list_title: 'Lista 1', group: 'Lista 1', title: 'G1', subtitle: 'Lista 1' },
      { seq_id: 11, source: 'google', project: 'Proj B', list_title: 'Lista 2', group: 'Lista 2', title: 'G2', subtitle: 'Lista 2' },
    ],
  });
  const gg = mountWidget('widget_google.html', { initialPush: googlePayload, startMs: now });
  assert.equal(byClass(gg.root, 'rt-tabs').length, 0);
  assert.equal(byClass(gg.root, 'rt-pager').length, 0);
});

test('widget_azure separa projetos em abas com Todos à direita, swipe sincronizado, collapse isolado e reorder global', () => {
  const style = extractStyle(readWidget('widget_azure.html'));
  assert.match(style, /\.rt-pager\s+\.rt-list\s*\{[^}]*touch-action:\s*pan-x\s+pan-y/);
  assert.match(style, /\.rt-pager\.dragging-lock\s+\.rt-list\s*\{[^}]*touch-action:\s*none/);

  const now = 1_700_000_000_000;
  const items = [
    { seq_id: 1, source: 'azure', project: 'Projeto Alpha', list_title: 'Fase 1', group: 'Fase 1', title: 'Alpha F1', subtitle: 'Azure #1 · Active' },
    { seq_id: 2, source: 'azure', project: 'Projeto Alpha', list_title: 'Fase 2', group: 'Fase 2', title: 'Alpha F2', subtitle: 'Azure #2 · Active' },
    { seq_id: 3, source: 'azure', project: 'Projeto Beta', list_title: 'Fase 2', group: 'Fase 2', title: 'Beta F2', subtitle: 'Azure #3 · Active' },
    { seq_id: 4, source: 'azure', project: 'Projeto Beta', list_title: 'Fase 3', group: 'Fase 3', title: 'Beta F3', subtitle: 'Azure #4 · Active' },
  ];

  const { root, push, clock, runCalls } = mountWidget('widget_azure.html', {
    initialPush: makePayload(now, { items }),
    startMs: now,
  });

  // Abas na ordem de aparição com Todos no final à direita
  const tabs = byClass(root, 'rt-tab');
  assert.deepEqual(
    tabs.map((t) => t.textContent),
    ['Projeto Alpha2', 'Projeto Beta2', 'Todos4']
  );
  assert.equal(tabs[0].classList.contains('active'), true);
  assert.equal(tabs[0].getAttribute('aria-selected'), 'true');

  const pages = byClass(root, 'rt-page');
  assert.equal(pages.length, 3);

  // Fase 2 de Alpha e Beta ficam isoladas nas respectivas páginas
  assert.deepEqual(
    byClass(pages[0], 'rt-item-title').map((e) => e.textContent),
    ['Alpha F1', 'Alpha F2']
  );
  assert.deepEqual(
    byClass(pages[1], 'rt-item-title').map((e) => e.textContent),
    ['Beta F2', 'Beta F3']
  );
  // Aba Todos prefixa o subtítulo com o nome do projeto
  assert.equal(byClass(pages[2], 'rt-sub')[0].textContent, 'Projeto Alpha · Azure #1 · Active');

  // Clique na pill Projeto Beta ativa a aba e rola o pager horizontalmente
  const pager = byClass(root, 'rt-pager')[0];
  tabs[1].click();
  assert.equal(tabs[1].classList.contains('active'), true);
  assert.equal(tabs[0].classList.contains('active'), false);
  assert.equal(pager.scrollLeft, 300);

  // Swipe horizontal (scroll para página 2 = Todos) sincroniza a pill após debounce
  clock.advance(400);
  pager.scrollLeft = 600;
  pager.dispatch('scroll');
  clock.advance(70);
  assert.equal(tabs[2].classList.contains('active'), true);
  assert.equal(tabs[2].getAttribute('aria-selected'), 'true');

  // Collapse de Fase 2 em Projeto Alpha não colapsa Fase 2 em Projeto Beta
  const alphaFase2Btn = byClass(pages[0], 'rt-sec-head')[1];
  alphaFase2Btn.click();
  const pagesAfterCollapse = byClass(root, 'rt-page');
  assert.deepEqual(
    byClass(pagesAfterCollapse[0], 'rt-item-title').map((e) => e.textContent),
    ['Alpha F1']
  );
  assert.deepEqual(
    byClass(pagesAfterCollapse[1], 'rt-item-title').map((e) => e.textContent),
    ['Beta F2', 'Beta F3']
  );
  // Aba ativa (Todos) preservada após re-render
  assert.equal(byClass(root, 'rt-tab')[2].classList.contains('active'), true);

  // Drag-reorder em Projeto Beta trava o pager durante o arraste e envia índices globais
  // Global order: ['Fase 1', 'Fase 2', 'Fase 3'] -> mover Fase 3 (idx 2) acima de Fase 2 (idx 1) = 10201
  const betaPage = pagesAfterCollapse[1];
  const betaHandles = byClass(betaPage, 'rt-sec-drag');
  const pager2 = byClass(root, 'rt-pager')[0];
  betaHandles[1].dispatch('pointerdown', { pointerId: 5, button: 0, clientY: 114 });
  assert.equal(pager2.classList.contains('dragging-lock'), true);
  betaHandles[1].dispatch('pointercancel', { pointerId: 5 });
  assert.equal(pager2.classList.contains('dragging-lock'), false);

  betaHandles[1].dispatch('keydown', { key: 'ArrowUp' });
  assert.equal(runCalls.length, 1);
  assert.equal(runCalls[0].id, 'reordenar-categoria');
  assert.equal(runCalls[0].val, 10201);

  // Se todos os itens de Projeto Beta forem concluídos, volta para 1 projeto e oculta as abas
  push({
    minhas_tarefas: makePayload(now + 1000, {
      items: items.slice(0, 2),
    }),
  });
  assert.equal(byClass(root, 'rt-tabs').length, 0);
  assert.equal(byClass(root, 'rt-pager').length, 0);
});
