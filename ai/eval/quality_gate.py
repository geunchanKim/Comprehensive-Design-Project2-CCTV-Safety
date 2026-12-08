"""
실험 품질 검사 + 결과 추이: run_experiment.py 결과 폴더들을 읽어
  1) 이번 실험이 직전 실험보다 기준 넘게 나빠졌으면 실패(종료 코드 1) → GitHub Actions 빨간불
  2) 지금까지 쌓인 실험의 핵심 지표를 추이 표·그래프로 만든다

핵심 지표 (사람, 기준 조건 하나 — 기본 basic/improved = 지금 서버가 쓰는 알고리즘)
  accuracy       맞음 / 기회 (50cm 안에 1:1 배정된 비율)          높을수록 좋음
  mean_cm        맞은 것들의 평균 바닥 위치 오차(cm)                 낮을수록 좋음
  mismatch_rate  결과 중 다른 사람·물체와 잘못 짝지은 비율             낮을수록 좋음
  id_switches    같은 사람의 번호가 바뀐 횟수 (합)                   낮을수록 좋음
  warn_fn        근접 경고를 놓친 횟수 (crossing.csv 합)            낮을수록 좋음
  warn_fp        근접 경고를 잘못 낸 횟수 (crossing.csv 합)         낮을수록 좋음
  warn_fn_band   경고 놓침 중 실제 거리 0.9~1.1m(1m 기준 경계) 를 뺀 횟수
  warn_fp_band   경고 오경보 중 경계 구간을 뺀 횟수
  경계 구간은 위치가 몇 cm만 달라도 맞음·틀림이 바뀌므로, 경고는 경계를 뺀 값으로 통과·실패를 판단하고
  전체 놓침·오경보는 참고로 표에 같이 보여 준다 (quality_gate.json 에서 허용 폭이 null 이면 참고만)

비교는 두 실험에 모두 있는 pack 만으로 한다 (pack 을 새로 넣거나 빼도 공정하게).
기준은 quality_gate.json (허용 악화 폭 allowed_worse, 절대 기준 absolute).

명령 (ai/ 폴더에서)
  python eval/quality_gate.py --root ~/cctv-experiments --label 20261208-1200-abc1234
  python eval/quality_gate.py --root runs/experiments --label real-2x2-recheck-1130 --report-only

결과: <root>/<label>/ 에
  gate.md     검사 결과 + 추이 (GitHub 작업 요약에 붙음)
  trend.csv   실험별 핵심 지표
  trend.svg   추이 그래프 (결과 파일에 같이 보관)
"""

import argparse
import csv
import json
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "quality_gate.json"
METRICS = ["accuracy", "mean_cm", "mismatch_rate", "id_switches", "warn_fn", "warn_fp", "warn_fn_band", "warn_fp_band"]
TREND_METRICS = METRICS[:6]                                # 추이 표에 넣는 지표
HIGHER_BETTER = {"accuracy"}
NAMES = {"accuracy": "위치 맞음률", "mean_cm": "평균 위치 오차", "mismatch_rate": "오매칭",
         "id_switches": "ID 바뀜", "warn_fn": "경고 놓침", "warn_fp": "경고 오경보",
         "warn_fn_band": "경고 놓침 (경계 빼고)", "warn_fp_band": "경고 오경보 (경계 빼고)"}
RATES = {"accuracy", "mismatch_rate"}


# ---------- 읽기 ----------

def _num(v):
    return None if v in (None, "", "None") else float(v)


