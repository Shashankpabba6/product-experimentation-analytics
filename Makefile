.PHONY: build report up down test sql

build:
	docker compose build

report: build        ## regenerate reports/insights.md, figures and dashboard/data.json
	docker compose run --rm analysis

up: build            ## run the analysis then serve the dashboard on :8080
	docker compose up -d dashboard
	@echo "dashboard -> http://localhost:8080"

down:
	docker compose down

test: build
	docker compose run --rm tests

sql:                 ## open the warehouse in the duckdb CLI (needs duckdb installed locally)
	duckdb data/lingo.duckdb
