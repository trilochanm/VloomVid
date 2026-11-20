import json

from groq import Groq
from pydantic import BaseModel

from backend.config import settings
from backend.providers.llm_base import LLMProvider


class GroqLLMProvider(LLMProvider):
    """
    Groq implementation of the LLMProvider interface.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
    ):
        self.api_key = (
            api_key
            or settings.GROQ_API_KEY
        )

        self.model = (
            model
            or settings.GROQ_MODEL
        )

        if not self.api_key:
            raise ValueError(
                "GROQ_API_KEY is not configured."
            )

        if not self.model:
            raise ValueError(
                "GROQ_MODEL is not configured."
            )

        self.client = Groq(
            api_key=self.api_key
        )

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> BaseModel:
        """
        Generate structured output using Groq.
        """

        schema = (
            response_model
            .model_json_schema()
        )

        schema["additionalProperties"] = False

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
                            "content": system_prompt,
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],

                    temperature=0.3,

                    reasoning_effort="low",

                    max_completion_tokens=4096,

                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": (
                                response_model
                                .__name__
                                .lower()
                            ),
                            "strict": True,
                            "schema": schema,
                        },
                    },
                )
            )

        except Exception as error:

            raise RuntimeError(
                "Groq LLM request failed: "
                f"{error}"
            ) from error

        if not response.choices:

            raise RuntimeError(
                "Groq returned no choices."
            )

        content = (
            response
            .choices[0]
            .message
            .content
        )

        if not content:

            raise RuntimeError(
                "Groq returned an empty response."
            )

        try:

            data = json.loads(content)

        except json.JSONDecodeError as error:

            raise RuntimeError(
                "Groq returned invalid JSON."
            ) from error

        try:

            return response_model.model_validate(
                data
            )

        except Exception as error:

            raise RuntimeError(
                "Groq response failed "
                "Pydantic validation: "
                f"{error}"
            ) from error