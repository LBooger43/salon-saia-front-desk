"""Private messages: a manager writes to one team member, that person can reply, every manager can read it,
and nobody else on the team can. Adds a "Private 🔒" tab and a "✉️ Message privately" button on the Managers tab.
Database side: db/private_messages.sql. The tab stays hidden until that file has been run.

Usage: python3 tools/private_patch.py index.html   (Salon Saia's live app only; the demo is left alone)"""
import pathlib, sys

CSS_AT = '.entry.resolved{opacity:.72}\n'
CSS = CSS_AT + (
    '.pm-thread{display:flex;flex-direction:column;gap:8px}\n'
    '.pm-msg{max-width:85%;align-self:flex-start;padding:8px 12px;border-radius:14px;background:var(--bg);border:1px solid var(--line);display:flex;flex-direction:column;gap:2px}\n'
    '.pm-msg.mine{align-self:flex-end;background:var(--private-soft,var(--accent-soft));border-color:var(--private,var(--accent))}\n'
    '.pm-new{display:inline-block;background:var(--warn);color:#fff;border-radius:999px;padding:1px 8px;font-size:12px;font-weight:700}\n'
    '.pm-head{all:unset;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px;width:100%}\n'
)

TAB_AT = '      <button role="tab" id="tab-chat" aria-selected="false">Team 💬</button>\n'
TAB = TAB_AT + '      <button role="tab" id="tab-pm" class="priv" aria-selected="false" hidden>Private 🔒</button>\n'

VIEW_AT = '    <!-- APPLICANTS (managers only'
VIEW = '''    <!-- PRIVATE MESSAGES (a manager and one team member; every manager can read them) -->
    <section id="view-pm" hidden style="display:flex;flex-direction:column;gap:16px">
      <div class="quick" id="pmNewBox" hidden>
        <h2 class="h2">🔒 New private message</h2>
        <p class="meta" style="margin:0">Only that person and the managers can see it. They can reply, but only managers can start one.</p>
        <form id="pmForm" class="plain" style="display:flex;flex-direction:column;gap:8px">
          <select id="pmTo" required aria-label="Send to"></select>
          <textarea id="pmText" class="grow" rows="2" required maxlength="2000" placeholder="Write your private message"></textarea>
          <div class="form-actions"><span class="form-err" id="pmErr"></span><button type="submit" class="primary priv">Send privately</button></div>
        </form>
      </div>
      <div class="quick">
        <h2 class="h2" id="pmTitle">🔒 Private messages</h2>
        <p class="meta" style="margin:0" id="pmHelp"></p>
        <div class="feed" id="pmFeed"></div>
      </div>
    </section>

''' + VIEW_AT

TABS_OLD = 'const TABS = ["daily", "log", "supplies", "cash", "chat", "time", "oo", "apps", "levels", "training", "staff", "team"];'
TABS_NEW = 'const TABS = ["daily", "log", "supplies", "cash", "chat", "pm", "time", "oo", "apps", "levels", "training", "staff", "team"];'

SET_AT = 'function setTab(t) {\n'
SET = SET_AT + '  if (t === "pm" && !pmReady) t = "chat";\n  if (t === "pm") setTimeout(renderPM, 0);\n'

ROLE_AT = '  $("roleBadge").textContent = roleName(effRole());\n'
ROLE = ROLE_AT + '  $("tab-pm").hidden = !pmReady;\n'

LOAD_AT = '  { const ral = await sb.from("staff_alerts")'
LOAD = ('  { const rpm = await sb.from("private_messages").select("*").order("created_at", { ascending: true }).limit(3000);\n'
        '    pmReady = !rpm.error; pmMsgs = rpm.data || []; $("tab-pm").hidden = !pmReady;\n'
        '    const rpr = pmReady ? await sb.from("private_reads").select("*") : { data: [] };\n'
        '    pmReadRows = rpr.data || []; }\n') + LOAD_AT

