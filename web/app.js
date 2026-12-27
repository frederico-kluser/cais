'use strict';

const $ = id => document.getElementById(id);
const show = (id, visible) => { $(id).hidden = !visible; };
const plural = (n, one, many) => n === 1 ? one : many;
const standardHeights = [4320, 2160, 1440, 1080, 720, 480, 360, 240, 144];
const queueState = {active: [], history: []};
const preferences = {
  get(key) { try { return localStorage.getItem('cais.' + key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem('cais.' + key, value); } catch { /* sessão privada */ } }
};
const remember = preferences.get('remember') === 'yes';
let mode = remember && preferences.get('mode') === 'audio' ? 'audio' : 'video';
const qualities = {
  audio: (remember && preferences.get('audio')) || '192',
  video: (remember && preferences.get('video')) || 'best'
};
let source = null, request = null, config = null, selected = new Set(), view = 'active';
let timer, refreshTimer, revision = 0;

function element(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg'), use = document.createElementNS(ns, 'use');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}
function button(label, symbol, tag = 'button') {
  const node = element(tag, 'icon');
  node.append(icon(symbol));
  node.title = label;
  node.setAttribute('aria-label', label);
  return node;
}
function toast(message) {
  clearTimeout(timer);
  $('toast').textContent = message;
  show('toast', true);
  timer = setTimeout(() => show('toast', false), 4500);
}
function report(message) {
  $('feedback').textContent = message || '';
  show('feedback', !!message);
}
function duration(value) {
  if (value == null) return '';
  const h = Math.floor(value / 3600), m = Math.floor(value / 60) % 60;
  const pad = n => String(n).padStart(2, '0');
  return (h ? h + ':' + pad(m) : m) + ':' + pad(value % 60);
}
function prettySize(bytes) {
  if (!bytes) return '';
  return bytes >= 1073741824 ? (bytes / 1073741824).toFixed(2) + ' GB' : (bytes / 1048576).toFixed(1) + ' MB';
}
function join(...list) { return list.filter(Boolean).join('  ·  '); }
function thumbnail(video, seconds) {
  const thumb = element('div', 'thumb');
  thumb.append(icon('video'));
  const img = new Image();
  img.loading = 'lazy';
  img.alt = '';
  img.referrerPolicy = 'no-referrer';
  img.onerror = () => img.remove();
  img.src = 'https://i.ytimg.com/vi/' + video + '/mqdefault.jpg';
  thumb.append(img);
  if (seconds != null) thumb.append(element('span', '', duration(seconds)));
  return thumb;
}

async function api(path, data, signal) {
  const options = data === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Cais': '1'},
    body: JSON.stringify(data), signal
  };
  let response, result;
  try {
    response = await fetch('/api/' + path, options);
    result = await response.json();
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Sem conexão com o Cais. Verifique se o servidor local está aberto.');
  }
  if (!response.ok) throw new Error(result.error || 'Não foi possível concluir a operação.');
  return result;
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === 'dark';
  $('theme').replaceChildren(icon(dark ? 'sun' : 'moon'));
  $('theme').title = 'Ativar tema ' + (dark ? 'claro' : 'escuro');
  $('theme').setAttribute('aria-label', $('theme').title);
}
setTheme(preferences.get('theme') === 'dark' ? 'dark' : 'light');
$('theme').onclick = () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  setTheme(theme);
  preferences.set('theme', theme);
};

