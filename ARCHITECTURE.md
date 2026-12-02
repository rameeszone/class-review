# Architecture: class-review

**Status: LOCKED (decision D8, 2026-12-01, approved by the owner). Changes need the owner's approval.**

Read with [PLAN.md](PLAN.md) (what to build) and [ENGINEERING.md](ENGINEERING.md) (how we build and ship).
Decisions referred to as D1 to D7 are in WORKLOG.md.

## 1. Goals

1. **Clean Architecture:** business rules do not depend on frameworks, tools or providers.
   FFmpeg, OpenCV, Whisper, the LLM provider and Streamlit are details that can be swapped.
2. **SOLID, applied pragmatically:** small single-purpose modules and small interfaces; no DI framework,
   no deep class hierarchies, no ceremony for simple parts. About 25 modules in total.
3. **The data rule is enforced by the code's structure, not by care alone** (section 6).
4. **Testable without media or network:** the core runs in tests with fakes and synthetic transcripts.

## 2. Layers and the dependency rule

Four layers. Dependencies point **inward only**: an outer layer may import an inner one, never the reverse.

1. **Domain** (innermost): the concepts and rules of judging a class. Pure Python and the standard
   library only. No I/O, no third-party imports.
2. **Application:** the use cases (assess a recording, calibrate) and the **ports**: small interfaces
   (Python `Protocol`s) for everything the use cases need from the outside world.
3. **Adapters:** implementations of the ports with real tools: FFmpeg, faster-whisper, OpenCV/YuNet,
   numpy, wordfreq, the LLM provider SDK, temp-file handling.
4. **Interface** (outermost): the Streamlit UI and the command-line scripts. Thin: collect input, call
   a use case, show the result.

Plus two special modules at the edge:
- `config.py`: the **only** place that reads environment variables (ENGINEERING.md rule).
- `bootstrap.py`: the **composition root**, the only place that knows which concrete adapter implements
  which port. It builds the use cases and hands them to the UI or a script.

## 3. Folder structure

Shown as a nested list (easier with a screen reader than a drawn tree).

- `app/`: the Python package
  - `main.py`: Streamlit entry point; calls `bootstrap` and `ui`
  - `config.py`: `Settings`, read once from the environment / `.env`
  - `bootstrap.py`: composition root; wires adapters into use cases
  - `domain/`: pure rules, no I/O
    - `models.py`: `Segment`, `Transcript`, `AnonymisedTranscript`, `Evidence`, `CriterionResult`,
      `Assessment`, and the enums `Role`, `Rating`, `Confidence`, `TranscriptSource`, `CriterionStatus`
    - `metrics.py`: `AudioMetrics`, `VisualMetrics`, `TranscriptMetrics` (plain numbers with timestamps)
    - `rubric.py`: the locked rubric (D4) as data: id, name, kind (scored / hint / info), evidence source
    - `teacher.py`: identify the teacher (most questions; most words as tie-break)
    - `anonymise.py`: the D5 rules, given a `Vocabulary`
    - `language.py`: English-coverage score and band (D6), given a `Vocabulary`
    - `transcript_metrics.py`: teacher silent stretches, A/V complaints, students addressed, talk share
    - `criteria/`: rule-based criterion evaluators (one small module per family: visual, audio,
      presence, av_issues); each returns a `CriterionResult`
    - `rating.py`: weighted score, re-normalisation over assessable criteria, thresholds, confidence
  - `application/`
    - `ports.py`: all `Protocol` interfaces (section 4)
    - `assess_recording.py`: the main use case (section 5)
    - `calibrate.py`: runs the use case over labelled samples; returns numbers only
  - `adapters/`
    - `media/ffmpeg_extractor.py`: video -> 16 kHz mono WAV + one frame per N seconds
    - `media/link_downloader.py`: recording from an https link (public addresses only, size limit)
    - `transcript/vtt_reader.py`: Zoom VTT -> `Transcript`
    - `transcript/whisper_transcriber.py`: audio -> `Transcript` (D7)
    - `vision/yunet_face_detector.py`: image -> face boxes
    - `vision/frame_analyser.py`: frames -> `VisualMetrics` (teacher tile, face presence, brightness,
      background similarity); uses a `FaceDetector`
    - `audio/audio_analyser.py`: WAV + teacher segments -> `AudioMetrics`
    - `text/wordfreq_vocabulary.py`: `Vocabulary` backed by wordfreq + chess terms
    - `llm/anthropic_client.py`: the only provider-specific LLM file (Claude, D15); other providers are
      one more file each, registered in `bootstrap.LLM_PROVIDERS` and chosen by a setting
    - `llm/judge.py`: `CriterionJudge` via any `LLMClient` (provider-neutral): builds prompts, validates
      the JSON reply, verifies every quote against the transcript (`domain/evidence.py`)
    - `llm/prompts/`: prompt templates (plain text files)
    - `workspace.py`: per-run temp folder, always deleted at the end
  - `ui/streamlit_view.py`: renders upload, progress and the result (headings, text, tables; no
    colour-only information)
- `tests/`
  - `unit/`: domain and application tests with fakes; synthetic transcripts only
  - `integration/`: adapter tests (skipped automatically when FFmpeg or the model file is missing)
  - `fixtures/`: synthetic VTTs with made-up names; never anything from `data/`
