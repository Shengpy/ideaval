"""Render landing-page copy (JSON from stage 3) into a self-contained HTML page
with waitlist form, fake-door pricing and event tracking."""

from __future__ import annotations

import json
import re
from html import escape as e

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_LANG = re.compile(r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})?$")

# Fixed page labels. Stage 3 asks Claude for these in the target language;
# these Vietnamese defaults fill any key an older/hand-edited copy file lacks.
DEFAULT_UI = {
    "pains_title": "Nghe quen không?",
    "benefits_title": "Bạn nhận được gì",
    "steps_title": "Cách hoạt động",
    "pricing_title": "Bảng giá",
    "pricing_note": "Đăng ký sớm để giữ giá này khi ra mắt.",
    "faq_title": "Câu hỏi thường gặp",
    "email_placeholder": "email@cua-ban.com",
    "hero_note": "Không spam. Chỉ báo khi sản phẩm sẵn sàng.",
    "reserve_title": "Giữ chỗ gói",
    "reserve_note": "Để lại email, bạn sẽ là người đầu tiên được dùng với giá này.",
    "reserve_button": "Giữ chỗ",
    "survey_submit": "Gửi",
    "thanks_title": "Cảm ơn bạn!",
    "close": "Đóng",
    "consent": "Tôi đồng ý nhận email thông báo về sản phẩm này.",
    "privacy_note": "Email chỉ dùng để báo tin ra mắt, không chia sẻ cho bên thứ ba. Muốn xoá dữ liệu, liên hệ:",
}


