// Cloudflare Worker: cron trigger that dispatches the GitHub workflow. No public surface, no secrets in code.
// Secrets (set with `wrangler secret put`): GH_TOKEN (fine-grained, Actions: write on this one repo). Var: GITHUB_REPO.
import schedule from "./schedule.json";

async function dispatch(env, job) {
  const url = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/autopilot.yml/dispatches`;
  for (let attempt = 1; attempt <= 3; attempt++) {
    const r = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "anchorline-autopilot-trigger",
      },
      body: JSON.stringify({ ref: "main", inputs: { job } }),
    });
    if (r.status === 204) return;
    console.log(`dispatch ${job} attempt ${attempt} -> ${r.status}`);
    await new Promise((res) => setTimeout(res, attempt * 2000));
  }
}

export default {
  async scheduled(event, env, ctx) {
    const d = new Date(event.scheduledTime);
    const jobs = new Set();
    const planned = schedule[`${d.getUTCMinutes()}:${d.getUTCHours()}`];
    if (planned) jobs.add(planned);
    if (schedule.inbox_minutes.includes(d.getUTCMinutes())) jobs.add("inbox");   // inbox every 15 minutes, 24/7
    for (const job of jobs) ctx.waitUntil(dispatch(env, job));
  },
  async fetch() {
    return new Response("not found", { status: 404 });
  },
};
