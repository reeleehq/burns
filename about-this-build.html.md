# About this build

This documentation was built on **2026-12-27 10:14 UTC** from commit 2b9c1f0 on branch main, for **burns 0.0.38** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2b9c1f0643ce7727ff4411ed87652914f7051f34 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/burns        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/burns                                                                |
| Run          | 52093066563                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 2b9c1f0643ce7727ff4411ed87652914f7051f34 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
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

Latest release: 0.0.38, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/burns && cd burns
git checkout 2b9c1f0643ce7727ff4411ed87652914f7051f34
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
