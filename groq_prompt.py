import os

from dotenv import load_dotenv
from groq import Groq


load_dotenv()


class GroqPromptEngine:

    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY is missing from .env"
            )

        self.client = Groq(api_key=api_key)

        self.model = "llama-3.3-70b-versatile"

    def create_video_prompt(self, user_idea: str) -> str:

        system_prompt = """
You are an expert cinematic text-to-video prompt engineer.

Your job is to convert a simple user idea into ONE
high-quality visual prompt for a text-to-video model.

The prompt must describe:

1. Main subject
2. Environment
3. Lighting
4. Camera movement
5. Composition
6. Visual style
7. Natural motion
8. Cinematic quality

Important rules:

- Focus only on visual information.
- Do not write a marketing script.
- Do not include dialogue.
- Do not include narration.
- Do not include subtitles.
- Do not include text or logos.
- Do not use bullet points.
- Do not explain your answer.
- Return ONLY the final video-generation prompt.
- Keep the prompt between 80 and 150 words.
"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": user_idea,
                },
            ],
            temperature=0.7,
            max_tokens=250,
        )

        prompt = response.choices[0].message.content.strip()

        return prompt