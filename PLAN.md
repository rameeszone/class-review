# Class Quality Assessor: build plan

24-hour build challenge. Window: **Tue 1 Dec 2026, 8:00 PM IST to Wed 2 Dec 2026, 8:00 PM IST**.
Expected effort is 4–5 hours. Aim to submit by about 6 PM on Wednesday.

## The task

Build a simple, working app that:
1. Accepts a new online class recording (upload or link).
2. Classifies its quality as **Poor, Average, Good or Excellent**.
3. Explains the rating with **specific observations** (with timestamps), not generic statements.

They will test it with a recording we have not seen.

Scoring: AI assessment quality 35% · problem-solving and use of AI 30% · working app and code 25% · clarity 10%.

## Data-handling rule (decided)

The brief says: keep recordings confidential, never publish them, and process them only with services
the organiser permits (children are visible). It does not list any permitted services, so:

- **Video and audio are processed locally only** (FFmpeg, OpenCV, audio library, local transcription).
- **Only anonymised text goes to an LLM**: the transcript with every person's name replaced
  ("Teacher", "Student 1", ...) plus the measured numbers. No video, audio or images leave the app.
- **Never commit recordings, transcripts or frames.** `data/` is git-ignored. Uploaded files are deleted
  after each analysis.
- The write-up states this choice explicitly.

## Dataset

Download the Drive folder into `data/` (git-ignored). Structure: level folders directly under `data/`:
`excellent`, `good`, `average`, `weak`, `quality issue`, `demo`, each with two MP4s (50–340 MB, 38–89 min)
and their Zoom `.vtt` transcripts, plus `feedbacks.pdf`. The two demos have no label.

Sample labels: 2 recordings per level (Excellent, Good, Average, Weak = Poor, and "known quality issues").
The class codes, labels and reviewer comments are in `data/feedbacks.pdf` (confidential: not repeated here).

## Rubric (locked 2026-12-01, decision D4 in WORKLOG.md)

Derived from the reviewers' feedback, then checked against the data in step 1 (evidence in WORKLOG.md).
The classes are online chess classes; layout is Zoom with the shared board and the speaker's tile top right.

**Scored criteria**

| # | Criterion | Source of evidence |
|---|---|---|
| 1 | Introduction and rapport building before teaching (not jumping straight into revision) | LLM on anonymised transcript, first ~5 min |
| 2 | Time for new joiners to introduce themselves | LLM on anonymised transcript |
| 3 | Individual engagement: calls on students by name, includes everyone | LLM on transcript + count of distinct students addressed |
| 4 | Homework given | LLM on transcript, last ~10 min (keyword search alone misses it: noisy ASR) |
| 5 | Proper conclusion / wrap-up | LLM on transcript, last ~5 min |
| 7 | Teacher's face visible | frames: YuNet face detection on the teacher (top-right) tile, share of minutes |
| 11 | Teacher present throughout (no long teacher-silent stretch, doesn't leave early) | transcript timings of the teacher's speech |
| 12 | Sound / connection problems | transcript: students' complaints ("can't hear you", "louder", ...) |

**Low-weight hints** (shown with their confidence)

| # | Criterion | Source of evidence |
|---|---|---|
| 6 | Energetic, pleasant communication | LLM tone read + teacher-only loudness and its variation (depends on mic gain) |
| 8 | 8x8 branded background in use | colour similarity of the area around the teacher's face vs a reference (medium confidence) |
| 9 | Lighting | brightness of the teacher's face (blur dropped: not reliable) |

**Shown as information, not scored**

| # | Criterion | Why not scored |
|---|---|---|
| 10 | Teacher vs student talk share | Points the wrong way in the samples (weak classes have the highest teacher share) |

Weights and the Poor / Average / Good / Excellent thresholds are set in calibration on the 10 labelled samples.

## Pipeline

1. **Input:** upload an MP4, or a link; optional `.vtt` transcript.
2. **Extract:** FFmpeg → mono 16 kHz audio + one frame every 30 s.
3. **Transcript** (locked, D7): use the `.vtt` if given (recommended on the upload page). Otherwise
   transcribe locally with faster-whisper (English, int8, VAD filter); `base` vs `small` chosen by a
   measured timing test (target: whole analysis < ~10 min). No diarisation: the LLM labels segments
   Teacher / Student, and teacher-timing criteria are capped at Medium confidence. The result page
   shows which transcript source was used.
4. **Anonymise** (locked, D5), all local, before any LLM call:
   (a) speaker labels → Teacher (asks the most questions) / S1..Sn;
   (b) name parts from the labels, fuzzy-matched in the text → the same role;
   (c) capitalised words not in an English word list (`wordfreq`) or chess vocabulary → `[NAME]`;
   (d) regex masks for emails, phone numbers, URLs, meeting IDs;
   (e) a local leak check over the sample transcripts (target: 0 label names survive).
4b. **Language check** (locked, D6): "English coverage" = share of transcript words in the English word
   list. High → normal run; medium → the LLM is told parts are non-English/garbled; low → transcript
   criteria are "not assessable" (never scored as "absent"). Thresholds set on the 12 samples.
   Non-English transcription/translation is out of scope (stated as a limitation).
5. **Measure:**
   - Audio: loudness/energy variation, silence ratio, speaking rate.
   - Frames: face-present ratio, camera-off stretches, brightness, blur, background similarity.
   - Transcript: talk ratio, number of distinct students addressed, questions asked.
6. **LLM judgement:** anonymised transcript (chunked) + measurements + rubric → JSON per criterion:
   score 1–5, evidence quotes, timestamps. Provider-agnostic wrapper (whichever API key is available).
7. **Rating:** weighted rubric score → Poor / Average / Good / Excellent, with thresholds calibrated on
   the 10 labelled samples. Any criterion may be "not assessable" (with a reason); weights are
   re-normalised over the assessable ones, and an overall confidence (High / Medium / Low) is shown. Show the per-criterion table and the 3 strongest and 3 weakest observations.
8. **Calibrate:** run all 10 samples, compare with their labels, and report the result (including
   leave-one-out) in the write-up. Store only the numeric results, never the media.

## App and hosting

Hosting and delivery follow [ENGINEERING.md](ENGINEERING.md) (owner decision, 2026-12-01).

- Streamlit (simple, accessible). Upload limit set in the container settings (ENGINEERING.md).
- Host on AWS: one EC2 `t3.large` behind Caddy (HTTPS) at `https://class-review.rameesmuhammed.com`,
  created with OpenTofu, deployed by GitHub Actions (OIDC). LLM API key in SSM Parameter Store.
- `main` is protected: each build step is a feature branch + PR with green CI; the owner merges.
- Show progress for each step; a typical class should finish within a few minutes.

## Time plan

| When | What |
|---|---|
| Tue 8–9 PM | Explore data: read the VTTs, grab sample frames, confirm the signals are visible |
| Tue 9–11 PM | Extraction + measurements + anonymisation |
| Wed morning | LLM rubric scoring, calibration on the 10 samples |
| Wed afternoon | Streamlit app, deploy, test with one sample end to end |
| Wed by ~6 PM | README, 300-word explanation, export AI chat history, submit the form |

## Submission checklist

- [ ] Hosted app link works from a private/incognito browser
- [ ] GitHub repo: code + README (how to run), no secrets, no recordings/transcripts/frames
- [ ] AI interaction history exported, personal info and credentials redacted
- [ ] Explanation, max 300 words: approach and why, what worked/failed, main limitations, data-handling choice
- [ ] Submit via the Google Form (signed in to Google for the file upload)
