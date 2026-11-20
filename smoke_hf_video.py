from video_generator import VideoGenerator


prompt = """
A cinematic luxury coffee advertisement.
Freshly brewed premium coffee in an elegant
modern cafe during warm golden morning light.
Gentle steam rises from the coffee cup.
The camera slowly moves toward the cup.
Shallow depth of field, realistic lighting,
natural motion, premium commercial cinematography,
photorealistic detail.
"""


print("\nStarting video generation...\n")


generator = VideoGenerator()


output = generator.generate(
    prompt=prompt,
    output_path="outputs/test_hf_video.mp4",
)


print("\n==============================")
print("VIDEO GENERATION SUCCESSFUL")
print("==============================")
print(f"Video: {output}")