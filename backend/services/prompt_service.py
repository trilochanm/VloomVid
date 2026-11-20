from groq import Groq

from backend.config import settings


class PromptService:
    """Generate professional video prompts using Groq."""

    SYSTEM_PROMPT = """
You are an expert AI video marketing prompt engineer.

Convert a simple business or marketing idea into a
professional text-to-video generation prompt.

The generated prompt should describe:

1. Main subject
2. Environment
3. Action
4. Camera movement
5. Lighting
6. Composition
7. Visual style
8. Motion
9. Mood
10. Commercial/marketing quality

The result must be a single detailed cinematic video prompt.

Do not explain your reasoning.
Do not add headings.
Return only the final video generation prompt.
"""

    def __init__(self):

        if not settings.GROQ_API_KEY:
            raise RuntimeError(
                "GROQ_API_KEY is missing from .env"
            )

        self.client = Groq(
            api_key=settings.GROQ_API_KEY
        )

    def generate_video_prompt(
        self,
        idea: str,
    ) -> str:

        if not idea or not idea.strip():
            raise ValueError(
                "Video idea cannot be empty."
            )

        response = self.client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0.7,
            max_tokens=500,
            messages=[
                {
                    "role": "system",
                    "content": self.SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": idea.strip(),
                },
            ],
        )

        prompt = (
            response.choices[0]
            .message
            .content
            .strip()
        )

        if not prompt:
            raise RuntimeError(
                "Groq returned an empty video prompt."
            )

        return prompt