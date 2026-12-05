// StrikePick bot gateway (Cloudflare Worker).
//
// Telegram sends every bot message here (webhook) instead of the 5-minute getUpdates poll.
// The Worker only queues the update and wakes GitHub Actions (poll.yml); all the logic,
// the subscriber list and /check stay in the Python engine. Nothing personal is kept here
// beyond the raw update, for at most 7 days or until the engine has processed it.
//
// Secrets (set by .github/workflows/cloudflare.yml, never typed by hand):
//   HOOK_SECRET  – Telegram puts it in X-Telegram-Bot-Api-Secret-Token on every webhook call
//   POLL_SECRET  – the engine's Bearer token for /pending
//   GH_TOKEN     – fine-grained GitHub token, Actions: write on this repository only
// Binding: UPDATES (Workers KV).

const REPO = "maxhim/options-scout-mx";
const WORKFLOW = "poll.yml";

function same(a, b) {
  // constant-time compare of two strings
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function wake(env) {
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "strikepick-bot",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (!r.ok) console.log("dispatch failed", r.status, await r.text());
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);

    if (req.method === "POST" && url.pathname === "/telegram") {
      if (!same(req.headers.get("X-Telegram-Bot-Api-Secret-Token") || "", env.HOOK_SECRET)) {
        return new Response("forbidden", { status: 403 });
      }
      let u;
      try { u = await req.json(); } catch { return new Response("bad request", { status: 400 }); }
      if (u && Number.isInteger(u.update_id) && u.message) {
        const key = "u:" + String(u.update_id).padStart(12, "0");
        await env.UPDATES.put(key, JSON.stringify(u), { expirationTtl: 7 * 86400 });
        ctx.waitUntil(wake(env));
      }
      return new Response("ok");   // always 200 fast, so Telegram never retries or backs off
    }

    if (req.method === "GET" && url.pathname === "/pending") {
      if (!same(req.headers.get("Authorization") || "", "Bearer " + env.POLL_SECRET)) {
        return new Response("forbidden", { status: 403 });
      }
      const below = Number(url.searchParams.get("ack") || 0);   // update_ids below this are done
      const out = [];
      let cursor;
      do {
        const page = await env.UPDATES.list({ prefix: "u:", cursor });
        for (const k of page.keys) {
          const id = Number(k.name.slice(2));
          if (id < below) { await env.UPDATES.delete(k.name); continue; }
          const v = await env.UPDATES.get(k.name);
          if (v) out.push(JSON.parse(v));
        }
        cursor = page.list_complete ? undefined : page.cursor;
      } while (cursor);
      out.sort((a, b) => a.update_id - b.update_id);
      return Response.json({ ok: true, result: out });
    }

    return new Response("StrikePick", { status: 200, headers: { "Content-Type": "text/plain" } });
  },
};
