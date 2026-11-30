"""Tool preferences are reproducible without publishing local account/trust state."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tool_settings", ROOT / "scripts/tool-settings.py")
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


class ToolSources(unittest.TestCase):
    def test_manifest_sources_exist_parse_and_have_no_credential_literals(self):
        files = list(tools.managed_files(ROOT))
        self.assertEqual(len(files), len(set(files)))
        for required in (".config/alacritty/alacritty.toml", ".config/fish/config.fish",
                         ".config/herdr/config.toml", ".pi/agent/AGENTS.md",
                         ".pi/agent/settings.json", ".pi/agent/extensions/herdr-agent-state.ts"):
            self.assertIn(Path(required), files)
        for relative in files:
            with self.subTest(path=relative):
                path = ROOT / relative
                text = path.read_text()
                self.assertIsNone(tools.CREDENTIAL.search(text), f"Credential-shaped data in {relative}")
                if path.suffix in {".json", ".jsonc"}:
                    tools.check_preferences(tools.jsonc(text))
                elif path.suffix == ".toml":
                    tomllib.loads(text)

    @unittest.skipUnless(shutil.which("git"), "Git is not installed")
    def test_private_runtime_paths_are_ignored_and_managed_sources_are_not(self):
        private = [".ssh/config", ".ssh/id_ed25519", ".gnupg/private-keys-v1.d/key", ".npmrc", ".netrc",
                   ".pi/agent/auth.json", ".pi/agent/models-store.json", ".pi/agent/trust.json",
                   ".pi/agent/remote-thread.json", ".pi/agent/npm/package.json",
                   ".pi/agent/sessions/example.jsonl", ".pi/web-search-cache/private.json",
                   ".config/pi/web-search-cache/private.json",
                   ".config/herdr/session.json", ".config/herdr/herdr.sock",
                   ".config/herdr/colors.conf", ".config/alacritty/colors.toml"]
        managed = [str(path) for path in tools.managed_files(ROOT)]
        result = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=ROOT,
                                input="\n".join(private + managed) + "\n", text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(result.stdout.splitlines()), set(private))


class PreferenceBoundaries(unittest.TestCase):
    def setUp(self):
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.home = Path(self.tmp.name) / "home"
        self.backups = Path(self.tmp.name) / "private-backup"
        self.root.mkdir()
        self.home.mkdir()

    def put(self, base, relative, value):
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value))
        return path

    def test_jsonc_keeps_urls_and_comment_like_text_inside_strings(self):
        text = '// comment\n{"url":"https://example.test/", "literal":",} /*keep*/ //keep", /*comment*/ "list":[1,],}'
        self.assertEqual(tools.jsonc(text), {"url": "https://example.test/", "literal": ",} /*keep*/ //keep", "list": [1]})

    def test_credential_shaped_or_nested_private_preferences_are_rejected(self):
        for value in ({"auth": "private"}, {"model": {"access_token": "private"}}, {"model": "gho_" + "X" * 36}):
            with self.assertRaises(ValueError):
                tools.check_preferences(value)

    def test_link_only_changes_manifest_files_and_keeps_private_siblings(self):
        self.put(self.root, "tool-settings/manifest.json", {"files": [".pi/agent/settings.json"]})
        source = self.put(self.root, ".pi/agent/settings.json", {"model": "fixture"})
        self.put(self.home, ".pi/agent/settings.json", {"model": "previous"})
        private = self.put(self.home, ".pi/agent/auth.json", "local-only")
        tools.link(self.root, self.home, self.backups)
        path = self.home / ".pi/agent/settings.json"
        self.assertTrue(path.is_symlink())
        self.assertFalse(os.path.isabs(os.readlink(path)), "Stow must recognize the relative link")
        self.assertEqual(path.resolve(), source)
        self.assertEqual(json.loads((self.backups / ".pi/agent/settings.json").read_text()), {"model": "previous"})
        self.assertEqual(private.read_text(), "local-only")
        tools.link(self.root, self.home, self.backups)
        self.assertEqual(json.loads((self.backups / ".pi/agent/settings.json").read_text()), {"model": "previous"})

    def test_link_can_select_only_requested_managed_paths(self):
        self.put(self.root, "tool-settings/manifest.json", {"files": [".config/fish/config.fish", ".pi/agent/settings.json"]})
        source = self.put(self.root, ".config/fish/config.fish", "tracked shell")
        self.put(self.root, ".pi/agent/settings.json", {"model": "fixture"})
        untouched = self.put(self.home, ".pi/agent/settings.json", {"model": "local"})
        tools.link(self.root, self.home, self.backups, only=[".config/fish/config.fish"])
        self.assertEqual((self.home / ".config/fish/config.fish").resolve(), source)
        self.assertFalse(untouched.is_symlink())
        self.assertEqual(json.loads(untouched.read_text()), {"model": "local"})
        self.assertFalse((self.backups / ".pi/agent/settings.json").exists())

    def test_link_rejects_unmanaged_selection_before_making_changes(self):
        self.put(self.root, "tool-settings/manifest.json", {"files": [".config/fish/config.fish"]})
        self.put(self.root, ".config/fish/config.fish", "tracked shell")
        with self.assertRaisesRegex(ValueError, "Unmanaged paths requested"):
            tools.link(self.root, self.home, self.backups, only=[".config/fish/config.fish", ".ssh/config"])
        self.assertFalse((self.home / ".config/fish/config.fish").exists())
        self.assertFalse(self.backups.exists())

    def test_existing_absolute_link_is_normalized_for_stow(self):
        self.put(self.root, "tool-settings/manifest.json", {"files": [".pi/agent/settings.json"]})
        source = self.put(self.root, ".pi/agent/settings.json", {"model": "fixture"})
        path = self.home / ".pi/agent/settings.json"
        path.parent.mkdir(parents=True)
        path.symlink_to(source)
        self.assertEqual(tools.link_status(source, path), "absolute")
        tools.link(self.root, self.home, self.backups)
        self.assertFalse(os.path.isabs(os.readlink(path)))
        self.assertEqual(path.resolve(), source)
        self.assertEqual(tools.link_status(source, path), "linked")
        if shutil.which("stow"):
            shutil.copy2(ROOT / ".stow-local-ignore", self.root / ".stow-local-ignore")
            result = subprocess.run(["stow", "--simulate", "--verbose", "--no-folding", "--dir", str(self.root), "--target", str(self.home), "."],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("LINK:", result.stdout + result.stderr)

    def test_existing_folded_directory_never_becomes_a_self_referencing_source_link(self):
        self.put(self.root, "tool-settings/manifest.json", {"files": [".pi/agent/settings.json"]})
        source = self.put(self.root, ".pi/agent/settings.json", {"model": "fixture"})
        folder = self.home / ".pi/agent"
        folder.parent.mkdir(parents=True)
        folder.symlink_to(os.path.relpath(source.parent, folder.parent))
        original = source.read_bytes()
        tools.link(self.root, self.home, self.backups)
        self.assertFalse(source.is_symlink())
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual((folder / "settings.json").resolve(), source)
        self.assertEqual(tools.link_status(source, folder / "settings.json"), "linked")


if __name__ == "__main__":
    unittest.main()
