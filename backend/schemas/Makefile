# If VIRTUAL_ENV is set, use its Python binary; otherwise, fall back to system Python
SYSTEM_PYTHON  = $(or $(shell which python3), $(shell which python))

# Cross-platform Python selection (macOS/Linux/Windows)
ifeq ($(OS), Windows_NT)
    PYTHON = $(if $(VIRTUAL_ENV), $(subst \,/,$(VIRTUAL_ENV))/Scripts/python.exe, \
              $(if $(wildcard venv/Scripts/python.exe), venv/Scripts/python.exe, \
              ${SYSTEM_PYTHON}))
else
    PYTHON = $(if $(VIRTUAL_ENV), $(VIRTUAL_ENV)/bin/python, \
              $(if $(wildcard venv/bin/python), venv/bin/python, \
              ${SYSTEM_PYTHON}))
endif

# Example with workbook version: SAM_API_KEY=my-sam-key make all WORKBOOK_VERSION=1.1.10
all:
	maybe_bump_workbook_version
	clean
	fetch_alns
	merge_aln_csvs
	source_data
	build_xlsx
	format_jsonnet
	build_templates
	build_sections
	build_audit_json
	build_test_workbooks

skip:
	@echo "Skipping ALN fetch and merge (using existing data)..."
  # Example --no-keep-going is needed to exit if any process fails while using a recursive make
	@$(MAKE) --no-keep-going \
		maybe_bump_workbook_version \
		clean \
		source_data \
		build_xlsx \
		format_jsonnet \
		build_templates \
		build_sections \
		build_audit_json \
		build_test_workbooks

json:
	format_jsonnet
	build_templates
	build_audit_json

template_specs = $(wildcard source/excel/templates/*.jsonnet)
section_specs = $(wildcard source/sections/*.jsonnet)
audit_specs = $(wildcard source/audit/*.jsonnet)
base_specs = $(wildcard source/base/*.jsonnet)

xlsx = $(wildcard output/excel/xlsx/*-workbook*.xlsx)
json = $(wildcard output/excel/json/*.json)

fetch_alns:
	@echo "Fetching ALNs from SAM.gov..."
	@${PYTHON} scripts/fetch_alns_from_sam.py

merge_aln_csvs:
	@echo "Merging and cleaning ALNs CSV files..."
	@${PYTHON} scripts/merge_aln_csvs.py
	@echo "Merged CSV generated successfully."

source_data:
	@echo "Generating lookup schemas..."
	@${PYTHON} scripts/generate_lookup_schemas.py cfda-lookup source/base/FederalProgramNames.json
	@${PYTHON} scripts/generate_lookup_schemas.py cluster-names source/base/ClusterNames.json

clean:
	@echo "Cleaning up output files..."
  # These stop loops upon an error and returns it to Make
	set -e; \
	for f in $(xlsx); do \
		rm -f $$f; \
	done

	set -e; \
	for f in $(json); do \
		rm -f $$f; \
	done
	@echo "Cleanup complete."

build_audit_json:
	@echo "Building audit JSON files..."
	set -e; \
	for jsonnet_file in $(audit_specs); do \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		jsonnet -o output/audit/"$$base_name.json" "$$jsonnet_file"; \
	done

build_xlsx: source_data
	@echo "Building XLSX files..."
	set -e; \
	for f in $(specs); do \
		${PYTHON} render.py $$f; \
	done

format_jsonnet:
	@echo "Formatting JSONNET files..."
	set -e; \
	for jsonnet_file in $(template_specs); do \
		jsonnetfmt -i "$$jsonnet_file"; \
	done

	set -e; \
	for jsonnet_file in $(section_specs); do \
		jsonnetfmt -i "$$jsonnet_file"; \
	done

build_template_json:
	@echo "Building template JSON files..."
	set -e; \
	for jsonnet_file in $(specs); do \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		jsonnet -o output/excel/json/"$$base_name.json" "$$jsonnet_file"; \
	done

build_sections:
	@echo "Building sections..."
	set -e; \
	for jsonnet_file in $(section_specs); do \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		jsonnet -o output/sections/"$$base_name.json" "$$jsonnet_file"; \
	done

build_templates: build_template_json
	@echo "Building templates..."
	set -e; \
	for jsonnet_file in $(template_specs); do \
		echo "------------------------------"; \
		echo $$jsonnet_file; \
		echo "------------------------------"; \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		${PYTHON} scripts/render.py $$jsonnet_file output/excel/xlsx/"$$base_name.xlsx"; \
	done
	
	set -e; \
	for jsonnet_file in $(template_specs); do \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		jsonnet -o output/excel/json/"$$base_name.json" "$$jsonnet_file"; \
	done

build_base_schemas:
	@echo "Building base schemas..."
	set -e; \
	for jsonnet_file in $(base_specs); do \
		base_name=$$(basename "$$jsonnet_file" .jsonnet); \
		jsonnet -o output/base/"$$base_name.json" "$$jsonnet_file"; \
	done

build_test_workbooks:
	@echo "Building Cypress test workbooks..."
	@${PYTHON} scripts/build_test_workbooks.py

maybe_bump_workbook_version:
ifdef WORKBOOK_VERSION
	@echo "Setting workbook version to $(WORKBOOK_VERSION)..."
	@${PYTHON} scripts/set_workbook_version.py $(WORKBOOK_VERSION)
else
	$(error WORKBOOK_VERSION is required. Example: SAM_API_KEY=my-sam-key make all WORKBOOK_VERSION=1.1.9)
endif
