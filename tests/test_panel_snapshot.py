"""panel-snapshot.sh against throwaway repos: what a seat's copy holds, and what it can't reach."""
import os
import pathlib
import subprocess
import tempfile
import unittest


SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "skill/reference/panel-snapshot.sh"


def git(cwd, *args, env=None):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


class PanelSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temporary.name).resolve()
        home = self.root / "home"
        home.mkdir()
        # No global config, hooks or excludes of Mike's, and nothing written under his home.
        self.env = {
            **os.environ,
            "HOME": str(home),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        self.repo = self.root / "repo with space"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main", env=self.env)
        (self.repo / "tracked.txt").write_text("one\n")
        (self.repo / "gone.txt").write_text("to delete\n")
        (self.repo / ".gitignore").write_text("ignored/\n")
        git(self.repo, "add", "-A", env=self.env)
        git(self.repo, "commit", "-q", "-m", "first", env=self.env)

    def tearDown(self):
        self.temporary.cleanup()

    def dirty(self, repo):
        (repo / "tracked.txt").write_text("one\nedited, unstaged\n")
        (repo / "staged.txt").write_text("staged, new\n")
        git(repo, "add", "staged.txt", env=self.env)
        (repo / "gone.txt").unlink()
        (repo / "notes dir").mkdir()
        (repo / "notes dir" / "untracked file.txt").write_text("untracked\n")
        (repo / "blob.bin").write_bytes(bytes(range(256)))
        (repo / "ignored").mkdir()
        (repo / "ignored" / "big.txt").write_text("never copied\n")

    def snapshot(self, source, name="snap"):
        destination = self.root / name
        result = subprocess.run(
            ["zsh", str(SCRIPT), str(source), str(destination)],
            capture_output=True, text=True, env=self.env,
        )
        return destination, result

    def test_copy_holds_edits_staged_and_untracked_files_but_not_ignored_ones(self):
        self.dirty(self.repo)
        before = git(self.repo, "status", "--porcelain", env=self.env)
        destination, result = self.snapshot(self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((destination / "tracked.txt").read_text(), "one\nedited, unstaged\n")
        self.assertEqual((destination / "staged.txt").read_text(), "staged, new\n")
        self.assertFalse((destination / "gone.txt").exists())
        self.assertEqual((destination / "notes dir" / "untracked file.txt").read_text(), "untracked\n")
        self.assertEqual((destination / "blob.bin").read_bytes(), bytes(range(256)))
        self.assertFalse((destination / "ignored").exists())
        # The real repo is as it was: same status, no stash entry, no new worktree.
        self.assertEqual(git(self.repo, "status", "--porcelain", env=self.env), before)
        self.assertEqual(git(self.repo, "stash", "list", env=self.env), "")
        self.assertNotIn(str(destination), git(self.repo, "worktree", "list", env=self.env))

    def test_copy_has_its_own_git_folder_and_no_way_back_to_the_repo(self):
        self.dirty(self.repo)
        first, result = self.snapshot(self.repo, "first")
        self.assertEqual(result.returncode, 0, result.stderr)
        second, result = self.snapshot(self.repo, "second")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((first / ".git").is_dir())
        self.assertEqual(git(first, "remote", env=self.env), "")
        listed = git(first, "worktree", "list", env=self.env)
        self.assertNotIn(str(second), listed)
        self.assertNotIn(str(self.repo), listed)

    def test_base_tree_shows_only_what_the_seat_changed(self):
        self.dirty(self.repo)
        destination, result = self.snapshot(self.repo)
        base = result.stdout.strip()
        self.assertEqual(base, (destination / ".git" / "panel-base").read_text().strip())
        # Nothing changed yet: the copy's tree is the base tree.
        index = destination / ".git" / "now.index"
        env = {**self.env, "GIT_INDEX_FILE": str(index)}
        git(destination, "add", "-A", env=env)
        self.assertEqual(git(destination, "write-tree", env=env), base)
        # A seat edits one file and builds a new one.
        (destination / "tracked.txt").write_text("seat edit\n")
        (destination / "prototype.py").write_text("print('hi')\n")
        index.unlink()
        git(destination, "add", "-A", env=env)
        now = git(destination, "write-tree", env=env)
        changed = git(destination, "diff", "--name-only", base, now, env=self.env).splitlines()
        self.assertEqual(sorted(changed), ["prototype.py", "tracked.txt"])

    def test_clean_repo_and_linked_worktree_both_snapshot(self):
        destination, result = self.snapshot(self.repo, "clean")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((destination / "tracked.txt").read_text(), "one\n")
        linked = self.root / "linked"
        git(self.repo, "worktree", "add", "-q", "--detach", str(linked), "HEAD", env=self.env)
        (linked / "tracked.txt").write_text("edited in the worktree\n")
        (linked / "fresh.txt").write_text("untracked in the worktree\n")
        destination, result = self.snapshot(linked / ".", "from-linked")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((destination / "tracked.txt").read_text(), "edited in the worktree\n")
        self.assertEqual((destination / "fresh.txt").read_text(), "untracked in the worktree\n")
        self.assertTrue((destination / ".git").is_dir())

    def test_refuses_an_existing_folder_and_bad_arguments(self):
        existing = self.root / "snap"
        existing.mkdir()
        (existing / "keep.txt").write_text("mine\n")
        _, result = self.snapshot(self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual((existing / "keep.txt").read_text(), "mine\n")
        result = subprocess.run(["zsh", str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
