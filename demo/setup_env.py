"""Create the local Compose credentials without changing an existing configuration."""
import os
import secrets
from pathlib import Path


def main() -> None:
    path = Path(__file__).resolve().parents[1] / ".env"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Using the existing .env. Check ADVISOR_USERNAME and ADVISOR_PASSWORD in your editor.")
        return
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(f"ADVISOR_USERNAME=advisor\nADVISOR_PASSWORD={secrets.token_urlsafe(32)}\n")
    print("Created .env. Open it in your editor to retrieve the advisor login.")


if __name__ == "__main__":
    main()
