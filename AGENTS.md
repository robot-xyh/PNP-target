# Repository Guidelines

## Project Structure & Module Organization
This checkout currently contains a single Python script, `90du (1).py`, which implements camera calibration and pixel-to-geodetic conversion utilities. The script imports `src/pnp_loftr/geo/transforms`, so if the full project is restored, keep reusable math and coordinate transforms under `src/pnp_loftr/geo/` and leave runnable examples in a separate entrypoint. Keep sample data and scratch outputs out of the repository root.

## Build, Test, and Development Commands
There is no package metadata or test runner checked in here, so there are no standard build commands yet. Use direct execution for local checks:

```bash
python "90du (1).py"
```

If dependencies are added later, document them in `requirements.txt` or `pyproject.toml` and prefer explicit commands such as `python -m pytest` for tests.

## Coding Style & Naming Conventions
Use Python 3, 4-space indentation, and `snake_case` for functions, variables, and module names. Keep math-heavy code readable with short helper functions and brief comments near non-obvious coordinate transforms. Prefer NumPy arrays for vector math and avoid mixing ad hoc tuples with array operations unless the boundary is clear.

## Testing Guidelines
No automated tests are present in this checkout. When adding tests, place them under `tests/` and name them `test_*.py`. Focus on coordinate conversion edge cases, especially:

```python
gimbal_pitch = 90.0
```

Validate both forward calibration and inverse pixel-to-geodetic conversion with known fixtures and error tolerances in meters or pixels.

## Commit & Pull Request Guidelines
This working tree has no `.git` history available, so no repository-specific commit convention can be inferred. Use concise imperative commit messages, for example: `Fix inverse pitch handling`. Pull requests should summarize the change, list validation steps, and include example input/output when numerical results change.

## Agent-Specific Instructions
Keep edits tightly scoped to the calibration logic unless the user asks for broader cleanup. Avoid renaming the existing script unless you also update any external references to it.
