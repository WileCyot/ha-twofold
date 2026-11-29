/* Twofold dashboard card. Vanilla custom element, no build step. */
const TWOFOLD_VERSION = "0.1.0";

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const STYLES = `
  :host { display: block; }
  ha-card { overflow: hidden; }
  .wrap { max-width: 640px; margin: 0 auto; padding: 16px; box-sizing: border-box; }
  .head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .title { font-size: 1.3rem; font-weight: 500; flex: 1; min-width: 0; }
  .chip { border-radius: 999px; padding: 4px 12px; font-size: 0.85rem; background: var(--secondary-background-color); color: var(--primary-text-color); display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
  .chip ha-icon { --mdc-icon-size: 16px; }
  .chip.warm { background: color-mix(in srgb, var(--warning-color, #ffa600) 22%, transparent); }
  .chip.good { background: color-mix(in srgb, var(--success-color, #43a047) 18%, transparent); }
  .chip.turn { background: color-mix(in srgb, var(--primary-color) 18%, transparent); }
  .label { margin-top: 18px; font-size: 0.8rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--secondary-text-color); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .label .chip { text-transform: none; letter-spacing: 0; }
  .question { font-size: 1.35rem; line-height: 1.35; margin: 8px 0 14px; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); }
  .hint { font-size: 0.82rem; color: var(--secondary-text-color); margin-top: 6px; }
  button { font: inherit; color: inherit; cursor: pointer; }
  button:disabled { opacity: 0.5; cursor: default; }
  textarea, input[type=text] { width: 100%; box-sizing: border-box; padding: 10px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; }
  textarea { min-height: 96px; resize: vertical; }
  .btns { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; align-items: center; }
  .btn { border: 1px solid var(--divider-color); background: none; border-radius: 10px; padding: 9px 14px; font-weight: 500; }
  .btn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .link { background: none; border: none; color: var(--primary-color); padding: 8px 4px; font-weight: 500; }
  .spacer { flex: 1; }
  .bubble { border-radius: 12px; padding: 10px 12px; background: var(--secondary-background-color); margin-top: 8px; }
  .bubble.mine { background: color-mix(in srgb, var(--primary-color) 12%, var(--secondary-background-color)); }
  .bubble .who { font-size: 0.78rem; font-weight: 600; color: var(--secondary-text-color); margin-bottom: 2px; }
  .bubble .said { white-space: pre-wrap; overflow-wrap: anywhere; }
  .box { margin-top: 18px; border-top: 1px solid var(--divider-color); padding-top: 6px; }
  .rows { margin-top: 4px; }
  .row { border-radius: 10px; padding: 10px 8px; }
  .row + .row { border-top: 1px solid var(--divider-color); border-radius: 0; }
  .rowhead { display: flex; align-items: center; gap: 10px; cursor: pointer; background: none; border: none; width: 100%; text-align: left; padding: 0; }
  .rowhead .rq { flex: 1; min-width: 0; }
  .rowhead .rdate { font-size: 0.78rem; color: var(--secondary-text-color); }
  .rowhead .rtext { overflow-wrap: anywhere; }
  .rowbody { padding: 2px 0 6px; }
  .note { margin-top: 10px; padding: 10px 12px; border-radius: 10px; background: color-mix(in srgb, var(--success-color, #43a047) 16%, transparent); }
  .err { margin-top: 10px; padding: 10px 12px; border-radius: 10px; background: color-mix(in srgb, var(--error-color) 16%, transparent); }
  .empty { text-align: center; padding: 24px 12px; color: var(--secondary-text-color); }
  .empty ha-icon { --mdc-icon-size: 36px; display: block; margin: 0 auto 8px; color: var(--primary-color); }
`;

class TwofoldCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._snap = null;
    this._snapJson = "";
    this._error = null;
    this._actionError = null;
    this._drafts = {};
    this._editing = new Set();
    this._open = new Set();
    this._more = [];
    this._moreDone = false;
    this._addOpen = false;
    this._added = false;
    this._busy = false;
    this._unsub = null;
    this._subscribing = false;
    this.shadowRoot.innerHTML = `<style>${STYLES}</style><ha-card><div class="wrap" id="main"></div></ha-card>`;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("input", (ev) => this._onInput(ev));
    this.shadowRoot.addEventListener("keydown", (ev) => this._onKey(ev));
  }

  static getStubConfig() {
    return { title: "Twofold" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "show_earlier", selector: { boolean: {} } },
        { name: "show_add", selector: { boolean: {} } },
      ],
      computeLabel: (schema) =>
        ({ title: "Title", show_earlier: "Show earlier questions", show_add: "Show \"Add your own question\"" }[schema.name]),
    };
  }

  setConfig(config) {
    this._config = { title: "Twofold", show_earlier: true, show_add: true, ...config };
    this._render();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first || !this._unsub) this._subscribe();
  }

  connectedCallback() {
    this._subscribe();
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
  }

  async _subscribe() {
    if (this._unsub || this._subscribing || !this._hass || !this.isConnected) return;
    this._subscribing = true;
    try {
      this._unsub = await this._hass.connection.subscribeMessage(
        (snap) => {
          const json = JSON.stringify(snap);
          if (json === this._snapJson && !this._error) return;
          this._snapJson = json;
          this._snap = snap;
          this._error = null;
          this._render();
        },
        { type: "twofold/subscribe" }
      );
    } catch (err) {
      this._error = (err && err.message) || "Twofold is not available";
      this._render();
    } finally {
      this._subscribing = false;
    }
    if (!this.isConnected && this._unsub) {
      this._unsub();
      this._unsub = null;
    }
  }

  // ------------------------------------------------------------- helpers
  _date(day) {
    const lang = (this._hass && this._hass.locale && this._hass.locale.language) || undefined;
    return new Date(`${day}T12:00:00`).toLocaleDateString(lang, { weekday: "short", month: "short", day: "numeric" });
  }

  _time(hhmm) {
    const [h, m] = String(hhmm || "07:00").split(":").map(Number);
    const d = new Date();
    d.setHours(h, m, 0, 0);
    const lang = (this._hass && this._hass.locale && this._hass.locale.language) || undefined;
    return d.toLocaleTimeString(lang, { hour: "numeric", minute: "2-digit" });
  }

  _earlier() {
    const seen = new Set();
    const out = [];
    for (const item of [...(this._snap.earlier || []), ...this._more]) {
      if (seen.has(item.day) || (this._snap.current && item.day === this._snap.current.day)) continue;
      seen.add(item.day);
      out.push(item);
    }
    return out;
  }

  // -------------------------------------------------------------- render
  _render() {
    const main = this.shadowRoot.getElementById("main");
    if (!main) return;
    const active = this.shadowRoot.activeElement;
    const field = active && active.dataset ? active.dataset.field : null;
    const caret = field && typeof active.selectionStart === "number" ? [active.selectionStart, active.selectionEnd] : null;
    main.innerHTML = this._html();
    if (field) {
      const again = main.querySelector(`[data-field="${CSS.escape(field)}"]`);
      if (again) {
        again.focus();
        if (caret) {
          try { again.setSelectionRange(caret[0], caret[1]); } catch (_e) { /* not a text field */ }
        }
      }
    }
  }

  _html() {
    const title = `<div class="title">${esc(this._config.title)}</div>`;
    if (this._error) return `<div class="head">${title}</div><div class="err">${esc(this._error)}</div>`;
    const s = this._snap;
    if (!s) return `<div class="head">${title}</div><div class="empty">Loading…</div>`;
    if (!s.configured) {
      return `<div class="head">${title}</div><div class="empty"><ha-icon icon="mdi:account-heart"></ha-icon>Choose the two partners under Settings, Devices &amp; services, Twofold.</div>`;
    }
    if (!s.partner) {
      return `<div class="head">${title}</div><div class="empty"><ha-icon icon="mdi:lock"></ha-icon>Twofold is private to the two partners. Sign in as one of them to see it.</div>`;
    }
    const chips = [];
    if (s.streak > 0) chips.push(`<span class="chip warm"><ha-icon icon="mdi:fire"></ha-icon>${s.streak} day streak</span>`);
    if (s.together > 0) chips.push(`<span class="chip">${s.together} answered together</span>`);
    let html = `<div class="head">${title}${chips.join("")}</div>`;
    if (this._actionError) html += `<div class="err">${esc(this._actionError)}</div>`;
    html += this._currentHtml(s);
    if (this._config.show_add !== false && s.custom_enabled) html += this._addHtml();
    if (this._config.show_earlier !== false) html += this._earlierHtml(s);
    return html;
  }

  _currentHtml(s) {
    const c = s.current;
    if (!c) {
      return `<div class="empty"><ha-icon icon="mdi:chat-question"></ha-icon>Your first question arrives at ${esc(this._time(s.question_time))}.</div>`;
    }
    const when = s.is_today ? "Today" : this._date(c.day);
    let html = `<div class="label"><span>${esc(when)}</span>${this._statusChip(c, s)}</div>`;
    html += `<div class="question">${esc(c.question)}</div>`;
    html += this._bodyHtml(c, s);
    if (s.can_skip && s.is_today && !c.mine && !this._drafts[`answer:${c.day}`]) {
      html += `<div class="btns"><span class="spacer"></span><button class="link" data-action="skip">Ask a different one</button></div>`;
    }
    if (!s.is_today) html += `<div class="hint">Today's question arrives at ${esc(this._time(s.question_time))}.</div>`;
    return html;
  }

  _statusChip(c, s) {
    if (c.revealed) return `<span class="chip good">Both answered</span>`;
    if (c.mine) return `<span class="chip">Waiting for ${esc(s.other.name)}</span>`;
    if (c.partner_answered) return `<span class="chip turn">${esc(s.other.name)} has answered</span>`;
    return "";
  }

  _bodyHtml(c, s) {
    if (c.revealed) {
      return `<div class="bubble"><div class="who">${esc(s.other.name)}</div><div class="said">${esc(c.theirs)}</div></div>` +
        `<div class="bubble mine"><div class="who">You</div><div class="said">${esc(c.mine)}</div></div>`;
    }
    const key = `answer:${c.day}`;
    if (c.mine && !this._editing.has(c.day)) {
      return `<div class="bubble mine"><div class="who">You</div><div class="said">${esc(c.mine)}</div></div>` +
        `<div class="hint">${esc(s.other.name)} sees this once they have answered too. Until then you can change it.</div>` +
        `<div class="btns"><button class="btn" data-action="edit" data-day="${esc(c.day)}">Change my answer</button></div>`;
    }
    const draft = this._drafts[key] ?? (c.mine || "");
    return `<textarea data-field="${esc(key)}" maxlength="2000" placeholder="Your answer">${esc(draft)}</textarea>` +
      `<div class="hint">${c.partner_answered ? "Sending your answer unlocks both." : `${esc(s.other.name)} cannot see your answer until they have answered too.`}</div>` +
      `<div class="btns"><button class="btn primary" data-action="send" data-day="${esc(c.day)}" ${this._busy ? "disabled" : ""}>${c.mine ? "Save" : "Send answer"}</button>` +
      (c.mine ? `<button class="btn" data-action="cancel" data-day="${esc(c.day)}">Cancel</button>` : "") + `</div>`;
  }

  _addHtml() {
    if (!this._addOpen) {
      return `<div class="box"><button class="link" data-action="add-open">Add your own question</button>` +
        (this._added ? `<div class="note">Added. It will turn up one of these days.</div>` : "") + `</div>`;
    }
    return `<div class="box"><div class="label">Add your own question</div>` +
      `<input type="text" data-field="add" maxlength="300" placeholder="Something you would like you both to answer" value="${esc(this._drafts.add || "")}">` +
      `<div class="hint">It joins the mix and comes up on a random day in the coming weeks, looking like any other question. Nothing records who wrote it.</div>` +
      `<div class="btns"><button class="btn primary" data-action="add-send" ${this._busy ? "disabled" : ""}>Add to the mix</button>` +
      `<button class="btn" data-action="add-close">Cancel</button></div></div>`;
  }

  _earlierHtml(s) {
    const items = this._earlier();
    if (!items.length) return "";
    let html = `<div class="box"><div class="label">Earlier</div><div class="rows">`;
    for (const item of items) {
      const open = this._open.has(item.day);
      html += `<div class="row"><button class="rowhead" data-action="toggle" data-day="${esc(item.day)}">` +
        `<div class="rq"><div class="rdate">${esc(this._date(item.day))}</div><div class="rtext">${esc(item.question)}</div></div>` +
        `${this._rowChip(item, s)}<ha-icon icon="${open ? "mdi:chevron-up" : "mdi:chevron-down"}"></ha-icon></button>`;
      if (open) html += `<div class="rowbody">${this._bodyHtml(item, s)}</div>`;
      html += `</div>`;
    }
    html += `</div>`;
    if (s.has_more && !this._moreDone) html += `<div class="btns"><button class="link" data-action="more">Show older</button></div>`;
    return html + `</div>`;
  }

  _rowChip(item, s) {
    if (item.revealed) return `<span class="chip good">Both answered</span>`;
    if (item.mine) return `<span class="chip">Waiting for ${esc(s.other.name)}</span>`;
    if (item.partner_answered) return `<span class="chip turn">Your turn</span>`;
    return `<span class="chip">Open</span>`;
  }

  // -------------------------------------------------------------- events
  _onInput(ev) {
    const field = ev.target && ev.target.dataset ? ev.target.dataset.field : null;
    if (!field) return;
    const had = Boolean(this._drafts[field]);
    this._drafts[field] = ev.target.value;
    // The "Ask a different one" link hides once typing starts.
    if (had !== Boolean(ev.target.value) && field.startsWith("answer:")) this._render();
  }

  _onKey(ev) {
    const field = ev.target && ev.target.dataset ? ev.target.dataset.field : null;
    if (!field) return;
    if (field === "add" && ev.key === "Enter") {
      ev.preventDefault();
      this._run(() => this._addSend());
    } else if (field.startsWith("answer:") && ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
      ev.preventDefault();
      this._run(() => this._send(field.slice(7)));
    }
  }

  _onClick(ev) {
    const el = ev.target.closest("[data-action]");
    if (!el) return;
    const day = el.dataset.day;
    switch (el.dataset.action) {
      case "send":
        this._run(() => this._send(day));
        break;
      case "edit":
        this._editing.add(day);
        delete this._drafts[`answer:${day}`];
        this._render();
        break;
      case "cancel":
        this._editing.delete(day);
        delete this._drafts[`answer:${day}`];
        this._render();
        break;
      case "skip":
        this._run(() => this._hass.callWS({ type: "twofold/skip" }));
        break;
      case "toggle":
        if (this._open.has(day)) this._open.delete(day);
        else this._open.add(day);
        this._render();
        break;
      case "more":
        this._run(() => this._loadMore());
        break;
      case "add-open":
        this._addOpen = true;
        this._added = false;
        this._render();
        break;
      case "add-close":
        this._addOpen = false;
        delete this._drafts.add;
        this._render();
        break;
      case "add-send":
        this._run(() => this._addSend());
        break;
      default:
    }
  }

  async _run(work) {
    if (this._busy) return;
    this._busy = true;
    this._actionError = null;
    try {
      await work();
    } catch (err) {
      this._actionError = (err && err.message) || "That did not work";
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _send(day) {
    const key = `answer:${day}`;
    const field = this.shadowRoot.querySelector(`[data-field="${CSS.escape(key)}"]`);
    const text = (field ? field.value : this._drafts[key] || "").trim();
    if (!text) throw new Error("Write an answer first");
    await this._hass.callWS({ type: "twofold/answer", day, text });
    delete this._drafts[key];
    this._editing.delete(day);
    if (this._more.length) await this._reloadMore();
  }

  async _addSend() {
    const field = this.shadowRoot.querySelector('[data-field="add"]');
    const text = (field ? field.value : this._drafts.add || "").trim();
    if (!text) throw new Error("Write a question first");
    await this._hass.callWS({ type: "twofold/question/add", text });
    delete this._drafts.add;
    this._addOpen = false;
    this._added = true;
  }

  async _loadMore() {
    const items = this._earlier();
    const before = items.length ? items[items.length - 1].day : null;
    const res = await this._hass.callWS({ type: "twofold/history", before, limit: 20 });
    this._more = [...this._more, ...res.days];
    if (res.days.length < 20) this._moreDone = true;
  }

  async _reloadMore() {
    const base = this._snap.earlier || [];
    const before = base.length ? base[base.length - 1].day : null;
    const res = await this._hass.callWS({ type: "twofold/history", before, limit: Math.min(100, Math.max(20, this._more.length)) });
    this._more = res.days;
  }
}

if (!customElements.get("twofold-card")) {
  customElements.define("twofold-card", TwofoldCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "twofold-card",
    name: "Twofold",
    description: "A private daily question for two partners. Answers unlock once both have answered.",
    preview: false,
  });
  console.info(`%c TWOFOLD %c ${TWOFOLD_VERSION} `, "background:#c2185b;color:#fff;border-radius:3px 0 0 3px", "background:#444;color:#fff;border-radius:0 3px 3px 0");
}
