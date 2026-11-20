from backend.services.job_manager import JobManager
from backend.services.prompt_service import PromptService
from backend.services.video_service import VideoService
from backend.worker import VideoWorker


class VideoApplication:

    def __init__(self):

        self.prompt_service = PromptService()

        self.video_service = VideoService()

        self.job_manager = JobManager()

        self.worker = VideoWorker(
            self.job_manager,
            self.video_service,
        )

        self.worker.start()

    def create_video_prompt(
        self,
        idea: str,
    ) -> str:

        return self.prompt_service.generate_video_prompt(
            idea
        )

    def create_video_job(
        self,
        video_prompt: str,
    ):

        return self.job_manager.create_job(
            video_prompt
        )

    def get_video_job(
        self,
        job_id: str,
    ):

        return self.job_manager.get_job(
            job_id
        )