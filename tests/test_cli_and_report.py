"""Smoke tests for the CLI and report output."""

from __future__ import annotations

from indiadcf.cli import main
from indiadcf.peers import load_peers
from indiadcf.report import build_pack, football_field_ranges, tear_sheet_markdown

from .conftest import ROOT

YAML = str(ROOT / "examples" / "inputs" / "example_co.yaml")


def test_cli_value(capsys):
    assert main(["value", YAML]) == 0
    out = capsys.readouterr().out
    assert "Value per share" in out and "Terminal value share of EV" in out


def test_cli_reverse(capsys):
    assert main(["reverse", YAML]) == 0
    assert "Implied constant revenue growth" in capsys.readouterr().out


def test_cli_bad_file(capsys):
    assert main(["value", "does-not-exist.yaml"]) == 2


def test_markdown_and_ranges(example_inputs, peers_path):
    pack = build_pack(example_inputs, load_peers(peers_path))
    md = tear_sheet_markdown(pack)
    assert md.startswith("# Example Co (illustrative)")
    assert "Not investment advice" in md
    ranges = football_field_ranges(pack)
    assert len(ranges) == 5
    assert (ranges["low"] <= ranges["mid"]).all() and (ranges["mid"] <= ranges["high"]).all()
