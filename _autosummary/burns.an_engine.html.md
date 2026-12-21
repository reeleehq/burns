# burns.an_engine

burns as a state-driven engine for `an` shots (burns#24, first slice).

`an` splits a renderer into a clock the core owns and an **engine** that draws
what it is handed (`an.engines`). A burns engine is *state-driven*: its state is
a crop rectangle over a still (`view:x`, `view:y`, `view:w`, `view:h`, the
normalised window of [`burns.Rect`](burns.html.md#burns.Rect)), the core evaluates the timeline at each
frame’s instant, and the engine only crops and resamples. `an` imports nothing of
burns; this module imports `an` (the optional `an` extra), so the dependency
points one way.

```pycon
>>> from burns import BurnsPath, Rect
>>> path = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect.from_center_zoom(0.5, 0.5, 2))
>>> timeline = path_timeline(path, 1.0, samples=5)
>>> from an.timing.timeline import evaluate_timeline
>>> state = evaluate_timeline(timeline, 1.0)
>>> [round(state[(VIEW, p)], 3) for p in RECT_PROPERTIES]
[0.25, 0.25, 0.5, 0.5]
```

**Lowering a path.** A [`BurnsPath`](burns.html.md#burns.BurnsPath) puts one easing over the whole
clock; `an`’s kernel puts easings on segments. They agree on every sampled
instant, so the path is lowered to linear keyframes sampled from `path.evaluate`,
in a property space that declares all four properties as plain numbers ([`view_space()`](#burns.an_engine.view_space);
the kernel’s default space would hold `w` and `h` until the next key). The engine puts a
keyframe on every instant the core will ask (each frame and each shutter sample), so every
frame is exact whatever the frame rate; `samples=` overrides with an even grid, exact at
its keys and linear between. Lowering to the path’s own easing as a segment easing, exact
between samples, waits for a view space that declares CSS easings (burns#24).

What this slice does not do: bind a shot’s entities to a still and a path (a shot
names its image and move; today the engine is constructed with them), and register
the camera moves in `an`’s vocabulary. Both are the issue’s later steps.

### Module Attributes

| [`VIEW`](#burns.an_engine.VIEW)       | The timeline target the crop rectangle lives on, and its four properties.   |
|-------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`VIEW_SPACE`](#burns.an_engine.VIEW_SPACE) | The name of the crop rectangle's property space.                            |

### Functions

| [`burns_renderer`](#burns.an_engine.burns_renderer)(image, path, \*[, samples])         | An `an` `Renderer` that films `image` along `path`: the core's clock, capture and mp4 sink.   |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| [`path_timeline`](#burns.an_engine.path_timeline)(path, duration, \*[, instants, ...]) | The `an.timing` timeline of `path` over `duration` seconds.                                   |
| [`rect_from_state`](#burns.an_engine.rect_from_state)(state)                             | The crop rectangle of an evaluated state; a property the state lacks is the whole image's.    |
| [`view_space`](#burns.an_engine.view_space)()                                       | The property space of the crop rectangle: four plain numbers (fractions of the image).        |

### Classes

| [`BurnsEngine`](#burns.an_engine.BurnsEngine)(image, path, \*[, samples])   | A stateless factory of crop sessions over one still, moved along one path.   |
|--------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|

### *class* burns.an_engine.BurnsEngine(image, path, `*`, samples=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A stateless factory of crop sessions over one still, moved along one path.

```pycon
>>> BurnsEngine.name
'burns'
```

#### open(job)

Load `job.shot`: the timeline is the path over the shot’s duration.

Keyframes sit on every instant the core will ask (each frame, each shutter sample), so
every frame is exact whatever the frame rate; `samples=` overrides with an even grid.
The output size is the job’s: a path’s `output_aspect` is not consulted (the shot’s
resolution decides, and the crop is cover-trimmed to it, as `ken_burns_video` does
for an explicit `output_size`).

### burns.an_engine.VIEW *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'view'*

The timeline target the crop rectangle lives on, and its four properties.

### burns.an_engine.VIEW_SPACE *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'burns.view'*

The name of the crop rectangle’s property space.

### burns.an_engine.burns_renderer(image, path, `*`, samples=None, \*\*options)

An `an` `Renderer` that films `image` along `path`: the core’s clock, capture and mp4 sink.

`options` go to `an.engines.frame_stage_renderer()` (`name`, `renderers`, `error`).

### burns.an_engine.path_timeline(path, duration, `*`, instants=None, samples=None)

The `an.timing` timeline of `path` over `duration` seconds.

Four channels (`RECT_PROPERTIES` on [`VIEW`](#burns.an_engine.VIEW)) of linear keyframes, in the
[`view_space()`](#burns.an_engine.view_space), sampled from `path.evaluate` (the path’s easing is in the values). Where:

- `instants`: exactly these times (plus 0 and `duration`): pass every instant that will be
  asked (`requests()`, shutter samples included) and each is exact;
- `samples`: that many evenly spaced instants, exact at them and linear between;
- neither: `DFLT_SAMPLES` evenly spaced.

### burns.an_engine.rect_from_state(state)

The crop rectangle of an evaluated state; a property the state lacks is the whole image’s.

* **Return type:**
  [`Rect`](burns.rect.html.md#burns.rect.Rect)

### burns.an_engine.view_space()

The property space of the crop rectangle: four plain numbers (fractions of the image).

Registered under [`VIEW_SPACE`](#burns.an_engine.VIEW_SPACE) (owner `burns`) and carried by the timeline and the
session, so the core interpolates `w` and `h` as it does `x` and `y`; without it
the kernel’s default space holds an undeclared property until the next key.
