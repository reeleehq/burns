# About this build

This documentation was built on **2026-12-22 04:18 UTC** from commit 2075b62 on branch main, for **burns 0.0.36** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2075b62ae2651f975df0644e71c23bdebbc3d501 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/burns        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/burns                                                                |
| Run          | 50970372146                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 2075b62ae2651f975df0644e71c23bdebbc3d501 (in the history of the built commit) |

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

Latest release: 0.0.36, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/burns && cd burns
git checkout 2075b62ae2651f975df0644e71c23bdebbc3d501
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
