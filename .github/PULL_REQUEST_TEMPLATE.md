## What and why

<!-- What changed, and the problem it solves. Link the issue: Closes #NN -->

## Evidence

<!-- For format/field claims: which fixtures, which test. For behaviour: what was observed on hardware. -->

## Checklist

- [ ] tests pass (`pytest`), including on a new fixture if one was added
- [ ] every new Observed claim has a test in `tests/`
- [ ] `tools/leakscan.sh` is clean (`tools/leakscan.sh --generic-only` if you do not hold the private list)
- [ ] docs updated (FIELDS/FORMAT/CHANGELOG as applicable); counts regenerated, not typed
- [ ] nothing here uploads to a device
