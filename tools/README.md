# tools

Small scripts the office uses. Scripts that reach outside services use an API (no browser clicking) and read their keys from `.env`, never from code.

- `state_trim.py`: keeps state pages under 8,000 bytes. Moves the oldest `## YYYY-MM-DD` entries word for word to `brain/10-Office/archive/state/`, with a backup first. No keys, no network. Test: `python3 -m unittest tools/test_state_trim.py`.
