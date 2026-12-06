// The docs page (bin/docs): search everything, mark where you are, copy code.
// No libraries; the page is one file built from the live repo.
(() => {
  const main = document.querySelector("main");
  const box = document.getElementById("q");
  const hits = document.getElementById("hits");
  const results = document.getElementById("results");
  const toc = document.getElementById("toc");
  const top = document.getElementById("top");

  // ---- an index of every block (heading, paragraph, list item, table row, code) ----
  const blocks = [];
  let h1 = "", h2 = "";
  for (const el of main.querySelectorAll("h1, h2, h3, p, li, tr, pre")) {
    if (el.tagName === "LI" && el.querySelector("li")) continue; // its items are indexed themselves
    if (el.closest("pre") && el.tagName !== "PRE") continue;
    const text = el.textContent.replace(/\s+/g, " ").trim();
    if (!text) continue;
    if (el.tagName === "H1") { h1 = text; h2 = ""; }
    if (el.tagName === "H2") h2 = text;
    blocks.push({ el, text, low: text.toLowerCase(), crumb: [h1, h2].filter(Boolean).join(" › "),
                  head: /^H[1-3]$/.test(el.tagName) });
  }

  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const reEsc = (s) => s.replace(/[.*+?^{}()|[\]\\]/g, "\\$&");

  function snippet(text, words) {
    const low = text.toLowerCase();
    const at = Math.max(0, low.indexOf(words[0]) - 60);
    let s = (at > 0 ? "…" : "") + text.slice(at, at + 200) + (text.length > at + 200 ? "…" : "");
    s = esc(s);
    for (const w of words) s = s.replace(new RegExp(reEsc(esc(w)), "gi"), (m) => `<mark>${m}</mark>`);
    return s;
  }

  let found = [], pick = -1;
  function search() {
    const q = box.value.trim().toLowerCase();
    const words = q.split(/\s+/).filter(Boolean);
    results.innerHTML = "";
    pick = -1;
    if (!words.length) { found = []; hits.textContent = ""; toc.style.display = ""; return; }
    toc.style.display = "none";
    found = blocks
      .filter((b) => words.every((w) => b.low.includes(w) || b.crumb.toLowerCase().includes(w)) && words.some((w) => b.low.includes(w)))
      .map((b) => ({ b, score: (b.head ? 6 : 0) + (b.low.includes(q) ? 4 : 0) + (b.low.startsWith(words[0]) ? 2 : 0) - b.text.length / 400 }))
      .sort((x, y) => y.score - x.score)
      .slice(0, 60);
    hits.textContent = found.length ? `${found.length}${found.length === 60 ? "+" : ""} found · Enter goes to the first` : "nothing found";
    found.forEach(({ b }, i) => {
      const a = document.createElement("a");
      a.href = "#";
      a.innerHTML = `<span class="crumb">${esc(b.crumb)}</span>${snippet(b.text, words)}`;
      a.addEventListener("click", (e) => { e.preventDefault(); go(i); });
      results.appendChild(a);
    });
  }

  // ---- go to a result: scroll there, outline it, mark the words ----
  function unmark() {
    for (const m of main.querySelectorAll("mark")) m.replaceWith(...m.childNodes);
    main.normalize();
    for (const f of main.querySelectorAll(".flash")) f.classList.remove("flash");
  }
  function markIn(el, words) {
    const re = new RegExp(words.map(reEsc).join("|"), "gi");
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walk.nextNode()) nodes.push(walk.currentNode);
    for (const n of nodes) {
      if (!re.test(n.data)) continue;
      re.lastIndex = 0;
      const frag = document.createDocumentFragment();
      let last = 0;
      n.data.replace(re, (m, off) => {
        frag.append(n.data.slice(last, off));
        const mk = document.createElement("mark");
        mk.textContent = m;
        frag.append(mk);
        last = off + m.length;
      });
      frag.append(n.data.slice(last));
      n.replaceWith(frag);
    }
  }
  function go(i) {
    const r = found[i];
    if (!r) return;
    unmark();
    markIn(r.b.el, box.value.trim().toLowerCase().split(/\s+/).filter(Boolean));
    r.b.el.classList.add("flash");
    r.b.el.scrollIntoView({ block: "center" });
    [...results.children].forEach((a, j) => a.classList.toggle("on", j === i));
    pick = i;
  }

  box.addEventListener("input", search);
  box.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); go(pick < 0 ? 0 : pick); }
    else if (e.key === "ArrowDown") { e.preventDefault(); go(Math.min(pick + 1, found.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); go(Math.max(pick - 1, 0)); }
    else if (e.key === "Escape") { box.value = ""; search(); unmark(); box.blur(); }
  });
  document.addEventListener("keydown", (e) => {
    const typing = /INPUT|TEXTAREA/.test(document.activeElement.tagName);
    if (e.key === "/" && !typing) { e.preventDefault(); box.focus(); box.select(); }
  });

  // ---- where you are: the contents entry of the section on screen ----
  const links = new Map([...toc.querySelectorAll("a")].map((a) => [decodeURIComponent(a.hash.slice(1)), a]));
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const a = links.get(e.target.id);
      if (!a) continue;
      for (const l of toc.querySelectorAll("a.here")) l.classList.remove("here");
      a.classList.add("here");
      a.scrollIntoView({ block: "nearest" });
    }
  }, { rootMargin: "0px 0px -75% 0px" });
  for (const h of main.querySelectorAll("h1[id], h2[id]")) seen.observe(h);

  // ---- copy buttons on code ----
  for (const pre of main.querySelectorAll("pre")) {
    const b = document.createElement("button");
    b.className = "copy";
    b.textContent = "copy";
    b.addEventListener("click", () => {
      navigator.clipboard.writeText(pre.innerText.replace(/copy$/, "").trim()).then(() => {
        b.textContent = "copied";
        setTimeout(() => (b.textContent = "copy"), 1200);
      });
    });
    pre.appendChild(b);
  }

  // ---- `docs search <words>` opens the page with them searched ----
  const asked = new URLSearchParams(location.search).get("q");
  if (asked) { box.value = asked; search(); }

  // ---- back to the top ----
  addEventListener("scroll", () => (top.style.display = scrollY > 800 ? "block" : "none"));
  top.addEventListener("click", () => scrollTo({ top: 0 }));
})();
