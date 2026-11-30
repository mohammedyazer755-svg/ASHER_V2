from __future__ import annotations

import ast
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch


# These tests deliberately avoid constructing a real Chromium/WebGL context.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_OPENGL", "software")

from asher.core.state import AssistantState
import asher.ui.web_orb_widget as web_orb_module
from asher.ui.web_orb_widget import (
    CompanionOrbHost,
    WEB_ORB_INDEX,
    WEB_ORB_REQUIRED_FILES,
    WEB_ORB_ROOT,
    WebOrbBridge,
    bounded_presentation_value,
    web_orb_missing_assets,
)


_FIRST_PARTY_WEB_FILES = (
    WEB_ORB_INDEX,
    WEB_ORB_ROOT / "orb.js",
    WEB_ORB_ROOT / "bridge.js",
    WEB_ORB_ROOT / "hand_tracker.js",
)


class _HtmlInventory(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        self.tags.append((tag.casefold(), dict(attrs)))


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _relative_imports(source: str) -> tuple[str, ...]:
    return tuple(
        match.group(1)
        for match in re.finditer(
            r"(?:\bfrom\s*|\bimport\s*)[\"']([^\"']+)[\"']",
            source,
        )
    )


def _javascript_function_body(source: str, function_name: str) -> str:
    """Return the body of one simple named JavaScript function."""

    match = re.search(
        rf"\bfunction\s+{re.escape(function_name)}\s*\([^)]*\)\s*\{{",
        source,
    )
    if match is None:
        raise AssertionError(f"Missing JavaScript function: {function_name}")

    opening_brace = source.find("{", match.start())
    depth = 0
    for index in range(opening_brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening_brace + 1 : index]
    raise AssertionError(f"Unterminated JavaScript function: {function_name}")


def _synthetic_hand(
    label: str,
    center: tuple[float, float],
    *,
    pinch_ratio: float = 0.20,
) -> dict[str, object]:
    """Return a JSON-safe, pinched MediaPipe-style 21-landmark hand."""

    center_x, center_y = center
    landmarks = [
        {"x": center_x, "y": center_y, "z": 0.0}
        for _index in range(21)
    ]
    landmarks[0] = {"x": center_x, "y": center_y + 0.30, "z": 0.0}
    landmarks[9] = {"x": center_x, "y": center_y + 0.10, "z": 0.0}
    pinch_distance = 0.20 * pinch_ratio
    landmarks[4] = {
        "x": center_x - (pinch_distance * 0.5),
        "y": center_y,
        "z": 0.0,
    }
    landmarks[8] = {
        "x": center_x + (pinch_distance * 0.5),
        "y": center_y,
        "z": 0.0,
    }
    return {"label": label, "landmarks": landmarks}


class WebOrbAssetContractTests(unittest.TestCase):
    def test_required_renderer_files_are_local_and_nonempty(self) -> None:
        root = WEB_ORB_ROOT.resolve()
        self.assertEqual(web_orb_missing_assets(), ())
        self.assertEqual(WEB_ORB_INDEX, WEB_ORB_ROOT / "index.html")
        for asset in WEB_ORB_REQUIRED_FILES:
            with self.subTest(asset=asset.relative_to(WEB_ORB_ROOT)):
                resolved = asset.resolve()
                self.assertTrue(resolved.is_relative_to(root))
                self.assertTrue(resolved.is_file())
                self.assertGreater(resolved.stat().st_size, 0)

        three_entries = tuple((root / "vendor" / "three").glob("three*.js"))
        wasm_entries = tuple((root / "vendor" / "mediapipe" / "wasm").glob("*.wasm"))
        model = root / "assets" / "hand_landmarker.task"
        self.assertTrue(three_entries, "A local Three.js runtime is required")
        self.assertTrue(wasm_entries, "At least one local MediaPipe WASM is required")
        self.assertTrue(model.is_file())
        for asset in (*three_entries, *wasm_entries, model):
            with self.subTest(local_binary=asset.name):
                self.assertGreater(asset.stat().st_size, 0)

    def test_html_is_a_parseable_local_entry_with_resolvable_resources(self) -> None:
        source = _text(WEB_ORB_INDEX)
        inventory = _HtmlInventory()
        inventory.feed(source)
        inventory.close()

        tags = [tag for tag, _attrs in inventory.tags]
        self.assertIn("html", tags)
        self.assertIn("head", tags)
        self.assertIn("body", tags)
        self.assertNotIn("base", tags)
        self.assertTrue(
            any(tag == "main" and attrs.get("id") == "orb-root" for tag, attrs in inventory.tags)
        )
        self.assertTrue(WEB_ORB_INDEX.resolve().as_uri().startswith("file:///"))

        resources = [
            value
            for _tag, attrs in inventory.tags
            for key in ("src", "href")
            if (value := attrs.get(key))
        ]
        self.assertIn("./bridge.js", resources)
        for reference in resources:
            with self.subTest(reference=reference):
                self.assertNotRegex(reference, r"(?i)^https?://|^//")
                if reference.startswith("qrc:///"):
                    continue
                target = (WEB_ORB_ROOT / reference).resolve()
                self.assertTrue(target.is_relative_to(WEB_ORB_ROOT.resolve()))
                self.assertTrue(target.is_file(), reference)

        # A local page should also explicitly prevent opportunistic remote loads.
        self.assertRegex(source, r"connect-src\s+'self'\s+file:\s+blob:")
        self.assertIn("object-src 'none'", source)
        self.assertIn("frame-src 'none'", source)

    def test_all_ecmascript_dependencies_resolve_inside_the_bundle(self) -> None:
        root = WEB_ORB_ROOT.resolve()
        scripts = tuple(root.rglob("*.js")) + tuple(root.rglob("*.mjs"))
        self.assertTrue(scripts)
        for script in scripts:
            for specifier in _relative_imports(_text(script)):
                with self.subTest(script=script.relative_to(root), import_=specifier):
                    self.assertNotRegex(specifier, r"(?i)^https?://|^//")
                    if specifier == "three" or specifier.startswith("three/addons/"):
                        # These are resolved by index.html's local import map.
                        continue
                    self.assertTrue(specifier.startswith("."), specifier)
                    target = (script.parent / specifier).resolve()
                    self.assertTrue(target.is_relative_to(root))
                    self.assertTrue(target.is_file(), f"Unresolved local import: {specifier}")

    def test_first_party_runtime_has_no_remote_url(self) -> None:
        network_string = re.compile(
            r"[\"'`]\s*(?:(?:https?:)?//)[^\"'`\s]+",
            re.IGNORECASE,
        )
        for path in _FIRST_PARTY_WEB_FILES:
            source = _text(path)
            with self.subTest(path=path.name):
                self.assertNotRegex(source, r"(?i)\bhttps?://")
                self.assertIsNone(network_string.search(source))

        if web_orb_module.WEBENGINE_AVAILABLE:
            allowed = web_orb_module._LocalOnlyRequestInterceptor._ALLOWED_SCHEMES
            self.assertTrue(allowed.issubset({"file", "qrc", "data", "blob", "about"}))
            self.assertTrue({"http", "https", "ws", "wss"}.isdisjoint(allowed))


@unittest.skipUnless(
    web_orb_module.QT_AVAILABLE,
    "PySide6 is optional; install it for the WebOrbBridge contract tests",
)
class WebOrbBridgeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication(["asher-web-orb-test"])

    def test_every_canonical_assistant_state_is_transmitted_unchanged(self) -> None:
        bridge = WebOrbBridge()
        transmitted: list[str] = []
        bridge.stateChanged.connect(transmitted.append)

        canonical_states = tuple(AssistantState)
        for state in canonical_states:
            bridge.set_state(state)

        self.assertEqual(transmitted, [state.value for state in canonical_states])
        self.assertIs(bridge.state, canonical_states[-1])

    def test_audio_and_animation_values_are_finite_and_bounded(self) -> None:
        samples = (
            (-10, 0.0),
            (-0.01, 0.0),
            (0, 0.0),
            (0.37, 0.37),
            (1, 1.0),
            (9, 1.0),
            (None, 0.0),
            ("invalid", 0.0),
            (float("nan"), 0.0),
            (float("inf"), 0.0),
            (float("-inf"), 0.0),
        )
        for value, expected in samples:
            with self.subTest(value=value):
                self.assertEqual(bounded_presentation_value(value), expected)

        bridge = WebOrbBridge()
        audio: list[float] = []
        intensity: list[float] = []
        bridge.audioLevelChanged.connect(audio.append)
        bridge.animationIntensityChanged.connect(intensity.append)
        for value, _expected in samples:
            bridge.set_audio_level(value)
            bridge.set_animation_intensity(value)

        expected = [item[1] for item in samples]
        self.assertEqual(audio, expected)
        self.assertEqual(intensity, expected)
        self.assertTrue(all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in audio))

    def test_reduced_motion_and_activity_are_truthful_signals(self) -> None:
        bridge = WebOrbBridge()
        reduced_motion: list[bool] = []
        activity: list[bool] = []
        gesture_enabled: list[bool] = []
        bridge.reducedMotionChanged.connect(reduced_motion.append)
        bridge.activeChanged.connect(activity.append)
        bridge.gestureEnabledChanged.connect(gesture_enabled.append)

        bridge.set_reduced_motion(True)
        bridge.set_reduced_motion(False)
        bridge.set_active(True)
        bridge.set_gesture_enabled(True)
        bridge.set_active(False)

        self.assertEqual(reduced_motion, [True, False])
        self.assertEqual(activity, [True, False])
        self.assertEqual(gesture_enabled, [True, False])
        self.assertFalse(bridge._active)
        self.assertFalse(bridge._gesture_enabled)

    def test_qwebchannel_surface_has_only_presentation_and_diagnostic_slots(self) -> None:
        from PySide6.QtCore import QMetaMethod

        bridge = WebOrbBridge()
        meta = bridge.metaObject()
        slots = {
            bytes(meta.method(index).name()).decode("ascii")
            for index in range(meta.methodOffset(), meta.methodCount())
            if meta.method(index).methodType() == QMetaMethod.MethodType.Slot
        }
        self.assertEqual(
            slots,
            {"rendererReady", "rendererError", "trackerStatus", "submitHandFrame"},
        )

        forbidden = (
            "command",
            "controller",
            "tool",
            "confirm",
            "approve",
            "authenticate",
            "authorize",
            "security",
            "permission",
            "execute",
            "unlock",
        )
        exposed = " ".join(slots).casefold()
        self.assertFalse(any(word in exposed for word in forbidden), exposed)

        tree = ast.parse(_text(Path(web_orb_module.__file__)))
        imported_modules = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        } | {
            node.module or ""
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        }
        self.assertFalse(
            any(
                module.startswith(
                    (
                        "asher.agent",
                        "asher.security",
                        "asher.tools",
                        "asher.voice.voiceguard",
                    )
                )
                for module in imported_modules
            )
        )

    def test_synthetic_hand_frames_emit_only_bounded_visual_output(self) -> None:
        bridge = WebOrbBridge()
        visual_frames: list[tuple[float, float, float, str]] = []
        state_changes: list[str] = []
        bridge.gestureChanged.connect(
            lambda x, y, expansion, mode: visual_frames.append((x, y, expansion, mode))
        )
        bridge.stateChanged.connect(state_changes.append)
        bridge.set_state(AssistantState.LOCKED)
        state_changes.clear()
        bridge.set_active(True)
        bridge.set_gesture_enabled(True)
        visual_frames.clear()

        compact = {
            "hands": [
                _synthetic_hand("Left", (0.35, 0.40)),
                _synthetic_hand("Right", (0.65, 0.40)),
            ]
        }
        spread = {
            "hands": [
                _synthetic_hand("Left", (0.08, 0.40)),
                _synthetic_hand("Right", (0.92, 0.40)),
            ]
        }
        bridge.submitHandFrame(json.dumps(compact))
        for _index in range(60):
            bridge.submitHandFrame(json.dumps(spread))

        self.assertTrue(visual_frames)
        self.assertTrue(any(frame[2] > 0.0 for frame in visual_frames))
        self.assertTrue(all(-0.22 <= frame[0] <= 0.22 for frame in visual_frames))
        self.assertTrue(all(-0.22 <= frame[1] <= 0.22 for frame in visual_frames))
        self.assertTrue(all(0.0 <= frame[2] <= 1.0 for frame in visual_frames))
        self.assertTrue(all(frame[3] in {"idle", "spin", "unfold"} for frame in visual_frames))
        self.assertIs(bridge.state, AssistantState.LOCKED)
        self.assertEqual(state_changes, [])

        # Even a hostile interpreter result is clamped before crossing the channel.
        bridge._gestures = SimpleNamespace(
            process=lambda _hands, _elapsed: SimpleNamespace(
                mode="expand",
                rotation_x=999.0,
                rotation_y=-999.0,
                expansion=999.0,
                tracked_hands=("Left", "Right", "Extra"),
            ),
            reset=lambda: None,
        )
        bridge.submitHandFrame(json.dumps(compact))
        self.assertEqual(visual_frames[-1], (0.22, -0.22, 1.0, "unfold"))

    def test_expansion_rise_and_fall_is_forwarded_while_unfolding(self) -> None:
        bridge = WebOrbBridge()
        bridge.set_active(True)
        bridge.set_gesture_enabled(True)

        outputs = iter(
            SimpleNamespace(
                mode="expand",
                rotation_x=0.0,
                rotation_y=0.0,
                expansion=expansion,
                tracked_hands=(),
            )
            for expansion in (0.0, 0.8, 0.4, 0.0)
        )
        bridge._gestures = SimpleNamespace(
            process=lambda _hands, _elapsed: next(outputs),
            reset=lambda: None,
        )
        forwarded: list[tuple[float, str]] = []
        bridge.gestureChanged.connect(
            lambda _x, _y, expansion, mode: forwarded.append((expansion, mode))
        )

        for _index in range(4):
            bridge.submitHandFrame("{}")

        self.assertEqual(
            forwarded,
            [
                (0.0, "unfold"),
                (0.8, "unfold"),
                (0.4, "unfold"),
                (0.0, "unfold"),
            ],
        )

    def test_released_idle_frames_continue_forwarding_expansion_decay(self) -> None:
        bridge = WebOrbBridge()
        bridge.set_active(True)
        bridge.set_gesture_enabled(True)

        outputs = iter(
            (
                SimpleNamespace(
                    mode="expand",
                    rotation_x=0.0,
                    rotation_y=0.0,
                    expansion=0.8,
                    tracked_hands=("Left", "Right"),
                ),
                *(
                    SimpleNamespace(
                        mode="idle",
                        rotation_x=0.0,
                        rotation_y=0.0,
                        expansion=expansion,
                        tracked_hands=(),
                    )
                    for expansion in (0.6, 0.3, 0.0)
                ),
            )
        )
        processed_hands: list[tuple[object, ...]] = []

        def process(hands: list[object], _elapsed: float) -> SimpleNamespace:
            processed_hands.append(tuple(hands))
            return next(outputs)

        bridge._gestures = SimpleNamespace(process=process, reset=lambda: None)
        forwarded: list[tuple[float, str]] = []
        bridge.gestureChanged.connect(
            lambda _x, _y, expansion, mode: forwarded.append((expansion, mode))
        )

        bridge.submitHandFrame(
            json.dumps({"hands": [{"label": "Left"}, {"label": "Right"}]})
        )
        for _index in range(3):
            bridge.submitHandFrame(json.dumps({"hands": []}))

        self.assertTrue(processed_hands[0])
        self.assertEqual(processed_hands[1:], [(), (), ()])
        self.assertEqual(
            forwarded,
            [
                (0.8, "unfold"),
                (0.6, "idle"),
                (0.3, "idle"),
                (0.0, "idle"),
            ],
        )


