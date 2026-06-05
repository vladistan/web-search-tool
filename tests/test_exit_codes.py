"""Exit codes must be stable, distinct integers for reliable scripting."""

from web_search_tool.core.exit_codes import ExitCode


def test_success_is_zero():
    assert ExitCode.SUCCESS == 0


def test_values_are_stable_integers():
    # Frozen contract: changing any of these breaks downstream scripts/agents.
    assert ExitCode.GENERAL_ERROR == 1
    assert ExitCode.USAGE_ERROR == 2
    assert ExitCode.INPUT_ERROR == 3
    assert ExitCode.NOT_FOUND == 4
    assert ExitCode.NETWORK_ERROR == 5
    assert ExitCode.TIMEOUT == 6
    assert ExitCode.CONFIG_ERROR == 7


def test_values_are_unique():
    values = [code.value for code in ExitCode]
    assert len(values) == len(set(values))