function connection(text, cls) {
  $('connection').textContent = text;
  $('connection').className = 'status ' + cls;
}
async function configure() {
  config = await api('config');
  const names = {yt_dlp: 'yt-dlp', ffmpeg: 'FFmpeg', ffprobe: 'ffprobe', javascript: 'Deno 2.3+ ou Node.js 22+'};
  const missing = [];
  $('dependencies').replaceChildren();
  for (const [key, ready] of Object.entries(config.deps)) {
    const line = element('div');
    if (!ready) missing.push(names[key]);
    line.append(element('span', '', names[key]), element('b', ready ? '' : 'warn', ready ? 'Detectado' : 'Ausente'));
    $('dependencies').append(line);
  }
  if (missing.length) {
    connection('Instalação incompleta', 'alert');
    report('Instale ' + missing.join(', ') + ' e reinicie o Cais. Veja o guia de instalação no README.');
  } else connection('Servidor local', 'online');
  $('pathHelp').textContent = config.container ? 'Esta pasta fica dentro do projeto, na máquina que executa o Docker.' :
    'Cada playlist fica em uma subpasta. Para mudar a pasta base, inicie o Cais com a opção --dir.';
  showDestination();
  $('version').textContent = 'Cais v' + config.version + '  ·  MIT';
}
function showDestination() {
  if (!config) return;
  const base = config.path, subfolder = source?.subfolder;
  const separator = base.includes('\\') ? '\\' : '/';
  const path = subfolder ? base.replace(/[\\/]$/, '') + separator + subfolder : base;
  $('path').textContent = path;
  $('location').textContent = path.split(/[\\/]/).slice(subfolder ? -2 : -1).join('/') || base;
  $('folder').title = config.container ? path : 'Abrir pasta base ' + base;
}
$('settings').onclick = () => $('preferences').showModal();
document.querySelectorAll('.close').forEach(node => node.onclick = () => $('preferences').close());
$('folder').onclick = async () => {
  try {
    if (config?.container || !(await api('folder', {})).opened) $('preferences').showModal();
  } catch (error) { toast(error.message); }
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('path').textContent);
    $('copy').replaceChildren(icon('check'));
    setTimeout(() => $('copy').replaceChildren(icon('clipboard')), 1500);
  } catch { $('pathHelp').textContent = 'Selecione o caminho acima e copie com o teclado.'; }
};
$('remember').checked = remember;
function saveOptions() {
  preferences.set('remember', $('remember').checked ? 'yes' : 'no');
  if ($('remember').checked) {
    for (const [key, value] of Object.entries({mode, ...qualities})) preferences.set(key, value);
  }
}
$('remember').onchange = saveOptions;

function setMode(value) {
  mode = value;
  const video = mode === 'video';
  $('video').setAttribute('aria-pressed', String(video));
  $('audio').setAttribute('aria-pressed', String(!video));
  const heights = source?.kind === 'video' && source.items[0].heights.length ? source.items[0].heights : standardHeights;
  const options = video ? [new Option('Melhor disponível', 'best'),
    ...heights.map(n => new Option((source?.kind === 'video' ? '' : 'Até ') + n + 'p', n))] :
    [320, 256, 192, 128].map(n => new Option(n + ' kbps', n));
  $('quality').replaceChildren(...options);
  let target = qualities[mode];
  if (!options.some(o => o.value === target)) {
    const nearest = heights.find(n => n <= Number(target));
    target = !video ? '192' : nearest ? String(nearest) : 'best';
    if (source && video) toast('Resolução ajustada para ' + (nearest ? nearest + 'p.' : 'a melhor disponível.'));
  }
  $('quality').value = target;
  updateSelection();
}
for (const key of ['video', 'audio']) $(key).onclick = () => { setMode(key); saveOptions(); };
$('quality').onchange = () => {
  qualities[mode] = $('quality').value;
  saveOptions();
  updateSelection();
};

