# class-review

Rates the quality of an online chess class recording as **Poor, Average, Good or Excellent**, and
explains the rating with specific, timestamped observations.

**Live app:** https://class-review.rameesmuhammed.com (upload a recording, ideally with its Zoom
`.vtt` transcript, or paste a link).

## What it does

1. Takes a class recording (upload up to 500 MB, or an https link) and, optionally, the Zoom `.vtt`
   transcript. Without the `.vtt`, the audio is transcribed on the server.
2. Measures what can be seen and heard: whether the teacher's face is visible, the branded background,
   lighting, the teacher's voice energy, silences, sound problems and whether the teacher stays present.
3. Asks a language model (Claude) to judge the teaching from the **anonymised** transcript: rapport,
   new joiners, individual engagement, homework, wrap-up and tone. Every quote it cites is checked
   against the transcript; unverifiable quotes are dropped.
4. Combines everything into a rating with a confidence level, the strongest and weakest points, and
   evidence for each of the 12 criteria.

## How it works

The pipeline, in order (each step is one module; see [ARCHITECTURE.md](ARCHITECTURE.md)):

1. **Extract** (FFmpeg): 16 kHz mono audio and one frame every 30 seconds.
2. **Transcript:** the Zoom `.vtt`, or local speech recognition (faster-whisper `base`) without speaker names.
3. **Anonymise:** speakers become Teacher / S1, S2, ...; names in the text become roles or `[NAME]`.
4. **Language check:** how much of the transcript is readable English (code-switched or non-English
   classes are flagged rather than misjudged).
5. **Measure:** face detection (YuNet) on the teacher's video tile, background colour similarity,
   face brightness, teacher-only loudness, silences, sound complaints, students addressed by name.
6. **Judge:** one call to Claude Opus 5.5 with the anonymised transcript and the measured facts.
7. **Rate:** a weighted score, calibrated cut-offs, a technical-quality gate and a confidence level.

## The rubric

Twelve criteria, derived from the class quality team's own review comments:

| # | Criterion | Type | Judged by |
|---|---|---|---|
| C1 | Introduction and rapport before teaching | Scored | Language model |
| C2 | Time for new joiners to introduce themselves | Scored | Language model |
| C3 | Individual engagement (students called by name) | Scored | Language model |
| C4 | Homework given | Scored | Language model |
| C5 | Proper wrap-up | Scored | Language model |
| C6 | Energetic, pleasant communication | Low-weight hint | Measured voice + language model |
| C7 | Teacher's face visible | Scored | Measured |
| C8 | 8x8 branded background | Low-weight hint | Measured |
| C9 | Lighting | Low-weight hint | Measured |
| C10 | Teacher vs student talk | Information only | Measured |
| C11 | Teacher present throughout | Scored | Measured |
| C12 | Sound and connection | Scored | Measured |

Talk share is shown but not scored: in the samples, the weakest classes had the highest teacher share.

## How the rating is made

- **Score:** a weighted mean of the criteria that could be assessed (weights reflect what the reviewers
  emphasise; a criterion that cannot be assessed neither helps nor hurts).
- **Cut-offs:** Average from 2.88, Good from 3.72, Excellent from 4.05, calibrated on the labelled samples.
- **Technical-quality gate:** two or more serious technical problems (face almost never visible,
  branded background not used, repeated sound or connection problems) make the class Poor, whatever
  the teaching score. The page says so in words.
- **Confidence (High / Medium / Low):** lowered when there is no `.vtt` (no speaker names), when the
  transcript is partly or mostly not English, or when much of the rubric could not be assessed.

## How well it works

On the 10 labelled sample classes (small sample; treat as indicative):

| Check | Exact level | Within one level |
|---|---|---|
| In-sample | 7 / 10 | 10 / 10 |
| Leave-one-out (cut-offs fitted on 9, predict the 10th) | 5 / 10 | 10 / 10 |

- The language model's per-criterion judgements match the reviewers' notes closely (for example,
  homework scored 1 exactly for the classes the reviewers told to "give homework").
- A class rated from its video alone (no `.vtt`) got the same level as with its transcript.
- Timing on the server (2 vCPUs): about 40 seconds with a `.vtt`; about 3 to 5 minutes for a
  40 to 60 minute class without one (local transcription).
- Cost: about $0.14 of language-model use per class.

## Data handling

The recordings show children, so:

- Audio, video and frames are processed **only on this app's server**; they are never sent anywhere.
- **Only anonymised text and measured numbers** go to the language model. The code enforces this: the
  model's interface accepts only an anonymised-transcript type that only the anonymiser can create.
- Uploads live in a temporary folder that is deleted when the analysis ends (also on errors).
- This repository contains no recordings, transcripts, frames or names. Calibration results are kept
  locally; only the calibrated numbers are in the code.

## Limitations

- **Ten labelled samples** are too few for reliable calibration; the weights are judgement, not fitted.
- **Speech recognition is noisy:** Zoom's and Whisper's transcripts mangle chess terms; the model is told so.
- **Non-English classes:** Malayalam (and mixed) speech cannot be judged from the transcript; such
  classes are rated on the measured criteria with Low confidence. Local Indian-language recognition is
  possible future work; cloud speech services were ruled out by the data rule.
- **Anonymisation is heuristic:** a name that is also a very common English word, or one garbled into
  capitals, could still pass. During development one misheard first name reached the language model
  before the rule was hardened.
- **"No face in the teacher's tile" is not "camera off":** Zoom uses another layout before screen sharing.
- **Without a `.vtt`** there are no speaker names, so teacher presence and talk share are not assessed.
- Streamlit's uploader shows only an unlabelled spinner while uploading; the page explains how long to wait.

## Run it locally

```bash
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -r requirements-dev.txt
bash scripts/fetch_models.sh models                 # YuNet + Whisper base (checksum / revision pinned)
cp .env.example .env                                # add CLASS_REVIEW_LLM_API_KEY
streamlit run app/main.py                           # http://localhost:8501
python scripts/assess.py VIDEO --vtt TRANSCRIPT.vtt # or the same pipeline from the command line
```

Tests and lint: `ruff check . && pytest` (no media, no network, no cost).

## Run with Docker

```bash
docker build -t class-review .
docker run --rm -p 8501:8501 --env-file .env class-review
```

## Project layout and deployment

- [ARCHITECTURE.md](ARCHITECTURE.md): layers (domain, application ports, adapters, interface) and modules.
- [ENGINEERING.md](ENGINEERING.md): AWS infrastructure (OpenTofu), CI/CD (GitHub Actions with OIDC), secrets.
- [PLAN.md](PLAN.md): the original plan and rubric.
- Another language-model provider can be added with one adapter file (`app/adapters/llm/`).

## Contributing

`main` is protected: work on a branch, open a pull request, and merge once CI (lint, tests, Docker
smoke test) is green.
