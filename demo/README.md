# First demo page (backup)

The main demo is now the bank website, see [backend/README.md](../backend/README.md). This simple page uses the same
models and stays as a backup. Both use port 8000, so run only one.

    .venv/bin/python demo/server.py     # real models, main Mac only
    python3 demo/server.py --fake       # fixed answers, works anywhere

Then open http://localhost:8000. No internet, listens on this computer only. Recordings are written to a
temporary folder for transcription and deleted right after.

The real models need `.venv` (`router/requirements.txt`, `speech/requirements.txt`), the cached
models and our decision model (not in git, see [backend/README.md](../backend/README.md)). Two trained Whisper models write one
transcript together (`speech/joint.py`), and the router decides from it. The text can be corrected by hand.

`stubs.py` holds the fake `transcribe()` and `route()` for `--fake`. The page then shows a "FAKE" notice.
