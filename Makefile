PYTHON ?= python3
IMPL ?= reference/minicore

.PHONY: test grade grade-local goldens zoo

test:
	cd reference/mini-lang/tests && PYTHONPATH=.. $(PYTHON) -m unittest discover -s . -q
	$(PYTHON) -m unittest discover -s reference/tests -q

grade-local:
	@echo "grader not built yet"

grade:
	@echo "grader not built yet"

goldens:
	@echo "no suites yet"

zoo:
	@echo "no cheaters yet"
