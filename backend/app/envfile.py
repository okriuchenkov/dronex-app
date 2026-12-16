from pathlib import Path


def env_path(backend: Path) -> Path:
    """backend/.env; in a git worktree (<main>/.claude/worktrees/<name>/backend) without its own, the main copy's."""
    own = backend / ".env"
    up = backend.parents  # /app in the Docker image has a single parent
    if own.exists() or len(up) < 4 or up[1].name != "worktrees" or up[2].name != ".claude":
        return own
    return up[3] / "backend" / ".env"