- `scripts/`: `calibrate.py`, `leak_check.py`, `fetch_models.sh` (downloads YuNet, checks SHA-256)
- `models/` (git-ignored), `data/` (git-ignored)
- `deploy/`, `infra/`, `.github/workflows/`: as in ENGINEERING.md
- `Dockerfile`, `requirements.txt`, `pyproject.toml`, `.env.example`, `README.md`

## 4. Ports (application/ports.py)

Each port is small and has one job (Interface Segregation). The use case depends only on these
(Dependency Inversion).

| Port | Input -> output | Adapter(s) |
|---|---|---|
| `MediaExtractor` | video path -> audio path, frame paths with timestamps, duration | FFmpeg |
| `TranscriptReader` | VTT path -> `Transcript` | Zoom VTT reader |
| `Transcriber` | audio path -> `Transcript` | faster-whisper |
| `Vocabulary` | word -> is it a common English word / chess term | wordfreq + chess list |
| `FaceDetector` | image -> face boxes with confidence | YuNet |
| `FrameAnalyser` | frames -> `VisualMetrics` | OpenCV (uses `FaceDetector`) |
| `AudioAnalyser` | audio + teacher segments -> `AudioMetrics` | numpy |
| `LLMClient` | system + user prompt + JSON schema -> parsed JSON | one adapter per provider (Claude today) |
| `CriterionJudge` | `AnonymisedTranscript` + metrics + rubric -> `CriterionResult`s | LLM judge |
| `Workspace` | creates and always deletes a per-run temp folder | temp folder |
| `ProgressReporter` | step name + fraction done | Streamlit progress bar / console |

## 5. The main use case: AssessRecording

Input: `AssessmentRequest(video_path, vtt_path | None)`. Output: `Assessment`.

1. Open a `Workspace` (temp folder; deleted in `finally`, success or failure).
2. `MediaExtractor` -> audio + frames.
3. Transcript: `TranscriptReader` if a VTT was given, else `Transcriber` (D7).
4. `domain.teacher` -> roles; `domain.anonymise` -> `AnonymisedTranscript` (D5).
5. `domain.language` -> coverage band (D6).
6. Measurements: `FrameAnalyser`, `AudioAnalyser`, `domain.transcript_metrics`.
7. Criteria: rule-based evaluators (domain) + `CriterionJudge` (LLM) for the transcript criteria.
8. `domain.rating` -> rating, confidence, strongest and weakest observations.
9. Report progress after each step.

**Fault tolerance:** a step that fails does not crash the run. Its criteria come back as
"not assessable" with the reason (e.g. no video stream -> visual criteria not assessable), and the
confidence drops. Only a run with nothing assessable ends in an error message.

## 6. How the data rule is enforced

1. **Type gate:** `CriterionJudge` and the LLM prompt builder accept only `AnonymisedTranscript`, a
   type that only `domain.anonymise` creates. Raw `Transcript` text cannot reach the LLM by accident.
2. **No media in the LLM adapter:** the LLM adapter has no access to audio, frames or file paths; it
   receives text and numbers only.
3. **Workspace cleanup:** uploads and extracted media live only in the per-run temp folder, deleted in
   `finally`.
4. **No content in logs:** logging records step names, timings and numbers, never transcript text.
5. **Tests never use `data/`:** fixtures are synthetic; `scripts/leak_check.py` and
   `scripts/calibrate.py` read `data/` locally and print numbers only.

## 7. SOLID, mapped to this design

- **Single responsibility:** one module per job (extract, read, transcribe, anonymise, measure, judge,
  rate, render). The UI only renders; the use case only orchestrates.
- **Open/closed:** a new criterion is a new evaluator + one rubric entry; a new LLM provider is a new
  `LLMClient` adapter. Existing code is not edited for either.
- **Liskov substitution:** both transcript sources return the same `Transcript`; shared contract tests
  run against the VTT reader and the Whisper transcriber alike.
- **Interface segregation:** small ports (a `FaceDetector` only detects faces), not one "MediaService".
- **Dependency inversion:** the use case depends on `ports.py`; `bootstrap.py` injects the adapters.

## 8. Deliberately not done (pragmatism)

- No dependency-injection framework: plain constructor arguments in `bootstrap.py`.
- No abstract base-class hierarchies: `typing.Protocol` + `dataclasses`.
- No database or repository layer: nothing is stored between runs (data rule).
- No plugin system or step registry: the use case is a readable, linear sequence of steps.

## 9. Testing strategy

- **Unit (fast, always run):** domain rules and the use case with fake ports and synthetic transcripts.
- **Integration (run when tools exist):** FFmpeg extractor, YuNet detector, VTT reader on synthetic
  files; skipped automatically if FFmpeg or the model is missing.
- **Local-only checks on real data (never in CI, never committed):** `leak_check.py` (D5 target 0) and
  `calibrate.py` (accuracy and leave-one-out on the 10 labelled samples, numbers only).
- **Lint:** ruff. CI runs ruff + unit + integration (per ENGINEERING.md).

## 10. Changes this made to ENGINEERING.md (applied 2026-12-01 on locking)

- The repository layout section changed from `app/pipeline/` + `app/llm/` to the layers above.
- Added `bootstrap.py` (composition root) and `scripts/fetch_models.sh`.
