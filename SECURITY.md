# Security status · 27 December 2026

**Local research preview.** This software is unsuitable for a
public service. Use only trusted files and archives on a trusted machine.
Do not forward ports, expose the launcher, post tokens or upload private
samples. No remote runtime was contacted to test these issues.

## Release scope and operating limits

| Context | Decision and controls |
|---|---|
| Source-only review | The tree contains code, manifests and tests. No runtimes, wheels, model files or data are bundled. Reading the source does not invoke the decoders. Installing dependencies or running the examples changes the exposure. |
| Trusted local demonstration | Prefer the language-only demo. Use the isolated 10F runtime on loopback with personal, known-origin media. Accept only expected archives with an independently obtained checksum. Integrity checks cannot make hostile media safe. |
| Untrusted media | Unsupported. Do not open third-party inputs, previews or returns. Future support needs separately patched, sandboxed parsers with no network or credentials and strict resource limits, including limits on child processes. |
| Hosted deployment | Unsupported. Keep ports private. Local pairing does not provide tenant isolation, authenticated TLS, quotas, hardened upload processing or incident response. Review all of these before considering hosting. |

## OpenSSL review for the source preview

On 27 December 2026 the isolated Python 3.14.11 and Node 26.15.1
executables both reported OpenSSL 3.5.10. This falls within the affected
3.5.x range for two low-severity denial-of-service issues in the
[22 December OpenSSL advisory](https://openssl-library.org/news/secadv/20261222.txt).
The [3.5 vulnerability list](https://openssl-library.org/news/vulnerabilities-3.5/)
identifies 3.5.11 as the first fixed 3.5 release for both.

| Issue | Exposure and mitigation |
|---|---|
| CVE-2026-120664 | Certificate path validation can consume excessive CPU if a verification callback continues after errors in RFC 3779 IP address extensions. Reject certificate errors immediately. No such permissive callback was found in the application. |
| CVE-2026-95690 | Reassembly during a DTLS handshake can exhaust memory in a client or server. No DTLS endpoint was found. Ordinary TLS connections do not use this path. Keep DTLS out of the demo. |

The same bulletin excludes OpenSSL 3.5 from CVE-2026-121481. The
source tree contains no OpenSSL binaries. The launcher, static server
and API communicate over loopback HTTP. Reading these files does not
trigger either issue. No direct trigger was identified in the reviewed
demo path. This assessment does not establish patch status for vendor
backports, transitive clients, browser components or separate workers.

Keep demonstrations local and limited to trusted inputs. Do not disable
certificate checks, expose ports or accept third-party uploads. Before
expanding deployment, use supported Python and Node builds containing
the fixes or verify vendor backports. Recheck both linked versions,
update the launcher pins and rerun offline and browser tests in isolation.
Replacing a system DLL alone may leave embedded copies unchanged.
Patched libraries alone do not make this application suitable for hosting.

## Phase 10G focused review

- **Pillow 13.0.0** is in the local lock. [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
  covers ImageMath integer division and modulo through 13.0.0 with no
  patched version listed at review. The API verifies and decodes images
  and reads returned masks. No direct ImageMath path was found. Keep it
  out of prompt handling. Retest a future fixed wheel before repinning.
- **FFprobe and OpenCV** are distinct. The API pipes MOV/MP4 to FFprobe,
  disables external references, limits individual allocations and uses
  a ten-second timeout. It requires one H.264 video stream after probing.
  Parsing begins before that decision. OpenCV VideoCapture decodes frames
  separately. These controls do not isolate native code.
  The local FFprobe reports libavcodec 63.20.100 at afead44165.
  Selected [upstream fixes](https://ffmpeg.org/security.html) are ancestors
  of that reported revision, including the three MagicYUV fixes for
  CVE-2026-8461 and the AV1 fix for CVE-2026-30997.
  This is a partial source comparison. Binary provenance, remaining
  patches and the OpenCV 5.1.0.95 avcodec/avformat 63.1.102 build remain
  unverified. Recheck both build inventories and patch histories separately.
- **Optional GPU worker** versions are historical observations only.
  PyTorch 2.11.0+cu130 falls in the [JIT advisory](https://github.com/advisories/GHSA-rrmf-rvhw-rf47)
  range through 2.12.1. Transformers 5.20.2 falls in the
  [serve advisory](https://github.com/advisories/GHSA-p9cj-vqc4-6qf6)
  range below 5.25.0. Neither is a dependency of the local CPU lock.
  No direct scripting of user code or Transformers serving route was
  found in the adapters. Avoid untrusted models and code, keep serve
  disabled and verify exact processor revisions. Before any new worker
  deployment, test a separate patched stack with compatible TorchVision
  and CUDA and rerun all four integration paths. Do not assume historical
  model outputs reproduce on a new stack.

## Phase 10F isolated Windows profile

Use **Launch SceneSeek 10F.cmd** on a trusted, provisioned host.
The official [Python 3.14.11](https://www.python.org/downloads/release/python-31411/)
and [Node 26.15.1 LTS](https://nodejs.org/en/blog/release/v26.15.1)
archives matched their upstream SHA-256 values. Both executables passed
Windows signature verification. Both reported OpenSSL 3.5.10. The new
launcher checks exact Python and Node versions and the installed versions
in the [wheel lock](backend/requirements-10f.txt). Installation checks
hashes. Startup does not attest the installed file contents.

Of 21 exact PyPI release records checked, only [Pillow 13.0.0](https://pypi.org/pypi/pillow/13.0.0/json)
returned an advisory, GHSA-rr9w-vmjp-9cg9. No direct ImageMath use was
found in project Python source. Keep expressions out of ImageMath and
recheck the next patch. AnyIO 4.16.0 and Certifi 2026.11.20 exceed the
listed fixes. The legacy installation still carries the findings below.

Unresolved scope includes native libraries, bundled npm tooling, external
FFprobe revision afead44165 and OpenCV's separate avcodec 63.1.102.
The private worker remains frozen and outside this CPU migration.
Neither wheel metadata nor passing fixture tests clear native codecs.
Keep untrusted media out. Use the [setup guide](docs/launcher.md).

## Legacy and separate worker findings

- [Python 3.10](https://devguide.python.org/versions/) reached end of life
  on 1 October 2026. The original launcher checks for system 3.10 and the reviewed
  machine runs 3.10.0. Its [OpenSSL 1.1.1](https://openssl-library.org/post/2023-09-11-eol-111/)
  line is also past public support. Loopback app traffic uses HTTP.
- The direct [Pillow 12.2.0 release record](https://pypi.org/pypi/pillow/12.2.0/json)
  contains multiple advisories. Examples involving supported media include
  [PNG EXIF processing](https://github.com/advisories/GHSA-g4qv-2jxx-769h)
  and [APNG disposal](https://github.com/advisories/GHSA-5xm2-6676-qcp9).
  File type and pixel caps reduce exposure but do not establish safety.
  Those entries list 13.0.0, which [requires Python 3.11+](https://pypi.org/project/pillow/13.0.0/).
  A separate [ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
  had no listed patch in the reviewed snapshot. The application does
  not intentionally invoke ImageMath. Review individual code paths.
- API transitive AnyIO 4.13.0 falls below the 4.14.2 fixes for
  [TLS host handling](https://github.com/advisories/GHSA-82r6-8w77-94w6)
  and [process pool availability](https://github.com/advisories/GHSA-5p39-cfhj-2xmp).
  The local API uses threads and a separate subprocess interface rather
  than those network client and process pool features.
- [Certifi 2026.5.20](https://github.com/advisories/GHSA-6q48-6c7w-9gw2)
  in the HTTPX test dependency set precedes the 2026.10.18 trust-store
  fix. In-process tests do not rely on external TLS.
- Node 26.3.1 predates [July](https://nodejs.org/en/blog/vulnerability/july-2026-security-releases),
  [October](https://nodejs.org/en/blog/vulnerability/october-2026-security-releases)
  and [December](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases)
  security updates. The local static server does not implement HTTP/2
  or a forwarding proxy. A major-version check cannot enforce patch status.
- Optional worker records match the affected base versions of
  [Transformers serve](https://github.com/advisories/GHSA-p9cj-vqc4-6qf6)
  and [PyTorch JIT](https://github.com/advisories/GHSA-rrmf-rvhw-rf47).
  The listed fixes are 5.25.0 and 2.13.0 respectively. The adapters
  do not launch Transformers serve or directly call torch.jit.script.
  Confirm native build coverage and dependencies before remote use.
- [FFmpeg advisories](https://ffmpeg.org/security.html) must be mapped
  to the specific snapshot and separately to any wheel-provided codecs.
  Neither the date nor a package scan certifies third-party binaries.

Package-version matches do not prove exploitability. The review did not
probe a running system for vulnerabilities. No-install verification
does not resolve the findings. Recheck upstream databases and supported
versions at release time.

## Before distribution

Review residual risks, repeat the advisory checks and validate video
tools on the intended machine. Independently review optional workers
and processor revisions before authorizing a new profile.
Keep external service credentials out of the environment. A local process
or extension can observe local traffic. Batch history stores limited
metadata and hashes. Downloads remain on disk after shutdown.

Use a private, owner-approved reporting channel for any future findings.
Do not include secrets, personal paths, research data or reproduction
archives in a public issue.
