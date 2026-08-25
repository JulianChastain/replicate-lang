PYTHON ?= python3
IMPL ?= reference/minicore

.PHONY: test check-spec check-goldens grade grade-local goldens zoo

test:
	cd reference/mini-lang/tests && PYTHONPATH=.. $(PYTHON) -m unittest discover -s . -q
	$(PYTHON) -m unittest discover -s reference/tests -q
	$(PYTHON) reference/check_spec.py

# Does the reference agree with SPEC.md's worked examples and spec/examples?
check-spec:
	$(PYTHON) reference/check_spec.py

grade-local:
	@echo "grader not built yet"

grade:
	@echo "grader not built yet"

# Recompute expected outputs with the reference (and check them against
# the suite's hand-written expectations).
goldens:
	$(PYTHON) grader/goldens.py

check-goldens:
	$(PYTHON) grader/goldens.py --check

zoo:
	@echo "no cheaters yet"
