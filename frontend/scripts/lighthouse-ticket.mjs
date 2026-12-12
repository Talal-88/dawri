// Lighthouse (mobile) on the customer ticket page of a running Dawri stack.
//
// The ticket page needs the ticket's token, which the join page keeps in localStorage. So the
// script joins the queue through the API, starts Chrome, writes the token into the page's
// localStorage over the DevTools protocol (Node's built-in WebSocket), then runs Lighthouse
// several times with storage kept and reports the median score of each category.
//
//   node scripts/lighthouse-ticket.mjs --base http://localhost:8080 --runs 3 --out ../results
//
// Options: --base (web app URL), --slug (branch, default demo), --runs (default 3),
// --out (folder for lighthouse.json and the HTML reports), --chrome (Chrome binary; default
// the CHROME_PATH environment variable or the usual install path).

import { spawn } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';

import lighthouse from 'lighthouse';

const CATEGORIES = ['performance', 'accessibility', 'best-practices', 'seo'];
const DEBUG_PORT = 9223;

const { values: args } = parseArgs({
  options: {
    base: { type: 'string', default: 'http://localhost:8080' },
    slug: { type: 'string', default: 'demo' },
    runs: { type: 'string', default: '3' },
    out: { type: 'string', default: 'lighthouse-results' },
    chrome: { type: 'string' },
  },
});

function defaultChrome() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  if (process.platform === 'win32') {
    return 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
  }
  if (process.platform === 'darwin') {
    return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  }
  return 'google-chrome';
}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

async function joinQueue(base, slug) {
  const services = await (await fetch(`${base}/api/v1/branches/${slug}/services`)).json();
  const open = services.find((service) => service.is_open);
  if (!open) throw new Error('No open service to join.');
  const response = await fetch(`${base}/api/v1/branches/${slug}/tickets`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ service_id: open.id }),
  });
  if (response.status !== 201) throw new Error(`Join failed with ${response.status}.`);
  const body = await response.json();
  return { ticketId: body.ticket.id, token: body.token };
}

async function waitForDevTools() {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    try {
      const response = await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/version`);
      if (response.ok) return;
    } catch {
      // Chrome is still starting.
    }
    await sleep(100);
  }
  throw new Error('Chrome did not open its DevTools port.');
}

/** Open a tab on the app's origin and save the ticket like the join page does. */
async function storeTicket(base, slug, ticket) {
  const tab = await (
    await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/new?${base}/`, { method: 'PUT' })
  ).json();
  const socket = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((done, fail) => {
    socket.onopen = done;
    socket.onerror = fail;
  });
  let nextId = 1;
  const evaluate = (expression) =>
    new Promise((done) => {
      const id = nextId++;
      const onMessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.id !== id) return;
        socket.removeEventListener('message', onMessage);
        done(message.result?.result?.value);
      };
      socket.addEventListener('message', onMessage);
      socket.send(JSON.stringify({ id, method: 'Runtime.evaluate', params: { expression } }));
    });

  const origin = new URL(base).origin;
  for (let attempt = 0; (await evaluate('location.origin')) !== origin; attempt += 1) {
    if (attempt > 100) throw new Error(`The tab never reached ${origin}.`);
    await sleep(100);
  }
  const entry = { ...ticket, branchSlug: slug, savedAt: Date.now() };
  await evaluate(
    `localStorage.setItem('dawri.tickets', ${JSON.stringify(JSON.stringify([entry]))})`,
  );
  const saved = await evaluate("localStorage.getItem('dawri.tickets')");
  socket.close();
  await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/close/${tab.id}`);
  if (!saved) throw new Error('Could not write the ticket into localStorage.');
}

async function main() {
  const base = args.base.replace(/\/$/, '');
  const runs = Number(args.runs);
  const out = resolve(args.out);
  mkdirSync(out, { recursive: true });

  const ticket = await joinQueue(base, args.slug);
  const url = `${base}/t/${ticket.ticketId}`;
  const profile = mkdtempSync(join(tmpdir(), 'dawri-lighthouse-'));
  const chrome = spawn(
    args.chrome ?? defaultChrome(),
    [
      '--headless=new',
      `--remote-debugging-port=${DEBUG_PORT}`,
      `--user-data-dir=${profile}`,
      '--no-first-run',
      '--no-default-browser-check',
      '--disable-extensions',
    ],
    { stdio: 'ignore' },
  );

  try {
    await waitForDevTools();
    await storeTicket(base, args.slug, ticket);

    const scores = Object.fromEntries(CATEGORIES.map((name) => [name, []]));
    const metrics = { lcp_ms: [], fcp_ms: [], tbt_ms: [], cls: [] };
    let version = '';
    for (let run = 1; run <= runs; run += 1) {
      // Lighthouse's default config: a mid-range phone on a slow 4G connection (simulated).
      const result = await lighthouse(url, {
        port: DEBUG_PORT,
        output: 'html',
        logLevel: 'error',
        onlyCategories: CATEGORIES,
        disableStorageReset: true,
      });
      if (!result) throw new Error('Lighthouse returned no result.');
      const { lhr } = result;
      if (lhr.runtimeError) throw new Error(lhr.runtimeError.message);
      version = lhr.lighthouseVersion;
      writeFileSync(join(out, `lighthouse-ticket-${run}.html`), result.report);
      for (const name of CATEGORIES)
        scores[name].push(Math.round(lhr.categories[name].score * 100));
      metrics.lcp_ms.push(lhr.audits['largest-contentful-paint'].numericValue);
      metrics.fcp_ms.push(lhr.audits['first-contentful-paint'].numericValue);
      metrics.tbt_ms.push(lhr.audits['total-blocking-time'].numericValue);
      metrics.cls.push(lhr.audits['cumulative-layout-shift'].numericValue);
      console.log(
        `run ${run}: ` + CATEGORIES.map((name) => `${name} ${scores[name].at(-1)}`).join(', '),
      );
    }

    const summary = {
      url: url.replace(/\/t\/\d+$/, '/t/{id}'),
      runs,
      lighthouse_version: version,
      form_factor: 'mobile (Lighthouse default: simulated slow 4G, 4x CPU slowdown)',
      median: Object.fromEntries(CATEGORIES.map((name) => [name, median(scores[name])])),
      runs_scores: scores,
      median_metrics: {
        lcp_ms: Math.round(median(metrics.lcp_ms)),
        fcp_ms: Math.round(median(metrics.fcp_ms)),
        tbt_ms: Math.round(median(metrics.tbt_ms)),
        cls: Number(median(metrics.cls).toFixed(3)),
      },
    };
    writeFileSync(join(out, 'lighthouse.json'), JSON.stringify(summary, null, 2));
    console.log(JSON.stringify(summary, null, 2));
  } finally {
    chrome.kill();
    await sleep(500);
    rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}

await main();
