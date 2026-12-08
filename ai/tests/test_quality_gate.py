"""실험 품질 검사(eval/quality_gate.py): 작은 가짜 실험 폴더로 통과·실패·추이 검사"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import quality_gate  # noqa: E402

SUMMARY_COLS = ["pack", "cls", "cond", "ok", "chance", "results", "mean_cm", "mismatch_rate", "id_switches"]
CROSS_COLS = ["pack", "cond", "warn_fn", "warn_fp"]


def _run(root, label, created, people, cross=(), commit="abc1234"):
    """people: [(pack, ok, chance, results, mean_cm, mismatch_rate, id_switches)]"""
    d = root / label
    d.mkdir()
    with open(d / "summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_COLS)
        for p in people:
            w.writerow([p[0], "person", "basic/improved", *p[1:]])
            w.writerow([p[0], "chair", "basic/improved", 1, 1, 1, 99.0, 0.5, 9])    # 사람만 봐야 함
    if cross:
        with open(d / "crossing.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(CROSS_COLS)
            for c in cross:
                w.writerow([c[0], "basic/improved", *c[1:]])
    (d / "meta.json").write_text(json.dumps({"created": created, "health": {"commit": commit}}))


def test_metrics_weighted_over_packs(tmp_path):
    _run(tmp_path, "a", "2026-12-01T00:00:00",
         [("s1", 9, 10, 10, 10.0, 0.1, 1), ("s2", 1, 10, 10, 20.0, 0.3, 2)], [("s1", 0, 1), ("s2", 1, 0)])
    run = quality_gate.load_run(tmp_path / "a")
    m = quality_gate.metrics(run, "basic/improved")
    assert m["accuracy"] == 0.5
    assert abs(m["mean_cm"] - 11.0) < 1e-9          # 맞은 개수로 가중: (9×10 + 1×20) / 10
    assert abs(m["mismatch_rate"] - 0.2) < 1e-9
    assert (m["id_switches"], m["warn_fn"], m["warn_fp"]) == (3, 1, 1)


def test_pass_then_fail_on_regression(tmp_path):
    _run(tmp_path, "a", "2026-12-01T00:00:00", [("s1", 10, 10, 10, 8.0, 0.1, 1)], [("s1", 0, 1)])
    _run(tmp_path, "b", "2026-12-02T00:00:00", [("s1", 10, 10, 10, 9.0, 0.1, 1)], [("s1", 0, 1)])
    assert quality_gate.main(["--root", str(tmp_path), "--label", "b"]) == 0
    assert "✅ 품질 검사 통과" in (tmp_path / "b" / "gate.md").read_text()

    _run(tmp_path, "c", "2026-12-03T00:00:00", [("s1", 10, 10, 10, 12.0, 0.1, 1)], [("s1", 1, 1)])
    assert quality_gate.main(["--root", str(tmp_path)]) == 1                  # 기본: 가장 최근 = c
    md = (tmp_path / "c" / "gate.md").read_text()
    assert "❌ 품질 검사 실패" in md and "평균 위치 오차" in md
    assert quality_gate.main(["--root", str(tmp_path), "--report-only"]) == 0


def test_compares_only_common_packs(tmp_path):
    _run(tmp_path, "a", "2026-12-01T00:00:00", [("s1", 10, 10, 10, 8.0, 0.0, 0)])
    # 새 pack s9 는 성적이 나빠도 직전과 비교하지 않음
    _run(tmp_path, "b", "2026-12-02T00:00:00", [("s1", 10, 10, 10, 8.0, 0.0, 0), ("s9", 0, 10, 10, 90.0, 0.9, 9)])
    assert quality_gate.main(["--root", str(tmp_path)]) == 0
    assert "같은 pack 1개" in (tmp_path / "b" / "gate.md").read_text()


def test_first_run_is_baseline_and_writes_trend(tmp_path):
    _run(tmp_path, "a", "2026-12-01T00:00:00", [("s1", 10, 10, 10, 8.0, 0.0, 0)])
    assert quality_gate.main(["--root", str(tmp_path)]) == 0
    out = tmp_path / "a"
    assert "기준선" in (out / "gate.md").read_text()
    assert (out / "trend.svg").read_text().startswith("<svg")
    assert len(list(csv.DictReader(open(out / "trend.csv")))) == 1


def test_absolute_limit(tmp_path):
    _run(tmp_path, "a", "2026-12-01T00:00:00", [("s1", 10, 10, 10, 30.0, 0.0, 0)])
    cfg = json.loads(quality_gate.CONFIG.read_text())
    cfg["absolute"]["mean_cm"] = 20.0
    (tmp_path / "cfg.json").write_text(json.dumps(cfg))
    assert quality_gate.main(["--root", str(tmp_path), "--label", "a", "--config", str(tmp_path / "cfg.json")]) == 1


def test_trend_keeps_only_changed_runs_on_current_packs(tmp_path):
    _run(tmp_path, "a", "2026-11-01T00:00:00", [("s1", 10, 10, 10, 20.0, 0.0, 0), ("old", 0, 10, 10, 90.0, 0.9, 9)])
    _run(tmp_path, "b", "2026-11-02T00:00:00", [("s1", 10, 10, 10, 20.0, 0.0, 0)])     # a 와 같음 (old 는 빼고 계산)
    _run(tmp_path, "c", "2026-11-03T00:00:00", [("s1", 10, 10, 10, 15.0, 0.0, 0)])     # 바뀜
    _run(tmp_path, "d", "2026-11-04T00:00:00", [("s1", 10, 10, 10, 15.0, 0.0, 0)])     # c 와 같음
    _run(tmp_path, "e", "2026-11-05T00:00:00", [("s1", 10, 10, 10, 15.0, 0.0, 0)])     # 이번 실험
    assert quality_gate.main(["--root", str(tmp_path)]) == 0
    rows = list(csv.DictReader(open(tmp_path / "e" / "trend.csv")))
    assert [r["label"] for r in rows] == ["a", "b", "c", "d", "e"]                  # csv 에는 전부
    assert float(rows[0]["mean_cm"]) == 20.0                                       # 이번 pack(s1)만으로 계산
    md = (tmp_path / "e" / "gate.md").read_text()
    assert "전체 5회 중 값이 바뀐 회차만" in md
    table = md.split("| 실험 |")[1]
    assert "| a |" in table and "| c |" in table and "| e |" in table
    assert "| b |" not in table and "| d |" not in table


def _band_run(root, label, created, warn_fp, warn_fp_band, mean_cm=10.0):
    _run(root, label, created, [("s1", 10, 10, 10, mean_cm, 0.0, 0)])
    with open(root / label / "crossing.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pack", "cond", "warn_fn", "warn_fp", "warn_fn_band", "warn_fp_band"])
        w.writerow(["s1", "basic/improved", 0, warn_fp, 0, warn_fp_band])


def test_warnings_judged_without_boundary_band(tmp_path):
    _band_run(tmp_path, "a", "2026-12-01T00:00:00", warn_fp=10, warn_fp_band=1, mean_cm=15.0)
    # 오경보가 늘었지만 경계(0.9~1.1m) 빼면 그대로 → 통과, 전체 오경보는 참고로만
    _band_run(tmp_path, "b", "2026-12-02T00:00:00", warn_fp=40, warn_fp_band=1, mean_cm=10.0)
    assert quality_gate.main(["--root", str(tmp_path)]) == 0
    md = (tmp_path / "b" / "gate.md").read_text()
    assert "| 경고 오경보 | 10 | **40** | +30 | 참고 |" in md
    assert "**좋아진 지표:** 평균 위치 오차 15.0 → 10.0" in md
    # 경계 밖 오경보가 늘면 실패
    _band_run(tmp_path, "c", "2026-12-03T00:00:00", warn_fp=40, warn_fp_band=5)
    assert quality_gate.main(["--root", str(tmp_path)]) == 1
    assert "경고 오경보 (경계 빼고)" in (tmp_path / "c" / "gate.md").read_text()
