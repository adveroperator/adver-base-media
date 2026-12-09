// Produtor: transforma specs/<slug>.json em posts/<slug>/<slug>-NN.jpg (1080x1350), no visual da adver.base.
// Uso: node studio/render.mjs specs/2026-12-15-exemplo.json [mais specs...]
// Sai com erro se algum texto estourar a área da lâmina ou se faltar ilustração.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const STUDIO = path.join(ROOT, 'studio');
const ILL_DIR = path.join(STUDIO, 'ilustracoes');

function findIll(name) {
  if (!name) return null;
  for (const dir of fs.readdirSync(ILL_DIR)) {
    const p = path.join(ILL_DIR, dir, name.endsWith('.png') ? name : name + '.png');
    if (fs.existsSync(p)) return p;
  }
  throw new Error(`Ilustração não encontrada: ${name}. Veja a lista em studio/ILUSTRACOES.md`);
}

const esc = (s = '') => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
// **trecho** vira destaque com sublinhado Sol (o único acento permitido)
const rich = (s = '') => esc(s).replace(/\*\*(.+?)\*\*/g, '<mark>$1</mark>').replace(/\n/g, '<br>');
const url = (p) => 'file://' + p;

const CSS = `
@font-face{font-family:Geist;src:url(${url(STUDIO + '/fonts/Geist-Regular.woff2')});font-weight:400}
@font-face{font-family:Geist;src:url(${url(STUDIO + '/fonts/Geist-Medium.woff2')});font-weight:500}
@font-face{font-family:Geist;src:url(${url(STUDIO + '/fonts/Geist-Bold.woff2')});font-weight:700}
@font-face{font-family:Serif;src:url(${url(STUDIO + '/fonts/InstrumentSerif-Italic.ttf')});font-style:italic}
@font-face{font-family:Mono;src:url(${url(STUDIO + '/fonts/JetBrainsMono-Regular.ttf')})}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;font-family:Geist;-webkit-font-smoothing:antialiased}
.s{position:relative;width:1080px;height:1350px;background:#F2EFE7;color:#0E0E10;padding:72px 80px;overflow:hidden}
.s.ink{background:#0E0E10;color:#F2EFE7}
.top{display:flex;justify-content:space-between;font-family:Mono;font-size:22px;letter-spacing:.18em;text-transform:uppercase;color:#4A4943}
.ink .top{color:#B9B5AA}
.top .eb::before{content:"";display:inline-block;width:14px;height:14px;border-radius:50%;background:#FFC53D;margin-right:16px;vertical-align:1px}
.body{position:absolute;left:80px;right:80px;top:180px;bottom:200px;display:flex;flex-direction:column}
h1{font-weight:500;font-size:96px;line-height:1.02;letter-spacing:-.035em}
h2{font-weight:500;font-size:84px;line-height:1.04;letter-spacing:-.03em}
.num{font-family:Mono;font-size:28px;letter-spacing:.12em;color:#4A4943;margin:20px 0 28px}
.ink .num{color:#B9B5AA}
.sub{font-size:40px;line-height:1.3;color:#4A4943;margin-top:36px;max-width:800px}
.ink .sub{color:#B9B5AA}
.big{font-weight:500;font-size:64px;line-height:1.12;letter-spacing:-.02em}
mark{background:none;color:inherit;-webkit-box-decoration-break:clone;box-decoration-break:clone;box-shadow:inset 0 -14px 0 #FFC53D}
.ink mark{box-shadow:inset 0 -10px 0 #FFC53D;color:inherit}
.swipe{position:absolute;left:80px;bottom:360px;font-family:Mono;font-size:24px;letter-spacing:.2em;text-transform:uppercase}
.ill{position:absolute;right:60px;bottom:170px;max-width:520px;max-height:560px;object-fit:contain}
.ill.small{max-width:400px;max-height:420px}
.foot{position:absolute;left:80px;right:80px;bottom:56px;display:flex;justify-content:space-between;align-items:baseline}
.foot .pz{font-family:Serif;font-style:italic;font-size:46px;letter-spacing:-.01em}
.wm{font-size:48px;letter-spacing:-.04em;font-weight:400}
.wm b{font-weight:700;letter-spacing:-.05em}
.wm i{font-style:normal;color:#FFC53D}
.cta{font-family:Mono;font-size:26px;letter-spacing:.14em;text-transform:uppercase;margin-top:48px;display:inline-flex;align-items:center;gap:18px;border:2px solid currentColor;border-radius:999px;padding:22px 34px;align-self:flex-start}
.cta::before{content:"";width:14px;height:14px;border-radius:50%;background:#FFC53D}
`;

