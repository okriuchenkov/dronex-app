from pathlib import Path


def env_path(backend: Path) -> Path:
    """backend/.env; in a git worktree (<main>/.claude/worktrees/<name>/backend) without its own, the main copy's."""
    own = backend / ".env"
    if own.exists() or backend.parents[1].name != "worktrees" or backend.parents[2].name != ".claude":
        return own
    return backend.parents[3] / "backend" / ".env"
