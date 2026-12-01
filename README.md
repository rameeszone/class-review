# class-review

Rates the quality of an online class recording as Poor, Average, Good or Excellent, and explains the
rating with specific, timestamped observations.

Work in progress. Design: [PLAN.md](PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md),
[ENGINEERING.md](ENGINEERING.md).

## Data handling

Recordings are processed locally. Only anonymised text and measured numbers are sent to an LLM.
No recordings, transcripts or frames are stored in this repository.

## Run locally

```bash
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -r requirements-dev.txt
ruff check . && pytest                              # lint and tests
streamlit run app/main.py                           # http://localhost:8501
```

## Run with Docker

```bash
docker build -t class-review .
docker run --rm -p 8501:8501 class-review           # http://localhost:8501
```

## Contributing

`main` is protected: work on a branch, open a pull request, and merge once CI (lint, tests, Docker
smoke test) is green.
