"""Build the HTML pages the browser shots display. Content comes verbatim from the repository's generated/committed
markdown (runs/demo/demo_report.md, docs/evaluation_report.md) and assets; only styling and navigation helpers are added."""
import re
import sys
import os
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("PREWISE_REPO", Path(__file__).resolve().parents[4]))
PAGES = HERE / "pages"
PAGES.mkdir(exist_ok=True)

FONT = "Inter, 'DejaVu Sans', sans-serif"
CSS = f"""
html,body{{margin:0;background:#fbfaf7;color:#1d1d1f;font-family:{FONT};}}
body{{font-size:21px;line-height:1.5}}
.wrap{{max-width:1720px;margin:0 auto;padding:36px 60px 140px}}
h1{{font-size:34px;margin:0 0 6px}} h2{{font-size:27px;margin:44px 0 14px;padding-top:6px;color:#0b3d91}}
h3,h4{{font-size:22px;margin:28px 0 10px;color:#0b3d91}}
code{{font-family:'DejaVu Sans Mono',monospace;font-size:.86em;background:#eceae4;padding:1px 5px;border-radius:4px}}
ul{{margin:6px 0;padding-left:30px}} li{{margin:3px 0}} p{{margin:8px 0}}
.hl{{background:#ffe680 !important;box-shadow:0 0 0 4px #ffe680;border-radius:4px;transition:background .3s}}
table{{border-collapse:collapse;font-size:15px;margin:10px 0;background:#fff}}
th,td{{border:1px solid #d9d6ce;padding:5px 7px;text-align:left;vertical-align:top}}
th{{background:#efece5}}
tr.hl td{{background:#ffe680}}
.src{{font-size:15px;color:#6b6b6b;margin-bottom:18px;font-family:'DejaVu Sans Mono',monospace}}
"""

JS = r"""
function ease(t){return t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2}
function scrollToY(y,ms){ms=ms||900;const y0=scrollY,t0=performance.now();y=Math.max(0,Math.min(y,document.documentElement.scrollHeight-innerHeight));
 return new Promise(r=>{function step(n){const k=Math.min(1,(n-t0)/ms);scrollTo(0,y0+(y-y0)*ease(k));k<1?requestAnimationFrame(step):r()}requestAnimationFrame(step)})}
function sec(id){return document.getElementById(id)||document.body}
function go(id,ms){const e=document.getElementById(id);return scrollToY(e.getBoundingClientRect().top+scrollY-24,ms)}
function clearhl(){document.querySelectorAll('.hl').forEach(e=>e.classList.remove('hl'))}
function cands(s){return [...sec(s).querySelectorAll('p,span.ln,li,em,h2,h4')].filter(e=>!(e.tagName=='LI'&&e.querySelector('ul,span.ln')))}
function find(s,needle){let all=needle.endsWith('*');if(all)needle=needle.slice(0,-1);let exact=needle.startsWith('=');if(exact)needle=needle.slice(1);
 const m=cands(s).filter(e=>exact?e.textContent.trim()==needle:e.textContent.includes(needle));return all?m:m.slice(0,1)}
function show(els){if(!els.length)return;const r0=els[0].getBoundingClientRect(),r1=els[els.length-1].getBoundingClientRect();
 if(r0.top<70||r1.bottom>innerHeight-110){const mid=(r0.top+r1.bottom)/2;scrollToY(scrollY+mid-innerHeight*0.45,900)}}
function hlmany(s,needles){clearhl();let els=[];needles.forEach(n=>els=els.concat(find(s,n)));els.forEach(e=>e.classList.add('hl'));show(els)}
function hl(s,needle){hlmany(s,[needle])}
function hlp(needle){clearhl();const e=[...document.querySelectorAll('li,p')].filter(e=>e.textContent.includes(needle)&&!e.querySelector('li'))[0];if(e){e.classList.add('hl');show([e])}}
function hlrows(needles,scope){clearhl();let start=scope?document.getElementById(scope):null;let rows=[...document.querySelectorAll('tr')];
 if(start){rows=rows.filter(r=>start.compareDocumentPosition(r)&Node.DOCUMENT_POSITION_FOLLOWING)}
 let els=[];needles.forEach(n=>{const r=rows.find(r=>r.cells[0]&&r.cells[0].textContent.includes(n));if(r)els.push(r)});els.forEach(e=>e.classList.add('hl'));show(els)}
document.querySelectorAll('li').forEach(li=>{const ul=li.querySelector(':scope>ul');if(!ul)return;const sp=document.createElement('span');sp.className='ln';
 while(li.firstChild&&li.firstChild!==ul)sp.appendChild(li.firstChild);li.insertBefore(sp,ul)});
"""


