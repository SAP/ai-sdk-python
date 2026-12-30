# Versioning of Packages after Gen Package Split

## Status

under development

## Context

As per ADR 0007, the `gen` package will be split into multiple packages. The versioning of these new packages needs to be decided.

## Decision

TBD

## Consequences

TBD

## Appendix

### Synchronized versioning

Overview:

- have one version for all packages resulting from the `gen` package split (`base` and `core` keep independent versions)
- for every release, bump all packages and release them together (even if some packages did not change)

Pros:

- Simplicity: one bump and release workflow per release cycle
- Docs and release notes handling is straightforward
- Consistent with other two SDKs

Cons:

- Version numbers don't have per-package semantics, this might be confusing to users
- Major version releases are needed more often (given that `gen` is already at v7, this is something that happens somewhat frequently)
- Inconsistent version handling of packages coming from the `gen` package split compared to `base` and `core`
- Would all packages start at v7 in line with the meta `gen` package?

### Independent versioning (as currently done with `base`, `core` and `gen`)

Overview:

- each package has its own version
- tight coupling between packages:
  - if package `X` is bumped to a new version and package `Y` depends on `X`, then package `Y` increases the lower version bound for package `X` in `pyproject.toml` and is itself also bumped
  - with regard to compatibility between versions this yields effectively the same behaviour as unified versioning

Pros:

- Version numbers are semantically accurate per package
- "Empty" releases only for packages that are downstream of a package that changed (fewer version bumps than fully synchronized versioning)
- Consistent handling of version numbers given that base, core and gen already have the same individual versioning

Cons:

- Requires more effort in release workflow (though much of it could be automated based on existing workflows for `base`, `core` and `gen`)
- Docs cannot be versioned as easily (this problem exists already with `base`, `core` and `gen`)
- Release notes handling is less clear (potential solution: include them in the gen meta package release with each change labelled according to its package)
