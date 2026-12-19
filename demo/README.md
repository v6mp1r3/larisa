# Demo page

    .venv/bin/python demo/server.py     # real models, main Mac only
    python3 demo/server.py --fake       # fixed answers, works anywhere

Then open http://localhost:8000. No internet, listens on this computer only. Recordings are written to a
temporary folder for transcription and deleted right after.

The real models need `.venv` (`router/requirements.txt`, `speech/requirements.txt`), the cached
models and a trained router (`.venv/bin/python -m router.train`). Two speech models listen to each
recording and the router uses both transcripts. If the text is corrected by hand, only the
corrected text counts.

`stubs.py` holds the fake `transcribe()` and `route()` for `--fake`. The page then shows a "FAKE" notice.
