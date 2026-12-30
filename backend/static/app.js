const $ = (id) => document.getElementById(id);
const GUIDES = [
  ["Incoterms basics", "What is the difference between FOB and CIF?"],
  ["Customs holds playbook", "My shipment is on customs hold, what do I do first?"],
  ["Import documents checklist", "What documents do I need to import garments?"],
  ["HS classification", "How do I classify a cotton T-shirt?"],
];
const PRODUCTS = [
  ["Clothing", "Plain cotton T-shirt, round neck"],
  ["Bags", "Women's leather handbag"],
  ["Food", "Basmati rice"],
  ["Electronics", "Laptop"],
];
const MODES = {
  ask: { label: "Your question", hint: "For example: my shipment is on customs hold, what do I do first?", go: "Ask",
    from: "Answers come only from these four guides", pick: "Pick a question to try one", items: GUIDES },
  code: { label: "Describe the product", hint: "For example: men's shirt, 100% cotton, woven", go: "Find code",
    from: "Codes come only from each country's official list", pick: "Pick a product to try one", items: PRODUCTS },
};
let latest = 0;
let question = "";

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const mode = () => document.querySelector("[name=mode]:checked").value;
// "HS code for a cotton T-shirt" typed as a question goes to the code finder.
const COUNTRIES = {
  UK: { name: "UK", list: "the official UK tariff", local: "The last four are for the UK." },
  India: { name: "India", list: "India's official ITC(HS) list", local: "The last two are for India." },
};
const namedCountry = (text) => (/\bindian?\b|\bitc\b/i.test(text) ? "India" : /\b(uk|britain|united kingdom|england)\b/i.test(text) ? "UK" : null);
const wantsCode = (text) => /\b(hsn?|hts|commodity|tariff|customs)\s*cod\w*\s+(for|of)\b/i.test(text);
const start = (text) => (mode() === "code" || wantsCode(text) ? find(text) : ask(text));

function show(view) {
  if (view !== "start" && !$("start").hidden) history.pushState({ answer: true }, "");
  for (const id of ["start", "result", "finder"]) $(id).hidden = id !== view;
  $("notice").hidden = view !== "start";
  $("new").hidden = view === "start";
  $("new").textContent = view === "finder" ? "New search" : "New question";
  scrollTo(0, 0);
}

function drawStart() {
  const m = MODES[mode()];
  $("q-label").textContent = m.label;
  $("country-row").hidden = mode() !== "code";
  $("q").placeholder = m.hint;
  $("go").textContent = m.go;
  $("from").textContent = m.from;
  $("pick").textContent = m.pick;
  $("guides").replaceChildren(...m.items.map(([name, text]) => {
    const button = el("button", { type: "button", textContent: text });
    button.addEventListener("click", () => start(text));
    return el("div", {}, el("strong", { textContent: name }), button);
  }));
}

async function post(path, body) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await response.json();
  if (!response.ok) throw new Error(data.answer || "Something went wrong. Please try again.");
  return data;
}
const problem = (error) => (error instanceof TypeError || error instanceof SyntaxError
  ? "Could not reach TradeFlow. Check your connection and try again." : error.message);

function reset(message) {
  $("asked").textContent = question;
  $("summary").textContent = message;
  $("points").replaceChildren();
  $("cards").replaceChildren();
  $("sources").hidden = $("legal").hidden = $("retry").hidden = true;
  $("result").classList.add("alone");
}

async function ask(text) {
  question = text.trim();
  if (!question) return;
  const mine = ++latest;
  reset("Searching the guides...");
  show("result");
  $("asked").focus({ preventScroll: true });
  const slow = setTimeout(() => { if (mine === latest) $("summary").textContent = "Still working. The first question after a quiet spell takes a little longer."; }, 7000);
  try {
    const data = await post("/chat", { question });
    if (mine !== latest) return; // a newer question, or back to the start
    render(data);
  } catch (error) {
    if (mine !== latest) return;
    $("summary").textContent = problem(error);
    $("retry").hidden = false;
  } finally {
    clearTimeout(slow);
  }
}

