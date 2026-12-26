"""Where the built phone server is, for the checks beside this: `blood build remote.app -o remote/app/phone-server`, or PHONE_SERVER_BINARY."""

import os
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "page.html"  # the phone's own page
BINARY = Path(os.environ.get("PHONE_SERVER_BINARY") or Path(__file__).resolve().parents[1] / "app/phone-server")
