"""Simulated-agent marker paths stay at the top of the request stack (TEST-ONLY harness)."""

from __future__ import annotations

from tests.e2e.client import marker_files, marker_paths, stack_top_level


def test_marker_is_a_top_level_file_when_the_stack_is_the_repository_root() -> None:
    files = marker_files("req-marker01", ".")
    assert set(files) == {"main.tf", "marker.tf"}
    assert "e2e/marker.tf" not in files
    assert marker_paths(".") == ("main.tf", "marker.tf")
    assert stack_top_level(None, "marker.tf") == "marker.tf"


def test_marker_and_main_sit_in_a_named_stack_folder() -> None:
    files = marker_files("req-marker02", "network")
    assert set(files) == {"network/main.tf", "network/marker.tf"}
    assert marker_paths("network") == ("network/main.tf", "network/marker.tf")
