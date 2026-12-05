// ==UserScript==
// @name         CMS Bulk Import (docx2cms)
// @namespace    https://github.com/Prakhar-998/docx-to-cms-llm-pipeline
// @version      2.0
// @description  Bulk-creates sections and articles in a form-based admin CMS from docx2cms JSON.
// @author       Prakhar Jaiswal
// @match        https://cms.example.com/admin/*
// @grant        none
// ==/UserScript==

/*
 * For CMSs with no import API: drives the admin UI the way a person would (click "Add", fill the
 * modal, paste into the rich-text editor, click "Create"), one article at a time.
 *
 * Point @match at your admin page and adjust CONFIG to its buttons and fields. Progress is saved in
 * localStorage, so a run that stops (page reload, a failed modal) resumes where it left off.
 */
(function () {
  'use strict';

  const CONFIG = {
    buttons: {
      addSection: ['Add Section', 'Add New Section'], // button text, exact match; the last match is used
      addArticle: ['Add New Article'],
      create: 'Create',                                // submit button inside the open modal (contains)
    },
    selectors: {
      openModal: '.sr-modal--open',
      sectionName: 'input[name="name"]',
      sectionSlug: 'input[name="url"]',
      articleTitle: 'input[name="title"]',
      articleSlug: 'input[name="url"]',
      richText: '.ck-content',                         // CKEditor 5 editable
    },
    delays: { modal: 1500, afterSection: 2500, beforePaste: 500, afterPaste: 1000, afterArticle: 3500 },
    modalTimeout: 8000,
    storageKey: 'docx2cms-progress',
  };

  // ---------- validation: the same contract docx2cms writes ----------
  function validate(data) {
    if (!Array.isArray(data)) throw new Error('expected a JSON array of sections');
    data.forEach((s, i) => {
      if (typeof s.section !== 'string' || !Array.isArray(s.articles)) throw new Error(`section ${i}: needs "section" and "articles"`);
      s.articles.forEach((a, j) => {
        for (const k of ['title', 'hash_path', 'content']) {
          if (typeof a[k] !== 'string') throw new Error(`section ${i} article ${j}: "${k}" must be a string`);
        }
      });
    });
    return data;
  }

  // ---------- DOM helpers ----------
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)+/g, '');

  function findButton(labels) {
    const all = Array.from(document.querySelectorAll('a.btn, button'));
    const hits = all.filter((b) => labels.includes(b.textContent.trim()));
    return hits[hits.length - 1] || null;
  }

  async function waitForModal() {
    const t0 = Date.now();
    while (Date.now() - t0 < CONFIG.modalTimeout) {
      const m = document.querySelector(CONFIG.selectors.openModal);
      if (m) return m;
      await sleep(200);
    }
    throw new Error('modal did not open');
  }

  // React-controlled inputs ignore el.value = x: use the native setter, then fire input/change
  function setValue(el, text) {
    if (!el) throw new Error('input not found');
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    setter.call(el, text);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  // CKEditor keeps its own model: a synthetic paste goes through its clipboard pipeline, keeping tables
  async function pasteHtml(editor, htmlText) {
    editor.focus();
    await sleep(CONFIG.delays.beforePaste);
    const dt = new DataTransfer();
    dt.setData('text/html', htmlText);
    dt.setData('text/plain', htmlText.replace(/<[^>]+>/g, ''));
    editor.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
    await sleep(CONFIG.delays.afterPaste);
    editor.dispatchEvent(new Event('input', { bubbles: true }));
    editor.blur();
  }

  function clickCreate(modal) {
    const btn = Array.from(modal.querySelectorAll('button, a.btn')).find((el) => el.textContent.includes(CONFIG.buttons.create));
    if (!btn) throw new Error('Create button not found');
    btn.click();
  }

  // ---------- progress (resumable) ----------
  const loadProgress = () => JSON.parse(localStorage.getItem(CONFIG.storageKey) || 'null');
  const saveProgress = (p) => localStorage.setItem(CONFIG.storageKey, JSON.stringify(p));
  const clearProgress = () => localStorage.removeItem(CONFIG.storageKey);

  // ---------- UI ----------
  const ui = typeof document !== 'undefined' ? buildUi() : null;
  let stopRequested = false;

  async function run(data, dryRun) {
    const prev = loadProgress();
    const total = data.reduce((n, s) => n + s.articles.length, 0);
    const resume = prev && prev.total === total && prev.firstTitle === data[0]?.articles[0]?.title ? prev : null;
    let done = resume ? resume.done : 0;
    let count = 0;
    stopRequested = false;
    ui.log(resume ? `Resuming after ${done} of ${total} articles` : `Importing ${data.length} sections, ${total} articles${dryRun ? ' (dry run)' : ''}`);

    for (const s of data) {
      const sectionStart = count;
      count += s.articles.length;
      if (count <= done) continue; // whole section already imported

      if (sectionStart >= done) { // section not created yet
        ui.log(`Section: ${s.section}`);
        if (!dryRun) {
          const add = findButton(CONFIG.buttons.addSection);
          if (!add) throw new Error('"Add Section" button not found');
          add.click();
          const m = await waitForModal();
          setValue(m.querySelector(CONFIG.selectors.sectionName), s.section);
          setValue(m.querySelector(CONFIG.selectors.sectionSlug), s.hash_path || slug(s.section));
          clickCreate(m);
          await sleep(CONFIG.delays.afterSection);
        }
      }

      for (let j = Math.max(0, done - sectionStart); j < s.articles.length; j++) {
        if (stopRequested) { ui.log(`Stopped at ${done}/${total}; run again to resume`); return; }
        const a = s.articles[j];
        ui.progress(done, total, a.title);
        if (!dryRun) {
          const add = findButton(CONFIG.buttons.addArticle);
          if (!add) throw new Error('"Add New Article" button not found');
          add.click();
          const m = await waitForModal();
          setValue(m.querySelector(CONFIG.selectors.articleTitle), a.title);
          setValue(m.querySelector(CONFIG.selectors.articleSlug), a.hash_path);
          const editor = m.querySelector(CONFIG.selectors.richText);
          if (!editor) throw new Error('rich-text editor not found');
          await pasteHtml(editor, a.content);
          clickCreate(m);
          await sleep(CONFIG.delays.afterArticle);
        }
        done += 1;
        if (!dryRun) saveProgress({ total, done, firstTitle: data[0].articles[0].title });
      }
    }
    ui.progress(total, total, '');
    ui.log(dryRun ? 'Dry run complete: the JSON is valid and the buttons were found.' : 'Import complete. Spot-check a few entries.');
    if (!dryRun) clearProgress();
  }

  function buildUi() {
    const css = (el, s) => { el.style.cssText = s; return el; };
    const open = css(document.createElement('button'), 'position:fixed;bottom:20px;right:20px;z-index:9999;padding:12px 18px;background:#2563eb;color:#fff;border:0;border-radius:6px;font-weight:600;cursor:pointer;box-shadow:0 4px 10px rgba(0,0,0,.15)');
    open.textContent = 'Bulk import JSON';
    const panel = css(document.createElement('div'), 'display:none;position:fixed;bottom:70px;right:20px;width:520px;max-width:92vw;z-index:10000;background:#fff;border-radius:8px;box-shadow:0 10px 30px rgba(0,0,0,.25);padding:16px;font:13px system-ui;flex-direction:column;gap:10px');
    panel.innerHTML = '<b>Paste docx2cms JSON</b>';
    const area = css(document.createElement('textarea'), 'height:200px;font:12px monospace;padding:8px;border:1px solid #ccc;border-radius:4px');
    const bar = css(document.createElement('div'), 'height:6px;background:#eee;border-radius:3px;overflow:hidden');
    const fill = css(document.createElement('div'), 'height:100%;width:0;background:#16a34a;transition:width .3s');
    bar.appendChild(fill);
    const status = css(document.createElement('div'), 'max-height:120px;overflow:auto;color:#333;white-space:pre-wrap');
    const row = css(document.createElement('div'), 'display:flex;gap:8px;justify-content:flex-end');
    const mk = (t, bg) => { const b = css(document.createElement('button'), `padding:8px 12px;border:0;border-radius:4px;cursor:pointer;background:${bg};color:${bg === '#eee' ? '#111' : '#fff'}`); b.textContent = t; row.appendChild(b); return b; };
    const dry = mk('Dry run', '#64748b'), start = mk('Start', '#16a34a'), stop = mk('Stop', '#dc2626'), reset = mk('Forget progress', '#eee');
    panel.append(area, bar, status, row);
    document.body.append(open, panel);

    const log = (m) => { status.textContent += m + '\n'; status.scrollTop = status.scrollHeight; console.log('[docx2cms]', m); };
    const progress = (d, t, title) => { fill.style.width = `${t ? (100 * d) / t : 0}%`; if (title) log(`(${d + 1}/${t}) ${title}`); };
    const go = (dryRun) => {
      let data;
      try { data = validate(JSON.parse(area.value)); } catch (e) { log(`Invalid input: ${e.message}`); return; }
      run(data, dryRun).catch((e) => log(`Stopped: ${e.message}. Fix the page and press Start to resume.`));
    };
    open.onclick = () => { panel.style.display = panel.style.display === 'flex' ? 'none' : 'flex'; };
    dry.onclick = () => go(true);
    start.onclick = () => go(false);
    stop.onclick = () => { stopRequested = true; };
    reset.onclick = () => { clearProgress(); log('Progress cleared.'); };
    return { log, progress };
  }

  // exported for tests (node), harmless in the browser
  if (typeof module !== 'undefined') module.exports = { validate, slug };
})();