def page(title: str, body: str, src: str, extra_css: str = "") -> str:
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title><style>{CSS}{extra_css}</style>"
            f"</head><body><div class='wrap'><div class='src'>{src}</div>{body}</div><script>{JS}</script></body></html>")


def report() -> None:
    md = (REPO / "runs/demo/demo_report.md").read_text()
    html = markdown.markdown(md, extensions=["tables"])
    ids = {"HOT": "hot", "WARM": "warm", "COLD": "cold", "ADVERSARIAL": "adversarial", "DEDUP": "dedup",
           "OPT-OUT": "optout", "SENSITIVE": "sensitive", "Totals": "totals"}
    parts = re.split(r"(?=<h2>)", html)
    out = [parts[0]]
    for p in parts[1:]:
        head = re.match(r"<h2>([A-Za-z-]+)", p).group(1)
        out.append(f"<section id='{ids[head]}'>{p}</section>")
    (PAGES / "report.html").write_text(page("Demo run report", "".join(out),
                                            "runs/demo/demo_report.md — written by apps/demo.py during this recording"))


def evaluation() -> None:
    md = (REPO / "docs/evaluation_report.md").read_text()
    html = markdown.markdown(md, extensions=["tables", "fenced_code"])
    html = html.replace("<h2>1. Headline", "<h2 id='headline'>1. Headline", 1)
    html = html.replace("<h4>Models (same prompt v1.3", "<h4 id='models'>Models (same prompt v1.3", 1)
    html = html.replace("<p><strong>Three evaluation tiers", "<p id='tiers'><strong>Three evaluation tiers", 1)
    assert html.count("id='") >= 3, "anchors missing"
    (PAGES / "eval.html").write_text(page("Evaluation report", html, "docs/evaluation_report.md (committed)",
                                          "body{font-size:19px} table{font-size:14.5px}"))


DIAGRAM_CSS = """
body{background:#11151c;overflow:hidden;font-family:Inter,sans-serif}
#stage{position:absolute;left:0;top:0;width:1340px;height:1010px;overflow:hidden;background:#fff}
#img{position:absolute;left:0;top:0;transform-origin:0 0;transition:transform 1.4s cubic-bezier(.45,0,.2,1)}
#panel{position:absolute;left:1340px;top:0;width:580px;height:1010px;color:#e9eef5;padding:70px 46px;box-sizing:border-box}
#panel .k{font-size:17px;letter-spacing:.12em;text-transform:uppercase;color:#7fb2ff;margin-bottom:14px}
#panel h1{font-size:38px;line-height:1.2;margin:0 0 26px;color:#fff}
#panel ul{padding-left:24px;margin:0} #panel li{font-size:24px;line-height:1.45;margin:0 0 16px;color:#cfd8e3}
#panel .src{position:absolute;bottom:90px;left:46px;font-size:15px;color:#7d8794;font-family:'DejaVu Sans Mono',monospace}
.fade{animation:f .6s ease}@keyframes f{from{opacity:0;transform:translateY(8px)}to{opacity:1}}
"""
REGIONS = [  # original-pixel boxes on docs/assets/workflow_flow.png (1568 x 2972) and the panel text
    ((0, 0, 1568, 2972), "Workflow", "End to end", ["Capture and normalise", "One LLM agent + deterministic verifier",
                                                   "Safety, routing, delivery guard", "Human queue for anything risky"]),
    ((650, 0, 1110, 910), "Step 1–3", "Capture, de-duplicate, store",
     ["5 input kinds → one schema", "Idempotency key drops repeated webhooks", "Identity resolution: e-mail / phone, "
      "Instagram handle; role mailboxes never merge", "Transactional CRM (SQLite in the demo)"]),
    ((845, 920, 1310, 1460), "Step 2 + 4", "Qualify and score: one bounded agent",
     ["Need, budget, timeline, decision maker, company, location", "Every stated field cites a verbatim quote",
      "Score, probabilities, confidence, reason, proposed action", "8 read-only tools"]),
    ((1020, 1160, 1310, 1460), "Verifier (code)", "Evidence or it did not happen",
     ["Strict JSON schema", "Quotes must be verbatim", "Money and dates re-parsed by frozen parsers",
      "Tier recomputed from the agent's own readings", "≤ 2 correction turns, then human"]),
    ((30, 1500, 1310, 2290), "Step 5", "Code decides what is allowed",
     ["L1 safety: opt-out, sensitive → human now", "L2 routing R1–R9, first match wins",
      "Hot → slots · Warm → follow-up · Cold → nurture/park", "Low confidence or P(hot) ≥ 0.25 → clarify or human"]),
    ((0, 2270, 1568, 2972), "Step 5", "Deliver safely, hand over",
     ["L3 delivery guard: caps, opt-out suppression", "Approved templates only: no invented prices or dates",
      "Delivery / scheduler / LLM failures → human queue", "Every decision audited: model, prompt version"]),
]


