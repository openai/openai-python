# Linux guest build assets

This directory is a component of the parent desktop example, not a standalone
host application. `Dockerfile`, `bridge.py`, and `seccomp.json` are copied by
`container_runtime.py` into a private build context alongside the fixed guest
assets. Do not run the bridge on your host or build with the repository as context.

Use Python 3.10+, x86-64 Linux and a local Docker daemon. From
`examples/computer-desktop`, provision and check the whole application:

```sh
python guest/setup.py --backend container --runtime-dir /tmp/desktop-example
python exercise.py --runtime-dir /tmp/desktop-example
```

See [guest setup](../README.md) for prerequisites, isolation, cleanup, and
reproducibility limits. `exercise_container.py` tests lifecycle and ownership
without starting Docker; `exercise.py --runtime-dir ...` tests actual guest input
and saved records. Live model verification runs through `run.py --live` in the
application directory, with `OPENAI_API_KEY` configured.
