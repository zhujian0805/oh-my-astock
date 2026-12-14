"""Tests for configuration and CLI components."""
import pytest
import argparse
from unittest.mock import patch, MagicMock
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.cli import CommandLineInterface


class TestCommandLineInterface:
    """Test CLI functionality."""

    def test_parse_arguments_default(self):
        """Test parsing default arguments."""
        with patch("sys.argv", ["evaluate.py"]):
            args = CommandLineInterface.parse_arguments()

            # Check that the actual attributes exist
            assert args.stock_pattern is None
            assert args.workers == 10
            assert not args.warm_cache
            assert not args.force
            assert not args.debug
            assert not args.print
            assert args.max_data_age == 3
            assert args.config == "config.yaml"

    def test_parse_arguments_with_values(self):
        """Test parsing arguments with provided values."""
        test_args = [
            "evaluate.py",
            "--stock", "000001",
            "--workers", "4",
            "--warm-cache",
            "--force",
            "--debug",
            "--print",
            "--max-data-age", "7",
            "--config", "custom.yaml",
            "--strategies", "rsi,macd"
        ]

        with patch("sys.argv", test_args):
            args = CommandLineInterface.parse_arguments()

            assert args.stock_pattern == "000001"
            assert args.workers == 4
            assert args.warm_cache
            assert args.force
            assert args.debug
            assert args.print
            assert args.max_data_age == 7
            assert args.config == "custom.yaml"
            assert args.strategies == "rsi,macd"

    def test_parse_arguments_list_strategies(self):
        """Test parsing with list-strategies flag."""
        test_args = [
            "evaluate.py",
            "--list-strategies"
        ]

        with patch("sys.argv", test_args):
            args = CommandLineInterface.parse_arguments()
            assert args.list_strategies

    def test_parse_arguments_format_option(self):
        """Test parsing format option."""
        test_args = [
            "evaluate.py",
            "--format", "yaml"
        ]

        with patch("sys.argv", test_args):
            args = CommandLineInterface.parse_arguments()
            assert args.format == "yaml"

    def test_parse_arguments_format_default(self):
        """Test that format defaults to table."""
        with patch("sys.argv", ["evaluate.py"]):
            args = CommandLineInterface.parse_arguments()
            assert args.format == "table"

    def test_parse_arguments_format_table(self):
        """Test parsing format as table."""
        test_args = [
            "evaluate.py",
            "--format", "table"
        ]

        with patch("sys.argv", test_args):
            args = CommandLineInterface.parse_arguments()
            assert args.format == "table"

