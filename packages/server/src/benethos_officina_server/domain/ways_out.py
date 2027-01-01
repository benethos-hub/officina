"""How the work of an agent can reach a network.

What lies behind an address can hold an instruction, and somebody else can change it at
any time. So an agent that reads from outside has no such way, and the catalog refuses a
type that has both. The question of a search is the one way that is left.
"""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_common.descriptions.agent_types import AgentType


def ways_out(types: Sequence[AgentType]) -> dict[str, str]:
    """Return the types with a way out, each with what it is, such as "has a network".

    A type has one with a network or a remote, or when it may start an agent that has
    one. Or it works in the workplace of such an agent, which can run what lies there.
    """
    found: dict[str, str] = {}
    for one in types:
        if one.remote:
            found[one.name] = "has a remote"
        elif one.network:
            found[one.name] = "has a network"
    in_workplace_above = {one.name for one in types if one.workplace == "parent"}
    before = -1
    while before < len(found):
        before = len(found)
        for above in types:
            for below in above.spawns:
                if above.name not in found and below in found:
                    found[above.name] = (
                        f"may start an agent of the type {below}, which {found[below]}"
                    )
                elif above.name in found and below in in_workplace_above - set(found):
                    found[below] = (
                        f"works in the workplace of the type {above.name}, which"
                        f" {found[above.name]}"
                    )
    return found
