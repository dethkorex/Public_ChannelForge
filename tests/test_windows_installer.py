import unittest
import tempfile
import hashlib
import os
from pathlib import Path
from unittest import mock

from installer import windows_installer
import windows_distribution


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        environment = mock.patch.dict(os.environ, {
            "USERPROFILE": str(self.root),
            "LOCALAPPDATA": str(self.root / "Local"),
            "APPDATA": str(self.root / "Roaming"),
        })
        registry = mock.patch.object(windows_installer, "winreg", None)
        for patch in (environment, registry):
            patch.start()
            self.addCleanup(patch.stop)

    def test_creator_setup_selects_creator_branding(self):
        self.assertEqual(windows_installer.product_key("ChannelForge_Creator_Setup.exe"), "creator")

    def test_tv_setup_selects_tv_branding(self):
        self.assertEqual(windows_installer.product_key("ChannelForge_TV_Setup.exe"), "tv")

    def test_unified_setup_selects_suite_branding(self):
        self.assertEqual(windows_installer.product_key("ChannelForge_Setup.exe"), "suite")

    def test_windows_build_bundles_both_apps_in_unified_setup(self):
        script = (Path(__file__).parents[1] / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("--name ChannelForge_Setup", script)
        self.assertIn('installer\\payload\\ChannelForge_Creator.exe;payload', script)
        self.assertIn('installer\\payload\\ChannelForge_TV.exe;payload', script)
        self.assertIn('ChannelForge_Creator_Setup.exe', script)
        self.assertIn('ChannelForge_TV_Setup.exe', script)

    def test_each_product_has_its_own_icon_and_install_folder(self):
        creator = windows_installer.PRODUCTS["creator"]
        tv = windows_installer.PRODUCTS["tv"]
        self.assertNotEqual(creator["icon"], tv["icon"])
        self.assertEqual(creator["folder"], tv["folder"])
        self.assertEqual(tv["app"], "ChannelForge_TV")
        self.assertEqual(windows_installer.INSTALL_PRODUCT_KEYS, ("creator", "tv"))

    def test_installer_removes_legacy_shortcuts_and_uses_registry_autostart(self):
        source = (Path(__file__).parents[1] / "installer" / "windows_installer.py").read_text(encoding="utf-8")
        self.assertIn("clean_legacy_shortcuts", source)
        self.assertIn("Software\\Microsoft\\Windows\\CurrentVersion\\Run", source)
        self.assertIn("startup_shortcut.unlink", source)

    def test_silent_update_reuses_existing_creator_executable(self):
        folder = Path(tempfile.mkdtemp(prefix="channel-forge-installed-"))
        target = folder / "ChannelForge_Creator.exe"
        target.write_bytes(b"installed")
        parsed = windows_installer.silent_update_target(["--silent-update", "--target-exe", str(target), "--wait-pid", "321"])
        self.assertEqual(parsed, (target.resolve(), 321, "creator"))

    def test_regular_setup_does_not_enter_silent_update(self):
        self.assertIsNone(windows_installer.silent_update_target([]))

    def test_selecting_desktop_uses_a_dedicated_application_folder(self):
        desktop = self.root / "Desktop"
        custom = desktop / "My ChannelForge"
        self.assertEqual(windows_installer.install_folder(desktop), desktop / "ChannelForge")
        self.assertEqual(windows_installer.install_folder(custom), custom)

    def test_registered_desktop_install_moves_into_subfolder_on_update(self):
        desktop = self.root / "Desktop"
        desktop.mkdir()
        folder = desktop / "ChannelForge"
        old = desktop / "ChannelForge_Creator.exe"
        old.write_bytes(b"4.0")
        note = desktop / "Keep.txt"
        note.write_text("user file")
        payload = self.root / "payload.exe"
        payload.write_bytes(b"4.1")
        with (mock.patch.object(windows_installer, "discovered_installation", return_value=desktop),
              mock.patch.object(windows_installer, "payload_for", return_value=payload),
              mock.patch.object(windows_installer, "icon_for", return_value=payload),
              mock.patch.object(windows_installer, "create_shortcut"),
              mock.patch.object(windows_installer, "stop_locked_channel_forge_apps"),
              mock.patch.object(windows_installer.subprocess, "Popen") as launch):
            windows_installer.apply_silent_update(old, 42)
        self.assertFalse(old.exists())
        self.assertEqual(note.read_text(), "user file")
        self.assertEqual((folder / old.name).read_bytes(), b"4.1")
        self.assertEqual(windows_installer.registered_installation(), folder)
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args, ([str(folder / old.name)],))

    def test_silent_update_replaces_existing_executable_without_wizard(self):
        folder = Path(tempfile.mkdtemp(prefix="channel-forge-update-test-")).resolve()
        target = folder / "ChannelForge_Creator.exe"
        payload = folder / "new-creator.exe"
        target.write_bytes(b"old-version")
        payload.write_bytes(b"new-version")
        icon = folder / "source.ico"
        icon.write_bytes(b"icon")
        with mock.patch.object(windows_installer, "payload_for", return_value=payload), mock.patch.object(windows_installer, "icon_for", return_value=icon), mock.patch.object(windows_installer.subprocess, "Popen") as launch:
            windows_installer.apply_silent_update(target, 321)
        self.assertEqual(target.read_bytes(), b"new-version")
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args, ([str(target)],))
        self.assertEqual(launch.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_silent_update_replaces_both_installed_apps(self):
        folder = self.root / "ChannelForge"
        folder.mkdir()
        studio_data = Path(os.environ["LOCALAPPDATA"]) / "Public_ChannelForge"
        studio_data.mkdir(parents=True)
        identity = studio_data / "community-relay-identity"
        enrollment = studio_data / "managed-community-relay.json"
        identity.write_bytes(b"fixture-key")
        enrollment.write_bytes(b'{"creator_id":"ab0123456789abcd"}')
        saved_channels = b'[{"id":"existing-channel","number":"7","schedule_anchor":"2026-11-28T18:00:00Z"}]'
        saved_config = b'{"creator_id":"ab0123456789abcd","creator_key":"existing-directory-key","managed_relay":true}'
        (studio_data / "channels.json").write_bytes(saved_channels)
        (studio_data / "config.json").write_bytes(saved_config)
        creator = folder / "ChannelForge_Creator.exe"
        tv = folder / "ChannelForge_TV.exe"
        creator.write_bytes(b"old-creator")
        tv.write_bytes(b"old-tv")
        payloads = {"creator": folder / "creator-payload.exe", "tv": folder / "tv-payload.exe"}
        payloads["creator"].write_bytes(b"new-creator")
        payloads["tv"].write_bytes(b"new-tv")
        icon = folder / "source.ico"
        icon.write_bytes(b"icon")
        with mock.patch.object(windows_installer, "payload_for", side_effect=lambda key: payloads[key]), mock.patch.object(windows_installer, "icon_for", return_value=icon), mock.patch.object(windows_installer.subprocess, "Popen"):
            windows_installer.apply_silent_update(tv, 44, "tv")
        self.assertEqual(creator.read_bytes(), b"new-creator")
        self.assertEqual(tv.read_bytes(), b"new-tv")
        self.assertEqual(identity.read_bytes(), b"fixture-key")
        self.assertEqual(enrollment.read_bytes(), b'{"creator_id":"ab0123456789abcd"}')
        self.assertEqual((studio_data / "channels.json").read_bytes(), saved_channels)
        self.assertEqual((studio_data / "config.json").read_bytes(), saved_config)

    def test_viewer_update_leaves_a_running_studio_and_its_publishing_files_alone(self):
        folder = self.root / "installed"
        folder.mkdir()
        studio = folder / "ChannelForge_Creator.exe"
        tv = folder / "ChannelForge_TV.exe"
        studio.write_bytes(b"running-studio")
        tv.write_bytes(b"old-tv")
        data = Path(os.environ["LOCALAPPDATA"]) / "Public_ChannelForge"
        data.mkdir(parents=True)
        saved = {
            "community-relay-identity": b"existing relay key",
            "managed-community-relay.json": b'{"creator_id":"ab0123456789abcd","profile":{"remote_port":18091}}',
            "config.json": b'{"creator_id":"ab0123456789abcd","creator_key":"fixture"}',
            "channels.json": b'[{"id":"ab0123456789abcd","number":"7"}]',
        }
        for name, value in saved.items():
            (data / name).write_bytes(value)
        payload = folder / "payload.exe"
        payload.write_bytes(b"new")
        replace_file = os.replace

        def replace(src, dst):
            if dst == studio:
                raise PermissionError("Studio is hosting")
            return replace_file(src, dst)

        with (mock.patch.object(windows_installer, "payload_for", return_value=payload),
              mock.patch.object(windows_installer, "icon_for", return_value=payload),
              mock.patch.object(windows_installer, "wait_for_update_requester") as wait,
              mock.patch.object(windows_installer, "stop_locked_channel_forge_apps") as force_stop,
              mock.patch.object(windows_installer.subprocess, "Popen") as launch,
              mock.patch.object(windows_installer.os, "replace", side_effect=replace)):
            windows_installer.apply_silent_update(tv, 321)
        wait.assert_called_once_with(tv, 321)
        force_stop.assert_not_called()
        launch.assert_called_once()
        self.assertEqual(studio.read_bytes(), b"running-studio")
        self.assertEqual(tv.read_bytes(), b"new")
        self.assertEqual({name: (data / name).read_bytes() for name in saved}, saved)

    def test_failed_suite_update_rolls_back_both_apps_and_cleans_temporary_files(self):
        folder = self.root / "installed"
        folder.mkdir()
        creator = folder / "ChannelForge_Creator.exe"
        tv = folder / "ChannelForge_TV.exe"
        creator.write_bytes(b"old-creator")
        tv.write_bytes(b"old-tv")
        icon = folder / "channel-forge-creator.ico"
        icon.write_bytes(b"old-icon")
        profile = folder / "personal.json"
        profile.write_bytes(b"keep")
        payload = self.root / "payload.exe"
        payload.write_bytes(b"new")
        original_replace = os.replace

        def replace(source, target):
            if target == tv and source.suffix == ".updating":
                raise OSError("simulated replacement failure")
            return original_replace(source, target)

        with mock.patch.object(windows_installer, "payload_for", return_value=payload), \
             mock.patch.object(windows_installer, "icon_for", return_value=payload), \
             mock.patch.object(windows_installer.os, "replace", side_effect=replace):
            with self.assertRaisesRegex(OSError, "simulated replacement failure"):
                windows_installer.install_binaries(folder, ("creator", "tv"))
        self.assertEqual(creator.read_bytes(), b"old-creator")
        self.assertEqual(tv.read_bytes(), b"old-tv")
        self.assertEqual(icon.read_bytes(), b"old-icon")
        self.assertEqual(profile.read_bytes(), b"keep")
        self.assertEqual(set(folder.iterdir()), {creator, tv, icon, profile})

    def test_desktop_update_migrates_both_apps_and_reuses_shortcuts(self):
        desktop = self.root / "Desktop"
        desktop.mkdir()
        creator = desktop / "ChannelForge_Creator.exe"
        tv = desktop / "ChannelForge_TV.exe"
        unrelated = desktop / "ChannelForge.exe"
        for path in (creator, tv, unrelated, desktop / "ChannelForge_Creator.lnk"):
            path.write_bytes(b"old")
        payload = self.root / "new.exe"
        payload.write_bytes(b"new")
        icon = self.root / "new.ico"
        icon.write_bytes(b"icon")
        desktop_icons = []

        def shortcut(path, target, shortcut_icon):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(target))
            if path.parent == desktop:
                desktop_icons.append(shortcut_icon)

        with mock.patch.object(windows_installer, "payload_for", return_value=payload), \
             mock.patch.object(windows_installer, "icon_for", return_value=icon), \
             mock.patch.object(windows_installer, "create_shortcut", side_effect=shortcut), \
             mock.patch.object(windows_installer, "refresh_shell_items") as shell_refresh, \
             mock.patch.object(windows_installer, "stop_locked_channel_forge_apps"), \
             mock.patch.object(windows_installer.subprocess, "Popen") as launch:
            windows_installer.apply_silent_update(creator, 44)
            folder = windows_installer.default_installation()
            icon.write_bytes(b"new-icon")
            windows_installer.apply_silent_update(folder / creator.name, 45)

        self.assertEqual(windows_installer.registered_installation(), folder.resolve())
        self.assertEqual((folder / creator.name).read_bytes(), b"new")
        self.assertEqual((folder / tv.name).read_bytes(), b"new")
        updated_icons = [folder / windows_installer.PRODUCTS[key]["icon"] for key in ("creator", "tv")]
        self.assertEqual([path.read_bytes() for path in updated_icons], [b"new-icon", b"new-icon"])
        self.assertEqual(set(shell_refresh.call_args.args), set(updated_icons))
        self.assertEqual(set(desktop_icons), {folder / creator.name, folder / tv.name})
        self.assertTrue(all(path.is_file() for path in desktop_icons))
        self.assertFalse(any(folder.glob("channel-forge-*-????????????.ico")))
        self.assertEqual((desktop / "ChannelForge TV.lnk").read_text(), str(folder / tv.name))
        self.assertEqual(sorted(path.name for path in desktop.iterdir()), [
            "ChannelForge Studio.lnk", "ChannelForge TV.lnk", "ChannelForge.exe",
        ])
        self.assertEqual([call.args for call in launch.call_args_list], [([str(folder / creator.name)],)] * 2)

    def test_apps_share_verified_download_and_prune_only_old_updaters(self):
        directory = windows_distribution.windows_update_cache()
        setup = b"verified package"
        checksum = hashlib.sha256(setup).hexdigest()
        download = mock.Mock(side_effect=lambda path: path.write_bytes(setup))
        report = mock.Mock()
        first = windows_distribution.verified_windows_setup(directory, "3.5.7", checksum, download, report)
        second = windows_distribution.verified_windows_setup(directory, "3.5.7", checksum, download, report)
        self.assertEqual(first, second)
        self.assertEqual(list(directory.iterdir()), [first])
        self.assertEqual(download.call_count, 1)

        old_tv = self.root / "Local" / "ChannelForge_TV" / "updates" / "ChannelForge_TV-Setup-v3.5.2.exe"
        old_tv.parent.mkdir(parents=True)
        old_tv.write_bytes(setup)
        retained = directory / "ChannelForge_Setup-v3.5.8.exe"
        retained.write_bytes(setup)
        unrelated = directory / "notes.txt"
        unrelated.write_text("keep")
        windows_distribution.clean_windows_update_cache("3.5.7")
        self.assertFalse(first.exists())
        self.assertFalse(old_tv.exists())
        self.assertTrue(retained.exists())
        self.assertTrue(unrelated.exists())

    def test_silent_updater_closes_only_exact_installed_app_paths(self):
        source = (Path(__file__).parents[1] / "installer" / "windows_installer.py").read_text(encoding="utf-8")
        self.assertIn("stop_locked_channel_forge_apps", source)
        self.assertIn("$_.ExecutablePath.ToLower()", source)
        self.assertIn("force_close_at", source)

    def test_regular_installer_removes_obsolete_desktop_executables(self):
        source = (Path(__file__).parents[1] / "installer" / "windows_installer.py").read_text(encoding="utf-8")
        self.assertIn("clean_legacy_desktop_files", source)
        self.assertIn('"ChannelForge_Creator.exe", "ChannelForge_TV.exe"', source)


if __name__ == "__main__":
    unittest.main()