VARS_AT = 'let session = null, me = null, previewRole = "", current = "daily";\n'
VARS = VARS_AT + 'let pmMsgs = [], pmReadRows = [], pmReads = {}, pmReady = false, pmOpen = null;   // private messages\n'

RENDER_OLD = 'function renderAll() { renderAlerts();'
RENDER_NEW = 'function renderAll() { renderPM(); renderAlerts();'

JS_AT = '/* ---------- phone notifications ---------- */\n'
JS = r'''/* ---------- private messages (manager and one team member) ---------- */
function pmThreads() { const g = {}; pmMsgs.forEach(m => (g[m.staff_email] = g[m.staff_email] || []).push(m)); return g; }
const pmUnread = (email, list) => { const r = pmReads[email]; return list.filter(m => m.created_by !== me.email && (!r || m.created_at > r)).length; };
const pmBubbles = list => list.map(m => `<div class="pm-msg${m.created_by === me.email ? " mine" : ""}"><div class="row"><b>${esc(m.created_by === me.email ? "You" : nameOf(m.created_by))}</b><span class="meta">${esc(whenFull(m.created_at))}</span></div><p class="note" style="margin:0;white-space:pre-wrap">${esc(m.body)}</p></div>`).join("");
const pmReplyBox = email => `<div class="todo-add plain" style="flex-direction:row;margin-top:4px"><textarea id="pmr-${esc(email)}" class="grow" rows="1" maxlength="2000" placeholder="Write a reply"></textarea><button type="button" class="primary priv" data-pm="send" data-email="${esc(email)}">Send</button></div><span class="form-err" id="pmrErr"></span>`;
function pmSetRead(email) {
  pmReadRows = pmReadRows.filter(x => !(x.reader === me.email && x.staff_email === email));
  pmReadRows.push({ reader: me.email, staff_email: email, read_at: new Date().toISOString() });
  pmReads[email] = pmReadRows[pmReadRows.length - 1].read_at;
}
function pmMarkRead(email) {
  pmSetRead(email);
  sb.rpc("private_read", { p_staff: email }).then(() => {}, () => {});
}
function renderPM() {
  if (!me || !$("pmFeed")) return;
  const g = pmThreads(), open = current === "pm";
  pmReads = {}; pmReadRows.filter(x => x.reader === me.email).forEach(x => pmReads[x.staff_email] = x.read_at);
  const keep = pmOpen && $("pmr-" + pmOpen) ? $("pmr-" + pmOpen).value : null;
  let unread = 0;
  if (isMgr()) {
    $("pmNewBox").hidden = false;
    const cur = $("pmTo").value;
    $("pmTo").innerHTML = `<option value="">Send to…</option>` + team.filter(p => p.role !== "manager" && p.email !== me.email).sort((a, b) => (a.name || "").localeCompare(b.name || ""))
      .map(p => `<option value="${esc(p.email)}">${esc(p.name)} (${roleName(p.role)})</option>`).join("");
    $("pmTo").value = cur;
    $("pmTitle").textContent = "🔒 Private conversations";
    $("pmHelp").textContent = "Every manager can read these. The rest of the team can't. Tap a name to open it.";
    const last = l => l[l.length - 1];
    const emails = Object.keys(g).sort((a, b) => last(g[a]).created_at > last(g[b]).created_at ? -1 : 1);
    if (pmOpen && open && g[pmOpen] && pmUnread(pmOpen, g[pmOpen])) pmMarkRead(pmOpen);
    emails.forEach(e => unread += pmUnread(e, g[e]));
    $("pmFeed").innerHTML = emails.length ? emails.map(e => {
      const l = g[e], lm = last(l), u = pmUnread(e, l), isOpen = pmOpen === e;
      const preview = (lm.created_by === me.email ? "You: " : nameOf(lm.created_by).split(" ")[0] + ": ") + lm.body;
      return `<article class="entry" style="--stripe:${u ? "var(--warn)" : "var(--private,var(--line))"}">
        <button type="button" class="pm-head" data-pm="open" data-email="${esc(e)}" aria-expanded="${isOpen}"><span><span class="name">${esc(nameOf(e))}</span> ${u ? `<span class="pm-new">${u} new</span>` : ""}</span><span class="meta">${esc(whenFull(lm.created_at))} ${isOpen ? "▴" : "▾"}</span></button>
        ${isOpen ? `<div class="pm-thread">${pmBubbles(l)}</div>${pmReplyBox(e)}` : `<p class="meta" style="margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(preview)}</p>`}
      </article>`;
    }).join("") : `<div class="meta">No private messages yet. Pick someone above, or tap ✉️ Message privately next to their name on the Managers ⚙ tab.</div>`;
  } else {
    $("pmNewBox").hidden = true;
    $("pmTitle").textContent = "🔒 Private messages";
    $("pmHelp").textContent = previewRole && realMgr() && !g[me.email] ? "Each person only sees their own private messages with the managers here." : "Only you and the managers can see these.";
    const l = g[me.email] || [];
    unread = l.length ? pmUnread(me.email, l) : 0;
    if (open && unread) { pmMarkRead(me.email); unread = 0; }
    pmOpen = l.length ? me.email : null;
    $("pmFeed").innerHTML = l.length ? `<div class="pm-thread">${pmBubbles(l)}</div>${pmReplyBox(me.email)}` : `<div class="meta">No private messages. If a manager sends you one, it shows up here.</div>`;
  }
  if (keep !== null && pmOpen && $("pmr-" + pmOpen)) { $("pmr-" + pmOpen).value = keep; growBox($("pmr-" + pmOpen)); }
  $("tab-pm").textContent = unread ? `Private 🔒 (${unread})` : "Private 🔒";
}
async function pmSend(email, body, errEl) {
  errEl.textContent = "";
  if (!email) { errEl.textContent = "Pick who it's for."; return false; }
  if (!body) return false;
  const { error } = await sb.from("private_messages").insert({ staff_email: email, body, created_by: me.email });
  if (error) { errEl.textContent = friendly(error); return false; }
  pmOpen = email; pmSetRead(email);
  loadAll(); return true;
}
$("pmForm").addEventListener("submit", async e => {
  e.preventDefault();
  const to = $("pmTo").value, ok = await pmSend(to, $("pmText").value.trim(), $("pmErr"));
  if (ok) { $("pmText").value = ""; growBox($("pmText")); $("pmTo").value = ""; }
});
$("pmFeed").addEventListener("click", async e => {
  const b = e.target.closest("[data-pm]"); if (!b) return;
  const email = b.dataset.email;
  if (b.dataset.pm === "open") { pmOpen = pmOpen === email ? null : email; return renderPM(); }
  if (b.dataset.pm === "send") {
    const box = $("pmr-" + email); b.disabled = true;
    const ok = await pmSend(email, box.value.trim(), $("pmrErr"));
    b.disabled = false; if (ok) { box.value = ""; growBox(box); }
  }
});
$("view-pm").addEventListener("input", e => { if (e.target.id && e.target.id.startsWith("pmr-")) growBox(e.target); });
$("view-pm").addEventListener("keydown", e => { const t = e.target; if (t.id && t.id.startsWith("pmr-") && e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(pointer: fine)").matches) { e.preventDefault(); const s = t.parentElement.querySelector("[data-pm=send]"); if (s) s.click(); } });
$("teamFeed").addEventListener("click", e => {
  const b = e.target.closest("[data-pmto]"); if (!b) return;
  const email = b.dataset.pmto; pmOpen = email; setTab("pm"); renderPM();
  const r = $("pmr-" + email);
  if (r) r.focus(); else { $("pmTo").value = email; $("pmText").focus(); }
});

''' + JS_AT

