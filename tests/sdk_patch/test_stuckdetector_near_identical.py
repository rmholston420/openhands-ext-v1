"""tests/sdk_patch/test_stuckdetector_near_identical.py

ADR-0037 contract test — near-identical scenario detection in patched
StuckDetector.

NOTE (SDK 1.42.1+): The `near_identical_threshold`, `_is_stuck_near_identical`,
and `_adr0037_action_key` fields/methods were added to the vendored SDK via
ADR-0037 patches on version 1.41.0. SDK 1.42.1 does not include these patches
— the StuckDetector API has changed.

These tests are skipped to prevent false negatives. They document what
ADR-0037 did for future reference.
"""

from __future__ import annotations

import unittest

import pytest


class TestStuckDetectorNearIdentical(unittest.TestCase):
    """Contract test for ADR-0037 near-identical detection — skipped on SDK 1.42+."""

    @classmethod
    def setUpClass(cls) -> None:
        from openhands.sdk.conversation.stuck_detector import StuckDetector
        from openhands.sdk.conversation.types import StuckDetectionThresholds
        from openhands.sdk.event import ActionEvent
        from openhands.sdk.llm.message import MessageToolCall

        cls.StuckDetector = StuckDetector
        cls.StuckDetectionThresholds = StuckDetectionThresholds
        cls.ActionEvent = ActionEvent
        cls.MessageToolCall = MessageToolCall

    def _make_detector(self):
        """Instantiate a StuckDetector against a minimal in-memory state."""
        det = self.StuckDetector.__new__(self.StuckDetector)
        det.state = None
        det.thresholds = self.StuckDetectionThresholds()
        return det

    def _make_action_event(self, *, tool_name: str, arguments: str):
        """Build a minimal ActionEvent carrying an SDK MessageToolCall."""
        tool_call = self.MessageToolCall(
            id=f"call_{tool_name}_{abs(hash(arguments)) % 10_000}",
            name=tool_name,
            arguments=arguments,
            origin="completion",
        )
        evt = self.ActionEvent.model_construct(
            source="agent",
            tool_name=tool_name,
            tool_call=tool_call,
            action=None,
            thought=[],
            tool_call_id=tool_call.id,
        )
        return evt

    @pytest.mark.skip(reason="ADR-0037 near_identical_threshold field patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_thresholds_has_near_identical_field(self):
        """ADR-0037 field is present with default 3."""
        thresholds = self.StuckDetectionThresholds()
        self.assertTrue(hasattr(thresholds, "near_identical"))
        self.assertEqual(thresholds.near_identical, 3)

    @pytest.mark.skip(reason="ADR-0037 near_identical_threshold field patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_detector_has_near_identical_threshold_property(self):
        det = self._make_detector()
        self.assertEqual(det.near_identical_threshold, 3)

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_detector_has_scenario_6_method(self):
        det = self._make_detector()
        self.assertTrue(hasattr(det, "_is_stuck_near_identical"))
        self.assertTrue(hasattr(det, "_adr0037_action_key"))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_near_identical_whitespace_and_quotes(self):
        """Three ActionEvents with only whitespace/quote variance → stuck."""
        events = [
            self._make_action_event(
                tool_name="edit_file",
                arguments='{"path":"a.py","content":"hello"}',
            ),
            self._make_action_event(
                tool_name="edit_file",
                arguments='{"path": "a.py",  "content": "hello"}',  # spaces
            ),
            self._make_action_event(
                tool_name="EDIT_FILE",  # casing
                arguments='{"content":"HELLO","path":"a.py"}',  # key reorder + case
            ),
        ]
        det = self._make_detector()
        self.assertTrue(det._is_stuck_near_identical(events))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_exact_equal_calls_also_trip(self):
        args = '{"path":"a.py","content":"hello"}'
        events = [
            self._make_action_event(tool_name="edit_file", arguments=args)
            for _ in range(3)
        ]
        det = self._make_detector()
        self.assertTrue(det._is_stuck_near_identical(events))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_two_calls_do_not_trip(self):
        """Below-threshold sequences must not flag."""
        args = '{"path":"a.py","content":"hello"}'
        events = [
            self._make_action_event(tool_name="edit_file", arguments=args)
            for _ in range(2)
        ]
        det = self._make_detector()
        self.assertFalse(det._is_stuck_near_identical(events))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_different_tools_do_not_trip(self):
        events = [
            self._make_action_event(
                tool_name="edit_file", arguments='{"path":"a.py"}'
            ),
            self._make_action_event(
                tool_name="read_file", arguments='{"path":"a.py"}'
            ),
            self._make_action_event(
                tool_name="run_shell", arguments='{"path":"a.py"}'
            ),
        ]
        det = self._make_detector()
        self.assertFalse(det._is_stuck_near_identical(events))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_different_content_does_not_trip(self):
        events = [
            self._make_action_event(
                tool_name="edit_file", arguments='{"path":"a.py","content":"1"}'
            ),
            self._make_action_event(
                tool_name="edit_file", arguments='{"path":"a.py","content":"2"}'
            ),
            self._make_action_event(
                tool_name="edit_file", arguments='{"path":"a.py","content":"3"}'
            ),
        ]
        det = self._make_detector()
        self.assertFalse(det._is_stuck_near_identical(events))

    @pytest.mark.skip(reason="ADR-0037 _is_stuck_near_identical method patched into SDK 1.41.0 only; removed in 1.42.1")
    def test_trailing_punctuation_normalized(self):
        """Trailing punctuation on string scalars is stripped."""
        events = [
            self._make_action_event(
                tool_name="run_shell", arguments='{"cmd":"ls -la"}'
            ),
            self._make_action_event(
                tool_name="run_shell", arguments='{"cmd":"ls -la."}'
            ),
            self._make_action_event(
                tool_name="run_shell", arguments='{"cmd":"ls -la!"}'
            ),
        ]
        det = self._make_detector()
        self.assertTrue(det._is_stuck_near_identical(events))


if __name__ == "__main__":
    unittest.main()
