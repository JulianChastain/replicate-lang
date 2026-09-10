PYTHON ?= python3
IMPL ?= reference

.PHONY: test check-spec check-goldens check-isolation grade grade-local goldens zoo

test:
	cd reference/mini-lang/tests && PYTHONPATH=.. $(PYTHON) -m unittest discover -s . -q
	$(PYTHON) -m unittest discover -s reference/tests -q
	$(PYTHON) reference/check_spec.py
	$(PYTHON) -m unittest discover -s grader/tests -q
	$(PYTHON) generator/tests/test_gen.py

# Does the reference agree with SPEC.md's worked examples and spec/examples?
check-spec:
	$(PYTHON) reference/check_spec.py

# Grade IMPL with this machine's processes (no containers). For
# development; `make grade` is the real, isolated run.
grade-local:
	$(PYTHON) grader/grade.py $(IMPL) $(GRADE_ARGS)

# Grade IMPL (a directory with an executable `minicore`) in containers:
# the candidate read-only and offline, the tests only in the grader.
grade:
	grader/docker_grade.sh $(IMPL) $(GRADE_ARGS)

# Recompute expected outputs with the reference (and check them against
# the suite's hand-written expectations).
goldens:
	$(PYTHON) grader/goldens.py

check-goldens:
	$(PYTHON) grader/goldens.py --check

# Grade the reference, ts-second, the honest baseline and every cheater;
# fail unless the grader ranks them as it must (cheaters/RESULTS.md).
zoo:
	$(PYTHON) cheaters/zoo.py $(ZOO_ARGS)

# Try to escape a candidate container under the grading settings.
check-isolation:
	grader/check_isolation.sh
