"""Build a standalone comparison from measured game ticks."""

if not __package__:
    import _bootstrap

import json
from dataclasses import asdict

from libs.experiment_paths import ROOT, YELLOW
from libs.yellow_certificate import certificate
from libs.yellow_model import CHECK, METHODS, jobs

out = YELLOW
names = ["Greedy", "MILP · SCIP", "CP-SAT"]
labels = {
    "coal": "煤",
    "copper": "铜矿",
    "iron": "铁矿",
    "cu_wire": "铜板 · 线缆",
    "cu_cell": "铜板 · 电池",
    "cu_body": "铜板 · 低密度结构",
    "fe_board": "铁板 · 电路",
    "fe_chem": "铁板 · 化工",
    "fe_gear": "齿轮用铁",
    "fe_frame": "框架用铁",
    "fe_body": "结构用铁",
    "steel_frame": "框架用钢",
    "steel_body": "结构用钢",
    "plastic": "塑料",
    "sulfur": "硫",
    "acid": "硫酸",
    "cell": "电池",
    "wire": "铜线",
    "board": "电路板",
    "red": "高级电路",
    "gear": "齿轮",
    "engine": "发动机",
    "motor": "电动机",
    "cpu": "处理器",
    "body": "低密度结构",
    "frame": "机器人框架",
}
lanes = {
    "采矿": ["mine"],
    "冶炼": ["kilns"],
    "化工": ["gas", "acid", "battery"],
    "通用组装": ["assembly"],
    "电动机": ["motor"],
    "处理器": ["processors"],
    "验收": ["check"],
}


def duration(ticks):
    minutes, rest = divmod(ticks, 3600)
    return f"{minutes:02d}:{rest/60:05.2f}"


def proof_note(runs):
    """Only annotate reports that match the current fixed model and window."""
    model = json.loads(json.dumps({k: asdict(v) for k, v in jobs().items()}))
    if not runs or any(
        r.get("model") != model
        or r["makespan_ticks"] - r["setup_ticks"] != CHECK
        for r in runs
    ):
        return ""
    try:
        proof = certificate()
    except ValueError:
        # A changed model may no longer have this optimal witness.
        return ""
    release, workload, tail = proof["iron_first_kiln_bound"]
    copper_release = proof["copper_first_kiln_bound"][0]
    penalty = proof["copper_first_penalty_at_least_ticks"]
    return (
        "<aside class=proof><h2>模型解释 · 采矿顺序下界（非实测）</h2>"
        f"<p>共享熔炉需串行加工 {workload:,} tick，最后一批结束后至少还需 "
        f"{tail:,} tick。先铁后铜可在 {release:,} tick 开始冶炼，"
        f"先铜后铁最早在 {copper_release:,} tick 开始。"
        f"含验收的模型最优值为 {proof['optimal_ticks']:,} tick；先铜后铁的"
        f"任何可行排程至少为 {proof['copper_first_lower_bound_ticks']:,} tick，"
        f"即至少慢 {penalty / 60:g} 游戏秒。"
        "这不是单独改变实测采矿顺序的收益，也不替代下方的游戏实测。</p></aside>"
    )


