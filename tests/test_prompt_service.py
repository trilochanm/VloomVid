
from unittest.mock import MagicMock, patch

from backend.services.prompt_service import PromptService


def test_generate_video_prompt_returns_generated_text():
    idea = (
        "Create a promotional video for "
        "JB Express Packers and Movers "
        "showing a family moving to a new home."
    )

    expected_prompt = (
        "Create a cinematic promotional video for "
        "JB Express Packers and Movers. Show a family "
        "moving into a new home, with smooth camera "
        "movements, realistic lighting, and professional "
        "visual storytelling."
    )

    with patch(
        "backend.services.prompt_service.settings"
    ) as mock_settings:
        mock_settings.GROQ_API_KEY = "test-api-key"

        with patch(
            "backend.services.prompt_service.Groq"
        ) as mock_groq_class:
            mock_client = MagicMock()
            mock_groq_class.return_value = mock_client

            mock_response = MagicMock()
            mock_response.choices[0].message.content = (
                expected_prompt
            )

            mock_client.chat.completions.create.return_value = (
                mock_response
            )

            service = PromptService()
            prompt = service.generate_video_prompt(idea)

    assert prompt == expected_prompt
    assert len(prompt) > 50

    mock_client.chat.completions.create.assert_called_once()
