# Third-party notices and dependency inventory

Reviewed 27 December 2026. This source subset calls external packages.
It does not redistribute installed packages, checkpoint or tokenizer
files, runtime binaries, model outputs or data. The labels below describe
upstream components. The [MIT notice](LICENSE) applies to original SceneSeek
source and accompanying documentation only. It grants no rights in third-party
models, processors, runtimes, data or package code. Preserve applicable
copyright notices and terms independently.

## Model and processor provenance

| Adapter | Exact upstream tree inspected | Metadata and scope |
|---|---|---|
| Grounding DINO Tiny | [IDEA-Research/grounding-dino-tiny at a2bb814](https://huggingface.co/IDEA-Research/grounding-dino-tiny/tree/a2bb814dd30d776dcf7e30523b00659f4f141c71) | Apache-2.0 card. GroundingDinoProcessor, GroundingDinoImageProcessor and BertTokenizer. Observed upstream head only. |
| OWLv2 B/16 ensemble | [google/owlv2-base-patch16-ensemble at cfd3195](https://huggingface.co/google/owlv2-base-patch16-ensemble/tree/cfd3195ba4ea9592eec887ded089f4c08eff231d) | Apache-2.0 card. Owlv2Processor, Owlv2ImageProcessor and CLIPTokenizer. Configured tokenizer limit 16. Observed upstream head only. |
| SAM 2.1 Hiera Tiny | [facebook/sam2.1-hiera-tiny at de431c4](https://huggingface.co/facebook/sam2.1-hiera-tiny/tree/de431c4043854a71d8101e17995dfe596bf101a5) | Apache-2.0 card. Image and video adapters both pass this fixed revision to their model and processor. |

The detector adapters request a model ID without a revision for both
AutoProcessor and the model. The two inspected heads are **not** verified
historical resolutions. Record actual Hub commits, separate processor and
tokenizer assets, and hashes before any repeatability claim. The SAM tree
declares sam2_video and Sam2VideoProcessor. The image path explicitly
requests Sam2Model and Sam2Processor from that same tree. Configuration
inspection does not certify compatibility on a new runtime.

None of the three inspected Hub file lists included a standalone LICENSE
or NOTICE. The attribution basis is the model cards and the upstream
projects. No weights were downloaded or hashed. Confirm the provenance
of converted files, inherited tokenizer vocabulary, merges, processors
and any extra terms before repackaging.

- [IDEA Research Grounding DINO](https://github.com/IDEA-Research/GroundingDINO/blob/main/LICENSE)
  supplies the Apache-2.0 code license. The [checkpoint card](https://huggingface.co/IDEA-Research/grounding-dino-tiny/blob/a2bb814dd30d776dcf7e30523b00659f4f141c71/README.md)
  is separate evidence for the hosted model.
- [Google Research Scenic OWL project](https://github.com/google-research/scenic/tree/main/scenic/projects/owl_vit#license)
  states Apache-2.0 for code and checkpoints. See the [Scenic license](https://github.com/google-research/scenic/blob/main/LICENSE).
- [Meta SAM 2](https://github.com/facebookresearch/sam2#license) specifies
  Apache-2.0 for checkpoints. The upstream optional connected-components
  code carries a [separate BSD-3-Clause notice](https://github.com/facebookresearch/sam2/blob/main/LICENSE_cctorch).
  SceneSeek uses Transformers adapters and does not include Meta's demo,
  fonts or that native implementation.

## Windows 10F CPU profile

The [Windows wheel lock](backend/requirements-10f.txt) records all 21
distribution versions and SHA-256 values. Metadata groups for this profile
are MIT (pip, AnyIO, FastAPI, Pydantic, pydantic-core, annotated-doc,
annotated-types, h11 and typing-inspection), BSD-3-Clause (Starlette,
Uvicorn, HTTPX, httpcore, Click and idna), MIT-CMU (Pillow), MPL-2.0
(Certifi), PSF-2.0 (typing_extensions) and Apache-2.0 (OpenTelemetry API
and OpenCV core). Review OpenCV packaging and bundled codecs separately.
NumPy carries multiple terms including BSD-3-Clause, 0BSD and MIT.
Read the actual wheel notices before redistribution.

External tools include [CPython 3.14.11](https://docs.python.org/3.14/license.html),
Tk 9, OpenSSL 3.5.10, [Node 26.15.1](https://github.com/nodejs/node/blob/v26.15.1/LICENSE)
and [npm 11.21.3](https://registry.npmjs.org/npm/11.21.3).
The application npm lock and worker constraints are unchanged.

## Legacy Windows CPU dependency inventory

The following exact versions came from installed distribution metadata,
evaluating default dependency markers on Windows Python 3.10. Links lead
to versioned PyPI records. Only the direct requirements are runtime pins.
The resolved closure is an observation, not a hash-locked installer.

| Package | Version | Role | Upstream terms |
|---|---|---|---|
| [annotated-doc](https://pypi.org/project/annotated-doc/0.0.4/) | 0.0.4 | API transitive | MIT |
| [annotated-types](https://pypi.org/project/annotated-types/0.7.0/) | 0.7.0 | API transitive | MIT |
| [anyio](https://pypi.org/project/anyio/4.13.0/) | 4.13.0 | API transitive | MIT |
| [certifi](https://pypi.org/project/certifi/2026.5.20/) | 2026.5.20 | Test transitive | MPL-2.0 |
| [click](https://pypi.org/project/click/8.4.1/) | 8.4.1 | API transitive | BSD-3-Clause |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | API transitive | BSD-3-Clause |
| [exceptiongroup](https://pypi.org/project/exceptiongroup/1.3.1/) | 1.3.1 | API transitive | MIT |
| [fastapi](https://pypi.org/project/fastapi/0.139.0/) | 0.139.0 | Direct API | MIT |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | API transitive | MIT |
| [httpcore](https://pypi.org/project/httpcore/1.0.9/) | 1.0.9 | Test transitive | BSD-3-Clause |
| [httptools](https://pypi.org/project/httptools/0.8.0/) | 0.8.0 | Observed optional import | MIT |
| [httpx](https://pypi.org/project/httpx/0.28.1/) | 0.28.1 | Test or video | BSD-3-Clause |
| [idna](https://pypi.org/project/idna/3.18/) | 3.18 | API transitive | BSD-3-Clause |
| [numpy](https://pypi.org/project/numpy/2.2.6/) | 2.2.6 | Test or video | BSD-3-Clause and bundled notices |
| [opencv-python](https://pypi.org/project/opencv-python/4.13.0.92/) | 4.13.0.92 | Test or video | MIT wrapper, Apache-2.0 core and bundled notices |
| [pillow](https://pypi.org/project/pillow/12.2.0/) | 12.2.0 | Direct API | MIT-CMU and bundled notices |
| [pydantic](https://pypi.org/project/pydantic/2.13.4/) | 2.13.4 | Direct API | MIT |
| [pydantic-core](https://pypi.org/project/pydantic-core/2.46.4/) | 2.46.4 | API transitive | MIT |
| [sniffio](https://pypi.org/project/sniffio/1.3.1/) | 1.3.1 | Observed optional import | MIT OR Apache-2.0 |
| [starlette](https://pypi.org/project/starlette/1.3.1/) | 1.3.1 | Direct API | BSD-3-Clause |
| [typing-extensions](https://pypi.org/project/typing-extensions/4.15.0/) | 4.15.0 | API transitive | PSF-2.0 |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.2/) | 0.4.2 | API transitive | MIT |
| [uvicorn](https://pypi.org/project/uvicorn/0.49.0/) | 0.49.0 | Direct API | BSD-3-Clause |
| [websockets](https://pypi.org/project/websockets/16.0/) | 16.0 | Observed optional import | BSD-3-Clause |

## Frontend lockfile

| Package | Version | Terms |
|---|---|---|
| [@types/prop-types](https://www.npmjs.com/package/@types/prop-types/v/15.7.15) | 15.7.15 | MIT |
| [@types/react](https://www.npmjs.com/package/@types/react/v/18.3.31) | 18.3.31 | MIT |
| [@types/react-dom](https://www.npmjs.com/package/@types/react-dom/v/18.3.7) | 18.3.7 | MIT |
| [csstype](https://www.npmjs.com/package/csstype/v/3.2.3) | 3.2.3 | MIT |
| [js-tokens](https://www.npmjs.com/package/js-tokens/v/4.0.0) | 4.0.0 | MIT |
| [loose-envify](https://www.npmjs.com/package/loose-envify/v/1.4.0) | 1.4.0 | MIT |
| [react](https://www.npmjs.com/package/react/v/18.3.1) | 18.3.1 | MIT |
| [react-dom](https://www.npmjs.com/package/react-dom/v/18.3.1) | 18.3.1 | MIT |
| [scheduler](https://www.npmjs.com/package/scheduler/v/0.23.2) | 0.23.2 | MIT |
| [typescript](https://www.npmjs.com/package/typescript/v/5.9.3) | 5.9.3 | Apache-2.0 |

All ten npm entries matched installed versions and registry integrity
fields. This compares lock metadata, not the bytes of every installed
file. The local build copies [React and React DOM](https://github.com/facebook/react/blob/v18.3.1/LICENSE)
UMD assets. Include their full MIT notices, including Meta's copyright,
and review embedded components before distributing a build. Preserve
[TypeScript's license](https://github.com/microsoft/TypeScript/blob/v5.9.3/LICENSE.txt)
and accompanying third-party notices if distributing the compiler.

## External tools and optional worker

- Observed system CPython 3.10.0 with OpenSSL 1.1.1l and Tcl 8.6.10.
  See [Python licensing](https://docs.python.org/3.10/license.html).
  Node.js 26.3.1 and npm 11.16.0 are external tools. Review the
  [Node license bundle](https://github.com/nodejs/node/blob/v26.3.1/LICENSE)
  and [npm CLI terms](https://registry.npmjs.org/npm/11.16.0) including
  Artistic-2.0 before bundling either.
- The local FFmpeg and FFprobe build reported revision afead44165,
  GPL and version 3 enabled, with libx264. Treat these executables
  separately from libraries inside OpenCV. Consult [FFmpeg legal notes](https://ffmpeg.org/legal.html)
  and the exact builder's materials before redistribution. Codec and
  patent questions need a jurisdiction-specific review.
- The [OpenCV Python packaging scripts](https://github.com/opencv/opencv-python/blob/4.x/LICENSE.txt)
  are MIT. The wheel metadata identifies Apache 2.0 and ships an additional
  LICENSE-3RD-PARTY file. Check its FFmpeg and codec terms. NumPy's
  installed notice includes OpenBLAS, LAPACK and GCC runtime exceptions.
  Pillow's license bundle covers more than its top-level label.
  httptools includes upstream parser notices. Retain the complete notices
  of the exact wheels if distributing binaries.
- Recorded private worker inventory only, outside the Windows install:
  [PyTorch 2.11.0](https://github.com/pytorch/pytorch/blob/v2.11.0/LICENSE)
  (BSD-3-Clause plus component notices), [torchvision 0.26.0](https://github.com/pytorch/vision/blob/v0.26.0/LICENSE)
  (BSD-3-Clause) and [Transformers 5.20.2](https://github.com/huggingface/transformers/blob/v5.20.2/LICENSE)
  (Apache-2.0). The historical torch builds reported +cu130.
  Public base-version records cannot identify all native dependencies
  in that environment. Review the applicable [CUDA terms](https://docs.nvidia.com/cuda/eula/index.html)
  and provider conditions separately. No remote wheel inventory is asserted.

## Redistribution gates

This is a source-reference inventory, not a complete binary notice bundle.
If the delivery scope changes, obtain exact upstream license texts.

- [MIT](https://opensource.org/license/mit) and [BSD-3-Clause](https://opensource.org/license/bsd-3-clause)
  require retaining applicable notices. Preserve disclaimers and observe
  BSD non-endorsement and binary documentation conditions.
- [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) requires the
  license on redistribution, relevant notices, marking changed files
  and carrying forward applicable NOTICE material. Review patent terms
  and trademark limits.
- For [MPL-2.0](https://www.mozilla.org/en-US/MPL/2.0/) covered material,
  preserve notices and follow covered-source availability rules. Consult
  individual PSF, MIT-CMU and bundled license texts rather than inferring
  terms from a package family.

No model distribution, rights to training data or institutional endorsement
is implied.
