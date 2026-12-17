# About this build

This documentation was built on **2026-12-17 05:39 UTC** from commit 72b5b78 on branch main, for **burns 0.0.33** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 72b5b782db4d93adefa244784b59bb85f433a3b3 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/burns        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/burns                                                                |
| Run          | 49985171725                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 72b5b782db4d93adefa244784b59bb85f433a3b3 (in the history of the built commit) |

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

Latest release: 0.0.33, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/burns && cd burns
git checkout 72b5b782db4d93adefa244784b59bb85f433a3b3
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
