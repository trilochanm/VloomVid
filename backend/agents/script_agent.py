import json

from groq import Groq
from pydantic import BaseModel, ConfigDict, Field

from backend.config import settings


# ============================================================
# VIDEO SCRIPT SCHEMA
# ============================================================


class VideoScript(BaseModel):
    """
    Structured video script produced by the Script Agent.
    """

    # Groq strict Structured Outputs requires closed objects.
    model_config = ConfigDict(
        extra="forbid"
    )

    title: str = Field(
        description="Short title for the video."
    )

    hook: str = Field(
        description="Short attention-grabbing opening."
    )

    body: str = Field(
        description="Concise main message of the video."
    )

    call_to_action: str = Field(
        description="Clear action for the viewer."
    )

    voiceover: str = Field(
        description="Complete spoken narration."
    )

    visual_direction: str = Field(
        description="Concise overall visual direction."
    )

    tone: str = Field(
        description="Overall creative tone."
    )

    language: str = Field(
        description="Language used for the script."
    )

    estimated_duration_seconds: int = Field(
        ge=5,
        le=180,
        description="Estimated final video duration."
    )


# ============================================================
# ERROR
# ============================================================


class ScriptAgentError(Exception):
    """
    Raised when the Script Agent cannot generate
    or validate a video script.
    """


# ============================================================
# SCRIPT AGENT
# ============================================================


class ScriptAgent:
    """
    AI agent that transforms a user video brief
    into a structured production-ready script.
    """

    SYSTEM_PROMPT = """
You are the Script Agent for a professional AI
video-generation SaaS platform.

Transform the user's video brief into a concise,
production-ready video script.

Return ONLY the requested structured data.

Rules:

- Respect the requested duration.
- Keep the narration concise.
- Make the opening hook strong.
- Keep the CTA clear.
- Match the audience, platform and tone.
- Do not invent facts not supplied by the user.
- Do not create scene numbers.
- Do not write long explanations.
- Do not repeat information.
- visual_direction must be concise.
- voiceover must naturally fit the requested duration.
"""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
    ):
        """
        Initialize the Script Agent.
        """

        self.api_key = (
            api_key
            or settings.GROQ_API_KEY
        )

        self.model = (
            model
            or settings.GROQ_MODEL
        )

        if not self.api_key:
            raise ScriptAgentError(
                "GROQ_API_KEY is not configured."
            )

        self.client = Groq(
            api_key=self.api_key
        )

    # ========================================================
    # GENERATE SCRIPT
    # ========================================================

    def generate(
        self,
        *,
        brief: str,
        duration_seconds: int = 30,
        platform: str = "general",
        audience: str = "general",
        tone: str = "professional",
        language: str = "English",
        call_to_action: str = "",
    ) -> VideoScript:
        """
        Generate a structured video script.
        """

        # ----------------------------------------------------
        # Validate brief
        # ----------------------------------------------------

        if not brief or not brief.strip():
            raise ValueError(
                "Video brief cannot be empty."
            )

        # ----------------------------------------------------
        # Validate duration
        # ----------------------------------------------------

        if duration_seconds < 5:
            raise ValueError(
                "Duration must be at least 5 seconds."
            )

        if duration_seconds > 180:
            raise ValueError(
                "Duration cannot exceed 180 seconds."
            )

        # ----------------------------------------------------
        # Build concise user prompt
        # ----------------------------------------------------

        user_prompt = f"""
Create a concise production-ready video script.

Brief:
{brief.strip()}

Duration:
{duration_seconds} seconds

Platform:
{platform}

Audience:
{audience}

Tone:
{tone}

Language:
{language}

CTA:
{call_to_action or "Create a suitable CTA."}

Output constraints:

- Voiceover must fit approximately {duration_seconds} seconds.
- Keep the hook short.
- Keep the body concise.
- Keep visual direction concise.
- Do not include scene breakdowns.
- Do not include explanations outside the schema.
"""

        # ----------------------------------------------------
        # Generate Pydantic JSON schema
        # ----------------------------------------------------

        schema = (
            VideoScript
            .model_json_schema()
        )

        # ----------------------------------------------------
        # Groq strict Structured Output requirement
        # ----------------------------------------------------

        schema[
            "additionalProperties"
        ] = False

        # ----------------------------------------------------
        # Groq request
        # ----------------------------------------------------

        try:

            response = (
                self.client
                .chat
                .completions
                .create(
                    model=self.model,

                    messages=[
                        {
                            "role": "system",
                            "content": (
                                self.SYSTEM_PROMPT
                            ),
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],

                    # Lower randomness gives us more
                    # predictable production scripts.
                    temperature=0.3,

                    # GPT-OSS reasoning control.
                    # Low is sufficient for this task.
                    reasoning_effort="low",

                    # Give enough room for the structured
                    # response while avoiding an
                    # unnecessarily large completion.
                    max_completion_tokens=4096,

                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "video_script",
                            "strict": True,
                            "schema": schema,
                        },
                    },
                )
            )

        except Exception as error:

            raise ScriptAgentError(
                "Groq Script Agent request failed: "
                f"{error}"
            ) from error

        # ----------------------------------------------------
        # Validate response structure
        # ----------------------------------------------------

        try:

            if not response.choices:

                raise ScriptAgentError(
                    "Groq returned no choices."
                )

            message = (
                response
                .choices[0]
                .message
            )

            content = (
                message.content
            )

        except (
            AttributeError,
            IndexError,
            TypeError,
        ) as error:

            raise ScriptAgentError(
                "Groq returned an unexpected "
                "response structure."
            ) from error

        # ----------------------------------------------------
        # Empty response
        # ----------------------------------------------------

        if not content:

            raise ScriptAgentError(
                "Groq returned an empty script."
            )

        # ----------------------------------------------------
        # Parse JSON
        # ----------------------------------------------------

        try:

            data = json.loads(
                content
            )

        except json.JSONDecodeError as error:

            raise ScriptAgentError(
                "Script Agent returned invalid JSON."
            ) from error

        # ----------------------------------------------------
        # Pydantic validation
        # ----------------------------------------------------

        try:

            script = (
                VideoScript
                .model_validate(data)
            )

        except Exception as error:

            raise ScriptAgentError(
                "Script Agent output failed "
                "Pydantic validation: "
                f"{error}"
            ) from error

        # ----------------------------------------------------
        # Application-level duration validation
        # ----------------------------------------------------

        if abs(
            script.estimated_duration_seconds
            - duration_seconds
        ) > 5:

            raise ScriptAgentError(
                "Generated script duration "
                f"({script.estimated_duration_seconds}s) "
                "differs too much from requested "
                f"duration ({duration_seconds}s)."
            )

        return script