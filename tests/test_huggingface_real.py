from pathlib import Path

from backend.providers.huggingface import (
    HuggingFaceVideoProvider,
)


def main():

    print()
    print("==============================")
    print("REAL HUGGING FACE TEST")
    print("==============================")

    provider = HuggingFaceVideoProvider()

    print(
        f"Provider: {provider.provider_name}"
    )

    print(
        f"Model: {provider.model}"
    )

    output_path = (
        "outputs/real_huggingface_test.mp4"
    )

    prompt = (
        "A cinematic aerial shot of "
        "Bhubaneswar city at sunset, "
        "golden light, realistic motion, "
        "professional commercial film style."
    )

    print()
    print("Sending request to Hugging Face...")
    print("This may take several minutes.")
    print()

    result = provider.generate(
        prompt=prompt,
        output_path=output_path,
    )

    print()
    print(
        f"Generated video: {result}"
    )

    output_file = Path(result)

    assert output_file.exists()

    assert output_file.stat().st_size > 0

    print(
        f"File size: "
        f"{output_file.stat().st_size:,} bytes"
    )

    print()
    print("==============================")
    print("REAL HUGGING FACE TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()