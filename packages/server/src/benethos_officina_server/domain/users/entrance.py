"""Everything about the users, put together for one database."""

from __future__ import annotations

from benethos_officina_server.data.sealing import Seal
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.users.accounts import Accounts
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.factors import Factors
from benethos_officina_server.domain.users.own_factors import FactorsOfUsers
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.proofs import Proofs
from benethos_officina_server.domain.users.record import Record
from benethos_officina_server.domain.users.sessions import SessionLimits, Sessions
from benethos_officina_server.domain.users.tokens import Tokens
from benethos_officina_server.domain.users.users import Users


class Entrance:
    """The parts share the threads for passwords and the counts of the wrong tries."""

    def __init__(
        self,
        database: Database,
        limits: SessionLimits,
        seal: Seal | None,
        chats: ChatsLeftBehind,
    ) -> None:
        passwords, brakes = Passwords(), Brakes()
        factors = Factors(database, seal)
        proofs = Proofs(database, passwords, brakes, factors)
        self.users = Users(database, passwords)
        self.sessions = Sessions(database, passwords, brakes, proofs, factors, limits)
        self.tokens = Tokens(database, brakes, proofs)
        self.accounts = Accounts(
            database, passwords, proofs, self.sessions, factors, chats
        )
        self.record = Record(database)
        self.factors = FactorsOfUsers(database, seal, proofs, factors)
