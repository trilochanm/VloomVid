from groq_prompt import GroqPromptEngine


engine = GroqPromptEngine()


user_idea = """
A premium coffee brand wants a cinematic
advertisement showing freshly brewed coffee
in a luxury modern cafe.
"""


video_prompt = engine.create_video_prompt(
    user_idea
)


print("\n==============================")
print("GENERATED VIDEO PROMPT")
print("==============================\n")

print(video_prompt)

print("\n==============================")
print("PROMPT ENGINE TEST SUCCESSFUL")
print("==============================")