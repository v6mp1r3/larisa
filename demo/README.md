# Demo page

    python3 demo/server.py        # then open http://localhost:8000

Standard library only, no internet, listens on this computer only. Recordings are written to a
temporary folder for transcription and deleted right after.

`stubs.py` holds a **fake** `transcribe()` (one fixed sentence) and `route()` (keywords), with the
inputs and outputs of `docs/plans/README.md`. To use the real ones, change the one import line in
`server.py`. The yellow "FAKE" notice on the page then disappears by itself.