def diagram() -> None:
    import json
    regs = json.dumps([r[0] for r in REGIONS])
    panels = json.dumps([[r[1], r[2], r[3]] for r in REGIONS])
    body = f"""<div id='stage'><img id='img' src='file://{REPO}/docs/assets/workflow_flow.png'></div>
<div id='panel'><div id='pc'></div><div class='src'>docs/assets/workflow_flow.png</div></div>
<script>
const R={regs},P={panels};
function region(i,instant){{const [x0,y0,x1,y1]=R[i];const W=1340,H=1010,pad=i==0?0.98:0.94;
 const s=Math.min(W/(x1-x0),H/(y1-y0))*pad;const tx=(W-s*(x1-x0))/2-s*x0,ty=(H-s*(y1-y0))/2-s*y0;
 const im=document.getElementById('img');if(instant)im.style.transition='none';im.style.transform=`translate(${{tx}}px,${{ty}}px) scale(${{s}})`;
 if(instant){{im.offsetHeight;im.style.transition=''}}
 const p=P[i];document.getElementById('pc').innerHTML=`<div class='fade'><div class='k'>${{p[0]}}</div><h1>${{p[1]}}</h1><ul>${{p[2].map(x=>'<li>'+x+'</li>').join('')}}</ul></div>`}}
</script>"""
    (PAGES / "diagram.html").write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{DIAGRAM_CSS}</style>"
                                         f"</head><body>{body}</body></html>")


CARD_CSS = """
body{margin:0;width:1920px;height:1080px;overflow:hidden;font-family:Inter,sans-serif;color:#fff;
 background:radial-gradient(ellipse at 20% 10%,#1d3b6e 0%,#0d1524 55%,#090d15 100%)}
.c{position:absolute;left:150px;top:150px;right:150px}
.k{font-size:22px;letter-spacing:.16em;text-transform:uppercase;color:#8cb8ff}
h1{font-size:84px;line-height:1.05;margin:18px 0 18px;font-weight:700}
.sub{font-size:36px;color:#d3dceb;margin-bottom:50px}
.flow{display:flex;gap:14px;margin-bottom:70px}.flow div{font-size:25px;padding:12px 22px;border-radius:30px;background:#ffffff14;border:1px solid #ffffff30}
.d{font-size:21px;line-height:1.6;color:#aab6c8;border-top:1px solid #ffffff26;padding-top:26px}
.d b{color:#e6edf7}
li{margin-bottom:6px}
"""