def load_run(exp: Path) -> dict | None:
    """실험 폴더 → {label, created, commit, rows, cross}. summary.csv 가 없으면 None"""
    if not (exp / "summary.csv").exists():
        return None
    meta = json.loads((exp / "meta.json").read_text(encoding="utf-8")) if (exp / "meta.json").exists() else {}
    with open(exp / "summary.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["cond"] = r.get("cond") or "basic/baseline"          # 조건 열이 생기기 전 실험
    cross = []
    if (exp / "crossing.csv").exists():
        with open(exp / "crossing.csv", encoding="utf-8") as f:
            cross = list(csv.DictReader(f))
    created = meta.get("created") or ""
    return {"label": exp.name, "created": created, "commit": (meta.get("health") or {}).get("commit", "?"),
            "rows": rows, "cross": cross, "mtime": (exp / "summary.csv").stat().st_mtime}


def list_runs(root: Path) -> list[dict]:
    """root 아래 실험을 오래된 순으로"""
    runs = [r for r in (load_run(d) for d in root.iterdir() if d.is_dir()) if r]
    return sorted(runs, key=lambda r: (r["created"] or "", r["mtime"]))


def pick_condition(run: dict, cfg: dict) -> str:
    conds = {r["cond"] for r in run["rows"]}
    return cfg["condition"] if cfg["condition"] in conds else cfg.get("fallback_condition", "basic/baseline")


def packs_of(run: dict, cond: str) -> set[str]:
    return {r["pack"] for r in run["rows"] if r["cls"] == "person" and r["cond"] == cond}


def metrics(run: dict, cond: str, packs: set[str] | None = None) -> dict:
    """사람 지표를 pack 들에 걸쳐 합친다 (평균은 개수로 가중)"""
    p = [r for r in run["rows"] if r["cls"] == "person" and r["cond"] == cond
         and (packs is None or r["pack"] in packs)]
    ok = sum(int(_num(r["ok"]) or 0) for r in p)
    chance = sum(int(_num(r["chance"]) or 0) for r in p)
    results = sum(int(_num(r["results"]) or 0) for r in p)
    err = sum((_num(r["mean_cm"]) or 0) * int(_num(r["ok"]) or 0) for r in p)
    mis = sum((_num(r["mismatch_rate"]) or 0) * int(_num(r["results"]) or 0) for r in p)
    c = [r for r in run["cross"] if r["cond"] == cond and (packs is None or r["pack"] in packs)]
    return {
        "packs": len(p),
        "accuracy": ok / chance if chance else None,
        "mean_cm": err / ok if ok else None,
        "mismatch_rate": mis / results if results else None,
        "id_switches": sum(int(_num(r["id_switches"]) or 0) for r in p),
        "warn_fn": sum(int(_num(r["warn_fn"]) or 0) for r in c) if c else None,
        "warn_fp": sum(int(_num(r["warn_fp"]) or 0) for r in c) if c else None,
        "warn_fn_band": _band_sum(c, "warn_fn_band"),
        "warn_fp_band": _band_sum(c, "warn_fp_band"),
    }


def _band_sum(cross_rows: list[dict], key: str):
    """crossing.csv 의 경계 빼고 지표 합. 열이 없는 옛 실험이면 None"""
    if not cross_rows or any(r.get(key) in (None, "", "None") for r in cross_rows):
        return None
    return sum(int(_num(r[key])) for r in cross_rows)


# ---------- 검사 ----------

def fmt(key, v):
    if v is None:
        return "-"
    if key in RATES:
        return f"{v * 100:.1f}%"
    return f"{v:.1f}" if key == "mean_cm" else str(int(v))


def fmt_delta(key, d):
    if key in RATES:
        return f"{d * 100:+.1f}%p"
    return f"{d:+.1f}" if key == "mean_cm" else f"{int(d):+d}"


def check(now: dict, before: dict | None, cfg: dict) -> list[dict]:
    """지표마다 {key, now, before, delta, limit, ok, why}"""
    out = []
    for key in METRICS:
        v, b = now.get(key), (before or {}).get(key)
        gated = cfg["allowed_worse"].get(key) is not None or cfg.get("absolute", {}).get(key) is not None
        item = {"key": key, "now": v, "before": b, "delta": None, "ok": True, "why": "", "gated": gated}
        if v is None:
            out.append(item)
            continue
        if b is not None:
            worse = (b - v) if key in HIGHER_BETTER else (v - b)       # 양수 = 나빠짐
            item["delta"] = v - b
            allowed = cfg["allowed_worse"].get(key)
            if allowed is not None and worse > allowed + 1e-9:
                item["ok"] = False
                allowed_txt = f"{allowed * 100:.1f}%p" if key in RATES else fmt(key, allowed)
                item["why"] = f"허용 폭 {allowed_txt} 넘게 나빠짐"
        limit = cfg.get("absolute", {}).get(key)
        if limit is not None and ((v < limit) if key in HIGHER_BETTER else (v > limit)):
            item["ok"] = False
            item["why"] = (item["why"] + " · " if item["why"] else "") + f"절대 기준 {fmt(key, limit)} 넘음"
        out.append(item)
    return out


# ---------- 추이 ----------

def trend_rows(runs: list[dict], cfg: dict, packs: set[str] | None = None) -> list[dict]:
    """실험별 핵심 지표. packs 를 주면 그 pack 들만으로 계산 (이번 실험과 같은 기준으로 맞춤)"""
    rows = []
    for r in runs:
        cond = pick_condition(r, cfg)
        use = packs_of(r, cond) & packs if packs is not None else None
        if use is not None and not use:
            continue                                       # 겹치는 pack 이 없는 옛 실험
        m = metrics(r, cond, use)
        rows.append({"label": r["label"], "created": r["created"], "commit": r["commit"], "cond": cond, **m})
    return rows


def changed_only(rows: list[dict]) -> list[dict]:
    """지표가 직전 회차와 똑같은 회차는 빼고, 값이 바뀐 회차만 (마지막 회차는 항상 남김)
    알고리즘을 안 바꾼 병합(문서·화면 수정)이 많아 그래프가 평평해지는 것을 막는다"""
    out, last = [], None
    for r in rows:
        key = tuple(None if r[m] is None else round(r[m], 4) for m in METRICS) + (r["packs"],)
        if key != last:
            out.append(r)
        last = key
    if rows and out[-1] is not rows[-1]:
        out.append(rows[-1])                               # 이번 실험은 값이 같아도 항상 보여 줌
    return out


def short(row: dict) -> str:
    """그래프 x축 이름: 날짜(MM/DD) + 커밋 앞 4자리"""
    d = row["created"][5:10].replace("-", "/") if row["created"] else row["label"][:8]
    c = row["commit"] if row["commit"] not in (None, "?", "unknown") else ""
    return f"{d} {c[:4]}".strip()


def mermaid_chart(rows: list[dict], key: str, title: str, scale: float = 1.0) -> str:
    pts = [(short(r), r[key] * scale) for r in rows if r.get(key) is not None]
    if len(pts) < 2:
        return ""
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.2, 1.0)
    lo, hi = max(0.0, lo - pad), hi + pad
    xs = ", ".join(f'"{x}"' for x, _ in pts)
    ys = ", ".join(f"{v:.1f}" for v in vals)
    return (f"```mermaid\nxychart-beta\n    title \"{title}\"\n    x-axis [{xs}]\n"
            f"    y-axis {lo:.0f} --> {hi:.0f}\n    line [{ys}]\n```\n")


