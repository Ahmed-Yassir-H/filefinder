# Code signing policy

A signature lets Windows show who published a program, and that nobody has changed it since.

**Status:** FileFinder's installers are not signed yet. The project is preparing an application to the SignPath Foundation. If it is accepted, this will apply to the Windows installer:

> Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

Windows would then show "SignPath Foundation" as the publisher. The Mac version will stay unsigned.

## Who does what

| Role | Person |
|---|---|
| Author | [Ahmed-Yassir-H](https://github.com/Ahmed-Yassir-H) |
| Reviewer of changes proposed by others | [Ahmed-Yassir-H](https://github.com/Ahmed-Yassir-H) |
| Approver of each signed release | [Ahmed-Yassir-H](https://github.com/Ahmed-Yassir-H) |

Only a person can approve a signed release.

## How a release is made

1. GitHub Actions builds the installer from a version tag, using only the code in this repository and packages with fixed versions. The recipe is [installers.yml](../.github/workflows/installers.yml).
2. The finished program is tested again before the installer is made.
3. The result is saved as a draft. The approver checks it before anything is signed or published.

Only FileFinder's own program and installer would be signed. Parts made by other projects are included as they are, and their licences are in `THIRD_PARTY_NOTICES.txt`.

## Privacy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

FileFinder has no accounts and no usage reports. It uses these parts made by others:

- **ONNX Runtime** runs the search model. It can report usage to Microsoft, so FileFinder blocks that before loading it.
- **Microsoft Edge WebView2** draws the window on Windows. It is a separate Microsoft program that updates itself and follows [Microsoft's privacy statement](https://privacy.microsoft.com/privacystatement).
- **Ollama** is optional and writes the AI answers. FileFinder only talks to it on the same computer. It is a separate program with its own [privacy policy](https://ollama.com/privacy).

## Removing FileFinder

On Windows, use **Settings → Apps**. On a Mac, move FileFinder to the Bin. **Delete all app data**, inside the app, erases the search index first.

## Reporting a problem

Please [report it privately](https://github.com/Ahmed-Yassir-H/filefinder/security/advisories/new).
