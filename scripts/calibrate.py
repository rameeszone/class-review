"""Local-only calibration of the rating cut-offs on the labelled samples (B11, decision D16). PAID.

Usage:  python scripts/calibrate.py [DATA_DIR] [--refresh]

1. Runs the full pipeline (with the LLM) on every sample with a .vtt. Per-sample criterion scores are
   cached in DATA_DIR/_calibration/ (git-ignored) so re-fitting never pays twice; --refresh re-runs.
2. Labels from the folder: excellent, good, average; weak and "quality issue" -> Poor (D16);
   demo folders are unlabelled (reported, not fitted).
3. Fits the three cut-offs on the weighted score (weights fixed): most exact matches, then the smallest
   total level distance, then cut-offs half-way between neighbouring scores. Reports in-sample and
   leave-one-out (fit on the others, predict the one left out).
Prints numbers only: no transcript text, no names.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.llm.judge import LlmCriterionJudge  # noqa: E402
from app.application.assess_recording import AssessmentRequest  # noqa: E402
from app.bootstrap import build_assess_recording, build_llm_client  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.rating import Rating, RatingPolicy, technical_problems  # noqa: E402

LEVELS = [Rating.POOR, Rating.AVERAGE, Rating.GOOD, Rating.EXCELLENT]
FOLDER_LABEL = {"excellent": Rating.EXCELLENT, "good": Rating.GOOD, "average": Rating.AVERAGE,
                "weak": Rating.POOR, "quality issue": Rating.POOR}
PRICE = (4.0, 20.0)  # claude-opus-5-5, USD per million input / output tokens


class CountingClient:
    def __init__(self, inner) -> None:
        self.inner, self.input_tokens, self.output_tokens = inner, 0, 0

    def complete_json(self, system, user, schema):
        try:
            return self.inner.complete_json(system, user, schema)
        finally:
            usage = getattr(self.inner, "last_usage", {})
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)


def _key(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return code.group(0) if code else ("english" if "english" in path.name.lower() else "malayalam")


def run_samples(data_dir: Path, refresh: bool) -> list[dict]:
    cache = data_dir / "_calibration"
    cache.mkdir(exist_ok=True)
    settings = Settings.from_env()
    counter = CountingClient(build_llm_client(settings))
    pipeline = build_assess_recording(settings, judge=LlmCriterionJudge(counter))
    samples = []
    for vtt in sorted(data_dir.glob("*/*.vtt")):
        sample_id = f"{vtt.parent.name}/{_key(vtt)}"
        cached = cache / f"{vtt.parent.name.replace(' ', '_')}_{_key(vtt)}.json"
        if cached.exists() and not refresh:
            samples.append(json.loads(cached.read_text(encoding="utf-8")))
            continue
        video = next(p for p in vtt.parent.glob("*.mp4") if _key(p) == _key(vtt))
        before = (counter.input_tokens, counter.output_tokens)
        report = pipeline.run(AssessmentRequest(video, vtt))
        record = {
            "id": sample_id,
            "label": FOLDER_LABEL[vtt.parent.name].value if vtt.parent.name in FOLDER_LABEL else None,
            "scores": {r.criterion: r.score for r in report.assessment.criteria},
            "language": report.facts.language.band.value if report.facts.language else None,
            "problems": len(report.problems),
            "tokens": [counter.input_tokens - before[0], counter.output_tokens - before[1]],
        }
        cached.write_text(json.dumps(record, indent=1), encoding="utf-8")
        samples.append(record)
        print(f"  ran {sample_id}: tokens {record['tokens']}", file=sys.stderr)
    spent = counter.input_tokens / 1e6 * PRICE[0] + counter.output_tokens / 1e6 * PRICE[1]
    print(f"LLM spend this run: {counter.input_tokens} in + {counter.output_tokens} out tokens "
          f"= ${spent:.2f}")
    return samples


def weighted(scores: dict, weights) -> float:
    used = [(weights[c], s) for c, s in scores.items() if s is not None and weights.get(c, 0) > 0]
    return sum(w * s for w, s in used) / sum(w for w, _ in used)


def predict(score: float, cuts: tuple[float, float, float]) -> Rating:
    return LEVELS[sum(score >= c for c in cuts)]


def fit(points: list[tuple[float, Rating]]) -> tuple[float, float, float]:
    """Cut-offs half-way between neighbouring scores; best exact matches, then smallest level distance."""
    xs = sorted({s for s, _ in points})
    candidates = [xs[0] - 0.5] + [(a + b) / 2 for a, b in itertools.pairwise(xs)] + [xs[-1] + 0.5]

    def cost(cuts):
        misses = sum(predict(s, cuts) != y for s, y in points)
        distance = sum(abs(LEVELS.index(predict(s, cuts)) - LEVELS.index(y)) for s, y in points)
        return misses, distance

    best = min((c for c in itertools.combinations(candidates, 3)), key=cost)
    return tuple(round(c, 3) for c in best)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("data_dir", nargs="?", type=Path, default=Path("data"))
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    samples = run_samples(args.data_dir, args.refresh)
    policy = RatingPolicy()
    for s in samples:
        s["score"] = weighted(s["scores"], policy.weights)
        s["gated"] = 0 < policy.quality_gate_flags <= len(technical_problems(s["scores"]))
    labelled = [s for s in samples if s["label"]]

    def ungated(group):  # the cut-offs are fitted on the classes the quality gate does not decide
        return [(o["score"], Rating(o["label"])) for o in group if not o["gated"]]

    cuts = fit(ungated(labelled))
    in_app = (policy.average, policy.good, policy.excellent)
    print(f"\nCut-offs in the app (Average, Good, Excellent): {in_app}")

    print(f"\nFitted cut-offs (Average, Good, Excellent): {cuts}")
    cols = [f"C{i}" for i in range(1, 13) if i != 10]
    header = " ".join(f"{c:>3s}" for c in cols)
    print(f"{'sample':24s} {'label':9s} {'score':>5s} {'in-sample':9s} {'leave-1-out':11s} {header}")
    exact = within = loo_exact = loo_within = 0
    for s in samples:
        pred = Rating.POOR.value if s["gated"] else predict(s["score"], cuts).value
        loo = "-"
        if s["label"]:
            others = ungated([o for o in labelled if o is not s])
            loo = Rating.POOR.value if s["gated"] else predict(s["score"], fit(others)).value
            truth = LEVELS.index(Rating(s["label"]))
            gap, loo_gap = (abs(LEVELS.index(Rating(p)) - truth) for p in (pred, loo))
            exact += gap == 0
            within += gap <= 1
            loo_exact += loo_gap == 0
            loo_within += loo_gap <= 1
        cells = " ".join(f"{s['scores'].get(c) if s['scores'].get(c) is not None else '-':>3}" for c in cols)
        print(f"{s['id']:24s} {(s['label'] or 'none'):9s} {s['score']:5.2f} {pred:9s} {loo:11s} {cells}")
    n = len(labelled)
    print(f"\nIn-sample: exact {exact}/{n}, within one level {within}/{n}")
    print(f"Leave-one-out: exact {loo_exact}/{n}, within one level {loo_within}/{n}")


if __name__ == "__main__":
    main()
