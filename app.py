import streamlit as st

from backend.services.video_application import (
    VideoApplication,
)


st.set_page_config(
    page_title="AI Video Marketing Generator",
    page_icon="🎬",
    layout="wide",
)


@st.cache_resource
def get_application():

    return VideoApplication()


application = get_application()


st.title("🎬 AI Video Marketing Generator")

st.markdown(
    "Create professional AI marketing videos "
    "using AI-generated prompts and video generation."
)


# ==================================================
# 1. VIDEO IDEA
# ==================================================

st.subheader("1. Describe your video")

idea = st.text_area(
    "What do you want to promote?",
    placeholder=(
        "Example: Create a promotional video "
        "for JB Express Packers and Movers "
        "showing a family moving to a new home."
    ),
    height=150,
)


if st.button(
    "✨ Generate Video Prompt",
    type="primary",
    use_container_width=True,
):

    if not idea.strip():

        st.warning(
            "Please describe your video idea."
        )

    else:

        with st.spinner(
            "Creating professional video prompt..."
        ):

            try:

                prompt = (
                    application.create_video_prompt(
                        idea
                    )
                )

                st.session_state[
                    "video_prompt"
                ] = prompt

                st.success(
                    "Video prompt generated!"
                )

            except Exception as error:

                st.error(
                    f"Prompt generation failed: {error}"
                )


# ==================================================
# 2. VIDEO PROMPT
# ==================================================

if "video_prompt" in st.session_state:

    st.divider()

    st.subheader(
        "2. Review or edit your video prompt"
    )

    edited_prompt = st.text_area(
        "Video Prompt",
        value=st.session_state[
            "video_prompt"
        ],
        height=300,
    )

    st.session_state[
        "video_prompt"
    ] = edited_prompt


    # ==================================================
    # 3. CREATE VIDEO JOB
    # ==================================================

    st.subheader(
        "3. Create Video Job"
    )

    if st.button(
        "🎬 Generate Video",
        use_container_width=True,
    ):

        if not edited_prompt.strip():

            st.warning(
                "Video prompt cannot be empty."
            )

        else:

            try:

                job = (
                    application.create_video_job(
                        edited_prompt
                    )
                )

                st.session_state[
                    "video_job_id"
                ] = job.id

                st.success(
                    "Video generation job created!"
                )

            except Exception as error:

                st.error(
                    f"Could not create video job: "
                    f"{error}"
                )


# ==================================================
# 4. JOB STATUS
# ==================================================

if "video_job_id" in st.session_state:

    job_id = st.session_state[
        "video_job_id"
    ]

    st.divider()

    st.subheader(
        "4. Video Generation Status"
    )


    @st.fragment(run_every="2s")
    def show_job_status():

        job = application.get_video_job(
            job_id
        )

        if job is None:

            st.error(
                f"Job not found: {job_id}"
            )

            return


        # ------------------------------------------
        # JOB INFORMATION
        # ------------------------------------------

        col1, col2 = st.columns(2)


        with col1:

            st.metric(
                "Job ID",
                job.id,
            )


        with col2:

            st.metric(
                "Status",
                job.status.value.upper(),
            )


        # ------------------------------------------
        # QUEUED
        # ------------------------------------------

        if job.status.value == "queued":

            st.info(
                "⏳ Your video generation job "
                "is waiting in the queue."
            )


        # ------------------------------------------
        # PROCESSING
        # ------------------------------------------

        elif job.status.value == "processing":

            st.warning(
                "⚙️ Your video is currently "
                "being generated."
            )

            st.progress(
                50,
                text="Generating video..."
            )


        # ------------------------------------------
        # COMPLETED
        # ------------------------------------------

        elif job.status.value == "completed":

            st.success(
                "✅ Video generation completed!"
            )

            if job.output_path:

                st.write(
                    f"Output: `{job.output_path}`"
                )

                st.info(
                    "The real MP4 will appear here "
                    "when the video provider is connected."
                )


        # ------------------------------------------
        # FAILED
        # ------------------------------------------

        elif job.status.value == "failed":

            st.error(
                "❌ Video generation failed."
            )

            if job.error:

                st.code(
                    job.error
                )


        else:

            st.warning(
                f"Unknown job status: "
                f"{job.status.value}"
            )


    show_job_status()