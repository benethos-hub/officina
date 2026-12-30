"""Everything about the users, put together for one database."""

from __future__ import annotations

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.users.accounts import Accounts
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.proofs import Proofs
from benethos_officina_server.domain.users.record import Record
from benethos_officina_server.domain.users.sessions import SessionLimits, Sessions
from benethos_officina_server.domain.users.tokens import Tokens
from benethos_officina_server.domain.users.users import Users


class Entrance:
    """The parts share the threads for passwords and the counts of the wrong tries."""

    def __init__(self, database: Database, limits: SessionLimits) -> None:
        passwords, brakes = Passwords(), Brakes()
        proofs = Proofs(database, passwords, brakes)
        self.users = Users(database, passwords)
        self.sessions = Sessions(database, passwords, brakes, proofs, limits)
        self.tokens = Tokens(database, brakes, proofs)
        self.accounts = Accounts(database, passwords, proofs, self.sessions)
        self.record = Record(database)
