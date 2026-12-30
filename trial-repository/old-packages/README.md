# Mirrors

A small module for the mirrors of a download page. It knows the address of a mirror and
which one has the newest version.

The packages that it needs stand in `pyproject.toml`, and `uv.lock` holds their versions.
Run the tests:

```
uv run python -m unittest
```

The page itself runs in containers, which `compose.yaml` describes.
