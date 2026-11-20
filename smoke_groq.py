import os

from dotenv import load_dotenv
from groq import Groq


# Load variables from .env
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise RuntimeError(
        "GROQ_API_KEY is missing from .env"
    )


client = Groq(api_key=api_key)


response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[
        {
            "role": "system",
            "content": (
                "You are an expert AI video prompt engineer."
            ),
        },
        {
            "role": "user",
            "content": (
                "Create a cinematic text-to-video prompt "
                "for a luxury coffee advertisement."
            ),
        },
    ],
    temperature=0.7,
)


print("\n--- GROQ RESPONSE ---\n")

print(
    response.choices[0].message.content
)

print("\n--- TEST SUCCESSFUL ---")