# About this build

This documentation was built on **2026-12-18 17:58 UTC** from commit 877fabe on branch main, for **burns 0.0.34** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.34) is behind the latest release on PyPI (0.0.35): `pip install burns` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 877fabe5a161c6cf08e38b2ee5fe32157293e958 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/burns        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/burns                                                                |
| Run          | 50354711375                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 877fabe5a161c6cf08e38b2ee5fe32157293e958 (in the history of the built commit) |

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

Latest release: 0.0.35, newer than the documented version (0.0.34).

## Reproduce

```bash
git clone https://github.com/reeleehq/burns && cd burns
git checkout 877fabe5a161c6cf08e38b2ee5fe32157293e958
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
