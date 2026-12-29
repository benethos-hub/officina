"""The connection of a worker to the server, over NATS.

This is the only folder of the package that imports ``nats``. Each way it
can fail ends in a ``ServerConnectionError`` with one plain sentence. The
sentence never holds the address or the password.
"""
