import streamlit as st

from groq_prompt import GroqPromptEngine


st.set_page_config(
    page_title="AI Video Generator",
    page_icon="🎬",
    layout="centered",
)


st.title("🎬 AI Video Generator")

st.write(
    "Turn a simple idea into a cinematic "
    "text-to-video prompt."
)


user_idea = st.text_area(
    "Describe your video idea",
    placeholder=(
        "Example: A premium coffee brand "
        "being prepared in a luxury cafe."
    ),
    height=150,
)


if st.button(
    "✨ Generate Video Prompt",
    type="primary",
):

    if not user_idea.strip():

        st.warning(
            "Please enter a video idea."
        )

    else:

        try:

            with st.spinner(
                "Creating cinematic prompt..."
            ):

                engine = GroqPromptEngine()

                video_prompt = (
                    engine.create_video_prompt(
                        user_idea
                    )
                )

            st.success(
                "Video prompt generated!"
            )

            st.subheader(
                "🎥 Generated Video Prompt"
            )

            st.write(video_prompt)

            st.divider()

            st.info(
                "Video generation will be connected "
                "in the next step."
            )

        except Exception as e:

            st.error(
                f"Something went wrong: {e}"
            )