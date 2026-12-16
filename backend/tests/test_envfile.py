from app.envfile import env_path


def test_own_env_wins(tmp_path):
    b = tmp_path / "main/.claude/worktrees/w/backend"
    b.mkdir(parents=True)
    (b / ".env").touch()
    assert env_path(b) == b / ".env"


def test_worktree_without_env_uses_main_copy(tmp_path):
    b = tmp_path / "main/.claude/worktrees/w/backend"
    b.mkdir(parents=True)
    assert env_path(b) == tmp_path / "main/backend/.env"


def test_regular_checkout_keeps_own_path(tmp_path):
    b = tmp_path / "app/backend"
    b.mkdir(parents=True)
    assert env_path(b) == b / ".env"


def test_shallow_path_in_docker():
    # The image runs from /app: only one parent, no worktree to look for.
    from pathlib import Path

    assert env_path(Path("/app")) == Path("/app/.env")
