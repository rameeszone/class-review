"""The Streamlit page (thin interface layer). Screen-reader first: real headings, text labels,
no information shown only by colour, tables with header rows.

All work happens in the AssessRecording use case; this module only collects input, shows progress
and renders the report. Uploads go to a per-run temp folder and are deleted afterwards (data rule).
"""

from __future__ import annotations

import shutil
import threading
from collections.abc import Callable
from pathlib import Path

import streamlit as st

from app.adapters.media.link_downloader import LinkDownloader, LinkError
from app.adapters.workspace import TempWorkspace
from app.application.assess_recording import AssessmentReport, AssessmentRequest, AssessRecording
from app.application.ports import MediaError
from app.domain.rubric import SPECS, CriterionStatus, clock
from app.ui.text_report import render_text

VIDEO_TYPES = ["mp4", "mov", "mkv", "webm", "m4a"]

# Also covers a click made while an upload is still in progress (found in B14). Streamlit shows the file
# name at once and only a spinner (with no accessible label) while uploading, so say how long it takes.
NO_INPUT = ("Please upload a recording or paste a link first. If you have just chosen a file, it may still "
            "be uploading (roughly 30 seconds for every 50 MB): wait a moment, then press the button again.")

INTRO = (
    "Upload a recording of an online chess class (or paste a link to it). The app rates the class as "
    "Poor, Average, Good or Excellent against a 12-point rubric based on the quality team's own review "
    "comments, and explains the rating with specific observations and timestamps."
)
HANDLING = (
    "- The recording is processed on this server only: audio, video and frames never leave it.\n"
    "- Names in the transcript are replaced (Teacher, S1, S2, ...) before anything is sent to the "
    "language model; only this anonymised text and measured numbers are sent.\n"
    "- Your files are deleted as soon as the analysis finishes. Nothing is stored."
)


# ---------------------------------------------------------------- plain helpers (unit-tested)


def result_line(report: AssessmentReport) -> str:
    a = report.assessment
    if a.rating is None:
        return "Rating: not possible (nothing could be assessed)"
    if a.gated:
        return f"Rating: {a.rating.value} (serious technical problems; teaching score {a.score:.1f} of 5)"
    return f"Rating: {a.rating.value} (score {a.score:.1f} of 5)"


def gate_explanation(report: AssessmentReport) -> str | None:
    a = report.assessment
    if not a.gated:
        return None
    return ("Rated Poor because of serious technical problems: " + "; ".join(a.technical_problems) + ". "
            "Classes with known quality issues are treated as failing whatever the teaching score.")


def criteria_rows(report: AssessmentReport) -> list[dict[str, str]]:
    rows = []
    for r in report.assessment.criteria:
        spec = SPECS[r.criterion]
        if r.status is CriterionStatus.ASSESSED:
            result = f"{r.score} of 5"
        elif r.status is CriterionStatus.INFO:
            result = "Information only"
        else:
            result = "Not assessable"
        first = r.observations[0] if r.observations else None
        evidence = _observation(first) if first else r.reason
        rows.append({"Criterion": f"{r.criterion}. {spec.name}", "Result": result,
                     "Type": spec.kind.value, "Main evidence": evidence})
    return rows


def _observation(o) -> str:
    return f"At {clock(o.timestamp)}: {o.text}" if o.timestamp is not None else o.text


# ---------------------------------------------------------------- page


