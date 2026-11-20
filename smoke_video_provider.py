from video_generator import VideoGenerator


generator = VideoGenerator()

try:
    generator.generate(
        prompt="A beautiful sunset over a tropical beach",
        output_path="outputs/test.mp4",
    )

except NotImplementedError as e:
    print("\nVIDEO PROVIDER CHECK")
    print("====================")
    print(e)
    print("====================")
    print("Architecture test successful.")