#!/usr/bin/env node
/**
 * build_pdf_and_qa.mjs — Stage 3a v1.1.0 Zero-npm Pipe-CDP Chromium Compiler & Aesthetic Telemetry Auditor.
 *
 * Uses `--remote-debugging-pipe` (fd 3/4, zero TCP ports) and an isolated temporary
 * `--user-data-dir` (cleaned in `finally`, never touches the user's browser session):
 *   1. Loads compiled single-file `deck.html` at exact 1920x1080 stage (supports #deck, .deck, or <deck-stage>)
 *   2. Steps through every slide: detects DOM overflow, pairwise block overlaps, broken images,
 *      AND quantitative visual craft telemetry:
 *        - dead_box_count (4-sided bordered boxes >220px tall where child content <32% of box height)
 *        - canvas_coverage_ratio (occupied visual area vs safe stage)
 *        - typographic_scale_ratio (max display font px / median body font px)
 *   3. Captures per-slide PNGs (`html-pages/slide-NN.png`) and exports selectable 16:9 vector PDF (`deck.pdf`)
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';


function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i += 1) {
    if (argv[i] === '--html') args.html = argv[++i];
    else if (argv[i] === '--out-dir') args.outDir = argv[++i];
    else if (argv[i] === '--pdf-out') args.pdfOut = argv[++i];
    else if (argv[i] === '--no-pdf') args.noPdf = true;
  }
  if (!args.html || !args.outDir) {
    console.error('Usage: node build_pdf_and_qa.mjs --html <deck.html> --out-dir <qa-dir> [--pdf-out <deck.pdf>] [--no-pdf]');
    process.exit(2);
  }
  return {
    htmlPath: path.resolve(args.html),
    outDir: path.resolve(args.outDir),
    pdfOut: args.pdfOut ? path.resolve(args.pdfOut) : path.resolve(args.outDir, 'deck.pdf'),
    noPdf: Boolean(args.noPdf),
  };
}

function findChrome() {
  const candidates = [];
  if (process.env.CHROME_PATH) candidates.push(process.env.CHROME_PATH);
  if (process.env.PLAYWRIGHT_EXECUTABLE_PATH) candidates.push(process.env.PLAYWRIGHT_EXECUTABLE_PATH);
  // Prefer full system Chrome/Chromium/Edge before chrome-headless-shell so HTML5 Canvas substrates render reliably
  candidates.push(
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  );
  const pwCache = path.join(os.homedir(), 'Library', 'Caches', 'ms-playwright');
  if (fs.existsSync(pwCache)) {
    for (const entry of fs.readdirSync(pwCache).sort().reverse()) {
      if (entry.startsWith('chromium-')) {
        candidates.push(
          path.join(pwCache, entry, 'chrome-mac-arm64', 'Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing'),
          path.join(pwCache, entry, 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'),
        );
      }
      if (entry.startsWith('chromium_headless_shell-')) {
        candidates.push(
          path.join(pwCache, entry, 'chrome-headless-shell-mac-arm64', 'chrome-headless-shell'),
          path.join(pwCache, entry, 'chrome-mac', 'headless_shell'),
        );
      }
    }
  }
  for (const c of candidates) {
    if (c && fs.existsSync(c)) return c;
  }
  return null;
}

class PipeCDP {
  constructor(proc) {
    this.pipeWrite = proc.stdio[3];
    this.pipeRead = proc.stdio[4];
    this.nextId = 1;
    this.pending = new Map();
    this.buf = '';
    this.pipeRead.setEncoding('utf8');
    this.pipeRead.on('data', (chunk) => {
      this.buf += chunk;
      let idx;
      while ((idx = this.buf.indexOf('\0')) !== -1) {
        const raw = this.buf.slice(0, idx);
        this.buf = this.buf.slice(idx + 1);
        if (!raw.trim()) continue;
        const msg = JSON.parse(raw);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve, reject, timer } = this.pending.get(msg.id);
          clearTimeout(timer);
          this.pending.delete(msg.id);
          if (msg.error) reject(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
          else resolve(msg.result);
        }
      }
    });
  }

  send(method, params = {}, sessionId = undefined, timeoutMs = 25000) {
    const id = this.nextId++;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP timeout (${timeoutMs}ms) on ${method}`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.pipeWrite.write(JSON.stringify(payload) + '\0');
    });
  }
}

async function main() {
  const { htmlPath, outDir, pdfOut, noPdf } = parseArgs(process.argv);
  fs.mkdirSync(outDir, { recursive: true });
  if (!noPdf) fs.mkdirSync(path.dirname(pdfOut), { recursive: true });

  const chromeBin = findChrome();
  if (!chromeBin) {
    const rep = { ok: false, skipped: true, reason: 'No local Chrome/Chromium found' };
    fs.writeFileSync(path.join(outDir, 'stage3-html-qa.json'), JSON.stringify(rep, null, 2) + '\n');
    console.log(JSON.stringify(rep, null, 2));
    process.exit(0);
  }

  const pagesDir = fs.mkdtempSync(path.join(outDir, 'html-pages-'));

  const tmpProfile = fs.mkdtempSync(path.join(os.tmpdir(), 'yuan-ppt-cdp-'));
  const isHeadlessShell = path.basename(chromeBin).includes('headless');
  const flags = [
    ...(isHeadlessShell ? [] : ['--headless=new']),
    '--remote-debugging-pipe',
    `--user-data-dir=${tmpProfile}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-sync',
    '--disable-extensions',
    '--window-size=1920,1080',
    'about:blank',
  ];

  const proc = spawn(chromeBin, flags, { stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe'] });
  const cdp = new PipeCDP(proc);

  try {
    const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
    await cdp.send('Page.enable', {}, sessionId);
    await cdp.send('Runtime.enable', {}, sessionId);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1920,
      height: 1080,
      deviceScaleFactor: 1,
      mobile: false,
    }, sessionId);

    // Block page resource requests before making any deck markup active.
    await cdp.send('Network.enable', {}, sessionId);
    await cdp.send('Network.setBlockedURLs', {
      urls: ['http://*', 'https://*', 'file://*', 'ftp://*', 'ws://*', 'wss://*'],
    }, sessionId);
    const { frameTree } = await cdp.send('Page.getFrameTree', {}, sessionId);
    await cdp.send('Page.setDocumentContent', {
      frameId: frameTree.frame.id, html: fs.readFileSync(htmlPath, 'utf8'),
    }, sessionId);
    const ready = await cdp.send('Runtime.evaluate', {
      awaitPromise: true,
      returnByValue: true,
      expression: `(async () => {
        const deadline = Date.now() + 8000;
        while (document.readyState !== 'complete' && Date.now() < deadline) {
          await new Promise(r => setTimeout(r, 30));
        }
        if (document.fonts && document.fonts.ready) {
          await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 2500))]);
        }
        await new Promise(r => setTimeout(r, 150));
        for (const sel of ['#hud', '.hud', '#nav', '.nav-hint']) {
          const el = document.querySelector(sel);
          if (el) el.style.display = 'none';
        }
        const ds = document.querySelector('deck-stage');
        if (ds && ds.shadowRoot) {
          const ov = ds.shadowRoot.querySelector('.overlay');
          if (ov) ov.style.display = 'none';
        }
        const st = document.createElement('style');
        st.textContent = '*, *::before, *::after { transition: none !important; animation-duration: 0s !important; animation-delay: 0s !important; }';
        document.head.appendChild(st);
        if (typeof fitStage === 'function') fitStage();
        if (ds) return ds.querySelectorAll(':scope > section, :scope > .slide').length;
        const deckSlides = document.querySelectorAll('#deck > .slide, .deck > .slide, .slides > .slide');
        return deckSlides.length;
      })()`,
    }, sessionId);

    const slideCount = Number(ready.result.value || 0);
    const slideMetrics = [];
    let totalOverflows = 0;
    let totalOverlaps = 0;
    let totalBrokenImgs = 0;
    let totalDeadBoxes = 0;
    let maxFontGlobal = 0;
    const bodyFonts = [];

    for (let i = 0; i < slideCount; i += 1) {
      const ev = await cdp.send('Runtime.evaluate', {
        awaitPromise: true,
        returnByValue: true,
        expression: `(async () => {
          const ds = document.querySelector('deck-stage');
          let s;
          if (ds && typeof ds.goTo === 'function') {
            ds.goTo(${i});
            s = ds.querySelectorAll(':scope > section, :scope > .slide')[${i}];
          } else if (typeof show === 'function') {
            show(${i}, false);
            s = document.querySelectorAll('#deck > .slide')[${i}];
          } else if (typeof go === 'function') {
            go(${i}, { force: true });
            s = document.querySelectorAll('#deck > .slide, .deck > .slide')[${i}];
          } else {
            const list = Array.from(document.querySelectorAll('#deck > .slide, .deck > .slide, .slides > .slide'));
            list.forEach((el, idx) => {
              el.classList.toggle('active', idx === ${i});
              el.classList.toggle('is-active', idx === ${i});
            });
            s = list[${i}];
          }
          await new Promise(r => setTimeout(r, 80));
          if (!s) throw new Error('Missing slide during Stage 3 QA');


          const sRect = s.getBoundingClientRect();
          const body = s.querySelector('.s-body');
          let overflowY = false, overflowX = false;
          if (body) {
            overflowY = body.scrollHeight > body.clientHeight + 8;
            overflowX = body.scrollWidth > body.clientWidth + 8;
          }

          const blockSel = '.ldg-row, .hero-kpi-cell, .kpi6-cell, .hcol-item, .exec-kpi-rail, .chart-stage, .anno-item, .fig-frame, .data-table, .bi-col, .phase-col, .p3-col, .gal-item, .ch-col, .tm-col, .diag-card, .b-card, .stack-card, .kpi-card, .step-card, .cmp-card, .chart-box';
          const cards = Array.from(s.querySelectorAll(blockSel));
          const overlaps = [];
          for (let a = 0; a < cards.length; a++) {
            const ra = cards[a].getBoundingClientRect();
            if (ra.width < 4 || ra.height < 4) continue;
            for (let b = a + 1; b < cards.length; b++) {
              if (cards[a].contains(cards[b]) || cards[b].contains(cards[a])) continue;
              const rb = cards[b].getBoundingClientRect();
              if (rb.width < 4 || rb.height < 4) continue;
              const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
              const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
              if (ox > 6 && oy > 6) {
                overlaps.push({ a, b, ox: Math.round(ox), oy: Math.round(oy) });
              }
            }
          }

          // Compare SVG labels within each plot, independently of block-level QA.
          let svgTextOverlaps = 0, svgTextOverflows = 0, svgTextCount = 0;
          for (const svg of s.querySelectorAll('.chart-stage svg')) {
            const frame = svg.getBoundingClientRect();
            const labels = Array.from(svg.querySelectorAll('text'), el => el.getBoundingClientRect())
              .filter(r => r.width > 0 && r.height > 0);
            svgTextCount += labels.length;
            for (const [a, ra] of labels.entries()) {
              if (ra.left < frame.left - 1 || ra.top < frame.top - 1 ||
                  ra.right > frame.right + 1 || ra.bottom > frame.bottom + 1) svgTextOverflows++;
              for (let b = a + 1; b < labels.length; b++) {
                const rb = labels[b];
                const dx = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
                const dy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
                // Font boxes include leading. Ignore edge contact within the leading.
                if (dx > 1 && dy > Math.min(ra.height, rb.height) * 0.15) svgTextOverlaps++;
              }
            }
          }

          // Aesthetic telemetry 1: Detect stretched 4-sided bordered "dead boxes" (>230px tall, <30% content fill)
          let deadBoxes = 0;
          const allDivs = Array.from(s.querySelectorAll('article, div, section'));
          for (const el of allDivs) {
            const cs = getComputedStyle(el);
            const bt = parseFloat(cs.borderTopWidth) || 0;
            const bb = parseFloat(cs.borderBottomWidth) || 0;
            const bl = parseFloat(cs.borderLeftWidth) || 0;
            const br = parseFloat(cs.borderRightWidth) || 0;
            if (bt >= 0.8 && bb >= 0.8 && bl >= 0.8 && br >= 0.8) {
              const r = el.getBoundingClientRect();
              if (r.height >= 240 && r.width >= 180 && r.width < sRect.width * 0.85) {
                let childBottom = r.top;
                let childTop = r.bottom;
                for (const ch of el.children) {
                  const cr = ch.getBoundingClientRect();
                  if (cr.height > 2) {
                    childTop = Math.min(childTop, cr.top);
                    childBottom = Math.max(childBottom, cr.bottom);
                  }
                }
                const usedH = Math.max(0, childBottom - childTop);
                if (usedH > 0 && (usedH / r.height) < 0.34) deadBoxes++;
              }
            }
          }

          // Aesthetic telemetry 2: Typography scale contrast & stage coverage
          let maxFs = 0;
          const pFs = [];
          for (const tx of s.querySelectorAll('h1, h2, p, li, td, span, div')) {
            if (!tx.textContent || !tx.textContent.trim()) continue;
            const fs = parseFloat(getComputedStyle(tx).fontSize) || 0;
            if (fs > maxFs) maxFs = fs;
            if (tx.tagName === 'P' || tx.tagName === 'LI' || tx.tagName === 'TD') pFs.push(fs);
          }
          pFs.sort((a, b) => a - b);
          const medBody = pFs.length ? pFs[Math.floor(pFs.length / 2)] : 19;

          let areaSum = 0;
          const topBlocks = cards.filter(c => !cards.some(other => other !== c && other.contains(c)));
          for (const tb of topBlocks) {
            const r = tb.getBoundingClientRect();
            areaSum += Math.max(0, r.width) * Math.max(0, r.height);
          }
          const stageArea = Math.max(1, sRect.width * sRect.height);
          const coverage = Math.min(1, +(areaSum / stageArea).toFixed(3));

          const imgs = Array.from(s.querySelectorAll('img'));
          const brokenImgs = imgs.filter(im => !im.complete || im.naturalWidth === 0).length;
          const svgs = s.querySelectorAll('svg').length;
          const outOfBounds = cards.filter(c => {
            const r = c.getBoundingClientRect();
            return r.right > sRect.right + 8 || r.bottom > sRect.bottom + 8;
          }).length;

          const hasArchitecturalContrast = Boolean(
            s.classList.contains('slide-cover') ||
            s.classList.contains('slide-split-bleed') ||
            s.classList.contains('slide-obsidian-dark') ||
            s.classList.contains('slide-hero-dark') ||
            s.classList.contains('slide-portfolio-wall') ||
            s.classList.contains('slide-manifesto-bleed') ||
            s.classList.contains('slide-partnership-close') ||
            s.querySelector('.is-spotlight')
          );
          const subCanvases = Array.from(s.querySelectorAll('canvas.substrate-layer, canvas.ascii-bg, canvas.gz-effect'));
          const hasSubstrateCraft = subCanvases.length > 0 || Boolean(s.querySelector('.swiss-bottom-hatch, .hatch'));
          const hasSafeZoneMask = subCanvases.some(c => c.dataset && c.dataset.safeMask === 'true');

          return {
            index: ${i + 1},
            slide_id: s.dataset.slideId || 's' + (${i + 1}),
            role: s.dataset.role || s.dataset.layout || '',
            overflow_y: overflowY,
            overflow_x: overflowX,
            out_of_bounds: outOfBounds,
            overlap_count: overlaps.length + svgTextOverlaps,
            svg_text_count: svgTextCount,
            svg_text_overlaps: svgTextOverlaps,
            svg_text_overflows: svgTextOverflows,
            broken_images: brokenImgs,
            svg_count: svgs,
            dead_boxes: deadBoxes,
            architectural_contrast: hasArchitecturalContrast,
            substrate_craft: hasSubstrateCraft,
            safe_masked_substrate: hasSafeZoneMask,
            coverage_ratio: coverage,
            max_font_px: Math.round(maxFs),
            body_font_px: Math.round(medBody),
          };
        })()`,
      }, sessionId);

      const m = ev.result.value;
      if (m.overflow_y || m.overflow_x || m.out_of_bounds > 0 || m.svg_text_overflows > 0) totalOverflows += 1;
      totalOverlaps += m.overlap_count;
      totalBrokenImgs += m.broken_images;
      totalDeadBoxes += (m.dead_boxes || 0);
      if (m.max_font_px > maxFontGlobal) maxFontGlobal = m.max_font_px;
      if (m.body_font_px) bodyFonts.push(m.body_font_px);
      slideMetrics.push(m);

      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' }, sessionId);
      const pngFile = path.join(pagesDir, `slide-${String(i + 1).padStart(2, '0')}.png`);
      fs.writeFileSync(pngFile, Buffer.from(shot.data, 'base64'));
    }

    let pdfBytes = 0;
    if (!noPdf) {
      await cdp.send('Emulation.setEmulatedMedia', { media: 'print' }, sessionId);
      const pdfRes = await cdp.send('Page.printToPDF', {
        printBackground: true,
        preferCSSPageSize: true,
        paperWidth: 13.333,
        paperHeight: 7.5,
        marginTop: 0,
        marginBottom: 0,
        marginLeft: 0,
        marginRight: 0,
      }, sessionId);
      const pdfBuf = Buffer.from(pdfRes.data, 'base64');
      fs.writeFileSync(pdfOut, pdfBuf);
      pdfBytes = pdfBuf.length;
    }

    bodyFonts.sort((a, b) => a - b);
    const medianBodyPx = bodyFonts.length ? bodyFonts[Math.floor(bodyFonts.length / 2)] : 19;
    const typeScaleRatio = +(maxFontGlobal / Math.max(medianBodyPx, 10)).toFixed(2);

    const splitOrSpotlightSlides = slideMetrics.filter(m => m.architectural_contrast).length;
    const substrateCraftSlides = slideMetrics.filter(m => m.substrate_craft).length;
    const safeMaskedSubstrateSlides = slideMetrics.filter(m => m.safe_masked_substrate).length;

    const report = {
      ok: totalOverflows === 0 && totalOverlaps === 0 && totalBrokenImgs === 0 && slideCount > 0,
      evidence_level: 'local-runtime',
      chrome_binary: path.basename(chromeBin),
      slide_count: slideCount,
      pdf_output: noPdf ? null : pdfOut,
      pdf_bytes: pdfBytes,
      total_overflow_slides: totalOverflows,
      total_overlaps: totalOverlaps,
      total_broken_images: totalBrokenImgs,
      aesthetic_telemetry: {
        total_dead_boxes: totalDeadBoxes,
        svg_text_count: slideMetrics.reduce((sum, m) => sum + m.svg_text_count, 0),
        svg_text_overlaps: slideMetrics.reduce((sum, m) => sum + m.svg_text_overlaps, 0),
        svg_text_overflows: slideMetrics.reduce((sum, m) => sum + m.svg_text_overflows, 0),
        split_or_spotlight_slides: splitOrSpotlightSlides,
        substrate_craft_slides: substrateCraftSlides,
        safe_masked_substrate_slides: safeMaskedSubstrateSlides,
        typographic_scale_ratio: typeScaleRatio,
        max_display_font_px: maxFontGlobal,
        median_body_font_px: medianBodyPx,
      },
      html_pages_dir: pagesDir,
      slides: slideMetrics,
    };
    fs.writeFileSync(path.join(outDir, 'stage3-html-qa.json'), JSON.stringify(report, null, 2) + '\n');
    console.log(JSON.stringify(report, null, 2));
    process.exitCode = report.ok ? 0 : 1;
  } finally {
    if (proc.exitCode === null && proc.signalCode === null) {
      const exited = new Promise(resolve => proc.once('exit', resolve));
      proc.kill('SIGTERM');
      const deadline = setTimeout(() => proc.kill('SIGKILL'), 3000);
      await exited;
      clearTimeout(deadline);
    }
    try { fs.rmSync(tmpProfile, { recursive: true, force: true }); } catch {}
  }
}

main().catch((err) => {
  console.error(err?.stack || err);
  process.exit(1);
});