function render(data) {
  $("summary").textContent = data.summary;
  $("legal").hidden = false;
  const cards = new Map(data.sources.map((s) => [s.n, card(s)]));
  const select = (point, button, move) => {
    for (const other of $("points").querySelectorAll("button")) other.setAttribute("aria-pressed", String(other === button));
    for (const [n, c] of cards) c.node.classList.toggle("on", n === point.source);
    const chosen = cards.get(point.source);
    chosen.quote(point.quote);
    if (move) chosen.node.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };
  const linked = [];
  $("points").replaceChildren(...data.points.map((p) => {
    const item = el("li", {}, el("div", {}, el("strong", { textContent: p.head }), p.text));
    if (cards.has(p.source)) {
      const button = el("button", { type: "button", textContent: p.source, ariaLabel: `Show source ${p.source} for ${p.head}` });
      button.addEventListener("click", () => select(p, button, true));
      item.append(button);
      linked.push([p, button]);
    }
    return item;
  }));
  // Until a point is chosen, each passage shows the first quote taken from it.
  for (const [p] of [...linked].reverse()) if (p.quote) cards.get(p.source).quote(p.quote);
  $("cards").replaceChildren(...[...cards.values()].map((c) => c.node));
  const times = data.rewrites === 1 ? "once more" : `${data.rewrites} more times`;
  $("evidence").textContent = !data.enough_evidence ? "The guides may not cover this question fully."
    : data.rewrites ? `Found enough evidence after searching ${times}.` : "Found enough evidence on the first search.";
  $("sources").hidden = !cards.size;
  $("result").classList.toggle("alone", !cards.size);
  if (linked.length) select(...linked[0], false);
}

function card({ n, name, text }) {
  const body = el("p");
  const toggle = el("button", { type: "button" });
  let quote = "", full = false;
  const draw = () => {
    const at = quote ? text.indexOf(quote) : -1;
    const from = Math.max(at, 0), to = at < 0 ? 0 : at + quote.length;
    // Short view: the quote with a little of what follows, cut at a word.
    let end = Math.min(text.length, to + (at < 0 ? 260 : 120));
    if (end < text.length) end = Math.max(to, text.lastIndexOf(" ", end));
    const before = full ? text.slice(0, from) : from ? "... " : "";
    const after = full ? text.slice(to) : text.slice(to, end) + (end < text.length ? " ..." : "");
    body.replaceChildren(before, el("mark", { textContent: text.slice(from, to) }), after);
    toggle.textContent = full ? "Show less" : "Read the full passage";
    toggle.setAttribute("aria-expanded", String(full));
    toggle.hidden = !full && !from && end === text.length;
  };
  toggle.addEventListener("click", () => { full = !full; draw(); });
  draw();
  return { node: el("div", { className: "card" }, el("h3", {}, el("b", { textContent: n }), name), body, toggle),
    quote: (q) => { quote = q; draw(); } };
}

/* Product code finder */
let country = "UK";
let product = "";
let answers = [];

function find(text) {
  if (!text.trim()) return;
  product = text.trim();
  answers = [];
  // A country named in the text wins over the menu, except in phrases like "made in India".
  country = (!/\b(from|made in|origin)\b/i.test(text) && namedCountry(text)) || $("country").value;
  search();
}

async function search() {
  const mine = ++latest;
  $("f-kind").textContent = `${COUNTRIES[country].name} customs code for`;
  $("product").textContent = product;
  $("known").replaceChildren(...answers.map((a) => el("li", {}, `${a.question} `, el("b", { textContent: a.answer }))));
  $("codes").replaceChildren();
  $("question").hidden = $("f-retry").hidden = $("other").hidden = true;
  $("f-status").textContent = `Checking ${COUNTRIES[country].list}...`;
  show("finder");
  $("product").focus({ preventScroll: true });
  try {
    const data = await post("/hs-code", { product, country, answers });
    if (mine === latest) drawFound(data);
  } catch (error) {
    if (mine !== latest) return;
    $("f-status").textContent = problem(error);
    $("f-retry").hidden = false;
  }
}

