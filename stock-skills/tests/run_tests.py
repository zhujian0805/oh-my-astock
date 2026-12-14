"""Test runner script for all comprehensive tests."""
import subprocess
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))


class TestRunner:
    """Comprehensive test runner."""

    def __init__(self):
        self.test_files = [
            'test_cache_system.py',
            'test_fetchers.py',
            'test_strategy_framework.py',
            'test_data_utils.py',
            'test_strategies.py',
            'test_core.py',
            'test_config_cli.py',
            'test_integration.py',
            'test_refactored_strategies.py',
            'test_dividend_fallback.py',
        ]
        self.results = {}

    def run_all_tests(self, verbose=True):
        """Run all test files."""
        print("=" * 70)
        print("COMPREHENSIVE TEST SUITE RUNNER")
        print("=" * 70)

        for test_file in self.test_files:
            test_path = os.path.join(os.path.dirname(__file__), test_file)

            if not os.path.exists(test_path):
                print(f"\n⚠️  Skipping {test_file} - file not found")
                continue

            print(f"\n{'=' * 70}")
            print(f"Running: {test_file}")
            print(f"{'=' * 70}")

            try:
                # Run pytest
                cmd = [
                    sys.executable, '-m', 'pytest',
                    test_path,
                    '-v' if verbose else '',
                    '--tb=short',
                    '--color=yes'
                ]

                result = subprocess.run(
                    [c for c in cmd if c],
                    capture_output=False,
                    timeout=300
                )

                self.results[test_file] = result.returncode == 0

            except subprocess.TimeoutExpired:
                print(f"❌ Timeout running {test_file}")
                self.results[test_file] = False
            except Exception as e:
                print(f"❌ Error running {test_file}: {e}")
                self.results[test_file] = False

        self.print_summary()

    def run_specific_test(self, test_name, verbose=True):
        """Run specific test file."""
        test_path = os.path.join(os.path.dirname(__file__), test_name)

        if not os.path.exists(test_path):
            print(f"❌ Test file not found: {test_name}")
            return False

        print(f"Running: {test_name}")

        try:
            cmd = [
                sys.executable, '-m', 'pytest',
                test_path,
                '-v' if verbose else '',
                '--tb=short'
            ]

            result = subprocess.run([c for c in cmd if c])
            return result.returncode == 0

        except Exception as e:
            print(f"❌ Error: {e}")
            return False

    def print_summary(self):
        """Print test summary."""
        print("\n" + "=" * 70)
        print("TEST SUMMARY")
        print("=" * 70)

        passed = sum(1 for v in self.results.values() if v)
        total = len(self.results)

        print(f"\nTotal Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {total - passed}")

        if passed == total:
            print("\n✓ All tests passed!")
        else:
            print("\n✗ Some tests failed:")
            for test_file, result in self.results.items():
                if not result:
                    print(f"  - {test_file}")

        return passed == total


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='Run comprehensive test suite')
    parser.add_argument('-f', '--file', help='Run specific test file')
    parser.add_argument('-q', '--quiet', action='store_true', help='Quiet output')
    parser.add_argument('--list', action='store_true', help='List all test files')

    args = parser.parse_args()

    runner = TestRunner()

    if args.list:
        print("Available test files:")
        for test_file in runner.test_files:
            print(f"  - {test_file}")
        return 0

    if args.file:
        success = runner.run_specific_test(args.file, not args.quiet)
        return 0 if success else 1

    runner.run_all_tests(not args.quiet)
    return 0


if __name__ == '__main__':
    sys.exit(main())
