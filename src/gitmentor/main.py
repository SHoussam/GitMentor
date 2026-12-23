"""Entry point for GitMentor CLI applications.

Individual CLI apps are exposed via console scripts in pyproject.toml:
- gitmentor: Main public CLI (gitmentor.cli.commands:app)
- gitr: Alias for gitmentor (gitmentor.cli.commands:app)
- gitrp: Low-level diagnostic commands (gitmentor.cli.low_level_commands:app)
"""

from gitmentor.cli.commands import app as main_app
from gitmentor.cli.low_level_commands import app as low_level_app

if __name__ == "__main__":
    # For direct module execution, default to the main app
    main_app()
    low_level_app()