function drawFound(data) {
  $("f-status").textContent = {
    match: "", question: "One detail changes the code.",
    closest: "I could not settle on one code. These are the closest. Ask your customs broker which one applies.",
    same_wording: "The official list describes these codes in the same words, so I can't tell them apart. Ask your customs broker which one applies.",
    none: "I could not find a code for this. Try naming the product, what it is made of and what it is used for.",
  }[data.status];
  if (data.status === "question") {
    const reply = (answer) => { answers.push({ question: data.question, answer }); search(); };
    $("f-question").textContent = data.question;
    $("options").replaceChildren(...[...data.options, "Not sure"].map((text) => {
      const button = el("button", { type: "button", className: "plain", textContent: text });
      button.addEventListener("click", () => reply(text));
      return button;
    }));
    $("own").value = "";
    $("question").onsubmit = (event) => { event.preventDefault(); if ($("own").value.trim()) reply($("own").value.trim()); };
    $("question").hidden = false;
    $("f-question").focus({ preventScroll: true });
  }
  $("codes").replaceChildren(...(data.status === "match" ? [data] : data.codes || []).map((found) => codeCard(found, data)));
  const next = country === "UK" ? "India" : "UK";
  $("other").textContent = `Find the ${next} code for this product`;
  $("other").onclick = () => { country = next; $("country").value = next; answers = []; search(); };
  $("other").hidden = data.status === "question";
}

function codeCard(found, data) {
  const { code } = found, spaced = [code.slice(0, 4), code.slice(4, 6), code.slice(6, 8), code.slice(8)].filter(Boolean);
  const india = data.country === "India";
  const copy = el("button", { type: "button", className: "plain", textContent: "Copy code" });
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(code); copy.textContent = "Copied"; }
    catch { copy.textContent = "Could not copy"; }
    setTimeout(() => { copy.textContent = "Copy code"; }, 2000);
  });
  const path = el("ol", {}, ...found.path.map((text, level) => {
    const line = el("li", { textContent: text });
    line.style.setProperty("--level", level);
    return line;
  }));
  const block = (title, ...content) => el("div", {}, el("h3", { textContent: title }), ...content);
  return el("section", { className: "code", ariaLabel: `Code ${code}` },
    el("div", { className: "top" },
      el("div", { className: "number" }, el("mark", { textContent: spaced.slice(0, 2).join(" ") }), ` ${spaced.slice(2).join(" ")}`), copy),
    el("p", { className: "small", textContent: `The highlighted six digits are the international HS code. ${COUNTRIES[data.country].local}` }),
    ...(found.why ? [block("Why this code", el("p", { textContent: found.why }))] : []),
    ...(found.assumed ? [Object.assign(block("Check this is true", el("p", { textContent: found.assumed })), { className: "check" })] : []),
    block("Official wording", path),
    ...(found.duty ? [block("Standard UK duty", el("p", { textContent: `${found.duty}. It may be lower under a trade agreement.` }))] : []),
    ...(india ? [el("p", { className: "small", textContent: `From the DGFT list saved on ${new Date(`${data.list_date}T00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}. Duty is not shown here. Check it on ICEGATE or with your broker.` })] : []),
    el("a", { href: india ? "https://www.dgft.gov.in/CP/?opt=itchs-import-export" : found.url, target: "_blank", rel: "noopener",
      textContent: india ? "Search this code on the DGFT website" : "See this code on GOV.UK" }),
    el("p", { className: "small", textContent: "This is a suggestion. Confirm the code with your customs broker before you declare it." }));
}

$("f-retry").addEventListener("click", () => search());
for (const input of document.querySelectorAll("[name=mode]")) input.addEventListener("change", drawStart);
drawStart();
$("ask").addEventListener("submit", (event) => { event.preventDefault(); start($("q").value); });
$("q").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("ask").requestSubmit(); }
});
$("again").addEventListener("submit", (event) => { event.preventDefault(); const text = $("next").value; $("next").value = ""; if (wantsCode(text)) find(text); else ask(text); });
$("retry").addEventListener("click", () => ask(question));
$("new").addEventListener("click", () => history.back());
addEventListener("popstate", () => { latest++; $("q").value = ""; show("start"); $("q").focus({ preventScroll: true }); });