def svg_chart(rows: list[dict]) -> str:
    """2×2 작은 꺾은선 그래프 (외부 라이브러리 없이)"""
    panels = [("accuracy", "위치 맞음률 (%)", 100), ("mean_cm", "평균 위치 오차 (cm)", 1),
              ("id_switches", "ID 바뀜 (회)", 1), ("warn_fn", "경고 놓침 (회)", 1)]
    W, H, PW, PH = 960, 560, 440, 220
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           'font-family="Apple SD Gothic Neo, Noto Sans KR, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           '<text x="24" y="32" font-size="18" font-weight="700" fill="#1f2328">실험 결과 추이 (사람, 서버 기준 알고리즘)</text>']
    for i, (key, title, scale) in enumerate(panels):
        ox, oy = 24 + (i % 2) * (PW + 48), 60 + (i // 2) * (PH + 50)
        pts = [(short(r), r[key] * scale) for r in rows if r.get(key) is not None]
        out.append(f'<text x="{ox}" y="{oy}" font-size="14" font-weight="600" fill="#1f2328">{title}</text>')
        gx, gy, gw, gh = ox + 40, oy + 14, PW - 50, PH - 50
        out.append(f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" fill="#f6f8fa" stroke="#d0d7de"/>')
        if not pts:
            out.append(f'<text x="{gx + 10}" y="{gy + 24}" font-size="12" fill="#656d76">데이터 없음</text>')
            continue
        vals = [v for _, v in pts]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        lo, hi = lo - (hi - lo) * 0.15, hi + (hi - lo) * 0.15
        n = len(pts)
        xy = [(gx + (gw * (k + 0.5) / n), gy + gh - (v - lo) / (hi - lo) * gh) for k, (_, v) in enumerate(pts)]
        for t in (lo, (lo + hi) / 2, hi):
            ty = gy + gh - (t - lo) / (hi - lo) * gh
            out.append(f'<text x="{gx - 6}" y="{ty + 4:.1f}" font-size="10" fill="#656d76" text-anchor="end">{t:.1f}</text>')
        if n > 1:
            out.append('<polyline fill="none" stroke="#0969da" stroke-width="2" points="'
                       + " ".join(f"{x:.1f},{y:.1f}" for x, y in xy) + '"/>')
        for k, ((label, v), (x, y)) in enumerate(zip(pts, xy)):
            last = k == n - 1
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4 if last else 3}" fill="{"#cf222e" if last else "#0969da"}"/>')
            vtxt = str(int(v)) if key in ("id_switches", "warn_fn") else f"{v:.1f}"
            if last or n <= 8:
                out.append(f'<text x="{x:.1f}" y="{y - 8:.1f}" font-size="10" fill="#1f2328" text-anchor="middle">{vtxt}</text>')
            if n <= 8 or k in (0, n - 1):
                out.append(f'<text x="{x:.1f}" y="{gy + gh + 14}" font-size="9" fill="#656d76" text-anchor="middle">{label}</text>')
    out.append("</svg>")
    return "\n".join(out)


def write_trend_csv(path: Path, rows: list[dict]):
    cols = ["label", "created", "commit", "cond", "packs", *METRICS]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows([{k: r.get(k) for k in cols} for r in rows])


# ---------- 보고서 ----------

def report(label: str, cond: str, common: int, before: dict | None, items: list[dict], trend: list[dict],
           total_runs: int | None = None) -> str:
    failed = [i for i in items if not i["ok"]]
    head = "❌ 품질 검사 실패" if failed else "✅ 품질 검사 통과"
    lines = [f"## {head} `{label}`", ""]
    if before:
        lines.append(f"- 직전 실험 `{before['label']}` (커밋 `{before['commit']}`)과 **같은 pack {common}개**로 비교 · 조건 `{cond}`")
    else:
        lines.append(f"- 비교할 직전 실험이 없어 기준선으로 저장 · 조건 `{cond}`")
    lines += ["", "| 지표 | 직전 | 이번 | 변화 | 결과 |", "|---|---|---|---|---|"]
    for i in items:
        k = i["key"]
        delta = fmt_delta(k, i["delta"]) if i["delta"] not in (None, 0) else "-"
        mark = "❌ " + i["why"] if not i["ok"] else ("✅" if i["gated"] else "참고")
        lines.append(f"| {NAMES[k]} | {fmt(k, i['before'])} | **{fmt(k, i['now'])}** | {delta} | {mark} |")
    better = [i for i in items if i["delta"] not in (None, 0)
              and ((i["delta"] > 0) == (i["key"] in HIGHER_BETTER))]
    if better:
        lines += ["", "**좋아진 지표:** " + ", ".join(
            f"{NAMES[i['key']]} {fmt(i['key'], i['before'])} → {fmt(i['key'], i['now'])}" for i in better)]
    if failed:
        lines += ["", "> 기준을 넘게 나빠진 지표가 있어요. 의도한 변화라면 `ai/eval/quality_gate.json` 기준을 조정하세요."]

    recent = trend[-15:]
    total = f" (전체 {total_runs}회 중 값이 바뀐 회차만)" if total_runs and total_runs != len(trend) else ""
    lines += ["", f"### 결과 추이 — 최근 {len(recent)}회{total}", ""]
    for key, title, scale in (("accuracy", "위치 맞음률 (%)", 100), ("mean_cm", "평균 위치 오차 (cm)", 1)):
        chart = mermaid_chart(recent, key, title, scale)
        if chart:
            lines += [chart]
    lines += ["| 실험 | 커밋 | pack | 맞음률 | 평균 오차(cm) | 오매칭 | ID 바뀜 | 경고 놓침 | 경고 오경보 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in reversed(trend[-10:]):
        lines.append(f"| {r['label']} | `{r['commit']}` | {r['packs']} | " +
                     " | ".join(fmt(k, r[k]) for k in TREND_METRICS) + " |")
    lines += ["", "- 추이는 이번 실험의 pack 중 그 회차에도 있던 pack 으로 계산해요. pack 수가 다른 회차는 값이 튈 수 있어요.",
              "- 통과·실패 판단은 직전 실험과 같은 pack 끼리만 비교해요. 모든 회차는 결과 파일 `trend.csv` 에 있어요."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="실험 품질 검사 + 결과 추이")
    ap.add_argument("--root", required=True, help="실험 결과를 모은 폴더 (run_experiment.py --out)")
    ap.add_argument("--label", default=None, help="검사할 실험 이름. 기본: 가장 최근")
    ap.add_argument("--config", default=str(CONFIG), help="기준 파일")
    ap.add_argument("--report-only", action="store_true", help="나빠져도 실패로 끝내지 않기")
    args = ap.parse_args(argv)

    root = Path(args.root).expanduser()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    runs = list_runs(root)
    if not runs:
        print(f"실험 결과가 없어요: {root}")
        return 1
    idx = len(runs) - 1 if args.label is None else next((k for k, r in enumerate(runs) if r["label"] == args.label), None)
    if idx is None:
        print(f"실험을 찾지 못했어요: {args.label}")
        return 1
    run = runs[idx]
    cond = pick_condition(run, cfg)
    before_run = next((r for r in reversed(runs[:idx]) if packs_of(r, cond)), None)

    common = packs_of(run, cond) & packs_of(before_run, cond) if before_run else set()
    if before_run and not common:
        before_run = None                                    # 겹치는 pack 이 없으면 비교 안 함
    now = metrics(run, cond, common or None)
    before = metrics(before_run, cond, common) if before_run else None
    items = check(now, before, cfg)

    trend = trend_rows(runs[: idx + 1], cfg, packs_of(run, cond))
    changed = changed_only(trend)
    out = root / run["label"]
    write_trend_csv(out / "trend.csv", trend)
    (out / "trend.svg").write_text(svg_chart(changed[-15:]), encoding="utf-8")
    md = report(run["label"], cond, len(common), before_run, items, changed, total_runs=len(trend))
    (out / "gate.md").write_text(md, encoding="utf-8")
    print(md)
    failed = [i for i in items if not i["ok"]]
    if failed and not args.report_only:
        print("실패한 지표: " + ", ".join(NAMES[i["key"]] for i in failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