def render(copy: dict, project: str, endpoint: str = "", contact: str = "") -> str:
    ui = {**DEFAULT_UI, **(copy.get("ui") or {})}
    accent = copy.get("accent_color", "")
    if not _HEX.match(accent or ""):
        accent = "#2f5bea"
    lang = copy.get("lang_code", "vi")
    if not _LANG.match(lang or ""):
        lang = "vi"

    pains = "".join(f"<li>{e(p)}</li>" for p in copy["pains"])
    benefits = "".join(
        f'<div class="card"><h3>{e(b["title"])}</h3><p>{e(b["description"])}</p></div>'
        for b in copy["benefits"]
    )
    steps = "".join(f"<li><span>{i}</span><p>{e(s)}</p></li>" for i, s in enumerate(copy["steps"], 1))
    tiers = "".join(
        f'<div class="tier{" hl" if t["highlighted"] else ""}">'
        f'<h3>{e(t["name"])}</h3>'
        f'<div class="price">{e(t["price"])}<small>{e(t["period"])}</small></div>'
        f'<ul>{"".join(f"<li>{e(x)}</li>" for x in t["features"])}</ul>'
        f'<button class="btn{"" if t["highlighted"] else " ghost"}" data-tier="{e(t["name"])}">'
        f'{e(copy["cta_text"])}</button></div>'
        for t in copy["pricing"]
    )
    faq = "".join(f"<details><summary>{e(f['q'])}</summary><p>{e(f['a'])}</p></details>" for f in copy["faq"])
    options = "".join(
        f'<label class="opt"><input type="radio" name="answer" value="{e(o)}"> {e(o)}</label>'
        for o in copy["survey_options"]
    )
    contact_html = f' <a href="mailto:{e(contact)}">{e(contact)}</a>' if contact else ""
    privacy = f'<p class="privacy">{e(ui["privacy_note"])}{contact_html}</p>'

    def signup_form(source: str, button: str) -> str:
        return (
            f'<form class="signup" data-source="{source}">'
            f'<input type="email" name="email" required placeholder="{e(ui["email_placeholder"])}" autocomplete="email">'
            f'<input type="text" name="website" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true">'
            f'<button class="btn" type="submit">{e(button)}</button>'
            f'<label class="consent"><input type="checkbox" name="consent" required> {e(ui["consent"])}</label>'
            f"</form>"
        )

    variants = [{"headline": copy["headline"], "subheadline": copy["subheadline"]}] + [
        {"headline": v["headline"], "subheadline": v["subheadline"]} for v in copy.get("headline_variants") or []
    ]
    config = json.dumps({"endpoint": endpoint.rstrip("/"), "project": project, "variants": variants},
                        ensure_ascii=False).replace("<", "\\u003c")  # can't break out of <script>

    return f"""<!doctype html>
<html lang="{e(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(copy["product_name"])}</title>
<meta name="description" content="{e(copy["meta_description"])}">
<meta property="og:title" content="{e(copy["headline"])}">
<meta property="og:description" content="{e(copy["meta_description"])}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' fill='%23{accent[1:]}'/></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>
:root {{
  --accent: {accent}; --bg: #fbfaf8; --surface: #ffffff; --text: #17171c; --muted: #5d5d6b;
  --line: #e7e5e0; --soft: color-mix(in srgb, var(--accent) 9%, var(--bg));
}}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg: #111216; --surface: #1a1b21; --text: #f1f0ec; --muted: #a3a3b0; --line: #2b2c34;
          --soft: color-mix(in srgb, var(--accent) 16%, var(--bg)); }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: "Be Vietnam Pro", system-ui, sans-serif; background: var(--bg);
       color: var(--text); line-height: 1.6; font-size: 17px; }}
a {{ color: var(--accent); }}
.wrap {{ max-width: 1040px; margin: 0 auto; padding: 0 20px; }}
nav {{ display: flex; justify-content: space-between; align-items: center; padding: 18px 0; }}
nav b {{ font-weight: 800; letter-spacing: -.01em; }}
nav .btn {{ white-space: nowrap; padding: 10px 16px; font-size: .9rem; }}
.hero {{ padding: 64px 20px 72px; text-align: center; }}
h1 {{ font-size: clamp(2rem, 5vw, 3.4rem); line-height: 1.12; letter-spacing: -.025em; margin: 0 auto 18px;
     max-width: 820px; font-weight: 800; text-wrap: balance; }}
.sub {{ font-size: 1.15rem; color: var(--muted); max-width: 640px; margin: 0 auto 32px; text-wrap: pretty; }}
form.signup {{ display: flex; gap: 8px; max-width: 480px; margin: 0 auto; flex-wrap: wrap; }}
input[type=email] {{ flex: 1 1 220px; padding: 14px 16px; border-radius: 10px; border: 1px solid var(--line);
                    background: var(--surface); color: var(--text); font: inherit; }}
.hp {{ position: absolute; left: -9999px; width: 1px; height: 1px; opacity: 0; }}
.consent {{ flex-basis: 100%; display: flex; gap: 8px; align-items: flex-start; text-align: left;
           font-size: .85rem; color: var(--muted); cursor: pointer; }}
.consent input {{ margin-top: 4px; accent-color: var(--accent); }}
.privacy {{ font-size: .8rem; color: var(--muted); margin: 10px auto 0; max-width: 480px; }}
.btn {{ display: inline-block; text-decoration: none; background: var(--accent); color: #fff; border: 0;
       border-radius: 10px; padding: 14px 22px; font: inherit; font-weight: 700; cursor: pointer;
       transition: transform .1s, opacity .1s; }}
.btn:hover {{ opacity: .92; }} .btn:active {{ transform: scale(.98); }}
.btn.ghost {{ background: transparent; color: var(--accent); border: 1.5px solid var(--accent); }}
.note {{ font-size: .85rem; color: var(--muted); margin-top: 12px; }}
section {{ padding: 64px 0; }}
section.soft {{ background: var(--soft); }}
h2 {{ font-size: clamp(1.5rem, 3vw, 2.1rem); letter-spacing: -.02em; margin: 0 0 28px; text-align: center; }}
.pains {{ max-width: 680px; margin: 0 auto; padding: 0; list-style: none; }}
.pains li {{ padding: 14px 18px 14px 46px; position: relative; background: var(--surface);
            border: 1px solid var(--line); border-radius: 12px; margin-bottom: 10px; }}
.pains li::before {{ content: "✕"; position: absolute; left: 18px; color: #d4483b; font-weight: 700; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; }}
.card, .tier {{ background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 24px; }}
.card h3 {{ margin: 0 0 6px; font-size: 1.1rem; }} .card p {{ margin: 0; color: var(--muted); }}
.steps {{ list-style: none; padding: 0; max-width: 680px; margin: 0 auto; }}
.steps li {{ display: flex; gap: 16px; align-items: flex-start; margin-bottom: 18px; }}
.steps span {{ flex: none; width: 36px; height: 36px; border-radius: 50%; background: var(--accent); color: #fff;
              display: grid; place-items: center; font-weight: 700; }}
.steps p {{ margin: 5px 0 0; }}
.tier {{ display: flex; flex-direction: column; }}
.tier.hl {{ border: 2px solid var(--accent); box-shadow: 0 8px 30px color-mix(in srgb, var(--accent) 18%, transparent); }}
.tier h3 {{ margin: 0; }} .price {{ font-size: 2rem; font-weight: 800; margin: 8px 0 12px; }}
.price small {{ font-size: .9rem; font-weight: 500; color: var(--muted); margin-left: 4px; }}
.tier ul {{ padding-left: 20px; margin: 0 0 20px; flex: 1; color: var(--muted); }}
details {{ max-width: 720px; margin: 0 auto 10px; background: var(--surface); border: 1px solid var(--line);
          border-radius: 12px; padding: 16px 20px; }}
summary {{ cursor: pointer; font-weight: 600; }} details p {{ color: var(--muted); margin: 10px 0 0; }}
footer {{ text-align: center; color: var(--muted); font-size: .85rem; padding: 40px 20px; }}
dialog {{ border: 0; border-radius: 16px; padding: 28px; max-width: 440px; width: calc(100% - 32px);
         background: var(--surface); color: var(--text); }}
dialog::backdrop {{ background: rgba(0,0,0,.45); }}
dialog h3 {{ margin-top: 0; }} .opt {{ display: block; padding: 10px 12px; border: 1px solid var(--line);
         border-radius: 10px; margin-bottom: 8px; cursor: pointer; }}
dialog form.signup {{ margin: 16px 0 0; }}
.hidden {{ display: none !important; }}
@media (max-width: 480px) {{ form.signup .btn {{ width: 100%; }} .hero {{ padding-top: 40px; }} }}
</style>
<script>
const CFG = {config};
const T0 = Date.now();
const store = {{
  get(k) {{ try {{ return localStorage.getItem(k); }} catch (_) {{ return null; }} }},
  set(k, v) {{ try {{ localStorage.setItem(k, v); }} catch (_) {{}} }},
  del(k) {{ try {{ localStorage.removeItem(k); }} catch (_) {{}} }},
}};
const qs = new URLSearchParams(location.search);
// ?me=1 marks this browser as the owner's so your own visits are never counted; ?me=0 undoes it.
if (qs.get("me") === "1") store.set("iv_owner", "1");
if (qs.get("me") === "0") store.del("iv_owner");
const OWNER = store.get("iv_owner") === "1";
let vid = store.get("iv_vid");
if (!vid) {{ vid = Math.random().toString(36).slice(2) + Date.now().toString(36); store.set("iv_vid", vid); }}
// A/B headline: each visitor always sees the same variant; ?v=2 previews variant B.
let vi = [...vid].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7) % CFG.variants.length;
const forced = parseInt(qs.get("v"), 10);
if (forced >= 1 && forced <= CFG.variants.length) vi = forced - 1;
const VARIANT = "ABCDEFGH"[vi];
</script>
</head>
<body>
<div class="wrap"><nav><b>{e(copy["product_name"])}</b>
<a class="btn ghost" href="#pricing" data-cta="nav">{e(copy["cta_text"])}</a></nav></div>

<header class="hero">
  <h1 id="hl">{e(copy["headline"])}</h1>
  <p class="sub" id="sub">{e(copy["subheadline"])}</p>
  <script>
    document.getElementById("hl").textContent = CFG.variants[vi].headline;
    document.getElementById("sub").textContent = CFG.variants[vi].subheadline;
  </script>
  {signup_form("hero", copy["cta_text"])}
  <p class="note">{e(ui["hero_note"])}</p>
</header>

<section class="soft"><div class="wrap"><h2>{e(ui["pains_title"])}</h2><ul class="pains">{pains}</ul></div></section>
<section><div class="wrap"><h2>{e(ui["benefits_title"])}</h2><div class="grid">{benefits}</div></div></section>
<section class="soft"><div class="wrap"><h2>{e(ui["steps_title"])}</h2><ol class="steps">{steps}</ol></div></section>
<section id="pricing"><div class="wrap"><h2>{e(ui["pricing_title"])}</h2><div class="grid">{tiers}</div>
<p class="note" style="text-align:center">{e(ui["pricing_note"])}</p></div></section>
<section class="soft"><div class="wrap"><h2>{e(ui["faq_title"])}</h2>{faq}</div></section>
<footer>© {e(copy["product_name"])}{privacy}</footer>

<dialog id="dlg">
  <div id="step-email">
    <h3>{e(ui["reserve_title"])} <span id="tier-name"></span></h3>
    <p class="note">{e(ui["reserve_note"])}</p>
    {signup_form("pricing", ui["reserve_button"])}
  </div>
  <div id="step-survey" class="hidden">
    <h3>{e(copy["survey_question"])}</h3>
    <form id="survey">{options}
      <button class="btn" type="submit" style="width:100%;margin-top:8px">{e(ui["survey_submit"])}</button>
    </form>
  </div>
  <div id="step-done" class="hidden"><h3>{e(ui["thanks_title"])}</h3><p>{e(copy["thank_you"])}</p>
    <button class="btn ghost" id="close">{e(ui["close"])}</button></div>
</dialog>

<script>
let source = qs.get("utm_source") || qs.get("ref") || "direct";
if (source === "direct" && document.referrer) {{ try {{ source = new URL(document.referrer).hostname; }} catch (_) {{}} }}
const campaign = qs.get("utm_campaign") || "";
let tier = "", email = "";

function post(path, data) {{
  if (OWNER || (location.protocol === "file:" && !CFG.endpoint)) return Promise.resolve();
  return fetch(CFG.endpoint + path, {{
    method: "POST", headers: {{ "Content-Type": "application/json" }}, keepalive: true,
    body: JSON.stringify({{ ...data, project: CFG.project, vid, source, campaign, variant: VARIANT, ms: Date.now() - T0 }}),
  }}).catch(() => {{}});
}}
const track = (event, extra = {{}}) => post("/api/event", {{ event, ...extra }});

track("page_view");
let scrolled = false;
addEventListener("scroll", () => {{
  if (!scrolled && scrollY + innerHeight > document.body.scrollHeight * 0.75) {{ scrolled = true; track("scroll_75"); }}
}}, {{ passive: true }});

const dlg = document.getElementById("dlg");
const show = id => ["step-email", "step-survey", "step-done"].forEach(s =>
  document.getElementById(s).classList.toggle("hidden", s !== id));

document.querySelectorAll("[data-cta]").forEach(a => a.addEventListener("click", () => track("cta_click", {{ where: a.dataset.cta }})));
document.querySelectorAll("[data-tier]").forEach(b => b.addEventListener("click", () => {{
  tier = b.dataset.tier; track("pricing_click", {{ tier }});
  document.getElementById("tier-name").textContent = tier; show("step-email"); dlg.showModal();
}}));

document.querySelectorAll("form.signup").forEach(f => f.addEventListener("submit", ev => {{
  ev.preventDefault();
  email = f.email.value.trim();
  const where = f.dataset.source;
  const t = where === "pricing" ? tier : "";
  post("/api/signup", {{ email, tier: t, where, consent: f.consent.checked, website: f.website.value }});
  track("signup", {{ where, tier: t }});
  f.reset(); show("step-survey"); if (!dlg.open) dlg.showModal();
}}));

document.getElementById("survey").addEventListener("submit", ev => {{
  ev.preventDefault();
  const a = new FormData(ev.target).get("answer");
  if (a) post("/api/event", {{ event: "survey_answer", answer: a, email }});
  show("step-done");
}});
document.getElementById("close").addEventListener("click", () => dlg.close());
</script>
</body>
</html>
"""