def render_page(
    get_pipeline: Callable[[], AssessRecording],
    get_downloader: Callable[[], LinkDownloader],
    workspace: TempWorkspace,
    lock: threading.Lock,
) -> None:
    st.title("Class quality review")
    st.write(INTRO)
    st.header("How your recording is handled")
    st.markdown(HANDLING)

    st.header("1. Provide the recording")
    run_id = st.session_state.setdefault("run_id", 0)  # changing it clears the uploaders after a run
    way = st.radio("How do you want to provide the recording?", ["Upload a file", "Paste a link"],
                   key="way")
    video = link = None
    if way == "Upload a file":
        video = st.file_uploader("Class recording (video file, up to 500 MB)", type=VIDEO_TYPES,
                                 key=f"video-{run_id}")
    else:
        link = st.text_input("Link to the recording (https://, a direct download or a Google Drive share "
                             "link set to 'Anyone with the link')", key=f"link-{run_id}")
    vtt = st.file_uploader("Zoom transcript (.vtt), optional but recommended: without it the audio is "
                           "transcribed on this server, which takes a few minutes, is less accurate and "
                           "has no speaker names", type=["vtt"], key=f"vtt-{run_id}")

    st.header("2. Run the assessment")
    if st.button("Assess the recording", type="primary"):
        if video is None and not (link or "").strip():
            st.error(NO_INPUT)
        elif not lock.acquire(blocking=False):
            st.warning("Another recording is being analysed on this server. Please wait a minute and try "
                       "again.")
        else:
            try:
                _run(get_pipeline, get_downloader, workspace, video, link, vtt)
            finally:
                lock.release()
            st.session_state["run_id"] = run_id + 1

    report: AssessmentReport | None = st.session_state.get("report")
    if report is not None:
        _render_report(report)


def _run(get_pipeline, get_downloader, workspace, video, link, vtt) -> None:
    progress = st.progress(0.0, text="Starting…")
    st.session_state.pop("report", None)
    with workspace.run_folder() as inputs:
        try:
            if video is not None:
                progress.progress(0.02, text="Saving the upload…")
                video_path = inputs / f"recording{Path(video.name).suffix.lower()}"
                with video_path.open("wb") as out:
                    shutil.copyfileobj(video, out)
            else:
                progress.progress(0.02, text="Downloading the recording from the link…")
                video_path = get_downloader().download(link, inputs)
            vtt_path = None
            if vtt is not None:
                vtt_path = inputs / "transcript.vtt"
                vtt_path.write_bytes(vtt.getvalue())

            report = get_pipeline().run(
                AssessmentRequest(video_path, vtt_path),
                progress=lambda step, done: progress.progress(min(1.0, done), text=f"{step}…"),
            )
        except LinkError as err:
            progress.empty()
            st.error(str(err))
            return
        except MediaError as err:
            progress.empty()
            st.error(f"The recording could not be analysed: {err}")
            return
    progress.progress(1.0, text="Done.")
    st.session_state["report"] = report


def _render_report(report: AssessmentReport) -> None:
    a, f = report.assessment, report.facts
    st.header("3. Result")
    st.subheader(result_line(report))
    explanation = gate_explanation(report)
    if explanation:
        st.write(explanation)
    st.write(f"Confidence: {a.confidence.value}.")
    if a.confidence_reasons:
        st.markdown("\n".join(f"- {r}" for r in a.confidence_reasons))

    st.subheader("Strongest points")
    st.markdown("\n".join(f"- **{SPECS[k.criterion].name}** ({k.score} of 5): {_observation(k.observation)}"
                          for k in a.strengths) or "None scored 4 or 5.")
    st.subheader("Weakest points")
    st.markdown("\n".join(f"- **{SPECS[k.criterion].name}** ({k.score} of 5): {_observation(k.observation)}"
                          for k in a.weaknesses) or "None scored 3 or below.")

    st.subheader("All criteria")
    st.table(criteria_rows(report))

    st.subheader("Evidence for every criterion")
    for r in a.criteria:
        lines = [f"- {_observation(o)}" for o in r.observations]
        if r.reason:
            lines.append(f"- Note: {r.reason}")
        body = "\n".join(lines) or "- No detail."
        st.markdown(f"**{r.criterion}. {SPECS[r.criterion].name}**\n\n{body}")

    st.subheader("About this recording")
    source = f.transcript_source.value if f.transcript_source else "none"
    language = f.language.band.value if f.language else "not checked"
    st.markdown(
        f"- Length: {f.duration / 60:.0f} minutes; video: {'yes' if f.has_video else 'no'}; audio: "
        f"{'yes' if f.has_audio else 'no'}.\n"
        f"- Transcript: {source}; readable English: {language}; language model used: "
        f"{'yes' if f.llm_used else 'no'}.\n"
        f"- Analysis time: {sum(s for _, s in report.timings):.0f} seconds."
    )
    if report.problems:
        st.markdown("**Problems during the analysis**\n\n" + "\n".join(f"- {p}" for p in report.problems))
    st.download_button("Download the report (.txt)", render_text(report), file_name="class-review-report.txt",
                       mime="text/plain")
