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