@unittest.skipUnless(
    web_orb_module.QT_AVAILABLE,
    "PySide6 is optional; install it for the CompanionOrbHost smoke tests",
)
class CompanionOrbHostContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication(["asher-web-orb-host-test"])

    def tearDown(self) -> None:
        self.app.processEvents()

    def test_qpainter_fallback_is_constructible_when_webgl_is_unavailable(self) -> None:
        from asher.ui.orb_widget import AsherOrbWidget

        missing = (WEB_ORB_ROOT / "missing-for-test.js",)
        with (
            patch.object(web_orb_module, "web_orb_available", return_value=False),
            patch.object(web_orb_module, "web_orb_missing_assets", return_value=missing),
        ):
            host = CompanionOrbHost()
        try:
            self.assertIsInstance(host._fallback, AsherOrbWidget)
            self.assertTrue(host.fallback_active)
            self.assertFalse(host.uses_webgl)
            self.assertIn("missing-for-test.js", host.renderer_error)
        finally:
            host.close()

    def test_web_view_is_selected_only_after_ready_and_failure_restores_fallback(self) -> None:
        from PySide6.QtWidgets import QWidget

        def create_fake_view(host: CompanionOrbHost) -> None:
            host._view = QWidget(host)
            host._layout.addWidget(host._view)

        with (
            patch.object(web_orb_module, "web_orb_available", return_value=True),
            patch.object(CompanionOrbHost, "_create_web_view", create_fake_view),
        ):
            host = CompanionOrbHost()
        try:
            host.show()
            self.app.processEvents()
            self.assertIsNotNone(host._view)
            self.assertTrue(host.fallback_active)
            self.assertFalse(host.uses_webgl)

            host.bridge.rendererReady()
            self.assertTrue(host.bridge.renderer_ready)
            self.assertTrue(host.uses_webgl)
            self.assertFalse(host.fallback_active)

            host.bridge.rendererError("synthetic WebGL failure")
            self.assertFalse(host.uses_webgl)
            self.assertTrue(host.fallback_active)
            self.assertEqual(host.renderer_error, "synthetic WebGL failure")
        finally:
            # The fake QWidget intentionally has no QWebEngine page/stop API.
            host._view = None
            host.close()

    def test_native_viewport_sync_keeps_real_size_without_shrink_restore(self) -> None:
        from PySide6.QtWidgets import QWidget
        from unittest.mock import Mock
        with patch.object(web_orb_module,'web_orb_available',return_value=True):
            host=CompanionOrbHost()
        try:
            host.resize(800,600)
            host._view=QWidget(host);host._layout.addWidget(host._view)
            host._layout.setCurrentWidget(host._view)
            host._web_ready=True;host._page=Mock()
            with patch.object(host._view,'resize',wraps=host._view.resize) as resize:
                host._sync_web_viewport()
                self.app.processEvents()
                self.assertEqual((host._view.width(),host._view.height()),(800,600))
                self.assertTrue(all(call.args==(800,600) for call in resize.call_args_list))
            host._page.runJavaScript.assert_called_with("window.dispatchEvent(new Event('resize'));")
        finally:
            host._view=None;host._page=None;host.close()

    def test_host_preserves_the_companion_orb_api_and_bounds(self) -> None:
        expected_surface = {
            "set_state",
            "set_audio_level",
            "set_overlay_text",
            "set_reduced_motion",
            "set_animation_intensity",
            "set_interactive_resize",
            "set_display_bounds",
            "set_display_size",
            "current_visual_scale",
            "set_gesture_enabled",
            "shutdown",
        }
        self.assertTrue(expected_surface.issubset(set(dir(CompanionOrbHost))))

        with patch.object(web_orb_module, "web_orb_available", return_value=False):
            host = CompanionOrbHost()
        try:
            host.set_state(AssistantState.SPEAKING)
            host.set_audio_level(8.0)
            host.set_overlay_text("SPEAKING", "Local speech")
            host.set_reduced_motion(True)
            host.set_animation_intensity(-4.0)
            self.assertIs(host.state, AssistantState.SPEAKING)
            self.assertEqual(host._audio_level, 1.0)
            self.assertEqual(host._animation_intensity, 0.0)
            self.assertEqual(host.set_display_bounds(340, 700), (340, 700))
            self.assertEqual(host.set_display_size(900), 700)
            self.assertEqual((host.width(), host.height()), (700, 700))
            self.assertTrue(math.isfinite(host.current_visual_scale()))
        finally:
            host.close()


