import os
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch
from xml.etree import ElementTree

from adega_ui.catalog import APPS, PAGES, RESTRICTED_FIREFOX, clock_text, installed
from adega_ui.navigation import neighbour
from app_windows import WindowTracker, parse_windows
from backend.core_v2.identity import ApiError
from backend.core_v2.kiosk_bridge import KioskAdapter, KioskAgent
from backend.core_v2.remote import APPLICATIONS, validate_action
from kiosk_remote import make_dispatch
from session import supervise


class Catalogue(unittest.TestCase):
    def test_exact_baseline_arguments(self):
        extra = set(PAGES['Party'][-1] + PAGES['Cards'][-1])
        actual = json.dumps({key: value[-1] for key, value in APPS.items() if key not in extra}, sort_keys=True)
        complete = json.dumps({key: value[-1] for key, value in APPS.items()}, sort_keys=True)
        self.assertEqual(hashlib.sha256(complete.encode()).hexdigest(), '1357ee4954f6c79e2cfc12cdbef8278b99e9ecc71cf27233fda486116078d9f9')
        self.assertEqual(hashlib.sha256(actual.encode()).hexdigest(), 'afa8e8047470f54d3feda6002ac16205b8dab6e885ee9876e65fda470c146087')
        self.assertEqual({key for page in PAGES.values() for key in page[-1]}, APPS.keys())

    def test_restricted_browser(self):
        for key in ('youtube', 'rtp', 'sic', 'tvi', 'radio', 'antena'):
            self.assertEqual(APPS[key][-1][:-1],
                             [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window'])
        self.assertTrue(RESTRICTED_FIREFOX.startswith('/opt/adega-kiosk-pilot/'))

    def test_local_is_not_remote(self):
        self.assertEqual(APPLICATIONS, set(PAGES['Home'][-1]))
        for key in (APPS.keys() - APPLICATIONS) | {'other'}:
            with self.assertRaises(ApiError):
                validate_action({'generation': 1, 'action': 'app.launch', 'args': {'id': key}})

    def test_art(self):
        root = Path(__file__).resolve().parents[1] / 'adega_ui' / 'assets'
        for page in PAGES.values():
            self.assertTrue((root / 'scenes' / (page[1] + '.jpg')).is_file())
        for data in APPS.values():
            ElementTree.parse(root / 'art' / (data[2] + '.svg'))

    def test_missing(self):
        with patch('shutil.which', return_value=None):
            self.assertFalse(any(installed().values()))
        with patch('shutil.which', return_value='ok'), patch('subprocess.run') as run:
            run.return_value.returncode = 1
            self.assertFalse(installed()['spotify'])
            self.assertEqual(run.call_args.args[0], ['flatpak', 'info', 'com.spotify.Client'])

    def test_pt_clock(self):
        self.assertEqual(clock_text(datetime(2026, 1, 1, 7, 5)), ('BOM DIA', '07:05', 'Quinta, 1 jan'))
        self.assertEqual(clock_text(datetime(2026, 1, 1, 19))[0], 'BOA NOITE')


class Spatial(unittest.TestCase):
    def test_boundaries(self):
        for count, cols in [(8, 4), (6, 3), (4, 4), (3, 3)]:
            for i in range(count):
                self.assertEqual(neighbour(i, 'left', count, cols), i - 1 if i % cols else i)
                self.assertEqual(neighbour(i, 'right', count, cols), i + 1 if (i+1) % cols else i)
                self.assertEqual(neighbour(i, 'down', count, cols), i+cols if i+cols < count else 'utility')
                self.assertEqual(neighbour(i, 'up', count, cols), i-cols if i >= cols else 'tabs')

    def test_window_settle(self):
        baseline = parse_windows('0x1 launch\n0xb keep\nother\n0xfffffffff bad')
        tracker = WindowTracker(baseline, 0)
        self.assertEqual(tracker.targets({1, 11, 12}), {12})
        self.assertEqual(tracker.observe({1, 11, 12}, 0, 0), 'active')
        self.assertEqual(tracker.observe(baseline, 0, .1), 'waiting')
        self.assertEqual(tracker.observe(baseline, 0, .6), 'done')
        tracker = WindowTracker(baseline, 0)
        self.assertEqual(tracker.observe(baseline, 1, 0), 'waiting')
        self.assertEqual(tracker.observe(baseline, 1, 6), 'failed')


class Session(unittest.TestCase):
    def test_supervisor_restart_and_maintenance(self):
        wm = Mock()
        wm.poll.return_value = None
        launch = MagicMock()
        children = []
        for code in (1, 42):
            child = Mock(returncode=code)
            child.poll.return_value = code
            children.append(child)
        launch.return_value.__enter__.side_effect = children
        self.assertEqual(supervise(wm, launch, sleep=Mock()), 0)
        self.assertEqual(launch.call_count, 2)

    def test_busy_launch_never_opens_twice(self):
        tracker = Mock(seen=True, closing=False)
        window = Mock(maintenance_requested=False, active_app=None, opening=None, modal=None, closed=False)
        dispatch = make_dispatch(window, APPS, lambda fn: fn(), Mock())
        for opening, active, expected in [
            (object(), None, 'APP_STARTING'),
            (None, (APPS['lutris'][0], None, tracker), 'APP_ALREADY_OPEN'),
            (None, ('Kodi', None, tracker), 'APP_OTHER_OPEN'),
            (None, ('Kodi', None, Mock(closing=True)), 'APP_CLOSING'),
            (None, ('Kodi', None, Mock(closing=False, seen=False)), 'APP_STARTING'),
        ]:
            window.active_app, window.opening = active, opening
            with self.assertRaises(ApiError) as caught:
                dispatch('app.launch', {'id':'lutris'})
            self.assertEqual(caught.exception.code, expected)
        window.launch.assert_not_called()

    def test_unix_bridge(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.sock'
            window = Mock(maintenance_requested=False, active_app=None, opening=None)
            local = Mock()
            local.dispatch.return_value = 'dispatched'
            dispatch = make_dispatch(window, APPS, lambda fn: fn(), local)
            agent = KioskAgent(dispatch, path, os.getuid()).start()
            client = KioskAdapter(path, os.getuid())
            try:
                client.preflight()
                self.assertEqual(client.dispatch('app.home', {}), 'dispatched')
                window.present.assert_called_once()
                self.assertEqual(client.dispatch('audio.mute', {}), 'dispatched')
                window.maintenance_requested = True
                for action in ('app.home', 'audio.mute'):
                    with self.assertRaises(ApiError):
                        client.dispatch(action, {})
                local.dispatch.assert_called_once()
            finally:
                agent.close()
            self.assertFalse(path.exists())