def cards() -> None:
    title = """<div class='c'><div class='k'>AI Engineer assignment · demo video</div><h1>Prewise Lead Agent</h1>
<div class='sub'>Agentic lead automation for a technology-services business</div>
<div class='flow'><div>Capture</div><div>Qualify</div><div>Store</div><div>Score</div><div>Follow up or hand over</div></div>
<div class='d'><b>Disclosures.</b> Narration is an AI-generated voice (Piper TTS). This video was recorded and edited
automatically by an AI coding agent (Claude Code) from a real run of the application in a headless Linux container.
Model answers are a deterministic <b>replay</b> of a recorded live run (claude-opus-5-5, effort low, prompt-v1.3, recorded
through the Claude Code CLI transport); all other code executes live. All leads are synthetic; contact details are masked.
Message delivery, Instagram and the calendar are simulated.</div></div>"""
    close = """<div class='c'><div class='k'>Summary</div><h1 style='font-size:68px'>The model judges.<br>Code decides.<br>People get anything risky.</h1>
<div class='d' style='margin-top:40px'><b>Limitations shown honestly.</b><ul>
<li>Model answers in this video are replayed from a recorded live run; new inputs need a live transport (<code>--transport sdk</code> or <code>cli</code>).</li>
<li>Instagram, e-mail delivery and the calendar are simulated (outbox log); no real messages were sent.</li>
<li>Development-set metrics are optimistic (prompt tuned on them); the 50-case sealed holdout has not been run.</li></ul>
<b>Read more:</b> README · docs/evaluation_report.md · docs/scoring_rubric.md · docs/prd.md · docs/reflection.md · docs/ai_assistance.md</div></div>"""
    for name, body in (("title.html", title), ("close.html", close)):
        (PAGES / name).write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{CARD_CSS}"
                                  f"code{{font-family:'DejaVu Sans Mono';font-size:.9em}}</style></head><body>{body}</body></html>")


DASH_JS = r"""
document.body.style.zoom='1.42';
function ease(t){return t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2}
function scrollToY(y,ms){const y0=scrollY,t0=performance.now();y=Math.max(0,Math.min(y,document.documentElement.scrollHeight-innerHeight));
 return new Promise(r=>{function step(n){const k=Math.min(1,(n-t0)/ms);scrollTo(0,y0+(y-y0)*ease(k));k<1?requestAnimationFrame(step):r()}requestAnimationFrame(step)})}
function h2(t){return [...document.querySelectorAll('h2')].find(h=>h.textContent.startsWith(t))}
function yOf(e){return e.getBoundingClientRect().top+scrollY-20}
async function dash(n){if(n==0)scrollTo(0,0);if(n==1)await scrollToY(yOf(h2('Leads by status'))-260,1600);
 if(n==2){await scrollToY(yOf(h2('Leads')),1500);await new Promise(r=>setTimeout(r,1300));await scrollToY(yOf(h2('Outbound')),1700)}}
"""


def chips() -> None:
    sys.path.insert(0, str(HERE))
    from script import SHOTS
    for sh in SHOTS:
        if sh["kind"] == "card":
            continue
        right = ("Replay of a recorded live run · claude-opus-5-5 · prompt-v1.3 · AI narration" if sh["replay"]
                 else "AI narration")
        dot = "<span style='color:#ff6b6b'>●</span> " if sh["replay"] else ""
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><style>
body{{margin:0;width:1920px;height:70px;background:#0c111b;font-family:Inter,sans-serif;color:#fff;display:flex;
 align-items:center;justify-content:space-between;padding:0 30px;box-sizing:border-box;border-top:2px solid #2a6df4}}
.l{{font-size:26px;font-weight:600}} .r{{font-size:18px;color:#c9d3e0}}</style></head>
<body><div class='l'>{sh['label']}</div><div class='r'>{dot}{right}</div></body></html>"""
        (PAGES / f"chip_{sh['id']}.html").write_text(html)


if __name__ == "__main__":
    report(); evaluation(); diagram(); cards(); chips()
    (PAGES / "dash.js").write_text(DASH_JS)
    print(sorted(p.name for p in PAGES.iterdir()))
