# SceneSeek AI · Vision Studio

**Which cup is left of the book?** SceneSeek separates the object you want
from the object you use as a reference. You can inspect the language step
in English, Urdu and Roman Urdu on a Windows CPU.

[Windows setup](docs/launcher.md) · [Security and dependency status](SECURITY.md) · [Third-party notices](THIRD_PARTY.md)

> **Source preview for trusted local demonstrations.** The
> isolated Windows runtime has residual security risks. The legacy runtime
> is end of life. Use only trusted examples in an isolated local
> development environment. Do not expose these services to a network.

## Try the language demonstration

On a provisioned Windows checkout, double-click **Launch SceneSeek 10F.cmd**.
Wait for the browser, select
**Connect API**, and type the temporary eight-digit code shown in the launcher.
**Local API · No worker** is expected.

Open **Guided demo → Language → Normalize example**. Switch the language
and repeat. For these examples, the parser returns the target *cup*, relation
*left of* and reference *book*.

| Language | Expression |
|---|---|
| English | cup left of book |
| Urdu | کتاب کے بائیں طرف کپ |
| Roman Urdu | kitab ke baen cup |

The cup-and-book illustration is an interface drawing. The examples check
specific grammar rules and say nothing about general translation accuracy.

## From an expression to a mask

```mermaid
flowchart TD
  A["Expression + language"] --> B["Local grammar"]
  B --> C["Prompt, object roles or clarification"]
  C -. "optional separate worker" .-> D["Grounding DINO / OWLv2"]
  D --> E["Candidate boxes"]
  E --> F["spatial-1 pair ranking"]
  F --> G["Clarify or abstain"]
  F --> H["Selected target box"]
  H --> I["SAM 2.1 mask or short track"]
```

- **Language.** The bounded grammar preserves the original expression
  and parses attributes, quantities and a single supported relation.
- **Spatial reasoning.** The engine ranks target and reference candidates
  using normalized geometry and model matches. It handles left, right,
  above, below and near. Missing candidates limit what it can select.
- **Vision adapters.** The project uses pretrained models. A selection
  can prompt SAM 2.1 on an image or initialize a single tracked object.
- **Evidence.** The viewer distinguishes an authenticated archive import
  from a historical visual preview. Matching scores, pair ranks and predicted
  mask quality are different signals. None measures independent accuracy.

## What this source subset includes

The Windows launcher, loopback API, React workspace, inference adapters,
software tests and private batch validation code are included. The launcher
does not configure a GPU worker. Local model-dependent requests can return
worker unavailable. No model weights, GPU notebook, credentials, datasets,
result archives or review records are supplied.

**GPU batch** is for a separately authorized manual workflow. Importing
a past v2 result requires the original request, matching return and a trusted
checksum obtained separately. Without them, use the language demonstration.
**Open visual** only previews a file. Neither path certifies scientific
correctness. The public subset cannot reproduce the private GPU experiments.

See [setup and verification](docs/launcher.md) for the exact local test
commands. Save temporary downloads and choose **Stop and close** when done.
Independent human review and formal quantitative evaluation remain paused.
Historical Grounding DINO and OWLv2 model and processor revisions are
unresolved. Current upstream heads cannot establish the historical versions.
The [third-party notices](THIRD_PARTY.md) document the available evidence.

## License scope

The owner selected the [MIT License](LICENSE) for the original application
source and accompanying documentation. Retain the copyright and permission
notice in copies or substantial portions. Third-party packages, checkpoints,
tokenizers and data remain subject to their own terms.