class WebOrbRendererSourceContractTests(unittest.TestCase):
    def test_renderer_preserves_reference_geometry_and_only_changes_color_identity(self) -> None:
        adapter_source = _text(WEB_ORB_ROOT / "orb.js")
        renderer_source = _text(WEB_ORB_ROOT / "ultron_exact" / "orbScene.js")
        html = _text(WEB_ORB_INDEX)

        # Exact ULTRON renderer is the visual authority.
        self.assertIn(
            'import { createOrbScene } from "./ultron_exact/orbScene.js";',
            adapter_source,
        )

        # Reference geometry / particle budgets belong to orbScene.js.
        self.assertIn("const CROSS_LINES = 18;", renderer_source)
        self.assertIn("const EQ_LINES = 20;", renderer_source)
        self.assertRegex(renderer_source, r"for \(let i = -15; i <= 15; i\+\+\)")
        self.assertRegex(renderer_source, r"for \(let i = 0; i < 24; i\+\+\)")
        self.assertRegex(renderer_source, r"for \(let i = 0; i < 30; i\+\+\)")
        self.assertRegex(renderer_source, r"for \(let i = 0; i < 250; i\+\+\)")
        self.assertIn("const dustCount = 2000;", renderer_source)
        self.assertRegex(renderer_source, r"textOuter\s*=\s*scatterText\(\s*1200")
        self.assertRegex(renderer_source, r"textInner\s*=\s*scatterText\(\s*100")
        self.assertRegex(renderer_source, r"textAmbient\s*=\s*scatterText\(\s*400")

        # Use the gentler exposure and startup bloom, with HDR tone mapping.
        self.assertIn("renderer.toneMappingExposure = 0.72;", renderer_source)
        self.assertRegex(
            renderer_source,
            r"new UnrealBloomPass\(\s*new THREE\.Vector2\(width, height\),\s*0\.46,\s*(?://[^\n]*\n\s*)?0\.4,\s*(?://[^\n]*\n\s*)?0\.2",
        )
        self.assertIn('composer.addPass(new OutputPass());', renderer_source)
        self.assertIn("ShaderPass", renderer_source)
        self.assertIn("OrbitControls", renderer_source)

        # Only the original orange/amber color identity is recolored.
        for old_color in (
            "0xffaa30",
            "0xdd7700",
            "0x884400",
            "0x553300",
            "0xffcc66",
        ):
            self.assertNotIn(old_color, renderer_source.casefold())

        for icy_color in (
            "0x4f9dff",
            "0x2367d1",
            "0x123f8a",
            "0x081d3d",
            "0xaed5ff",
        ):
            self.assertIn(icy_color, renderer_source.casefold())

        # ASHER presentation integration lives in the adapter.
        self.assertIn("let expansion = 0;", adapter_source)
        self.assertNotIn("lastExpansion", adapter_source)
        self.assertIn("scene.rotateBy", adapter_source)
        self.assertIn("scene.setExpansion", adapter_source)

        # Measured audio reaches the scene; one animation owner, stable camera.
        self.assertIn('state === "speaking"', adapter_source)
        self.assertIn('scene.setAudioLevel(audioLevel)', adapter_source)
        self.assertNotIn('requestAnimationFrame(', adapter_source)
        self.assertNotIn('speakingZoom', adapter_source)

        # No CSS-scale shortcut.
        css_and_dom = (
            html
            + "\n"
            + adapter_source
            + "\n"
            + renderer_source
            + "\n"
            + _text(WEB_ORB_ROOT / "bridge.js")
        )
        self.assertNotRegex(css_and_dom, r"(?i)transform\s*:\s*scale\s*\(")
        self.assertNotRegex(
            css_and_dom,
            r"(?i)\.style\.transform\s*=.*scale\s*\(",
        )

    def test_gesture_expansion_is_absolute_without_camera_zoom(self) -> None:
        adapter_source = _text(WEB_ORB_ROOT / "orb.js")
        renderer_source = _text(WEB_ORB_ROOT / "ultron_exact" / "orbScene.js")
        gesture_body = _javascript_function_body(adapter_source, "applyGesture")

        # Rotation remains gated to rotation modes.
        self.assertRegex(
            gesture_body,
            r"(?s)if\s*\(\s*gestureMode === \"spin\"\s*\|\|\s*"
            r"gestureMode === \"rotate\"\s*\|\|\s*"
            r"gestureMode === \"grab\"\s*\)\s*\{\s*"
            r"scene\.rotateBy\(ry, rx\);\s*\}",
        )

        # Every bounded sample reaches the scene at function scope, including
        # falling idle samples; gestures never repurpose camera zoom.
        statement = "scene.setExpansion(nextExpansion);"
        self.assertEqual(gesture_body.count(statement), 1)
        statement_offset = gesture_body.index(statement)
        statement_prefix = gesture_body[:statement_offset]
        self.assertEqual(statement_prefix.count("{"), statement_prefix.count("}"))
        self.assertNotIn("zoomBy", gesture_body)
        self.assertNotIn("lastExpansion", adapter_source)

        # The rendered (smoothed) value is exposed diagnostically through a
        # frozen snapshot and a getter that cannot mutate scene state.
        snapshot_body = _javascript_function_body(adapter_source, "snapshot")
        get_expansion_body = _javascript_function_body(renderer_source, "getExpansion")
        self.assertIn("return Object.freeze({", snapshot_body)
        self.assertIn(
            "renderedParticleExpansion: scene.getExpansion(),",
            snapshot_body,
        )
        self.assertEqual(get_expansion_body.strip(), "return displayedExpansion;")

    def test_particle_expansion_uses_immutable_origins_and_reused_attributes(self) -> None:
        renderer_source = _text(WEB_ORB_ROOT / "ultron_exact" / "orbScene.js")
        update_body = _javascript_function_body(renderer_source, "updateParticleField")

        for declaration in (
            "const dustBasePosition = new Float32Array(dustCount * 3);",
            "const dustRadialDirection = new Float32Array(dustCount * 3);",
            "const dustSpreadAmount = new Float32Array(dustCount);",
        ):
            self.assertIn(declaration, renderer_source)

        self.assertIn(
            "dustBasePosition[index] = dustPos[index] = x;",
            renderer_source,
        )
        self.assertIn(
            "dustBasePosition[index + 1] = dustPos[index + 1] = y;",
            renderer_source,
        )
        self.assertIn(
            "dustBasePosition[index + 2] = dustPos[index + 2] = z;",
            renderer_source,
        )
        self.assertNotRegex(update_body, r"dustBasePosition\[[^]]+\]\s*=")
        self.assertIn(
            "const spread = dustSpreadAmount[i] * displayedExpansion;",
            update_body,
        )
        for axis in ("index", "index + 1", "index + 2"):
            self.assertRegex(
                update_body,
                rf"dustPos\[{re.escape(axis)}\]\s*=\s*"
                rf"dustBasePosition\[{re.escape(axis)}\]\s*\+\s*"
                rf"dustRadialDirection\[{re.escape(axis)}\]\s*\*\s*spread;",
            )

        for name, attribute in (
            ("dustPositionAttribute", "position"),
            ("dustColorAttribute", "color"),
        ):
            self.assertIn(
                f'const {name} = dustGeo.getAttribute("{attribute}");',
                renderer_source,
            )
            self.assertIn(
                f"{name}.setUsage(THREE.DynamicDrawUsage);",
                renderer_source,
            )
            self.assertIn(f"{name}.needsUpdate = true;", update_body)
            self.assertEqual(
                renderer_source.count(f'dustGeo.getAttribute("{attribute}")'),
                1,
            )
        self.assertNotIn("getAttribute(", update_body)

    def test_particle_twinkle_is_stable_and_strengthened_by_expansion(self) -> None:
        renderer_source = _text(WEB_ORB_ROOT / "ultron_exact" / "orbScene.js")
        update_body = _javascript_function_body(renderer_source, "updateParticleField")
        set_expansion_body = _javascript_function_body(renderer_source, "setExpansion")
        update_offset = renderer_source.index("function updateParticleField")

        stable_properties = (
            "dustTwinklePhase",
            "dustTwinkleFrequency",
            "dustBaseBrightness",
            "dustTwinkleMultiplier",
        )
        for name in stable_properties:
            self.assertIn(
                f"const {name} = new Float32Array(dustCount);",
                renderer_source,
            )
            initialization = re.search(
                rf"{name}\[i\]\s*=\s*[^;]*Math\.random\(\)[^;]*;",
                renderer_source,
            )
            self.assertIsNotNone(initialization, name)
            self.assertLess(initialization.start(), update_offset)
            self.assertIn(f"{name}[i]", update_body)

        self.assertNotIn("Math.random", update_body)
        self.assertRegex(
            update_body,
            r"(?s)const twinkleAmount = DUST_IDLE_TWINKLE\s*"
            r"\+ \(DUST_EXPANDED_TWINKLE - DUST_IDLE_TWINKLE\)"
            r" \* displayedExpansion;",
        )
        self.assertRegex(
            update_body,
            r"(?s)Math\.sin\(time \* dustTwinkleFrequency\[i\]"
            r" \+ dustTwinklePhase\[i\]\)\s*"
            r"\* twinkleAmount\s*\* dustTwinkleMultiplier\[i\]",
        )

        self.assertRegex(
            set_expansion_body,
            r"(?s)targetExpansion = Number\.isFinite\(number\)\s*"
            r"\? THREE\.MathUtils\.clamp\(number, 0, 1\)\s*: 0;",
        )
        self.assertNotIn(".scale", set_expansion_body)
        for object_name in (
            "scene",
            "orbGroup",
            "outerShell",
            "shell2",
            "innerCore",
            "coreSphere",
            "glowSphere",
        ):
            self.assertNotIn(object_name, set_expansion_body)

    def test_camera_is_hidden_local_only_and_released(self) -> None:
        html = _text(WEB_ORB_INDEX)
        tracker = _text(WEB_ORB_ROOT / "hand_tracker.js")
        runtime = "\n".join(_text(path) for path in _FIRST_PARTY_WEB_FILES)

        inventory = _HtmlInventory()
        inventory.feed(html)
        videos = [attrs for tag, attrs in inventory.tags if tag == "video"]
        self.assertEqual(len(videos), 1)
        camera = videos[0]
        self.assertEqual(camera.get("id"), "camera-source")
        self.assertEqual(camera.get("aria-hidden"), "true")
        self.assertIn("muted", camera)
        self.assertIn("playsinline", camera)
        self.assertNotIn("controls", camera)
        self.assertRegex(html, r"(?s)#camera-source\s*\{[^}]*opacity:\s*0")
        self.assertRegex(html, r"(?s)#camera-source\s*\{[^}]*(?:-10000px|display:\s*none)")

        self.assertIn("navigator.mediaDevices.getUserMedia", tracker)
        self.assertRegex(tracker, r"audio:\s*false")
        self.assertRegex(
            tracker,
            r"getTracks\(\)\.forEach\(\(track\)\s*=>\s*track\.stop\(\)\)",
        )
        self.assertIn("this.video.srcObject = null", tracker)
        self.assertNotRegex(runtime, r"\bMediaRecorder\b|\bVideoTexture\b")
        self.assertNotRegex(
            runtime,
            r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|RTCPeerConnection)\b",
        )

    def test_animation_visibility_and_disposal_have_single_owned_lifecycles(self) -> None:
        orb = _text(WEB_ORB_ROOT / "orb.js")
        bridge = _text(WEB_ORB_ROOT / "bridge.js")
        tracker = _text(WEB_ORB_ROOT / "hand_tracker.js")

        scene = _text(WEB_ORB_ROOT / "ultron_exact" / "orbScene.js")
        self.assertNotIn("requestAnimationFrame", orb)
        self.assertIn("requestAnimationFrame", scene)
        self.assertIn("cancelAnimationFrame", scene)
        self.assertRegex(orb, r"\bdispose\s*\(")
        self.assertIn("setDocumentVisible", orb)
        self.assertIn('"visibilitychange"', bridge)
        self.assertIn("document.hidden", bridge)
        self.assertIn("asherOrbShutdown", bridge)
        self.assertIn('"beforeunload"', bridge)
        self.assertIn("tracker?.dispose()", bridge)
        self.assertIn("renderer?.dispose()", bridge)
        self.assertIn("requestAnimationFrame", tracker)
        self.assertIn("cancelAnimationFrame", tracker)
        self.assertRegex(tracker, r"\bdispose\s*\(")

    def test_reduced_motion_is_bridged_and_used_by_the_renderer(self) -> None:
        orb = _text(WEB_ORB_ROOT / "orb.js")
        bridge = _text(WEB_ORB_ROOT / "bridge.js")

        self.assertIn("reducedMotionChanged.connect", bridge)
        self.assertIn("renderer.setReducedMotion", bridge)
        self.assertRegex(orb, r"\bsetReducedMotion\s*\(")
        # One occurrence can be a write-only setter; several occurrences prove
        # the value also participates in animation/render decisions.
        self.assertGreaterEqual(len(re.findall(r"\breducedMotion\b", orb)), 3)


if __name__ == "__main__":
    unittest.main()

