.PHONY: help \
	airflow-setup airflow-install airflow-init airflow-start \
	sales-db-test sales-db-stop sales-db-wait

REPO_ROOT := $(CURDIR)
PYTHON ?= python3.12
AIRFLOW_VERSION ?= 2.11.2
AIRFLOW_HOME := $(REPO_ROOT)/section-1/airflow
AIRFLOW_BIN := $(REPO_ROOT)/.venv-airflow/bin/airflow
AIRFLOW_PYTHON := $(REPO_ROOT)/.venv-airflow/bin/python
AIRFLOW_ADMIN_USERNAME ?= admin
AIRFLOW_ADMIN_PASSWORD ?= admin

SALES_DB_IMAGE ?= de-assessment-section-2-db
SALES_DB_CONTAINER ?= section-2-postgres
SALES_DB_NAME ?= ecommerce_sales
SALES_DB_USER ?= ecommerce_user
SALES_DB_PORT ?= 5432

AIRFLOW_ENV := \
	PATH=$(REPO_ROOT)/.venv-airflow/bin:$(PATH) \
	OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES \
	AIRFLOW_HOME=$(AIRFLOW_HOME) \
	AIRFLOW__CORE__LOAD_EXAMPLES=False \
	AIRFLOW__CORE__EXECUTE_TASKS_NEW_PYTHON_INTERPRETER=True \
	AIRFLOW__CORE__DEFAULT_IMPERSONATION=$(USER) \
	AIRFLOW__WEBSERVER__WORKERS=1 \
	DE_ASSESSMENT_REPO_ROOT=$(REPO_ROOT) \
	DE_ASSESSMENT_PYTHON_BIN=$(AIRFLOW_PYTHON)

help:
	@echo "Available commands:"
	@echo ""
	@echo "Section 1 - Airflow membership pipeline"
	@echo "  make airflow-setup      Create the Airflow venv, install dependencies, and initialize Airflow"
	@echo "  make airflow-start      Start the local Airflow webserver and scheduler"
	@echo ""
	@echo "Section 2 - PostgreSQL sales database"
	@echo "  make sales-db-test      Rebuild, start, smoke test, and run analyst queries"
	@echo "  make sales-db-stop      Stop and remove the sales database container"

# Section 1 commands
airflow-setup: airflow-install airflow-init

airflow-install:
	$(PYTHON) -m venv .venv-airflow
	$(AIRFLOW_PYTHON) -m pip install --upgrade pip
	@PYTHON_VERSION="$$($(AIRFLOW_PYTHON) -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')" ; \
	CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-$(AIRFLOW_VERSION)/constraints-$${PYTHON_VERSION}.txt" ; \
	$(AIRFLOW_PYTHON) -m pip install "apache-airflow==$(AIRFLOW_VERSION)" --constraint "$${CONSTRAINT_URL}"
	$(AIRFLOW_PYTHON) -m pip install -r section-1/requirements.txt

airflow-init:
	$(AIRFLOW_ENV) $(AIRFLOW_BIN) db migrate
	@if $(AIRFLOW_ENV) $(AIRFLOW_BIN) users list -o plain | grep -Eq "^[[:space:]]*[0-9]+[[:space:]]+$(AIRFLOW_ADMIN_USERNAME)[[:space:]]"; then \
		echo "Airflow user '$(AIRFLOW_ADMIN_USERNAME)' already exists."; \
	else \
		$(AIRFLOW_ENV) $(AIRFLOW_BIN) users create \
			--username "$(AIRFLOW_ADMIN_USERNAME)" \
			--firstname Admin \
			--lastname User \
			--role Admin \
			--email admin@example.com \
			--password "$(AIRFLOW_ADMIN_PASSWORD)"; \
	fi

airflow-start:
	@$(AIRFLOW_ENV) $(AIRFLOW_BIN) webserver --debug --port 8080 & \
	echo "Airflow webserver starting on http://localhost:8080"; \
	echo "Airflow scheduler starting in the foreground. Press Ctrl+C to stop it."; \
	$(AIRFLOW_ENV) $(AIRFLOW_BIN) scheduler

# Section 2 commands
sales-db-test:
	@docker rm -f $(SALES_DB_CONTAINER) >/dev/null 2>&1 || true
	docker build -f section-2/Dockerfile -t $(SALES_DB_IMAGE) .
	docker run --name $(SALES_DB_CONTAINER) -p $(SALES_DB_PORT):5432 -d $(SALES_DB_IMAGE)
	@$(MAKE) --no-print-directory sales-db-wait
	docker exec -i $(SALES_DB_CONTAINER) psql -U $(SALES_DB_USER) -d $(SALES_DB_NAME) -c "SELECT 'members' AS table_name, COUNT(*) FROM members UNION ALL SELECT 'items', COUNT(*) FROM items UNION ALL SELECT 'sales_transactions', COUNT(*) FROM sales_transactions UNION ALL SELECT 'transaction_items', COUNT(*) FROM transaction_items ORDER BY table_name;"
	docker exec -i $(SALES_DB_CONTAINER) psql -U $(SALES_DB_USER) -d $(SALES_DB_NAME) < section-2/sql/analyst_queries.sql

sales-db-stop:
	@docker rm -f $(SALES_DB_CONTAINER) >/dev/null 2>&1 || true
	@echo "Sales PostgreSQL container stopped."

sales-db-wait:
	@echo "Waiting for sales PostgreSQL database to finish initialization..."
	@for attempt in $$(seq 1 60); do \
		if docker exec $(SALES_DB_CONTAINER) psql -U $(SALES_DB_USER) -d $(SALES_DB_NAME) -At -c "SELECT COUNT(*) FROM transaction_items;" >/dev/null 2>&1; then \
			exit 0; \
		fi; \
		sleep 1; \
	done; \
	docker logs $(SALES_DB_CONTAINER); \
	echo "Sales PostgreSQL database did not become ready in time." >&2; \
	exit 1
