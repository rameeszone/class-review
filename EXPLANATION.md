# Class quality review: approach (300-word explanation)

**Approach.** I first read the reviewers' feedback and the data, and built a 12-criterion rubric from what
the reviewers actually comment on: rapport, new joiners, calling students by name, homework, wrap-up,
energy, the teacher's camera, the branded background and lighting. Each criterion is judged by the best
signal for it. Measurable ones are measured locally (face detection on the teacher's video tile,
background colour, voice loudness, silences, sound complaints). Spoken-content ones are judged by Claude
from an anonymised transcript, which must quote the transcript; every quote is verified and unverifiable
ones are dropped. A weighted score, calibrated on the ten labelled classes, gives the rating, with a
confidence level and timestamped evidence.

**Data handling.** The brief lists no permitted services, so audio, video and frames never leave our
server; only anonymised text and numbers reach the language model, enforced by the code's types.

**What worked.** The language model's judgements matched the reviewers' notes closely (homework, rapport).
Leave-one-out, 5 of 10 classes get the exact level and all 10 are within one level. A "technical-quality
gate" mirrors the reviewers' "known quality issues" category. Without a transcript, local Whisper
transcription still gave the same level for a tested class.

**What failed, and was fixed.** JPEG colours differed between FFmpeg versions, breaking the background
check in production (now PNG, verified inside the Docker image). A child's misheard name slipped past
the anonymiser once, without speaker labels (rule hardened). Zoom writes Malayalam as real English
words, so language detection needed a stricter vocabulary.

**Limitations.** Ten samples are too few for confident calibration. Non-English classes are rated on
measured criteria only, with low confidence. Anonymisation is heuristic. Without a `.vtt`, teacher
presence cannot be assessed.