function slideHTML(spec, slide, i, n) {
  const ink = slide.theme === 'ink';
  const ill = slide.ill ? `<img class="ill ${slide.type === 'cover' ? '' : 'small'}" src="${url(findIll(slide.ill))}">` : '';
  let inner = '';
  if (slide.type === 'cover') {
    inner = `<h1 data-fit>${rich(slide.title)}</h1>${slide.sub ? `<p class="sub">${rich(slide.sub)}</p>` : ''}`;
  } else if (slide.type === 'item') {
    inner = `${slide.num ? `<div class="num">${esc(slide.num)}</div>` : ''}<h2 data-fit>${rich(slide.title)}</h2>${slide.body ? `<p class="sub">${rich(slide.body)}</p>` : ''}`;
  } else if (slide.type === 'text') {
    inner = `<p class="big" data-fit>${rich(slide.body)}</p>`;
  } else if (slide.type === 'cta') {
    inner = `<h2 data-fit>${rich(slide.title)}</h2>${slide.body ? `<p class="sub">${rich(slide.body)}</p>` : ''}${slide.button ? `<span class="cta">${esc(slide.button)}</span>` : ''}`;
  } else throw new Error(`Tipo de lâmina desconhecido: ${slide.type}`);
  const swipe = slide.type === 'cover' ? `<div class="swipe">Arrasta para o lado →</div>` : '';
  return `<!doctype html><html><head><meta charset="utf-8"><style>${CSS}</style></head><body>
<div class="s ${ink ? 'ink' : ''}">
  <div class="top"><span class="eb">${esc(spec.eyebrow)}</span><span>${String(i + 1).padStart(2, '0')}/${String(n).padStart(2, '0')}</span></div>
  <div class="body" id="body">${inner}</div>
  ${swipe}${ill}
  <div class="foot"><span class="pz">peso zero.</span><span class="wm">ad<b>ver</b><i>.</i>base</span></div>
</div></body></html>`;
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1350 } });
let failed = false;
for (const specPath of process.argv.slice(2)) {
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const slug = spec.slug;
  const out = path.join(ROOT, 'posts', slug);
  fs.mkdirSync(out, { recursive: true });
  const n = spec.slides.length;
  if (spec.slides[0].type !== 'cover') throw new Error(`${slug}: a primeira lâmina tem que ser cover`);
  if (spec.slides[0].theme === 'ink') throw new Error(`${slug}: a capa nunca é ink`);
  if (spec.slides.filter((s) => s.theme === 'ink').length > 1) throw new Error(`${slug}: no máximo uma lâmina ink`);
  for (let i = 0; i < n; i++) {
    const html = slideHTML(spec, spec.slides[i], i, n);
    const tmp = path.join(out, `.tmp-${i}.html`);
    fs.writeFileSync(tmp, html);
    await page.goto(url(tmp));
    await page.evaluate(() => document.fonts.ready);
    // Texto não pode estourar a área nem encostar na ilustração.
    const problem = await page.evaluate(() => {
      const body = document.getElementById('body');
      const b = body.getBoundingClientRect();
      const kids = [...body.children];
      const last = kids.length ? kids[kids.length - 1].getBoundingClientRect() : b;
      if (body.scrollHeight > body.clientHeight + 2 || last.bottom > b.bottom + 2) return 'texto estoura a lâmina';
      const ill = document.querySelector('.ill');
      if (ill) {
        const r = ill.getBoundingClientRect();
        for (const k of kids) {
          const t = k.getBoundingClientRect();
          const overlap = !(t.right < r.left || t.left > r.right || t.bottom < r.top || t.top > r.bottom);
          if (overlap) return 'texto encosta na ilustração (texto nunca por cima do traço)';
        }
      }
      return null;
    });
    fs.unlinkSync(tmp);
    const file = path.join(out, `${slug}-${String(i + 1).padStart(2, '0')}.jpg`);
    await page.screenshot({ path: file, type: 'jpeg', quality: 90 });
    if (problem) { console.error(`ERRO ${slug} lâmina ${i + 1}: ${problem}`); failed = true; }
    else console.log(`ok ${path.relative(ROOT, file)}`);
  }
}
await browser.close();
process.exit(failed ? 1 : 0);
