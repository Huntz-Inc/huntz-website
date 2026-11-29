/* Home page behaviour (build/home.js, inlined by build/assemble.py).
   A vanilla port of the Claude Design Component class. The page markup is
   rendered at build time (build/prerender.py), so this only wires events and
   runs the motion: no React, no dc-runtime. */
(function () {
  'use strict';
  var rootEl = document.getElementById('top');
  if (!rootEl) return;

  class Home {
    // Defaults from the design export's data-props (Motion section).
    props = { marqueeSpeed: 200, phoneTilt: true };
    root = rootEl;
  faqOpen = 0;
  toggleFaq(i) {
    const open = this.faqOpen === i ? -1 : i;
    this.faqOpen = open;
    for (let j = 0; j < 5; j++) {
      const ar = this.$('faq-ar-' + j), an = this.$('faq-an-' + j);
      if (ar) ar.style.transform = open === j ? 'rotate(90deg)' : 'rotate(0deg)';
      if (an) an.style.gridTemplateRows = open === j ? '1fr' : '0fr';
    }
  }
  $(id) { return this.root ? this.root.querySelector('#' + id) : null; }
  $$(s) { return this.root ? Array.from(this.root.querySelectorAll(s)) : []; }
  componentDidMount() {
    this.reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.boost = 0; this.lastY = scrollY; this.tickX = 0;
    this.cRX = 0; this.cRY = 0; this.tRX = 0; this.tRY = 0; this.lastP = -1;
    requestAnimationFrame(() => this.setup());
  }
  componentWillUnmount() {
    cancelAnimationFrame(this.raf);
    if (this.onResize) removeEventListener('resize', this.onResize);
    if (this.onScrollFn) removeEventListener('scroll', this.onScrollFn);
  }
  setup() {
    const need = () => this.root && this.root.querySelector('#tick-track') && this.root.querySelector('#hz-phone') && this.root.querySelector('#tick2-track');
    if (!need()) { this.setupTries = (this.setupTries || 0) + 1; if (this.setupTries < 600) requestAnimationFrame(() => this.setup()); return; }
    const $ = id => this.$(id);
    this.pulseEls = this.$$('[data-pulse]').map(el => ({ el: el, stroke: el.querySelector('[data-pstroke]'), i: Array.prototype.indexOf.call(el.parentElement.children, el) }));
    this.pulseStep = -1;
    this.progEls = this.$$('[data-prog]');
    this.progFilled = -1;
    this.finSec = document.getElementById('cta');
    this.finWords = this.$$('[data-fw]');
    this.finCells = this.$$('[data-fin]').map(el => ({ el: el, stroke: el.querySelector('[data-finstroke]'), i: +el.dataset.i }));
    this.finBits = [$('fin-eyebrow'), $('fin-sub'), $('fin-form')].filter(Boolean);
    this.finGlow = $('fin-glow');
    this.finMark = $('fin-mark');
    this.finPlayed = false;
    if (this.reduced) this.playFinale(true);
    else setTimeout(() => this.playFinale(true), 6000);
    this.wipeEl = null;
    const wipe = this.$$('[data-wipe]')[0];
    if (wipe && !this.reduced) {
      wipe.style.clipPath = 'inset(0 50% 0 50%)';
      this.wipeEl = wipe;
      setTimeout(() => this.openWipe(), 6000);
    }
    const rail = $('ch-rail');
    if (rail) { rail.addEventListener('scroll', () => { clearTimeout(this._rt); this._rt = setTimeout(this.railState, 90); }, { passive: true }); this.railState(); }
    this.glow = $('hz-glow'); this.lit = $('hz-lit');
    if (!this.reduced && matchMedia('(pointer:fine)').matches) {
      this.gx = innerWidth / 2; this.gy = innerHeight / 2; this.tgx = this.gx; this.tgy = this.gy;
      addEventListener('pointermove', e => {
        this.tgx = e.clientX; this.tgy = e.clientY;
        if (!this.glowOn) { this.glowOn = true; if (this.glow) this.glow.style.opacity = '1'; if (this.lit) this.lit.style.opacity = '1'; }
      }, { passive: true });
      addEventListener('pointerleave', () => { this.glowOn = false; if (this.glow) this.glow.style.opacity = '0'; if (this.lit) this.lit.style.opacity = '0'; });
    }
    this.ticker = $('tick-track'); this.ticker2 = $('tick2-track'); this.tick2X = -1; this.phone = $('hz-phone');
    this.measure();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => this.measure());
    addEventListener('resize', this.onResize = () => this.measure());
    const hero = $('hz-hero'); this.fine = matchMedia('(pointer:fine)').matches;
    if (hero && this.fine && (true) && !this.reduced) {
      hero.addEventListener('mousemove', e => {
        const r = hero.getBoundingClientRect();
        this.tRY = ((e.clientX - r.left) / r.width - .5) * 14;
        this.tRX = -(((e.clientY - r.top) / r.height) - .5) * 10;
      });
      hero.addEventListener('mouseleave', () => { this.tRX = 0; this.tRY = 0; });
    }
    const cards = this.$$('[data-card]');
    if (this.reduced) { cards.forEach(c => { c.style.opacity = 1; c.style.transform = 'none'; }); }
    else if (cards.length) {
      const grid = cards[0].parentElement;
      const io = new IntersectionObserver(es => {
        if (es.some(e => e.isIntersecting)) {
          cards.forEach((c, i) => {
            c.style.transition = 'transform .8s cubic-bezier(.22,1.35,.36,1) ' + (i * 90) + 'ms, opacity .55s ease ' + (i * 90) + 'ms';
            c.style.transform = 'none'; c.style.opacity = '1';
          });
          io.disconnect();
        }
      }, { threshold: .2 });
      io.observe(grid);
    }
    const nums = this.$$('[data-target]'); const statsEl = $('stats');
    const don1 = $('don-1'), don2 = $('don-2');
    const setNums = t => {
      nums.forEach(el => {
        const v = (+el.dataset.target) * t; const f = el.dataset.format;
        el.textContent = f === 'money' ? '$' + Math.round(v).toLocaleString('en-US') : f === 'pct' ? Math.round(v) + '%' : f === 'plus' ? Math.round(v).toLocaleString('en-US') + '+' : Math.round(v).toLocaleString('en-US');
      });
      if (don1) don1.setAttribute('stroke-dasharray', (407.1 * t) + ' 502.7');
      if (don2) { don2.setAttribute('stroke-dasharray', (95.5 * t) + ' 502.7'); don2.setAttribute('stroke-dashoffset', String(-407.1 * t)); }
    };
    if (this.reduced) { setNums(1); }
    else if (statsEl) {
      const io2 = new IntersectionObserver(es => {
        if (es.some(e => e.isIntersecting)) {
          io2.disconnect();
          const t0 = performance.now();
          const step = now => { const t = Math.min(1, (now - t0) / 1700); setNums(1 - Math.pow(1 - t, 3)); if (t < 1) requestAnimationFrame(step); };
          requestAnimationFrame(step);
        }
      }, { threshold: .3 });
      io2.observe(statsEl);
    }
    if (this.reduced) return;
    cancelAnimationFrame(this.raf);
    this.raf = requestAnimationFrame(t => this.loop(t));
  }
  measure() {
    if (this.ticker) { const k = this.ticker.children; if (k.length > 1) this.tickHalf = k[k.length / 2].offsetLeft - k[0].offsetLeft; }
    if (this.ticker2) { const k = this.ticker2.children; if (k.length > 1) this.tick2Half = k[k.length / 2].offsetLeft - k[0].offsetLeft; }
  }
  loop(now) {
    const dt = Math.min(.05, (now - (this.prev || now)) / 1000); this.prev = now;
    const vel = Math.abs(scrollY - this.lastY); this.lastY = scrollY;
    this.boost += (Math.min(vel * .09, 3) - this.boost) * .09;
    if (!this.ticker || !this.ticker.isConnected) { this.ticker = this.$('tick-track'); this.tickHalf = 0; this.measure(); }
    if (!this.phone || !this.phone.isConnected) this.phone = this.$('hz-phone');
    if (this.ticker && this.tickHalf) {
      this.tickX -= (this.props.marqueeSpeed) * (1 + this.boost) * dt;
      if (-this.tickX >= this.tickHalf) this.tickX += this.tickHalf;
      this.ticker.style.transform = 'translate3d(' + this.tickX + 'px,0,0)';
    }
    if (this.ticker2 && this.tick2Half) {
      this.tick2X += (this.props.marqueeSpeed) * (1 + this.boost) * dt;
      if (this.tick2X >= 0) this.tick2X -= this.tick2Half;
      this.ticker2.style.transform = 'translate3d(' + this.tick2X + 'px,0,0)';
    }
    if (this.glow && this.glowOn) {
      this.gx += (this.tgx - this.gx) * .12; this.gy += (this.tgy - this.gy) * .12;
      this.glow.style.transform = 'translate3d(' + this.gx.toFixed(1) + 'px,' + this.gy.toFixed(1) + 'px,0)';
      if (this.lit) {
        const m = 'radial-gradient(circle 210px at ' + this.gx.toFixed(1) + 'px ' + this.gy.toFixed(1) + 'px, rgba(0,0,0,.9) 0%, rgba(0,0,0,.35) 46%, rgba(0,0,0,0) 72%)';
        this.lit.style.maskImage = m; this.lit.style.webkitMaskImage = m;
      }
    }
    if (this.phone) {
      this.cRX += (this.tRX - this.cRX) * .075; this.cRY += (this.tRY - this.cRY) * .075;
      const par = this.fine ? 0 : Math.max(-36, Math.min(36, scrollY * -.06));
      this.phone.style.transform = 'perspective(1100px) rotateX(' + this.cRX + 'deg) rotateY(' + this.cRY + 'deg) translateY(' + par + 'px)';
    }
    if (this.finSec) {
      const r = this.finSec.getBoundingClientRect();
      if (!this.finPlayed && r.top < innerHeight * .72) this.playFinale(false);
      if (this.finMark && r.top < innerHeight && r.bottom > 0) {
        const t = 1 - (r.top + r.height / 2) / innerHeight;
        this.finMark.style.transform = 'translateY(' + (t * -30).toFixed(2) + 'px)';
      }
    }
    if (this.wipeEl) {
      const r = this.wipeEl.getBoundingClientRect();
      if (r.top < innerHeight * .85) this.openWipe();
    }
    if (this.pulseEls && this.pulseEls.length) {
      const step = Math.floor(now / 560) % 9;
      if (step !== this.pulseStep) {
        this.pulseStep = step;
        this.pulseEls.forEach(o => {
          const on = o.i < step;
          const col = o.el.dataset.pulse === 'clay' ? '#C24E1F' : '#4F6A45';
          o.el.style.background = on ? col : 'transparent';
          o.el.style.borderColor = on ? col : 'rgba(22,19,14,.2)';
          if (o.stroke) o.stroke.style.background = on ? '#F3EFE7' : 'rgba(22,19,14,.15)';
        });
      }
    }
    this.raf = requestAnimationFrame(t => this.loop(t));
  }
  playFinale(instant) {
    if (this.finPlayed) return;
    this.finPlayed = true;
    const ease = 'cubic-bezier(.16,1.1,.3,1)';
    (this.finWords || []).forEach((w, k) => {
      w.style.transition = 'opacity .8s ease ' + (instant ? 0 : k * .11) + 's, transform .95s ' + ease + ' ' + (instant ? 0 : k * .11) + 's';
      w.style.opacity = 1; w.style.transform = 'translateY(0) rotate(0deg)';
    });
    (this.finBits || []).forEach((b, k) => {
      const d = instant ? 0 : .5 + k * .16;
      b.style.transition = 'opacity .7s ease ' + d + 's, transform .8s ' + ease + ' ' + d + 's';
      b.style.opacity = 1; b.style.transform = 'translateY(0)';
    });
    if (this.finGlow) {
      this.finGlow.style.transition = 'opacity 1.6s ease .25s, transform 2.6s cubic-bezier(.2,.8,.2,1) .25s';
      this.finGlow.style.opacity = 1;
      this.finGlow.style.transform = 'translate(-50%,-50%) scale(1)';
    }
    (this.finCells || []).forEach(o => {
      const d = instant ? 0 : .35 + o.i * .035;
      const clay = o.i === 11;
      const c = clay ? '#C24E1F' : '#4F6A45';
      o.el.style.transition = 'background .45s ease ' + d + 's, border-color .45s ease ' + d + 's, transform .5s cubic-bezier(.2,1.5,.4,1) ' + d + 's';
      o.el.style.background = c; o.el.style.borderColor = c;
      o.el.style.transform = 'scaleY(1.12)';
    });
  }
  openWipe() {
    const el = this.wipeEl;
    if (!el) return;
    this.wipeEl = null;
    el.style.transition = 'clip-path 2.4s cubic-bezier(.65,0,.18,1)';
    el.style.clipPath = 'inset(0 0 0 0)';
  }
  railState = () => {
    const rail = this.$('ch-rail'), prev = this.$('ch-prev'), next = this.$('ch-next');
    if (!rail || !prev) return;
    const max = rail.scrollWidth - rail.clientWidth;
    const back = rail.scrollLeft > 8;
    prev.style.opacity = back ? '1' : '0';
    prev.style.pointerEvents = back ? 'auto' : 'none';
    if (next) { const end = rail.scrollLeft >= max - 8; next.style.opacity = end ? '.35' : '1'; next.style.pointerEvents = end ? 'none' : 'auto'; }
  };
  scrollRail = (dir) => {
    const rail = this.$('ch-rail');
    if (!rail) return;
    const card = rail.firstElementChild;
    const step = card ? card.offsetWidth + 18 : rail.clientWidth / 3;
    rail.scrollBy({ left: dir * step, behavior: 'smooth' });
    setTimeout(this.railState, 420);
  };
  // Waitlist backend: the Loops newsletter-form endpoint (JSON replies, CORS
  // enabled for browser POSTs).
  WAITLIST_ENDPOINT = 'https://app.loops.so/api/newsletter-form/cmwilpplp044x0jylopv2w9nf';
  // Client-side bot trap: a generic honeypot name, never sent to the endpoint.
  WAITLIST_HONEYPOT = 'b_b7144d02c740628b3280ff55f_3ee28a30af';
  emailOk(v) { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v); }
  // The Android notify form has three build-time states (data-hz="idle" the
  // form, "err" its message, "sub" the confirmation); this shows and hides them.
  setForm(s) {
    const form = this.root.querySelector('form[data-hz-form]');
    if (!form) return;
    const btn = form.querySelector('button[type="submit"]');
    const err = this.root.querySelector('[data-hz="err"]');
    const idle = this.root.querySelector('[data-hz="idle"]');
    const sub = this.root.querySelector('[data-hz="sub"]');
    if (s.busy !== undefined && btn) { btn.disabled = s.busy; btn.textContent = s.busy ? 'JOINING\u2026' : 'NOTIFY ME'; }
    if (s.err !== undefined && err) { err.textContent = s.err; err.hidden = !s.err; }
    if (s.sub) { if (idle) idle.hidden = true; if (sub) sub.hidden = false; }
  }
  submit(e) {
    e.preventDefault();
    const i = e.target.querySelector('input[type="email"]');
    const v = i ? i.value.trim() : '';
    if (!this.emailOk(v)) { this.setForm({ err: "That email doesn't look right. Check it and try again." }); return; }
    if (!this.WAITLIST_ENDPOINT) { this.setForm({ sub: true, err: '' }); return; }
    this.setForm({ busy: true, err: '' });
    const FALLBACK = "Couldn't join right now. Try again, or email team@huntz.ai.";
    const RATE = "Too many tries. Give it a minute and try again.";
    const done = (ok, msg) => this.setForm(ok ? { sub: true, busy: false } : { busy: false, err: msg || FALLBACK });
    // Honeypot: a bot that fills the hidden trap field gets a fake success and no request.
    const trap = e.target.querySelector('input[name="' + this.WAITLIST_HONEYPOT + '"]');
    if (trap && trap.value) { done(true); return; }
    fetch(this.WAITLIST_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'email=' + encodeURIComponent(v) + '&userGroup=android-notify&source=website'
    }).then(r => {
      if (r.status === 429) { done(false, RATE); return null; }
      return r.json().catch(() => ({})).then(j => {
        // "Email already on list" is a success from the visitor's point of view.
        if ((r.ok && j && j.success === true) || (j && /already/i.test(String(j.message || '')))) done(true);
        else done(false);
      });
    }).catch(() => done(false));
  }
  // Event wiring: delegated, so it does not depend on what the markup nests.
  wire() {
    this.root.addEventListener('click', e => {
      const t = e.target.closest && e.target.closest('[data-faq-toggle]');
      if (t) this.toggleFaq(+t.getAttribute('data-faq-toggle'));
    });
    this.root.addEventListener('keydown', e => {
      const t = e.target.closest && e.target.closest('[data-faq-key]');
      if (t && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); this.toggleFaq(+t.getAttribute('data-faq-key')); }
    });
    this.root.addEventListener('submit', e => {
      if (e.target.matches && e.target.matches('form[data-hz-form]')) this.submit(e);
    });
    const prev = this.$('ch-prev'), next = this.$('ch-next');
    if (prev) prev.addEventListener('click', () => this.scrollRail(-1));
    if (next) next.addEventListener('click', () => this.scrollRail(1));
  }
  }

  var home = new Home();
  home.wire();
  home.componentDidMount();
})();
