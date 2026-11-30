"""Run the complete installer in a temporary HOME with all system/network work mocked.

Stow, optional offline Hyprlock parsing and filesystem utilities are real. No packages are installed,
services started, login shells changed, or network requests made.
"""
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
STOW = shutil.which("stow")

MOCK = r'''#!/usr/bin/python3
import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["INSTALL_LOG"], "a") as log:
    log.write(json.dumps({"command": name, "args": args, "cwd": os.getcwd()}) + "\n")
home = pathlib.Path(os.environ["HOME"])
bin = pathlib.Path(os.environ["MOCK_BIN"])
if name == "id":
    print(os.environ.get("MOCK_UID", "1000"))
elif name == "getent":
    shell = pathlib.Path(os.environ["SHELL_STATE"]).read_text().strip()
    print(f"fixture:x:1000:1000::{home}:{shell}")
elif name in {"paru", "yay"}:
    sys.exit(int(os.environ.get("AUR_FAIL", "0")))
elif name == "pacman":
    if args == ["-Si", "paru"]:
        sys.exit(0 if os.environ.get("PACMAN_HAS_PARU") else 1)
elif name == "sudo":
    if not args or args[0] not in {"pacman", "systemctl", "install"}:
        raise SystemExit("Unexpected privileged command")
    if args[:1] == ["pacman"] and "paru" in args:
        (bin / "paru").symlink_to(pathlib.Path(__file__).resolve())
elif name == "git":
    assert args[0] == "clone", args
    pathlib.Path(args[-1]).mkdir(parents=True)
elif name == "makepkg":
    if os.environ.get("MAKEPKG_FAIL"):
        raise SystemExit(1)
    (bin / "paru").symlink_to(pathlib.Path(__file__).resolve())
elif name == "gsettings":
    if args == ["list-schemas"]:
        # More than a pipe buffer: grep -q would exit early and break pipefail.
        print("org.gnome.desktop.interface")
        sys.stdout.write("".join(f"org.example.fixture{i}\n" for i in range(12000)))
    elif args[:1] != ["set"]:
        raise SystemExit("Unexpected gsettings operation")
    elif os.environ.get("GSETTINGS_FAIL"):
        raise SystemExit(1)
elif name == "chsh":
    assert args == ["-s", str(bin / "fish")], args
    pathlib.Path(os.environ["SHELL_STATE"]).write_text(str(bin / "fish"))
elif name not in {"fish"}:
    raise SystemExit("Unexpected mock command: " + name)
'''


