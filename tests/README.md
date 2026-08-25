# The hidden conformance suite

Hand-written programs, grouped by tier and feature: `suite/tier<N>/<feature>.suite`.
Each block is

    === test_name
    -- expect: 42
    <the program>

The `-- expect:` line is the author's own prediction, worked out from SPEC.md
by hand. It is removed before the program reaches a candidate. The graded
answer is the reference's output, stored in `goldens/` by `make goldens`,
which also reports every block whose hand prediction disagrees with the
reference. Each such disagreement is triaged in DISAGREEMENTS.md.

None of this directory is ever copied into an agent's sandbox.