function updateSelection() {
  if (!source) return;
  const playlist = source.kind === 'playlist', count = selected.size;
  const label = $('quality').selectedOptions[0].text;
  const available = source.items.filter(v => v.available).length;
  $('all').indeterminate = count > 0 && count < available;
  $('all').checked = count > 0 && count === available;
  $('all').disabled = !available;
  $('allLabel').textContent = count + ' de ' + source.items.length + plural(count, ' selecionado', ' selecionados');
  $('enqueue').disabled = !count || !!source.submitting;
  $('enqueue').replaceChildren(icon('download'), 'Baixar ' + (playlist ? count + ' ' : '') +
    (mode === 'audio' ? plural(count, 'áudio', 'áudios') : plural(count, 'vídeo', 'vídeos')));
  $('summary').textContent = join(mode === 'audio' ? 'MP3' : 'MP4', label);
  $('hint').textContent = mode === 'audio' ? 'Converter para MP3 não aumenta a qualidade da fonte.' :
    (playlist ? 'Cada vídeo usará a melhor resolução dentro do limite escolhido.' : 'Vídeo e áudio em um único arquivo.');
  if (!available) $('hint').textContent = 'Não há itens disponíveis nesta playlist.';
}
function renderTracks() {
  const query = $('search').value.toLocaleLowerCase('pt-BR').trim();
  const fragment = document.createDocumentFragment();
  source.items.forEach((item, i) => {
    if (query && !join(item.title, item.author).toLocaleLowerCase('pt-BR').includes(query)) return;
    const row = element('label', 'track'), box = element('input');
    box.type = 'checkbox';
    box.disabled = !item.available;
    box.checked = selected.has(i);
    box.onchange = () => {
      if (box.checked) selected.add(i); else selected.delete(i);
      updateSelection();
    };
    const details = element('span', 'info');
    details.append(element('span', 'title', item.title));
    const by = item.available ? item.author || source.author : 'Indisponível';
    if (by) details.append(element('p', '', by));
    row.append(box, element('b', '', String(i + 1).padStart(2, '0')), thumbnail(item.id, item.duration), details);
    fragment.append(row);
  });
  if (!fragment.childNodes.length) fragment.append(element('p', 'row', 'Nenhum vídeo encontrado para esta busca.'));
  $('tracks').replaceChildren(fragment);
}
function selectAll(checked) {
  selected.clear();
  if (checked) source.items.forEach((item, i) => { if (item.available) selected.add(i); });
  if (source.kind === 'playlist') renderTracks();
  updateSelection();
}
$('search').oninput = renderTracks;
$('all').onchange = () => selectAll($('all').checked);
$('all').title = 'Marcar ou desmarcar toda a playlist, inclusive os itens fora da busca.';
function result(data) {
  source = data;
  showDestination();
  const list = data.kind === 'playlist', first = data.items[0];
  $('resultTitle').textContent = data.title;
  $('meta').textContent = join(data.author, list ? data.items.length + plural(data.items.length, ' vídeo', ' vídeos') : duration(first.duration));
  $('poster').replaceChildren(thumbnail(first.id));
  $('search').value = '';
  show('playlist', list);
  show('result', true);
  setMode(mode);
  selectAll(true);
  $('tracks').scrollTop = 0;
  $('resultTitle').focus({preventScroll: true});
  if ($('result').getBoundingClientRect().bottom > innerHeight)
    document.querySelector('.controls').scrollIntoView({block: 'start'});
}
function reset() {
  request?.abort();
  request = null;
  source = null;
  showDestination();
  selected.clear();
  show('result', false);
  show('scope', false);
  $('tracks').replaceChildren();
  report('');
  busy(false);
  setMode(mode);
  const filled = !!$('url').value;
  $('paste').replaceChildren(icon(filled ? 'x' : 'clipboard'), filled ? '' : 'Colar');
  $('paste').title = filled ? 'Limpar link' : 'Colar link';
  $('paste').setAttribute('aria-label', $('paste').title);
}
function busy(loading) {
  $('inspect').setAttribute('aria-busy', String(loading));
  $('analyze').replaceChildren(...(loading ? [element('span', 'spin'), 'Cancelar'] : ['Analisar', icon('arrow')]));
}
$('url').oninput = reset;
$('dismiss').onclick = () => { reset(); $('url').focus(); };
$('paste').onclick = async () => {
  if ($('url').value) $('url').value = '';
  else try { $('url').value = (await navigator.clipboard.readText()).trim(); }
  catch { toast('Cole o link no campo com Ctrl+V ou ⌘V.'); }
  reset();
  $('url').focus();
};
async function inspect(scope = 'auto') {
  if (request) { reset(); return; }
  reset();
  const url = $('url').value.trim();
  if (!url) { report('Cole o link do YouTube para analisar.'); $('url').focus(); return; }
  if (scope === 'auto' && /[?&]list=/.test(url) && /[?&]v=|youtu\.be\/|\/(shorts|live|embed)\/(?!videoseries)/i.test(url)) {
    show('scope', true);
    $('scopeList').focus();
    return;
  }
  const current = new AbortController();
  request = current;
  busy(true);
  try {
    const data = await api('inspect', {url, scope}, current.signal);
    if (current === request) result(data);
  } catch (error) { if (error.name !== 'AbortError') report(error.message); }
  finally { if (current === request) { request = null; busy(false); } }
}
$('inspect').onsubmit = event => { event.preventDefault(); inspect(); };
$('scopeList').onclick = () => inspect('playlist');
$('scopeSingle').onclick = () => inspect('video');
$('enqueue').onclick = async () => {
  if (!source || !selected.size || source.submitting) return;
  source.submitting = true;
  $('enqueue').disabled = true;
  const current = source;
  try {
    const {count} = await api('queue', {key: source.key, selection: [...selected], mode, quality: $('quality').value});
    if (current === source) { $('url').value = ''; reset(); }
    toast(count + plural(count, ' item adicionado à fila.', ' itens adicionados à fila.'));
    changeView('active');
    await refresh();
    $('queue').scrollIntoView({block: 'nearest'});
  } catch (error) { toast(error.message); }
  finally { current.submitting = false; updateSelection(); }
};

