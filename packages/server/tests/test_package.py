"""The package is installed in the environment of the workspace."""

import agent_xt_server


def test_the_package_says_what_it_is() -> None:
    assert agent_xt_server.__doc__
