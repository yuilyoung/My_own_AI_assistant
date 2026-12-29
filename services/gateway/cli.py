import argparse
import os
import secrets
import webbrowser
from dataclasses import replace
from threading import Thread

import uvicorn

from .api import create_app
from .config import Settings


class GatewayServer(uvicorn.Server):
    def __init__(self, settings: Settings, *, open_browser: bool):
        super().__init__(
            uvicorn.Config(
                create_app(settings), host=settings.host, port=settings.port, access_log=False
            )
        )
        self.settings = settings
        self.open_browser = open_browser

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if not self.started:
            return

        settings = self.settings
        local_url = f"http://127.0.0.1:{settings.port}/"
        if settings.public_origin:
            print(f"Public URL: {settings.public_origin}")
            print("Pair privately with /#token=<ASSISTANT_TOKEN>; token omitted from logs.")
        else:
            print("Local only. Keep this pairing URL private:")
            print(f"{local_url}#token={settings.token}")
        print(
            f"LLM={settings.llm}; TTS={settings.tts}; STT={settings.stt} "
            "(opt-in; transcript review before sending).",
            flush=True,
        )
        if self.open_browser and not settings.public_origin:
            Thread(target=webbrowser.open, args=(local_url,), daemon=True).start()


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Start My own AI assistant")
    parser.add_argument(
        "--open-browser", action="store_true", help="Open the local app in a browser"
    )
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    if not settings.token:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        token_path = settings.data_dir / "access-token"
        try:
            fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(secrets.token_urlsafe(32))
        except FileExistsError:
            pass
        settings = replace(settings, token=token_path.read_text(encoding="utf-8").strip())
    GatewayServer(settings, open_browser=args.open_browser).run()


if __name__ == "__main__":
    main()
