# About this build

This documentation was built on **2026-12-21 14:55 UTC** from commit 41753d0 on branch main, for **burns 0.0.35** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.35) is behind the latest release on PyPI (0.0.36): `pip install burns` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 41753d07992d403b920aca6af8d58a746d04474e |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/burns        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/burns                                                                |
| Run          | 50826983951                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 41753d07992d403b920aca6af8d58a746d04474e (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #006980                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.36, newer than the documented version (0.0.35).

## Reproduce

```bash
git clone https://github.com/reeleehq/burns && cd burns
git checkout 41753d07992d403b920aca6af8d58a746d04474e
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
