# Steam Frame VR Performance & Tuning Notes

Measured telemetry and configuration findings for **XI: Forever Offline** running natively on Valve Steam Frame using `xi-on-anything` (`host64`, Vulkan + OpenXR).

## Test Environment

- **Device**: Valve Steam Frame (ARM64 SteamOS, Snapdragon 8 Gen 3 / Adreno 750, Mesa Turnip 27.0.0-devel / Vulkan 1.4.363)
- **Runtime**: Native ARM64 `host64 --vr` (OpenXR + Vulkan, zero Wine/Proton/FEX overhead)
- **Eye Resolution**: `2176x2176` per eye (`scale = 1.25`)
- **UI Panel**: Curved OpenXR cylinder layer (`1920x1080` or `2560x1080`, Porter-Duff Over alpha transparency)

## Active Vulkan + OpenXR Optimizations (Phases 1-4)

- **Phase 1 (`XR_KHR_visibility_mask`)**: Per-eye hidden-area mesh (`e0=39/39 e1=39/39`) writes `z=0.0` right after eye depth clear, skipping lens-occluded corners in Early-Z and TAA/RCAS.
- **Phase 2 (Eye-Tracked VRS)**: `VK_KHR_fragment_shading_rate` (`8x8` tiles, `272x272` `R8_UINT` per eye) centered on live `XR_EXT_eye_gaze_interaction` gaze UV with optical-center fallback (`vrs=0..3`, default `2`).
- **Phase 3A (Foveated TAA + RCAS Fast-Path)**: Attaches the per-eye VRS shading-rate map to `pipe_taa` (and `pipe_taa_direct` when no overlay is present), gated by `vr_foveated_taa`. Hidden-corner fast-path in `VR_RCAS_FS_GLSL` skips neighbor taps when `max(e.rgb) <= 1e-5`.
- **Phase 3B (`XR_FB_display_refresh_rate`)**: Runtime refresh rate enumeration and live switching via `/vr -> AA & Rendering`.
- **Phase 4A (Eye-Pass Consolidation)**: Queues `world_draw()` into the unified `e1_ops` batch alongside `chars_draw()` and `draw3d()`, pre-transitioning all textures before opening either eye pass (`e=6 -> e=2`, eliminating 4 full-res GMEM unresolve/resolve cycles per frame).
- **Phase 4B (Per-Eye Frustum Culling)**: Conservative 6-plane Gribb-Hartmann AABB cull in `world_draw()` (`+0.5` margin, skips unknown-extent items), live toggle `vr_frustum_cull`.
- **Phase 4C (Single-Pass Multiview RCAS)**: `VK_KHR_multiview` (`viewMask = 0x3`) composites both eyes and per-eye overlays to the stereo OpenXR swapchain array in one pass (`rmv=1`).

## Live Telemetry Progression (from `ashita.log` at `2176x2176`, 90 Hz)

| Stage | GPU Frame (`gpu`) | Scene (`sc` / `w`) | TAA (`ta`) | RCAS (`rc`) | Eye Passes (`e`) | Period (Hz) | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Phase 1 + 2 (vismask + VRS) | `8.22 - 9.77 ms` | `3.33 - 4.79 ms` | `3.63 - 4.01 ms` | `~1.1 ms` | `6` | `11.11 ms` (90 Hz) | First big drop on `sc=` vs un-foveated baseline (`6.3 - 7.4 ms`). |
| Phase 3 (VRS on TAA) | `8.06 - 13.17 ms` | `4.18 - 9.46 ms` | `2.08 - 3.17 ms` | `0.96 - 1.45 ms` | `6` | `11.11 / 22.22 ms` | Heavy views spiked `w=8.45-8.91 ms` due to `e=6` GMEM cycles. |
| **Phase 4 (`e=2` + cull + MV RCAS)** | **`7.41 - 10.10 ms`** | **`4.98 - 6.49 ms`** | **`1.01 - 2.75 ms`** | **`0.10 - 1.68 ms`** | **`2`** | **`11.11 ms` (90 Hz)** | **Locked 90 Hz across `wf=60..7537` (`e1f=1`, `wcull=1-5%`, `rmv=1`).** |

Sample Phase 4 `vr: pace` lines:
- `wf=180`: `gpu=8.36(sc=6.07(w=6.07)+ta=1.26+rc=1.02) period=11.11 passes=8(e=2) e1f=1 vrs=3 gz=1 vm=1 ftaa=1 wcull=1% rmv=1 hz=90`
- `wf=360`: `gpu=8.84(sc=4.98(w=4.92)+ta=2.75+rc=1.11) period=11.11 passes=8(e=2) e1f=1 vrs=3 gz=1 vm=1 ftaa=1 wcull=3% rmv=1 hz=90`
- `wf=7018`: `gpu=7.41(sc=6.31(w=6.23)+ta=1.01+rc=0.10) period=11.11 passes=11(e=2) e1f=1 taa=2 vrs=3 gz=1 vm=1 ftaa=1 wcull=4% rmv=1 hz=90`
- `wf=7537`: `gpu=8.75(sc=5.62(w=5.54)+ta=1.91+rc=1.23) period=11.11 passes=8(e=2) e1f=1 taa=1 vrs=3 gz=1 vm=1 ftaa=1 wcull=5% rmv=1 hz=90`

## Key Turnip / Adreno 750 Constraints

- `layeredShadingRateAttachments` is `false` on Turnip, so per-eye `VK_KHR_fragment_shading_rate` requires separate per-eye passes for world/TAA (while multiview works cleanly on RCAS Pass 2).
- Keep `STORAGE_BIT` and `TRANSFER_DST_BIT` off `hist[0..1]` and `eye_motion` so Adreno UBWC compression stays enabled.
- Use `highp` (FP32) for TAA YCoCg/variance/AABB/blend math to avoid FP16 `sigma` collapse.
- Porter-Duff Over alpha blending (`srcAlpha=ONE, dstAlpha=ONE_MINUS_SRC_ALPHA`) is required on `ui_rt` and `eye_overlay_rt[0..1]` for transparent chat/fade animations.
