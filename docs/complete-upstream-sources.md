# Complete upstream source copies

The full upstream projects are pinned Git submodules so a developer can recover the original sources without renaming or stripping attribution. The Windows preview owner also has full detached source checkouts of these exact revisions under `third_party/`. No upstream app or provider is started simply by checking out source.

| Source | Pinned commit | License |
|---|---|---|
| [Freefall](https://github.com/walidboulanouar/freefall) | `88520b21c6afdb85ad616d3486ca6cf988a40eeb` | MIT |
| [Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI) | `55dc2d8a90f77de130bd0c3795feb5be257e2fbd` | MIT |
| [OpenWhispr](https://github.com/OpenWhispr/openwhispr) | `58b4c8a60e56e3e1340295bcd886e287a84ec62c` | MIT |
| [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) | `16dd16280151e7a6ce630aeac504bff9eb73a06f` | Apache-2.0 (LICENSE and NOTICE retained) |

To retrieve the full pinned source: `git submodule update --init third_party/freefall third_party/open-generative-ai third_party/openwhispr third_party/openultron`. Each upstream LICENSE remains in its own checkout; FRIDAY's adapted feature notices remain in docs/third-party. Large LFS binaries/models are not installed. Each project has its own runtime/dependency and model requirements, so do not merge their incompatible environments into FRIDAY's backend.

Actual upstream app integration and provider calls require separate configuration and testing. The source checkouts are not proof that every upstream feature works inside FRIDAY.

OpenUltron is a local-first voice assistant and agent framework derived from Stanford OpenJarvis; upstream voice identity, wake word, Android, Pilot and provider routes are not automatically activated by the checkout. Its original Apache-2.0 LICENSE and NOTICE remain in the complete upstream source. The Windows owner preview has all 2,440 tracked source files at the pinned commit. No OpenUltron setup script, dependencies, model, credentials, microphone or remote provider has been run or enabled.
