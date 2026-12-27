# Windows setup and reproducibility

This profile is for a trusted Windows 11 x64 account. Review [security](../SECURITY.md)
and [notices](../THIRD_PARTY.md). Provision once. Skip provisioning on the
verified host. Use a disposable copy for builds and tests so the pinned
source tree stays pristine. Do not replace an existing environment.

## Provision a fresh account

Use the full x64 CPython runtime from the [official feed](https://www.python.org/ftp/python/index-windows.json)
and the [Node distribution](https://nodejs.org/dist/v26.15.1/SHASUMS256.txt).
The following PowerShell example assumes new directories, trusted source
and official network access. The pins are for this snapshot only. Recheck
current advisories and publisher signatures before provisioning.

~~~powershell
$ErrorActionPreference = 'Stop'
$d = "$env:LOCALAPPDATA\SceneSeekAI\runtime-10F"
if (Test-Path $d) { throw 'Existing runtime. Stop here.' }
New-Item -ItemType Directory -Path $d | Out-Null
function Expand-VerifiedRuntime($url, $digest, $destination) {
    $zip = Join-Path $d ($url.Split('/')[-1])
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $digest) { throw 'Digest mismatch' }
    Expand-Archive -LiteralPath $zip -DestinationPath $destination
}
Expand-VerifiedRuntime 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.zip' '3cc72b5a42e613a1927f9fcf8c595760164fb488ec86db37bda4d6c6f0e75d6e' "$d\python"
Expand-VerifiedRuntime 'https://nodejs.org/dist/v26.15.1/node-v26.15.1-win-x64.zip' 'd2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e' $d
foreach ($exe in "$d\python\python.exe","$d\node-v26.15.1-win-x64\node.exe") {
    if ((Get-AuthenticodeSignature $exe).Status -ne 'Valid') { throw 'Signature check failed' }
}
& "$d\python\python.exe" -I -m venv "$d\venv"
if ($LASTEXITCODE) { throw 'venv failed' }
$py = "$d\venv\Scripts\python.exe"
$env:PIP_CONFIG_FILE = 'NUL'
& $py -I -m pip --isolated --disable-pip-version-check --no-cache-dir install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r backend/requirements-10f.txt
if ($LASTEXITCODE) { throw 'Installation failed' }
& $py -I -m pip check
if ($LASTEXITCODE) { throw 'Dependency conflict' }
~~~

Use the existing matching frontend dependencies. For a fresh disposable
copy only, prepend the isolated Node directory as below and run
~~~
npm.cmd ci --prefix frontend --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org/
~~~
only with an absent frontend/node_modules directory. The lockfile pins
the ten packages. The migration reused the installed packages. Video checks
also require trusted FFmpeg and FFprobe on PATH. No worker is installed.
Close the provisioning shell when done. No global PATH changes are needed.

## Launch

1. Start **Launch SceneSeek 10F.cmd**.
   The launcher checks ports and dependencies, builds the frontend and
   waits for both loopback services. Leave an existing listener alone.
2. Open [Studio](http://127.0.0.1:5173/) if the browser does not open after
   readiness. Use **Connect API** and type the eight digits in the launcher.
   A pairing code expires after two minutes, one use or five wrong guesses.
   **New code** replaces the code. Refreshing a tab requires pairing again.
3. Select **Guided demo → Language**. No media or remote access is needed.
   A no-worker message is normal. Never enter a code in another site.
4. Use **Stop and close**. Closing the browser alone leaves the services
   running. Disconnecting a tab does not revoke a bearer held elsewhere.

## Verify the subset

~~~powershell
$d = "$env:LOCALAPPDATA\SceneSeekAI\runtime-10F"
$env:Path = "$d\node-v26.15.1-win-x64;$env:Path"
$py = "$d\venv\Scripts\python.exe"
Push-Location frontend
npm.cmd run build
npm.cmd test
Pop-Location
& $py -B -m unittest discover -s backend/tests
~~~

These checks compile the UI and run frontend and API tests using disposable
software fixtures. They do not measure model accuracy. A compiler error
calls for checking the approved local packages. A port conflict calls for
checking service ownership. A missing worker is unrelated to pairing.
The private notebook, browser harness and research tests are intentionally
outside this subset. Do not attempt to recover them from personal storage.

## Rollback

Stop and close the migrated launcher and exit the shell. On a host with
the previous environment intact, Launch SceneSeek.cmd uses the original
system Python 3.10 and Node on PATH. Use it only for trusted offline
regression checks. A fresh host does not need that unsupported stack.
Keep private history and downloads protected. Do not run both launchers
on the same ports.