function jobRow(job) {
  const row = element('div', 'row ' + job.status), details = element('div', 'info');
  row.dataset.id = job.id;
  const quality = job.mode === 'audio' ? job.quality + ' kbps' : job.quality === 'best' ? 'Melhor disponível' : 'Até ' + job.quality + 'p';
  const type = job.mode === 'audio' ? 'MP3' : 'MP4';
  const date = job.ended ? new Date(job.ended * 1000).toLocaleString('pt-BR', {dateStyle:'short', timeStyle:'short'}) : '';
  details.append(element('h3', '', job.filename || job.prefix + job.title),
    element('p', '', join(type, quality, prettySize(job.size), job.subfolder, date, job.author)));
  const line = element('p', 'status-line', job.note);
  details.append(line);
  row.append(thumbnail(job.video), details);
  if (job.status === 'running') {
    const bar = element('progress');
    bar.max = 100;
    bar.setAttribute('aria-label','Progresso de ' + job.title);
    details.append(bar);
    updateProgress(row, job);
  }
  if (job.status === 'done') {
    line.prepend(icon('check'));
    const link = button('Salvar outra cópia pelo navegador', 'download', 'a');
    link.download = job.filename;
    link.href = '/files/' + job.id;
    row.append(link);
  } else {
    const retry = !!job.ended;
    const action = button(retry ? 'Tentar novamente' : 'Cancelar download', retry ? 'retry' : 'x');
    action.onclick = () => runCommand(retry ? 'retry' : 'cancel', job.id);
    row.append(action);
  }
  return row;
}
function updateProgress(row, job) {
  const bar = row.querySelector('progress');
  if (job.progress == null) bar.removeAttribute('value');
  else bar.value = job.progress;
  row.querySelector('.status-line').textContent = join(job.note, job.progress == null ? '' : job.progress + '%');
}
function changeView(next) {
  view = next;
  const active = view === 'active';
  $('queue').setAttribute('aria-pressed', String(active));
  $('history').setAttribute('aria-pressed', String(!active));
  $('emptyTitle').textContent = active ? 'Sua fila está vazia' : 'Histórico vazio';
  $('emptyText').textContent = active ? 'Os downloads em andamento aparecerão aqui.' : 'Os downloads finalizados aparecerão aqui.';
  const label = active ? 'Cancelar todos' : 'Limpar histórico';
  $('manage').replaceChildren(icon(active ? 'x' : 'trash'), label);
  $('manage').title = label;
  $('manage').setAttribute('aria-label', label);
  draw(true);
}
function draw(force = false) {
  const rows = $('rows'), data = queueState[view];
  $('count').textContent = queueState.active.length;
  show('empty', !data.length);
  show('manage', !!data.length && (view === 'history' || data.length > 1));
  const unchanged = !force && rows.childElementCount === data.length && data.every((job, i) =>
    rows.children[i].dataset.id === job.id && rows.children[i].classList.contains(job.status));
  if (unchanged) {
    if (data[0]?.status === 'running') updateProgress(rows.firstElementChild, data[0]);
  } else rows.replaceChildren(...data.map(jobRow));
}
async function refresh() {
  const current = ++revision;
  clearTimeout(refreshTimer);
  try {
    if (!config) await configure();
    const state = await api('state');
    if (current !== revision) return;
    const finished = queueState.active.length > 0 && !state.active.length;
    Object.assign(queueState, state);
    if (finished && view === 'active') {
      changeView('history');
      toast('Fila finalizada. Confira o histórico.');
    } else draw();
  } catch (error) {
    config = null;
    connection('Desconectado', 'alert');
  } finally {
    if (current === revision) refreshTimer = setTimeout(refresh, queueState.active.length ? 900 : 4500);
  }
}
async function runCommand(path, id) {
  try {
    await api(path, {id});
    if (path === 'retry') changeView('active');
    await refresh();
  } catch (error) { toast(error.message); }
}
$('queue').onclick = () => changeView('active');
$('history').onclick = () => changeView('history');
$('manage').onclick = () => {
  const clear = view === 'history';
  $('question').textContent = clear ? 'Limpar histórico?' : 'Cancelar toda a fila?';
  $('detail').textContent = clear ? 'Os arquivos salvos continuarão na pasta de downloads.' :
    'O download atual será interrompido e os demais sairão da fila.';
  $('accept').textContent = clear ? 'Limpar histórico' : 'Cancelar todos';
  $('confirm').returnValue = '';
  $('confirm').onclose = () => {
    if ($('confirm').returnValue === 'yes') runCommand(clear ? 'clear' : 'cancel', 'all');
  };
  $('confirm').showModal();
};
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
reset();
changeView('active');
refresh();
