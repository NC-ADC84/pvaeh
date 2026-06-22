.PHONY: install server calls one report tunnel

install:
	pip install -r requirements.txt

# Terminal 1: the media bridge (must be running before placing calls)
server:
	uvicorn harness.server:app --host 0.0.0.0 --port $${PORT:-5050}

# Convenience tunnel (needs ngrok installed); copy the https URL into PUBLIC_URL in .env
tunnel:
	ngrok http $${PORT:-5050}

# Terminal 2: place the full ten-scenario corpus
calls:
	python -m harness.run --scenario all

# Place a single scenario, e.g. make one S=medication_refill
one:
	python -m harness.run --scenario $(S)

# Rebuild BUG_REPORT.md and coverage from existing artifacts
report:
	python -m harness.run --report