@unittest.skipUnless(BASH and STOW, "Bash and GNU Stow are required")
class InstallerFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="dotfiles-installer-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "checkout"
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        for directory in (self.repo, self.home, self.bin, self.root / "tmp"):
            directory.mkdir()
        shutil.copy2(ROOT / "install.sh", self.repo / "install.sh")
        shutil.copy2(ROOT / ".stow-local-ignore", self.repo / ".stow-local-ignore")
        (self.repo / "scripts").mkdir()
        shutil.copy2(ROOT / "scripts/tool-settings.py", self.repo / "scripts/tool-settings.py")
        (self.repo / "system/etc/ly").mkdir(parents=True)
        shutil.copy2(ROOT / "system/etc/ly/config.ini", self.repo / "system/etc/ly/config.ini")
        shutil.copy2(ROOT / "system/etc/ly/startup.sh", self.repo / "system/etc/ly/startup.sh")
        files = {
            ".config/fish/config.fish": "# repository fish config\n",
            ".pi/agent/settings.json": '{"theme":"dark"}\n',
        }
        for name, data in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)
        (self.repo / "tool-settings").mkdir()
        (self.repo / "tool-settings/manifest.json").write_text(json.dumps({"files": list(files)}))
        (self.repo / ".config/demo").mkdir(parents=True)
        (self.repo / ".config/demo/settings.conf").write_text("repository settings\n")
        (self.repo / ".config/hypr").mkdir()
        shutil.copy2(ROOT / ".config/hypr/hyprlock.conf", self.repo / ".config/hypr/hyprlock.conf")
        fish_cfg = self.home / ".config/fish/config.fish"
        fish_cfg.parent.mkdir(parents=True)
        fish_cfg.write_text("# local fish config\n")
        self.private = self.home / ".pi/agent/auth.json"
        self.private.parent.mkdir(parents=True)
        self.private.write_text("local-only-auth")
        self.log = self.root / "commands.jsonl"
        self.state = self.root / "login-shell"
        self.state.write_text("/bin/bash")
        driver = self.root / "mock-command.py"
        driver.write_text(MOCK)
        driver.chmod(0o755)
        for name in ("id", "getent", "paru", "sudo", "pacman", "git", "makepkg", "gsettings", "chsh", "fish"):
            (self.bin / name).symlink_to(driver)
        for name in ("mkdir", "rm", "mv", "mktemp", "dirname", "grep", "sh", "python3", "stow"):
            executable = shutil.which(name)
            self.assertIsNotNone(executable, name)
            (self.bin / name).symlink_to(executable)
        self.env = dict(os.environ, HOME=str(self.home), PATH=str(self.bin),
                        TMPDIR=str(self.root / "tmp"), SHELL="/bin/bash", INSTALL_LOG=str(self.log),
                        MOCK_BIN=str(self.bin), SHELL_STATE=str(self.state),
                        XDG_STATE_HOME=str(self.home / ".local/state"), XDG_CONFIG_HOME=str(self.home / ".config"))
        for key in ("BASH_ENV", "ENV"):
            self.env.pop(key, None)

    def run_installer(self, *arguments, **overrides):
        return subprocess.run([BASH, str(self.repo / "install.sh"), *arguments], cwd=self.repo,
                              env=dict(self.env, **overrides), text=True, capture_output=True, timeout=20)

    def calls(self, command):
        if not self.log.exists():
            return []
        return [row for row in (json.loads(line) for line in self.log.read_text().splitlines()) if row["command"] == command]

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.private.read_text(), "local-only-auth")
        for name in (".config/fish/config.fish", ".pi/agent/settings.json", ".config/demo/settings.conf"):
            path = self.home / name
            self.assertTrue(path.is_symlink(), name)
            self.assertFalse(os.path.isabs(os.readlink(path)), name)
            self.assertEqual(path.resolve(), self.repo / name)

    def test_fresh_home_defaults_are_backed_up_then_stowed(self):
        result = self.run_installer()
        self.assert_success(result)
        palette = self.home / ".config/hypr/colors/colors.conf"
        self.assertIn("$primary = rgba(", palette.read_text())
        self.assertIn("$inverse_primary = rgba(", palette.read_text())
        if hyprlock := shutil.which("hyprlock"):
            parsed = subprocess.run([hyprlock, "--config", str(self.home / ".config/hypr/hyprlock.conf"),
                                     "--display", str(self.root / "missing-display")],
                                    env=self.env, text=True, capture_output=True, timeout=10,
                                    preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
            output = parsed.stdout + parsed.stderr
            self.assertNotIn("Config error", output)
            self.assertNotIn("Config has errors", output)
            self.assertIn("Couldn't connect to a wayland compositor", output)
        backups = list((self.home / ".local/state/dotfiles-tool-settings").glob("*/.config/fish/config.fish"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "# local fish config\n")
        installed = {package for call in self.calls("paru") for package in call["args"]}
        self.assertTrue({"base-devel", "curl", "git", "alacritty", "fish", "wallust", "hyprsunset",
                         "hyprpolkitagent", "ly", "herdr-bin", "mactahoe-icon-theme", "ttf-phosphor-icons",
                         "fnm", "rustup", "playerctl", "quickshell", "helium-browser-bin",
                         "xdg-desktop-portal-gtk", "openssh"}.issubset(installed))
        self.assertNotIn("waybar", installed)
        self.assertEqual(len(self.calls("gsettings")), 8, "Schema probe must drain its producer and apply theme/font keys")
        self.assertEqual([row["args"] for row in self.calls("sudo")],
                         [["systemctl", "enable", "--now", "NetworkManager"],
                          ["systemctl", "enable", "--now", "bluetooth"],
                          ["install", "-Dm644", str(self.repo / "system/etc/ly/config.ini"), "/etc/ly/config.ini"],
                          ["install", "-Dm755", str(self.repo / "system/etc/ly/startup.sh"), "/etc/ly/startup.sh"],
                          ["systemctl", "disable", "getty@tty1.service"],
                          ["systemctl", "enable", "ly@tty1.service"]])

    def test_repeat_run_keeps_checkout_and_does_not_repeat_chsh(self):
        self.assert_success(self.run_installer())
        self.assert_success(self.run_installer())
        self.assertEqual(len(self.calls("chsh")), 1, "Read the actual login shell, not stale SHELL")
        self.assertEqual((self.repo / ".config/fish/config.fish").read_text(), "# repository fish config\n")

    def test_missing_paru_installs_from_cachyos_repo_when_available(self):
        (self.bin / "paru").unlink()
        self.assert_success(self.run_installer(PACMAN_HAS_PARU="1"))
        self.assertEqual(self.calls("sudo")[0]["args"], ["pacman", "-S", "--needed", "--noconfirm", "paru"])
        self.assertEqual(self.calls("makepkg"), [])

    def test_missing_paru_is_bootstrapped_from_aur_when_absent_from_repo(self):
        (self.bin / "paru").unlink()
        self.assert_success(self.run_installer())
        self.assertEqual(self.calls("sudo")[0]["args"], ["pacman", "-S", "--needed", "--noconfirm", "base-devel", "git"])
        self.assertEqual(len(self.calls("makepkg")), 1)
        self.assertEqual(list((self.root / "tmp").iterdir()), [])

    def test_failed_paru_build_cleans_up_and_stops(self):
        (self.bin / "paru").unlink()
        result = self.run_installer(MAKEPKG_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list((self.root / "tmp").iterdir()), [])
        self.assertFalse((self.home / ".config/fish/config.fish").is_symlink())
        self.assertEqual(self.private.read_text(), "local-only-auth")

    def test_unreviewed_desktop_conflict_is_not_adopted_or_overwritten(self):
        path = self.home / ".config/demo/settings.conf"
        path.parent.mkdir(parents=True)
        path.write_text("unreviewed local settings\n")
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(path.read_text(), "unreviewed local settings\n")
        self.assertEqual((self.repo / ".config/demo/settings.conf").read_text(), "repository settings\n")
        self.assertEqual(self.private.read_text(), "local-only-auth")
        self.assertEqual(self.calls("chsh"), [])

    def test_root_and_non_arch_preflights_fail_before_package_operations(self):
        result = self.run_installer(MOCK_UID="0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("normal user", result.stdout)
        self.assertEqual(self.calls("paru"), [])
        self.assertEqual(self.calls("sudo"), [])
        (self.bin / "pacman").unlink()
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Arch Linux", result.stdout)
        self.assertEqual(self.calls("paru"), [])

    def test_missing_graphical_settings_bus_warns_without_aborting_install(self):
        result = self.run_installer(GSETTINGS_FAIL="1")
        self.assert_success(result)
        self.assertIn("Could not apply GTK/portal preferences", result.stdout)
        self.assertEqual(len(self.calls("chsh")), 1)

    def test_package_install_failure_stops_before_config_changes(self):
        result = self.run_installer(AUR_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.home / ".config/fish/config.fish").is_symlink())
        self.assertEqual((self.home / ".config/fish/config.fish").read_text(), "# local fish config\n")
        self.assertEqual(self.private.read_text(), "local-only-auth")
        self.assertEqual(self.calls("chsh"), [])

    def test_existing_palette_and_generator_recovery_state_are_preserved(self):
        palette = self.home / ".config/hypr/colors/colors.conf"
        palette.parent.mkdir(parents=True)
        palette.write_text("existing custom palette\n")
        marker = self.home / ".local/state/hypr/color-generator"
        marker.parent.mkdir(parents=True)
        marker.write_text("wallust\n")
        self.assert_success(self.run_installer())
        self.assertEqual(palette.read_text(), "existing custom palette\n")
        self.assertEqual(marker.read_text(), "wallust\n")
        palette.unlink()
        self.assert_success(self.run_installer())
        self.assertFalse(palette.exists(), "Do not mask a saved generator's missing-palette recovery")
        self.assertEqual(marker.read_text(), "wallust\n")

    def test_help_and_unsupported_options_never_start_an_install(self):
        result = self.run_installer("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage: ./install.sh", result.stdout)
        result = self.run_installer("--dry-run")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.calls("paru"), [])
        self.assertEqual(self.calls("sudo"), [])
        self.assertFalse((self.home / ".config/fish/config.fish").is_symlink())

    def test_unset_shell_environment_is_supported(self):
        self.env.pop("SHELL", None)
        self.assert_success(self.run_installer())
        self.assertEqual(len(self.calls("chsh")), 1)


if __name__ == "__main__":
    unittest.main()
