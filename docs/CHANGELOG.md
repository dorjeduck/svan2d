# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `frame_fn` on an element with keystates: the function gets the state the keystates give at each time and adds what has to be computed. The element exists where its keystates do
- Physics, `svan2d.physics`: a `World` simulates how elements fall, bounce and push each other between two of their keystates, and records it before rendering. Needs `pymunk`: `pip install "svan2d[physics]"`. See `docs/PHYSICS.md`
- `text_box` in `svan2d.font`: the box around the letters of a line of text
- `last_keystate` and `has_own_clock` on elements and groups: their last keystate, and whether they have an easing of their own

### Changed
- An element with keystates and a `frame_fn` with a `base_state` raises a `ValueError`; the keystates were ignored

## [0.8.0-alpha] - 2026-12-24

### Added
- Skia backend, `ConverterType.SKIA`: draws a scene directly, without SVG in between, and needs `skia-python`. It draws clips, masks, the camera, composites, sequences, pause overlays, gradients, `GlowFilter` and emoji, and streams MP4 frames straight into ffmpeg. What it cannot draw it reports before the first frame
- WebP (`to_webp`, `webp_quality`) and JPEG (`jpg_quality`) export, with the Skia converter
- `time_range` for `to_mp4`, `to_gif`, `to_html` and `to_frames`: renders a part of the film as it is in the whole
- `VScene.add_pauses`: several pauses at once, in units of your own
- `VScene.camera_framing`: the camera state that shows a given region
- `VElement.element_easing`: an element on a clock of its own, as `group_easing` gives a group
- `cubic_bezier`: an easing from a Bézier curve, as in CSS
- Letter spacing in em: `Em(0.04)` or `"0.04em"`
- `State.interpolate_field`: a state can blend a field itself
- `text_width` in `svan2d.font`: how wide a line of text will be
- `spiral_equidistant` layout
- `y_up` for states whose own geometry has y pointing up
- `stroke_dasharray` for `CircleState`, `stroke_gradients` for `PathBandState`, `text` for `PathAndTextVariantsState`
- `Interpolatable` in `svan2d.core`: a value type of your own derives from it and says in `blend` how two of its kind blend between keystates; different kinds switch halfway
- `RenderSession`: keeps what is reused between frames; `to_svg` and `to_drawing` accept one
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
- The variant of a `PathVariantsState` or `PathAndTextVariantsState` is a field of the state; the renderers take none
- MP4s are encoded in TV range with BT.709 labels, so players show the brightness of the frames
- `gaussian_smooth` raises a `ValueError` for fewer than two samples
- `fonttools` is a regular dependency
- Two keystates of an element at the same time raise a `ValueError`; use the dual-state form instead
- Frame, video and GIF exports raise an error instead of leaving frames out: for a frame that fails, a frame format they don't write, a `time_range` without frames
- A PDF without a size is as large as the scene, at 96 units per inch; it had one inch per unit, and Playwright wrote none
- An unknown converter raises a `ValueError` instead of falling back to CairoSVG
- Adding something that is neither an element nor a scene raises a `TypeError`
- `hold`, `fade_inout`, `bounce` and `crossfade` come from `svan2d.transition.segment`, with other parameters (`hold_duration`, `center_t`, `t_start`, `t_end`)
- States appearing in or vanishing from a list fade by their opacity alone: half visible halfway, not a quarter
- A state without a renderer of its own is drawn by that of its nearest parent class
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
- Arcs bend to the right side, and arcs of 360° or more are drawn
- `in_elastic` and `out_elastic` oscillate as they should, without a jump at the end or the start
- The clip and mask of an element or a group are applied; they were ignored
- The clip and mask of a scene scale with the output, and survive in composites and transitions
- A dashed line stays dashed while it turns
- Texts on circles or paths of the same kind no longer share one path; `CircleTextState` follows its rotation
- An image's opacity counts once, not twice
- `RANDOM_CROP` no longer stretches the image on quarter turns
- A group with only `group_easing` works
- Pause overlays are drawn at the output scale
- A sequence fills an output of another aspect, as a scene does
- `path_points` leaves the list it is given alone, and `circular_midpoint` of 350° and 10° is 0, not 360
- A scene without a background no longer draws an empty rectangle
- The Playwright server starts its browser again when it has died
- `from svan2d.primitive import *` works
- A built wheel contains all of svan2d; it had only the top-level `__init__.py`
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

## [0.7.0-alpha] - 2026-05-13

### Added
- `frame_fn`: an element whose state comes from a function of a base state and the time
- `VScene.add_pause`, with an optional overlay
- `StaggerSchedule` and `WeightedSchedule`: start and end times for a series of elements
- `.transition()` takes an easing for all fields (`easing`), `interpolation_dict`, `state_interpolation`, `exact_rotation` and `covers_boundaries`
- resvg converters (`ConverterType.RESVG` and `RESVG_HTTP`) and a resvg server
- `PathBandState`: a line whose segments have their own color, width and opacity
- `draw_progress` for `LineState` and `PathState`, `draw_commands` for `PathState`: draw only a part
- `GlowFilter`, and a filter region for `GaussianBlurFilter` and `DropShadowFilter`
- `non_scaling_stroke`: a stroke that keeps its width when scaled
- `VScene(reverse=True)` and `VScene.set_motion_speeds`
- `gaussian_smooth`, `gaussian_smooth_2d`, `catmull_rom_2d`, `densify_catmull_rom` and `log_lerp` in `svan2d.core`
- Text measuring in `FontGlyphs`: `measure_char_widths`, `measure_text_width`, `centered_char_x_positions`
- States, renderers, effects and easings can be imported from `svan2d` itself

### Changed
- The y of a position points up; it pointed down
- `svan2d.component` is now `svan2d.primitive`
- `curve_dict` is now `interpolation_dict`, which takes functions for any field
- Layouts take `counter_clockwise` instead of `clockwise`
- `Pillow` is a regular dependency

## [0.6.0-alpha] - 2026-02-07

### Added
- `VSceneSequence`: scenes one after the other, with the transitions `Fade`, `Wipe`, `Slide`, `Zoom` and `Iris`
- `VSceneComposite`: scenes beside or below each other
- Dual-state keystates: `.keystate([incoming, outgoing], at=...)` switches at once, `render_index` says which one is shown
- `TextPathState`
- `FontGlyphs.get_letters`, one state per letter, and a glyph cache
- `ExplicitMapper`: says which shapes belong together
- `parallel_workers` for `to_frames` and `to_mp4`
- `Rounding` for `NumberState`, `text_rendering` for texts

### Changed
- `skip_render_at` of keystates is replaced by `render_index=None`

### Removed
- `text_align` of `TextState`, `NumberState` and `PathTextState`: use `text_anchor`
- `Color.with_opacity` and `Color.with_alpha`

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
