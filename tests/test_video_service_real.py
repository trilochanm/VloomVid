from pathlib import Path

from backend.services.video_service import VideoService


def main():

    print()
    print("==============================")
    print("REAL VIDEO SERVICE TEST")
    print("==============================")

    service = VideoService()

    prompt = (
        "A cinematic commercial showing "
        "a professional moving company carefully "
        "moving furniture and boxes into a modern "
        "family home, realistic lighting, "
        "smooth camera movement, premium "
        "advertising style."
    )

    print("VideoService initialized.")
    print("Sending generation request...")
    print("This may take several minutes.")
    print()

    output_path = service.generate(
        prompt=prompt
    )

    print(
        f"Generated video: {output_path}"
    )

    output_file = Path(
        output_path
    )

    assert output_file.exists()

    assert output_file.stat().st_size > 0

    print(
        f"File size: "
        f"{output_file.stat().st_size:,} bytes"
    )

    print()
    print("==============================")
    print("REAL VIDEO SERVICE TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()