TEAM_FN = 'function renderTeam() {\n'
TEAM_END_OLD = '\n  </article>`).join("");'
TEAM_END_NEW = ('\n    ${pmReady && p.role !== "manager" && p.email !== me.email ? `<div class="actions"><button class="link" data-pmto="${esc(p.email)}">✉️ Message privately</button></div>` : ""}'
                '\n  </article>`).join("");')

# ---- demo only ----
RPC_AT = '      if (name === "archive_entry") {\n'
RPC = '''      if (name === "private_read") {
        const who = (window.__demoMe && window.__demoMe()) || DEMO_EMAIL;
        DB.private_reads = (DB.private_reads || []).filter(x => !(x.reader === who && x.staff_email === a.p_staff));
        DB.private_reads.push({ reader: who, staff_email: a.p_staff, read_at: now() });
        save(); return { data: null, error: null };
      }
''' + RPC_AT
SEED_AT = '    _fileMap: { "print/demo-flyer.png": "demo-flyer.png", "print/demo-sign.png": "demo-sign.png" },\n'
SEED = '''    private_messages: [
      { id: id("pm"), staff_email: MAYA, created_by: ME, body: "Hi Maya, can you stop by before your 10:00 tomorrow? Nothing bad, I just want to go over your Saturday schedule.", created_at: ts(1, 17, 5) },
      { id: id("pm"), staff_email: MAYA, created_by: MAYA, body: "Sure! I'll be in at 9:40.", created_at: ts(1, 17, 22) },
      { id: id("pm"), staff_email: MAYA, created_by: ME, body: "Perfect, thank you.", created_at: ts(1, 17, 30) },
      { id: id("pm"), staff_email: NOAH, created_by: SAM, body: "Noah, great job with the walk-in color correction today. The client called to say thanks.", created_at: ts(0, 11, 15) },
      { id: id("pm"), staff_email: NOAH, created_by: NOAH, body: "Thank you!! That one was a lot of foils 😅", created_at: ts(0, 12, 2) },
    ],
    private_reads: [
      { reader: ME, staff_email: MAYA, read_at: ts(1, 17, 31) },
      { reader: MAYA, staff_email: MAYA, read_at: ts(1, 17, 20) },
    ],
''' + SEED_AT


