"""Standalone local recording console. No API client or provider calls."""
import streamlit as st

from speech_recording import load_guide, recording_path, save_recording

st.set_page_config(page_title="Local speech recording", layout="centered")
cases = load_guide()
st.title("Local Speech Recording Console")
st.caption("Local recordings only. Obtain consent before recording. Saving does not mark audio reviewed.")
if "speech_index" not in st.session_state:
    st.session_state.speech_index = 0
if "speech_take" not in st.session_state:
    st.session_state.speech_take = 0


def navigate(delta):
    st.session_state.speech_index = max(0, min(len(cases) - 1, st.session_state.speech_index + delta))
    st.session_state.speech_take += 1


def retake():
    st.session_state.speech_take += 1


saved = sum(recording_path(c["filename"]).is_file() for c in cases)
st.progress(saved / len(cases), text=f"Saved {saved} of {len(cases)}")
left, right = st.columns(2)
left.button("Previous", on_click=navigate, args=(-1,), disabled=st.session_state.speech_index == 0)
right.button("Next", on_click=navigate, args=(1,), disabled=st.session_state.speech_index == len(cases) - 1)
case = cases[st.session_state.speech_index]
st.subheader(f"{st.session_state.speech_index + 1}. {case['case_id']}")
st.caption(f"Language {case['language']} · Condition {case['condition']}")
st.write(case["script"])
if case["ambiguous"]:
    st.info("Record a reviewed ambiguous or inaudible signal. Do not invent a definite measurement.")
path = recording_path(case["filename"])
if path.is_file():
    st.caption("Existing local recording")
    st.audio(str(path))
clip = st.audio_input("Record up to 30 seconds", key=f"take_{st.session_state.speech_take}")
st.button("Retake", on_click=retake)
overwrite = st.checkbox("Confirm overwrite of this existing recording",
                        key=f"overwrite_{st.session_state.speech_take}") if path.exists() else False
if st.button("Save recording", disabled=clip is None or (path.exists() and not overwrite)):
    try:
        save_recording(case["filename"], clip.getvalue(), overwrite=overwrite)
    except Exception:
        st.error("Recording could not be saved. Check WAV format, duration and file availability.")
    else:
        st.success("Saved locally. Review remains pending.")
