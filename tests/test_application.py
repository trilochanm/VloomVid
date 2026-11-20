
from unittest.mock import Mock, patch

from backend.services.video_application import VideoApplication


def test_video_application_generates_prompt():
    expected_prompt = (
        "A cinematic coffee brand advertisement "
        "in a luxury modern cafe during warm sunlight."
    )

    with patch(
        "backend.services.video_application.PromptService"
    ) as prompt_service_class:
        prompt_service = Mock()
        prompt_service.generate_video_prompt.return_value = (
            expected_prompt
        )
        prompt_service_class.return_value = prompt_service

        with patch(
            "backend.services.video_application.VideoService"
        ), patch(
            "backend.services.video_application.JobManager"
        ), patch(
            "backend.services.video_application.VideoWorker"
        ):
            app = VideoApplication()

    prompt = app.create_video_prompt(
        "A premium coffee brand being prepared "
        "in a luxury modern cafe during warm morning sunlight."
    )

    assert prompt == expected_prompt
    prompt_service.generate_video_prompt.assert_called_once()
