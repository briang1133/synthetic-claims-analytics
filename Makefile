.PHONY: setup test small medium full daily parquet clean help

PYTHON ?= uv run python
OUTPUT_DIR ?= ./output
FORMAT ?= csv
SEED ?= 42
ORGANIZATION_CHURN_RATE ?= 0.08
CLAIM_SAMPLING_RATE ?= 0.01
RUN_DATE ?=

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: ## Create virtual environment and install dependencies
	uv sync
	@echo ""
	@echo "✓ Environment ready. Run commands with 'uv run', or activate with:"
	@echo "  source .venv/bin/activate"

test: ## Generate a tiny claim lifecycle dataset
	$(PYTHON) clearinghouse_data_generator.py \
		--scale 0.005 --start-date 2024-01-01 --end-date 2024-01-31 \
		--output-dir $(OUTPUT_DIR)/test --format $(FORMAT) --seed $(SEED) \
		--organization-churn-rate $(ORGANIZATION_CHURN_RATE) \
		--claim-sampling-rate $(CLAIM_SAMPLING_RATE)

small: ## Generate a small claim lifecycle dataset
	$(PYTHON) clearinghouse_data_generator.py \
		--scale 0.02 --start-date 2024-01-01 --end-date 2024-03-31 \
		--output-dir $(OUTPUT_DIR)/small --format $(FORMAT) --seed $(SEED) \
		--organization-churn-rate $(ORGANIZATION_CHURN_RATE) \
		--claim-sampling-rate $(CLAIM_SAMPLING_RATE)

medium: ## Generate a medium claim lifecycle dataset
	$(PYTHON) clearinghouse_data_generator.py \
		--scale 0.05 --start-date 2024-01-01 --end-date 2024-12-31 \
		--output-dir $(OUTPUT_DIR)/medium --format $(FORMAT) --seed $(SEED) \
		--organization-churn-rate $(ORGANIZATION_CHURN_RATE) \
		--claim-sampling-rate $(CLAIM_SAMPLING_RATE)

full: ## Generate the full claim lifecycle dataset
	$(PYTHON) clearinghouse_data_generator.py \
		--scale 0.10 \
		--output-dir $(OUTPUT_DIR)/full --format $(FORMAT) --seed $(SEED) \
		--organization-churn-rate $(ORGANIZATION_CHURN_RATE) \
		--claim-sampling-rate $(CLAIM_SAMPLING_RATE)

daily: ## Append the next simulated day to the full dataset
	$(PYTHON) clearinghouse_data_generator.py \
		--mode daily --output-dir $(OUTPUT_DIR)/full \
		--format $(FORMAT) $(if $(RUN_DATE),--run-date $(RUN_DATE),)

parquet: ## Generate a small dataset in Parquet format
	$(MAKE) small FORMAT=parquet

clean: ## Remove all generated output
	rm -rf $(OUTPUT_DIR)
	@echo "✓ Cleaned $(OUTPUT_DIR)"
