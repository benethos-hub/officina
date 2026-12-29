"""The side of the server that faces the workers, over NATS.

This layer calls ``domain``. It uses ``data.messaging`` directly and
no other part of ``data``.
"""