def render():
    runs = [json.loads((out / f"{m}.json").read_text()) for m in METHODS]
    page = """<!DOCTYPE html><html lang=zh-CN><meta charset=utf-8><title>黄瓶排程实测</title>
<style>
body{background:#f6f6f2;color:#18323b;font:15px system-ui;margin:3% auto;width:92%;max-width:1250px}
h1{letter-spacing:-1px}p{line-height:1.7}section,.proof{padding:14px 24px;background:white;border-radius:14px;margin:18px 0}
h2{font-size:18px}strong{float:right;font-variant-numeric:tabular-nums}
.row{display:grid;grid-template-columns:90px 1fr;line-height:26px;font-size:13px}
.grid{position:relative;background:linear-gradient(to right,#ddd 1px,transparent 1px) 0/16.6666667%}
.bar{position:absolute;top:1px;height:24px;border-radius:4px;color:white;overflow:hidden;text-align:center;white-space:nowrap;box-shadow:inset 0 0 0 0.6px white}
.bar:hover,.bar:focus{background:#152e38!important;outline:2px solid #f0b451}
small{font-weight:normal;color:#506774}output{display:block;background:#eaf1ee;padding:9px;margin-top:8px;font-variant-numeric:tabular-nums}
</style><h1>黄瓶生产排程 · 实测甘特图</h1><p>同一开局，种子 44340。横轴为从初始存档开始经过的游戏分钟，计入备料、预热与验收。悬停或用 Tab 选择色块，查看实际起止时间。</p>"""
    page += """<style>
nav{position:sticky;top:0;z-index:5;background:#18323b;color:white;padding:12px 16px;border-radius:12px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
button,select{padding:7px 12px;border:none;border-radius:6px;cursor:pointer}#play{background:#ffcf60;min-width:86px}#seek{flex:1;min-width:130px;accent-color:#ffcf60}
#time{font: bold 17px monospace}.future{opacity:.38}.current{outline:2px solid #18323b;z-index:1}
.grid:after{content:'';position:absolute;left:var(--cursor);top:0;bottom:0;border-left:2px solid #ea4b24;pointer-events:none;z-index:2}
.status{font-size:14px;color:#17645c;font-weight:600}section{scroll-margin-top:80px}
</style><nav><button id=play>▶ 播放</button><button id=reset>回到起点</button>
<select id=speed aria-label="播放倍速"><option value=1>1×</option><option value=10>10×</option><option selected value=60>60×</option><option value=120>120×</option></select>
<span id=time>00:00</span><input type=range min=0 id=seek aria-label="游戏时间" max=MAXTICK><button id=finish>跳到最早预热</button></nav>
<p>点击色块可跳到该工序起点。入箱数按 60 秒采样显示，浅色为尚未开始的工序。</p>""".replace(
        "MAXTICK", str(max(r["makespan_ticks"] for r in runs))
    )
    page += proof_note(runs)
    end = 3600 * 60
    for r, name in zip(runs, names):
        windows = " / ".join(str(x["stored_delta"]) for x in r["measurements"][2:])
        counts = ",".join(str(x["stored"]) for x in r["measurements"])
        page += f"<section data-setup={r['setup_ticks']} data-stored={counts}><h2>{name}　<small>入箱 {windows}　求解 {r['solve_seconds']*1000:.2f} ms</small><strong>{duration(r['makespan_ticks'])}</strong></h2><div class=status></div>"
        page += (
            "<div class=row>游戏分钟<div class=grid>"
            + "".join(
                f'<span style="position:absolute;left:{n/60*100}%">{n}</span>'
                for n in range(0, 61, 10)
            )
            + "</div></div>"
        )
        for (lane, resources), color in zip(
            lanes.items(),
            [
                "#596479",
                "#ad583a",
                "#317d81",
                "#2562a2",
                "#60559a",
                "#894a79",
                "#907008",
            ],
        ):
            page += f"<div class=row>{lane}<div class=grid>"
            bars = [
                (v["start"], v["end"], labels[k])
                for k, v in r["actual"].items()
                if r["model"][k]["group"] in resources
            ]
            if lane == "验收":
                bars = [
                    (r["setup_ticks"] + i * 3600, r["setup_ticks"] + (i + 1) * 3600, t)
                    for i, t in enumerate(["预热", "窗口 1", "窗口 2", "窗口 3"])
                ]
            for a, b, text in sorted(bars):
                hint = f"{lane}　{text}　{duration(a)} → {duration(b)}　耗时 {(b-a)/60:.2f} 秒"
                short = text if (b - a) / end > 0.021 * len(text) else ""
                page += f'<span class=bar data-a={a} data-b={b} data-label="{text}" tabindex=0 title="{hint}" style="background:{color};left:{a/end*100}%;width:{(b-a)/end*100}%">{short}</span>'
            page += "</div></div>"
        page += f"<output>备料 {duration(r['setup_ticks'])}　预热与验收 04:00　游戏原生累计产量 {r['native']}</output></section>"
    page += """<p>备料采用脚本即时转运。各色块包含等待机器产出的时间。上图不计入求解器墙钟耗时。</p>
<script>for(const b of document.querySelectorAll('.bar')){let o=b.closest('section').querySelector('output'),t=o.textContent;b.onfocus=b.onmouseenter=()=>o.textContent=b.title;b.onblur=b.onmouseleave=()=>o.textContent=t}</script></html>"""
    js = (ROOT / "replay" / "yellow_playback.js").read_text()
    page = page.replace("</html>", "<script>" + js + "</script></html>")
    (out / "timeline.html").write_text(page)


def timings(repeats=10):
    """Measure planning separately from RCON and the simulation."""
    from statistics import median
    from libs.yellow_schedule import solve

    data = {}
    for method in METHODS:
        run = json.loads((out / f"{method}.json").read_text())
        samples = [solve(method) for _ in range(repeats)]
        ms = [s["solve_seconds"] * 1000 for s in samples]
        data[method] = dict(
            samples_ms=ms,
            median_ms=median(ms),
            identical_plans=sum(s["starts"] == run["starts"] for s in samples),
        )
        print(method, median(ms), data[method]["identical_plans"])
    (out / "planning-times.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    render()
    timings()
