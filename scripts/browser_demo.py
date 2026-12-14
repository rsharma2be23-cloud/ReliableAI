"""Local Playwright fixture with the real saved model and disposable storage."""
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets

import uvicorn
from reliable_ai.agent.config import AgentSettings
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.seed import seed_demo_users
from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.main import create_app


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        db = DemoDatabase(Path(directory) / "browser.sqlite3")
        seed_demo_data(db)
        seed_demo_users(db)
        app = create_app(
            database=db,
            auth_settings=AuthSettings(secrets.token_urlsafe(48)),
            agent_settings=AgentSettings(missing_credentials=True),
        )
        uvicorn.run(app, host="127.0.0.1", port=18743, log_level="warning", access_log=False)
