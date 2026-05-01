.PHONY: help airflow-setup airflow-install airflow-init airflow-start airflow-webserver airflow-scheduler

REPO_ROOT := $(CURDIR)
PYTHON ?= python3.12
AIRFLOW_VERSION ?= 2.11.2
AIRFLOW_HOME := $(REPO_ROOT)/section-1/airflow
AIRFLOW_BIN := $(REPO_ROOT)/.venv-airflow/bin/airflow
AIRFLOW_PYTHON := $(REPO_ROOT)/.venv-airflow/bin/python
AIRFLOW_ADMIN_USERNAME ?= admin
AIRFLOW_ADMIN_PASSWORD ?= admin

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
	@echo "  make airflow-setup      Create the Airflow venv, install dependencies, and initialize Airflow"
	@echo "  make airflow-start      Start the local Airflow webserver and scheduler"
	@echo "  make airflow-webserver  Start only the local Airflow webserver on port 8080"
	@echo "  make airflow-scheduler  Start only the Airflow scheduler"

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

airflow-webserver:
	$(AIRFLOW_ENV) $(AIRFLOW_BIN) webserver --debug --port 8080

airflow-scheduler:
	$(AIRFLOW_ENV) $(AIRFLOW_BIN) scheduler
