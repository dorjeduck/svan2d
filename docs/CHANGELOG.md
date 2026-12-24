# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.0-alpha] - 2026-12-24

### Added
- `Interpolatable` in `svan2d.core`: a value type of your own derives from it and says in `blend` how two of its kind blend between keystates; different kinds switch halfway
- `RenderSession`: keeps what is reused between frames; `to_svg` and `to_drawing` accept one
- Skia draws linear and radial gradients, and follows a group's `transform_origin`, `scale_x` and `scale_y`
- `default_transition` takes `exact_rotation` and `covers_boundaries`
- Builder calls also work after an element has been rendered
- `py.typed`: type checkers use svan2d's own annotations
- `PerforatedSquareState` can be imported like the other perforated shapes
- `StateTransition` and `StateListTransition` in `svan2d.transition`: the way between two states or two lists of states, prepared once and asked for every frame
- Hole shapes of your own: a class that derives from `Shape` and says in `_generate_outline` what it looks like
- Renderers can name the state they draw, `Renderer[MyState]` and `SkiaRenderer[MyState]`, so that type checkers know it; without it they work as before

### Changed
- Shapes in lists, clips and masks are matched and lined up once per transition instead of in every frame, and the search for the best fit stops early: morphs of collections and words render many times faster
- Shapes in lists, clips and masks morph as shapes alone do: the fill fades when an open shape closes, clips and masks stay, and holes are matched as configured
- Holes are lined up with the configured `morphing.vertex_alignment_norm`, like outlines; they always used `l1`
- Updated documentation to reflect current builder API
- Two keystates of an element at the same time raise a `ValueError`; use the dual-state form instead
- Frame, video and GIF exports raise an error instead of leaving frames out: for a frame that fails, a frame format they don't write, a `time_range` without frames
- A PDF without a size is as large as the scene, at 96 units per inch; it had one inch per unit, and Playwright wrote none
- An unknown converter raises a `ValueError` instead of falling back to CairoSVG
- Adding something that is neither an element nor a scene raises a `TypeError`
- `hold`, `fade_inout`, `bounce` and `crossfade` come from `svan2d.transition.segment`, with other parameters (`hold_duration`, `center_t`, `t_start`, `t_end`)
- States appearing in or vanishing from a list fade by their opacity alone: half visible halfway, not a quarter
- A state without a renderer of its own is drawn by that of its nearest parent class
- Skia reports a state that has only an SVG renderer of its own, instead of drawing it as its parent class
- The center of an `Iris` transition is in scene units
- A boolean that changes between two keystates switches halfway, as documented, instead of right after the start (to true) or at the very end (to false)
- A gradient, pattern or filter that goes to `None` switches off halfway, as it switches on halfway when coming from `None`; it used to stay until the end
- Gradients, patterns and filters of your own implement `blend`, for two of their kind, instead of `interpolate`
- An unknown `morphing.vertex_loop_mapper` raises a `ValueError` instead of becoming `greedy`; `discrete`, which never had a mapper, is no longer listed

### Removed
- `rotation_target` and the rotations in `AlignmentContext`: a vertex aligner compares the outlines without the rotation of the shapes
- `TypeInterpolators`
- `StateListInterpolator` and `InterpolationEngine.create_eased_state`: `StateListTransition` and `StateTransition` take their place
- The `vertex_buffer` parameter of the interpolation: it saved no time
- `PathResolver`, and `MutablePoint2D` with its pool (`MutablePoint2DPool`, `get_pooled_point`, `reset_point_pool`): svan2d itself used neither
- `velement/segments.py`
- `num_vertices` field of `PointState`
- 14 settings that nothing read (`export.*`, state `x` and `y`, most visual defaults, `balance_clusters`, the servers' `log_level`)
- The settings `state.scale`, `opacity`, `rotation`, `skew_x` and `skew_y`: they only counted for a state given `None`, which now stands for the built-in default

### Fixed
- A shape that turns while it becomes another one keeps its size; it shrank on the way, in a list by 180° to nothing
- A shape with holes in a list can become one without; it raised a `TypeError`
- `LineState.from_endpoints` with a color but no width draws a line 1 wide; it raised a `TypeError`
- Type checkers know the states: the decorators `renderer` and `skia_renderer` hid what they are
- A frame depends only on the scene and the time, not on the frames rendered before it
- Builder calls keep `frame_fn` and every transition setting
- Patterns fill their tile, and perforated shapes no longer crash at rest
- The automatic camera follows group transforms and group time
- Skewed groups lean as single elements do
- PDF pages have exactly the size asked for, not rounded to whole inches; given one side, Playwright writes them too
- The Playwright server set in the configuration is used
- `ConverterType.IMAGEMAGICK` uses ImageMagick; it was CairoSVG
- `morphing.vertex_loop_mapper = "hungarian"` uses the Hungarian mapper

## [0.5.0-alpha] - 2026-01-23

### Added
- Rounded corners for `RectangleState` and `SquareState` via `corner_radius` parameter
- `VertexRectangle` now supports `corner_radius` for morphing rounded shapes

### Added
- VScene and VSceneExporter tests
- Path module tests (parser, svg_path)
- Converter tests with mocking
- Server, CLI, and font module tests
- Completed `transition_and_keystates.md` documentation

### Changed
- Improved test coverage for core modules (color, point2d, scalar_functions)
- Pylance-compliance improvements
- Synchronized version numbers across project files

### Fixed
- Bare except clauses in `config.py` and `flubber_morpher.py`

## [0.4.2] - 2026-01-11

### Added
- Z-index support for element layering

## [0.4.0] - 2025-12-17

### Added
- State collections (`StateCollectionState`)

## [0.3.0] - 2025-12-16

### Added
- Builder pattern for VElement construction
- Segment functions for common animation patterns

### Changed
- Complete API refactoring

## [0.2.0] - 2025-12-11

### Changed
- States now use `Point2D` for position fields

## [0.1.0] - 2025-12-08

### Added
- Initial release
