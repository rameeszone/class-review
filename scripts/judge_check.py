"""Local-only, PAID: run the LLM judge on ONE sample transcript (needs CLASS_REVIEW_LLM_API_KEY in .env).

Usage:  python scripts/judge_check.py PATH_TO_VTT
Sends only the anonymised transcript and measured numbers. Prints the scores, the verified
observations (anonymised), how many cited quotes were dropped, the tokens used and the estimated cost.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.llm.judge import LlmCriterionJudge  # noqa: E402
from app.bootstrap import (  # noqa: E402
    build_english_lexicon,
    build_language_thresholds,
    build_llm_client,
    build_transcript_reader,
    build_vocabulary,
)
from app.config import Settings  # noqa: E402
from app.domain.anonymise import anonymise  # noqa: E402
from app.domain.language import assess_language  # noqa: E402
from app.domain.rubric import SPECS, clock  # noqa: E402
from app.domain.teacher import assign_roles  # noqa: E402
from app.domain.transcript_metrics import compute_transcript_metrics  # noqa: E402

PRICE_PER_MTOK = {"claude-opus-5-5": (4.0, 20.0)}  # input, output (USD); from the Claude API reference


def main(vtt: Path) -> None:
    s = Settings.from_env()
    client = build_llm_client(s)
    if client is None:
        raise SystemExit("No CLASS_REVIEW_LLM_API_KEY configured (.env).")
    raw = build_transcript_reader().read(vtt)
    anon = anonymise(raw, assign_roles(raw), build_vocabulary(s))
    language = assess_language(anon, build_english_lexicon(s), build_language_thresholds(s))
    judge = LlmCriterionJudge(client)
    start = time.perf_counter()
    results = judge.judge(anon, compute_transcript_metrics(anon), language)
    took = time.perf_counter() - start
    for r in results:
        print(f"{r.criterion} {SPECS[r.criterion].name}: {r.score if r.score else r.status.value}"
              f"{' (' + r.reason + ')' if r.reason else ''}")
        for o in r.observations:
            print(f"    [{clock(o.timestamp) if o.timestamp is not None else '  -  '}] {o.text}")
    usage = getattr(client, "last_usage", {})
    price_in, price_out = PRICE_PER_MTOK.get(s.llm_model, (0.0, 0.0))
    cost = usage.get("input_tokens", 0) / 1e6 * price_in + usage.get("output_tokens", 0) / 1e6 * price_out
    print(f"dropped quotes: {judge.last_dropped_quotes}; tokens: {usage}; ~${cost:.3f}; {took:.0f} s; "
          f"model {s.llm_model}, effort {s.llm_effort}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: judge_check.py PATH_TO_VTT")
    main(Path(sys.argv[1]))