def sub(s, old, new, name, f):
    n = s.count(old)
    if n != 1:
        sys.exit(f"{f}: expected 1 '{name}' anchor, found {n}")
    return s.replace(old, new)


for f in sys.argv[1:]:
    p = pathlib.Path(f); s = p.read_text()
    if 'id="tab-pm"' in s:
        print(f"{f}: already has private messages, skipped"); continue
    s = sub(s, CSS_AT, CSS, "css", f)
    s = sub(s, TAB_AT, TAB, "tab", f)
    s = sub(s, VIEW_AT, VIEW, "view", f)
    s = sub(s, TABS_OLD, TABS_NEW, "TABS", f)
    s = sub(s, SET_AT, SET, "setTab", f)
    s = sub(s, ROLE_AT, ROLE, "applyRole", f)
    s = sub(s, LOAD_AT, LOAD, "loadAll", f)
    s = sub(s, RENDER_OLD, RENDER_NEW, "renderAll", f)
    s = sub(s, VARS_AT, VARS, "vars", f)
    s = sub(s, JS_AT, JS, "js", f)
    i = s.index(TEAM_FN); j = s.index(TEAM_END_OLD, i)
    s = s[:j] + TEAM_END_NEW + s[j + len(TEAM_END_OLD):]
    if "window.__demoSeed" in s:
        s = sub(s, RPC_AT, RPC, "demo rpc", f)
        s = sub(s, SEED_AT, SEED, "demo seed", f)
        s = s.replace('const KEY = "loopdDemoDB_v6";', 'const KEY = "loopdDemoDB_v7";')   # fresh sample data with the new conversations
    p.write_text(s); print(f"{f}: private messages added")
